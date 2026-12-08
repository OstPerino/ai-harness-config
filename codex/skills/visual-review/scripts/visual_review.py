#!/usr/bin/env python3
import argparse
import copy
import datetime
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
from urllib.parse import urlsplit
import uuid

SCHEMAS = Path(__file__).resolve().parents[1] / 'schemas'
WEIGHTS = dict(visual_hierarchy=.15, layout=.15, typography=.1, color_consistency=.1,
               component_consistency=.1, responsive_design=.15, interaction_quality=.15, product_polish=.1)
DEFAULTS = {'scope':'full', 'viewports': [{'id':'mobile','width':375,'height':812}, {'id':'tablet','width':768,'height':1024}, {'id':'desktop','width':1440,'height':900}], 'screenshot_dir':'screenshots', 'min_score':7, 'fail_on_high':True, 'max_review_iterations':1, 'allow_remote':False, 'mask_selectors':[], 'design_guidelines':[]}


def validate(value, schema):
    known = {'$schema','type','properties','required','additionalProperties','items','minItems','minLength','minimum','maximum','enum','const','anyOf'}
    if set(schema) - known:
        raise ValueError('Unsupported schema keyword')
    if 'anyOf' in schema:
        for option in schema['anyOf']:
            try:
                validate(value, option)
                return
            except ValueError:
                pass
        raise ValueError('No schema alternative matched')
    types = {'object':dict, 'array':list, 'string':str, 'boolean':bool, 'null':type(None), 'integer':int, 'number':(int,float)}
    if 'type' in schema:
        names = schema['type'] if isinstance(schema['type'],list) else [schema['type']]
        if not any(isinstance(value, types[n]) and not (isinstance(value,bool) and n in ('integer','number')) for n in names):
            raise ValueError('Invalid value type')
    if 'enum' in schema and value not in schema['enum']:
        raise ValueError('Invalid enum')
    if 'const' in schema and (value != schema['const'] or type(value) is not type(schema['const'])):
        raise ValueError('Invalid constant')
    if isinstance(value,dict):
        props = schema.get('properties',{})
        if set(schema.get('required',[])) - value.keys():
            raise ValueError('Required field absent')
        if schema.get('additionalProperties') is False and value.keys() - props.keys():
            raise ValueError('Unknown field')
        for key,item in value.items():
            if key in props:
                validate(item,props[key])
    if isinstance(value,list):
        if len(value) < schema.get('minItems',0):
            raise ValueError('Too few items')
        for item in value:
            validate(item,schema.get('items',{}))
    if isinstance(value,str) and len(value.strip()) < schema.get('minLength',0):
        raise ValueError('Empty string')
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        if not math.isfinite(value) or value < schema.get('minimum',-math.inf) or value > schema.get('maximum',math.inf):
            raise ValueError('Number out of range')


def read(path):
    return json.loads(Path(path).read_text())


def check(value,name):
    validate(value,read(SCHEMAS / (name+'.schema.json')))


def relative(value):
    p=Path(value)
    if p.is_absolute() or '..' in p.parts or not p.parts or '\\' in value:
        raise ValueError('Unsafe relative path')
    return p


def safe_path(root,name):
    p=root / relative(name)
    if any(v.is_symlink() for v in (p,*p.parents)):
        raise ValueError('Symlink artifact path')
    return p


def config(path):
    raw=read(path)
    check(raw,'config')
    c={**copy.deepcopy(DEFAULTS),**raw}
    u=urlsplit(c['base_url'])
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError('Unsafe application URL')
    if not c['allow_remote'] and u.hostname not in ('localhost','127.0.0.1','::1'):
        raise ValueError('Remote application requires explicit configuration')
    relative(c['screenshot_dir'])
    if not {375,768,1440} <= {v['width'] for v in c['viewports']}:
        raise ValueError('Required viewport widths absent')
    unique([v['id'] for v in c['viewports']])
    unique([r['id'] for r in c['routes']])
    route_ids = {route['id'] for route in c['routes']}
    for r in c['routes']:
        if not r['path'].startswith('/') or r['path'].startswith('//') or '?' in r['path'] or '#' in r['path'] or '\\' in r['path']:
            raise ValueError('Unsafe route')
        unique([s['id'] for s in r['states']])
        if any(state.get('final_route', r['id']) not in route_ids for state in r['states']):
            raise ValueError('Unknown final route')
    return c


def unique(values):
    if len(values)!=len(set(values)) or any(not re.fullmatch(r'[A-Za-z0-9_-]+',v) for v in values):
        raise ValueError('IDs must be unique safe identifiers')


def evidence(root,name):
    p=safe_path(root,name)
    data=p.read_bytes()
    if len(data)<33 or data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR' or b'IEND' not in data[-16:]:
        raise ValueError('Evidence must be a PNG image')
    width,height=struct.unpack('>II',data[16:24])
    if not width or not height:
        raise ValueError('Invalid PNG dimensions')


def finalize(c,o,root):
    check(o,'observations')
    expected={(r['id'],s['id'],v['id']) for r in c['routes'] for s in r['states'] for v in c['viewports']}
    actual=set()
    complete=True
    broken=False
    for row in o['coverage']:
        key=(row['route'],row['state'],row['viewport'])
        if key in actual or key not in expected:
            raise ValueError('Duplicate or unrequested coverage')
        actual.add(key)
        if 'screenshot' in row:
            evidence(root,row['screenshot'])
        complete &= row['status']!='BLOCKED' and row['viewed'] and 'screenshot' in row
        broken |= row['status']=='FAILED' or row.get('critical_flow_failed',False) or row.get('major_layout_defect',False)
    focused=c.get('scope','full')=='focused'
    complete &= actual==expected and (focused or 'scores' in o)
    unique([f['id'] for f in o['findings']])
    for f in o['findings']:
        if f['status']!='OPEN':
            raise ValueError('Initial findings must be OPEN')
        if f['route'] not in {r['id'] for r in c['routes']} or f['viewport'] not in {v['id'] for v in c['viewports']}:
            raise ValueError('Finding outside coverage')
        allowed={r.get('screenshot') for r in o['coverage'] if r['route']==f['route'] and r['viewport']==f['viewport'] and r['viewed']}
        if not set(f['evidence']) <= allowed:
            raise ValueError('Finding evidence must match inspected screen')
        for name in f['evidence']:
            evidence(root,name)
        broken |= f['severity']=='BLOCKER' or (c['fail_on_high'] and f['severity']=='HIGH')
    scores=o.get('scores') if complete and not focused else None
    overall=round(sum(scores[k]['score']*w for k,w in WEIGHTS.items()),2) if scores else None
    status='BLOCKED' if not complete else 'FAILED' if broken or (not focused and overall<c['min_score']) else 'PASSED'
    try:
        commit=subprocess.run(['git','rev-parse','HEAD'],capture_output=True,text=True,timeout=5).stdout.strip() or None
    except (OSError,subprocess.TimeoutExpired):
        commit=None
    result={'scope':c.get('scope','full'),'schema_version':1,'review_id':str(uuid.uuid4()),'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'commit_hash':commit,'application_url':c['base_url'],'review_iterations':1,**o,'scores':scores,'weights':WEIGHTS,'overall_score':overall,'final_status':status}
    check(result,'review')
    write_pair(root,'review',result,render(result))
    return result


def render(r):
    lines=['# Visual review', '', '## Executive summary',r['summary'],f"Status: **{r['final_status']}**; scope: {r.get('scope','full')}",'', '## Review coverage']
    lines += [f"- {x['route']} / {x['state']} / {x['viewport']}: {x['status']}; viewed={x['viewed']}; {x['notes']}" + (f" [Screenshot]({x['screenshot']})" if 'screenshot' in x else '') for x in r['coverage']]
    lines += ['', '## Scorecard','Heuristic design assessments; weights sum to 1. Incomplete evidence yields no score.']
    if r['scores']:
        lines += [f"- {k}: {v['score']}/10 (weight {WEIGHTS[k]}): {v['explanation']}" for k,v in r['scores'].items()]
    lines += [f"Overall: {r['overall_score']}",f"Information architecture: {r['information_architecture']}",'','## Findings']
    for f in r['findings']:
        lines += [f"### {f['id']} — {f['severity']} — {f['status']}",f"{f['route']} / {f['viewport']} / {f['region']}", f['description'],f"Impact: {f['impact']}",f"Correction: {f['correction']}",f"Acceptance: {f['acceptance']}"] + [f"[Screenshot]({p})" for p in f['evidence']]
    lines += ['', '## Improvement plan']+[f"- {f['id']}: {f['correction']}" for f in sorted(r['findings'],key=lambda f:['BLOCKER','HIGH','MEDIUM','LOW'].index(f['severity']))]
    lines += ['', '## Verification']+[f"- {v}" for v in r['limitations']]+['No independent re-review. The executor records fix verification separately.']
    return '\n\n'.join(lines)+'\n'


def write_pair(root,stem,data,markdown):
    root.mkdir(parents=True,exist_ok=True)
    paths=[safe_path(root,stem+'.json'),safe_path(root,stem+'.md')]
    if any(p.exists() for p in paths):
        raise ValueError('Immutable artifact already exists')
    for p,body in zip(paths,[json.dumps(data,ensure_ascii=False,indent=2)+'\n',markdown]):
        with p.open('x') as out:
            out.write(body)


def verify(review,v,root):
    check(review,'review')
    check(v,'verification-input')
    original={f['id']:f for f in review['findings']}
    unique([f['id'] for f in v['findings']])
    if {f['id'] for f in v['findings']}!=original.keys():
        raise ValueError('Verification must retain all finding IDs')
    for f in v['findings']:
        if f['status']=='ACCEPTED' and not f.get('authorization'):
            raise ValueError('ACCEPTED requires owner authorization reference')
        for path in f['evidence']:
            evidence(root,path)
    required={(r['route'],r['state'],r['viewport']) for r in review['coverage'] if r['status']=='FAILED' or r.get('critical_flow_failed') or r.get('major_layout_defect')}
    checked=set()
    for row in v.get('coverage',[]):
        key=(row['route'],row['state'],row['viewport'])
        if key in checked or key not in {(r['route'],r['state'],r['viewport']) for r in review['coverage']}:
            raise ValueError('Invalid verification coverage')
        if row['status']!='PASSED' or not row['viewed'] or row.get('critical_flow_failed') or row.get('major_layout_defect') or 'screenshot' not in row:
            raise ValueError('Fix coverage did not pass')
        evidence(root,row['screenshot'])
        checked.add(key)
    for finding in v['findings']:
        if finding['status']!='RESOLVED':
            continue
        old=original[finding['id']]
        affected={(r['route'],r['state'],r['viewport']) for r in review['coverage'] if r['route']==old['route'] and r['viewport']==old['viewport'] and r.get('screenshot') in old['evidence']}
        matching={r['screenshot'] for r in v.get('coverage',[]) if (r['route'],r['state'],r['viewport']) in affected}
        if not affected or not affected <= checked or not set(finding['evidence']) <= matching:
            raise ValueError('Resolved finding requires matching inspected fix coverage')
    if not required <= checked:
        raise ValueError('Failed browser checks must be verified by executor')
    status='FAILED' if any(f['status'] in ('OPEN','REGRESSED') or (f['status']=='ACCEPTED' and original[f['id']]['severity']=='BLOCKER') for f in v['findings']) else 'PASSED' if v['checks_passed'] else 'BLOCKED'
    if review['final_status']=='FAILED' and not original and not required:
        status='FAILED'
    if review['final_status']=='BLOCKED':
        status='BLOCKED'
    result={'review_id':review['review_id'],'kind':'executor-verification','review_iterations':1,'final_status':status,**v}
    write_pair(root,'verification',result,'# Executor verification\n\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['validate-config','finalize','verify-fixes'])
    parser.add_argument('--config'); parser.add_argument('--observations'); parser.add_argument('--artifacts'); parser.add_argument('--review')
    a=parser.parse_args()
    try:
        if a.command=='validate-config':
            print(json.dumps(config(a.config),ensure_ascii=False))
            return 0
        root=Path(a.artifacts).absolute()
        safe_path(root,'review.json')
        if a.command=='finalize':
            result=finalize(config(a.config),read(a.observations),root)
        else:
            result=verify(read(a.review),read(a.observations),root)
        print(result['final_status'])
        return {'PASSED':0,'FAILED':1,'BLOCKED':2}[result['final_status']]
    except (ValueError,OSError,TypeError,KeyError):
        print('BLOCKED: invalid input, unsafe path, or unavailable evidence; no passing report written',file=sys.stderr)
        return 2

if __name__=='__main__':
    sys.exit(main())
