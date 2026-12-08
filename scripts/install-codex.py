#!/usr/bin/env python3
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import shlex
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
CONFIG_MARKERS = ('# >>> ai-harness-config', '# <<< ai-harness-config')
RULE_MARKERS = ('<!-- >>> ai-harness-config -->', '<!-- <<< ai-harness-config -->')


def fail(message):
    raise ValueError(message)


def read(path, default=''):
    return path.read_text() if path.exists() else default


def strip_block(text, markers):
    start, end = markers
    lines = text.splitlines(keepends=True)
    opening = [i for i, line in enumerate(lines) if line.rstrip('\r\n') == start]
    closing = [i for i, line in enumerate(lines) if line.rstrip('\r\n') == end]
    if not opening and not closing:
        return text, ''
    if len(opening) != 1 or len(closing) != 1 or opening[0] >= closing[0]:
        fail('Malformed managed block: ' + start)
    a, b = opening[0], closing[0] + 1
    return ''.join(lines[:a] + lines[b:]), ''.join(lines[a:b])


def add_block(text, body, markers):
    if not body:
        return text
    return text + ('' if not text or text.endswith('\n') else '\n') + markers[0] + '\n' + body.rstrip('\n') + '\n' + markers[1] + '\n'


def recover_config_block(text, owned):
    original = tomllib.loads(text)
    lines = text.splitlines(keepends=True)
    clean = [line for line in lines if line.rstrip('\r\n') not in CONFIG_MARKERS]
    remainder = ''.join(clean)
    if tomllib.loads(remainder) != original:
        fail('Config marker appears inside a TOML value')
    entries = tomllib.loads(owned).get('skills', {}).get('config', [])
    if len(entries) != 1 or set(entries[0]) != {'path', 'enabled'} or entries[0]['enabled'] is not False:
        fail('Unrecognized config ownership in manifest')
    expected = entries[0]
    settings = original.get('skills', {}).get('config', [])
    matching = [entry for entry in settings if entry.get('path') == expected['path']]
    if not matching:
        return remainder
    if matching != [expected] or matching[0].get('enabled') is not False:
        fail('Managed skill entry was changed or duplicated')
    for start, line in enumerate(clean):
        if not line.lstrip().startswith('[['):
            continue
        indexes = [start]
        for index in range(start + 1, len(clean)):
            value = clean[index].lstrip()
            if value.strip() and not value.startswith('#'):
                indexes.append(index)
                if len(indexes) == 3:
                    break
        try:
            candidate = tomllib.loads(''.join(clean[index] for index in indexes))
        except tomllib.TOMLDecodeError:
            continue
        if candidate != {'skills': {'config': [expected]}}:
            continue
        result = ''.join(line for index, line in enumerate(clean) if index not in indexes)
        after = tomllib.loads(result)
        remaining = after.get('skills', {}).get('config', [])
        if expected in remaining:
            continue
        after.setdefault('skills', {})['config'] = settings
        if after == original and remaining == [entry for entry in settings if entry != expected]:
            return result
    fail('Cannot locate the owned skill entry without changing other settings')


def strip_config_block(text, owned):
    markers = [line for line in text.splitlines() if line in CONFIG_MARKERS]
    if owned and markers in ([], [CONFIG_MARKERS[0]], [CONFIG_MARKERS[1]]):
        return recover_config_block(text, owned)
    remaining, block = strip_block(text, CONFIG_MARKERS)
    if block == owned:
        return remaining
    if owned and block:
        prefix = ''.join(owned.splitlines(keepends=True)[:-1])
        if block.startswith(prefix):
            extra = ''.join(block[len(prefix):].splitlines(keepends=True)[:-1])
            expected = tomllib.loads(owned)
            additions = tomllib.loads(extra)
            if extra.lstrip().startswith('[') and additions and not expected.keys() & additions.keys():
                if tomllib.loads(block) == dict(expected, **additions):
                    return text.replace(block, extra, 1)
    fail('Managed block was modified or has no owner: config_block')


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + '\n'


def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        if path.exists():
            os.fchmod(fd, path.stat().st_mode & 0o777)
        else:
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(content)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def tree_hash(source):
    if source.is_symlink() or not source.is_dir():
        fail('Release source must be an ordinary directory')
    digest = hashlib.sha256()
    for path in sorted(source.rglob('*')):
        if path.is_symlink():
            fail('Release source contains a symlink: ' + str(path))
        if any(part == '__pycache__' or part.endswith('.pyc') for part in path.relative_to(source).parts):
            continue
        if path.is_file():
            digest.update(str(path.relative_to(source)).encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()[:24]


def no_symlink_parents(path):
    for parent in (path, *path.parents):
        if parent.is_symlink():
            fail('Refusing symlinked installation path: ' + str(parent))


def journal_save(state, paths):
    backups = state / 'backups'
    backups.mkdir(exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='install-', dir=backups))
    journal = []
    for i, path in enumerate(paths):
        entry = {'path': str(path), 'kind': 'absent'}
        if path.is_symlink():
            entry.update(kind='symlink', target=str(path.readlink()))
        elif path.is_file():
            shutil.copy2(path, backup / str(i))
            entry.update(kind='file', copy=str(i), sha256=hashlib.sha256((backup / str(i)).read_bytes()).hexdigest())
        elif path.exists():
            fail('Refusing to replace a directory: ' + str(path))
        journal.append(entry)
    atomic(backup / 'journal.json', json_text(journal))
    return backup, journal


def journal_apply(backup, journal):
    for item in reversed(journal):
        path = Path(item['path'])
        if path.is_symlink() or path.is_file():
            path.unlink()
        if item['kind'] == 'file':
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup / item['copy'], path)
        elif item['kind'] == 'symlink':
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(item['target'])


def restore(args, home, skills):
    state = home / 'harness'
    backup = Path(os.path.abspath(args.restore))
    if backup.parent != state / 'backups':
        fail('Restore requires a backup directory from this Codex home')
    no_symlink_parents(backup / 'journal.json')
    journal = json.loads((backup / 'journal.json').read_text())
    if not isinstance(journal, list):
        fail('Invalid restore journal')
    allowed = {home / n for n in ('config.toml', 'hooks.json', 'AGENTS.md', 'harness/manifest.json')}
    seen = set()
    for item in journal:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            fail('Invalid restore entry')
        path = Path(item['path'])
        if str(path) != os.path.abspath(path) or path in seen or (path not in allowed and path.parent not in (home / 'agents', skills)):
            fail('Invalid restore destination')
        seen.add(path)
        no_symlink_parents(path.parent)
        if path.exists() and path.is_dir() and not path.is_symlink():
            fail('Restore destination is a directory: ' + str(path))
        if item.get('kind') == 'file':
            copy = item.get('copy')
            if not isinstance(copy, str) or not copy.isdigit():
                fail('Invalid restore copy')
            no_symlink_parents(backup / copy)
            if not (backup / copy).is_file():
                fail('Missing restore copy')
            if 'sha256' in item and hashlib.sha256((backup / copy).read_bytes()).hexdigest() != item['sha256']:
                fail('Backup copy was modified')
        elif item.get('kind') == 'symlink':
            if not isinstance(item.get('target'), str) or not item['target'] or '\x00' in item['target']:
                fail('Invalid restore symlink')
        elif item.get('kind') != 'absent':
            fail('Invalid restore kind')
    if args.dry_run:
        print('restore:', backup)
        return
    undo, current = journal_save(state, [Path(item['path']) for item in journal])
    try:
        journal_apply(backup, journal)
    except BaseException:
        journal_apply(undo, current)
        raise
    print('restored:', backup, 'undo backup:', undo)


def file_state(path):
    if path.is_symlink():
        return path.readlink()
    if path.is_file():
        return path.read_bytes()
    if path.exists():
        fail('Expected a file or link: ' + str(path))
    return None


def install(args, home, skills, staging):
    state = home / 'harness'
    for path in (home, home / 'agents', state / 'releases', state / 'backups', skills):
        no_symlink_parents(path)
    lock = state / 'install.lock'
    if lock.exists() or lock.is_symlink():
        no_symlink_parents(lock / 'backup')
        if not args.restore or read(lock / 'backup') != os.path.abspath(args.restore):
            fail('Interrupted operation owns ' + str(lock) + '; restore its recorded backup')
        restore(args, home, skills)
        if not args.dry_run:
            (lock / 'backup').unlink()
            lock.rmdir()
        return
    if args.restore:
        restore(args, home, skills)
        return
    manifest_path = state / 'manifest.json'
    no_symlink_parents(manifest_path)
    watched = {path: file_state(path) for path in [manifest_path, *(home / name for name in ('config.toml', 'AGENTS.md', 'hooks.json'))]}
    old = json.loads(read(manifest_path, '{}'))
    if not isinstance(old, dict):
        fail('Invalid manifest')
    if args.uninstall and not old:
        print('codex: not installed')
        return
    if old and (old.get('version') != 1 or old.get('skills_home') != str(skills) or not isinstance(old.get('links'), list) or not isinstance(old.get('hooks'), dict)):
        fail('Invalid manifest or changed skills directory')
    for filename in ('config.toml', 'hooks.json', 'AGENTS.md'):
        if (home / filename).is_symlink():
            fail('Refusing managed writes through symlink: ' + filename)
    if manifest_path.is_symlink():
        fail('Refusing a symlinked manifest')
    config_path, hooks_path, rules_path = (home / n for n in ('config.toml', 'hooks.json', 'AGENTS.md'))
    original_config = read(config_path)
    tomllib.loads(original_config)
    config = strip_config_block(original_config, old.get('config_block', ''))
    rules, rules_block = strip_block(read(rules_path), RULE_MARKERS)
    for field, block in [('rules_block', rules_block)]:
        if block != old.get(field, ''):
            fail('Managed block was modified or has no owner: ' + field)
    hooks = json.loads(read(hooks_path, '{}'))
    if not isinstance(hooks, dict) or not isinstance(hooks.get('hooks', {}), dict):
        fail('Invalid hooks.json')
    previous_hooks = old.get('hooks', {})
    if any(not isinstance(entries, list) for entries in previous_hooks.values()):
        fail('Invalid manifest hooks')
    for event, entries in hooks.get('hooks', {}).items():
        if not isinstance(entries, list):
            fail('Invalid hook groups: ' + event)
    old_links = {}
    for item in old.get('links', []):
        if not isinstance(item, dict) or item.get('kind') not in ('agent', 'skill') or not isinstance(item.get('name'), str) or Path(item['name']).name != item['name'] or item['name'] in ('', '.', '..'):
            fail('Invalid owned link in manifest')
        path = (home / 'agents' if item['kind'] == 'agent' else skills) / item['name']
        target = item.get('target', '')
        if not isinstance(target, str) or not Path(target).resolve().is_relative_to((state / 'releases').resolve()):
            fail('Owned target is outside releases')
        old_links[path] = target
    desired = {}
    release_id = None
    release_source = None
    if not args.uninstall:
        subprocess.run(['sh', str(ROOT / 'scripts/render.sh'), '--check'], check=True, stdout=subprocess.DEVNULL)
        release_source = ROOT / 'codex'
        release_id = tree_hash(release_source)
        if args.release:
            if not re_release(args.release):
                fail('Invalid release id')
            release_source = state / 'releases' / args.release
            if not release_source.is_dir() or tree_hash(release_source) != args.release:
                fail('Release missing or modified')
            release_id = args.release
        snapshot = staging / 'content'
        shutil.copytree(release_source, snapshot, symlinks=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        if tree_hash(snapshot) != release_id:
            fail('Release source changed while taking its snapshot; retry after edits finish')
        release_source = snapshot
        release = state / 'releases' / release_id
        no_symlink_parents(release)
        if release.exists() and tree_hash(release) != release_id:
            fail('Existing release was modified')
        for path in sorted((release_source / 'agents').glob('*.toml')):
            agent = tomllib.loads(path.read_text())
            if not all(isinstance(agent.get(k), str) and agent[k] for k in ('name', 'description', 'developer_instructions')):
                fail('Invalid agent: ' + path.name)
            desired[home / 'agents' / path.name] = (str(release / 'agents' / path.name), 'agent')
        for path in sorted((release_source / 'skills').iterdir()):
            if path.is_dir() and (path / 'SKILL.md').is_file():
                desired[skills / path.name] = (str(release / 'skills' / path.name), 'skill')
        for path, (target, _) in desired.items():
            watched[path] = file_state(path)
            if path.is_symlink():
                if str(path.readlink()) != old_links.get(path):
                    fail('Foreign or modified symlink: ' + str(path))
            elif path.exists():
                fail('Foreign file/directory: ' + str(path))
        rules = add_block(rules, (release_source / 'AGENTS.md').read_text(), RULE_MARKERS)
        brainstorming = skills / 'brainstorming/SKILL.md'
        config_body = ''
        if brainstorming.exists():
            settings = tomllib.loads(config).get('skills', {}).get('config', [])
            existing = [s for s in settings if s.get('path') == str(brainstorming)]
            if existing and any(s.get('enabled', True) for s in existing):
                fail('Existing brainstorming config enables the conflicting workflow; review it first')
            if not existing:
                config_body = '[[skills.config]]\npath = ' + json.dumps(str(brainstorming)) + '\nenabled = false\n'
        config = add_block(config, config_body, CONFIG_MARKERS)
        command = shlex.quote(sys.executable) + ' ' + shlex.quote(str(release / 'hooks/dispatch.py'))
        new_hooks = {
            'SessionStart': [{'matcher': 'startup|resume|clear|compact|fork', 'hooks': [{'type': 'command', 'command': command + ' session', 'timeout': 10}]}],
            'PreToolUse': [{'matcher': '.*', 'hooks': [{'type': 'command', 'command': command + ' pre', 'timeout': 15}]}],
            'PostToolUse': [{'matcher': '^(apply_patch|Edit|Write|MultiEdit)$', 'hooks': [{'type': 'command', 'command': command + ' post', 'timeout': 300}]}],
        }
    else:
        new_hooks = {}
    tomllib.loads(config)
    owned_hooks = {}
    merged = dict(hooks)
    merged['hooks'] = dict(hooks.get('hooks', {}))
    for event in sorted(set(previous_hooks) | set(new_hooks)):
        current = list(merged['hooks'].get(event, []))
        for entry in previous_hooks.get(event, []):
            if entry in current:
                current.remove(entry)
        owned_hooks[event] = []
        for entry in new_hooks.get(event, []):
            if entry not in current:
                current.append(entry)
                owned_hooks[event].append(entry)
        if current:
            merged['hooks'][event] = current
        else:
            merged['hooks'].pop(event, None)
    manifest = {'version': 1, 'release': release_id, 'source_repo': str(ROOT), 'skills_home': str(skills), 'links': [{'kind': kind, 'name': p.name, 'target': target} for p, (target, kind) in desired.items()], 'hooks': owned_hooks, 'config_block': strip_block(config, CONFIG_MARKERS)[1], 'rules_block': strip_block(rules, RULE_MARKERS)[1]}
    writes = {config_path: config, hooks_path: json_text(merged), rules_path: rules, manifest_path: json_text(manifest)}
    if args.uninstall:
        writes[manifest_path] = None
    changes = {}
    for path, text in writes.items():
        if text is None:
            if path.exists():
                changes[path] = None
        elif read(path) != text:
            changes[path] = text
    link_changes = {}
    for path, (target, _) in desired.items():
        if not path.is_symlink() or str(path.readlink()) != target:
            link_changes[path] = target
    for path, target in old_links.items():
        if path not in desired and path.is_symlink() and str(path.readlink()) == target:
            watched[path] = Path(target)
            link_changes[path] = None
    for path in changes:
        if path.exists() and not path.is_file():
            fail('Not a regular file: ' + str(path))
    print('codex:', 'uninstall' if args.uninstall else release_id, 'files=' + str(len(changes)), 'links=' + str(len(link_changes)))
    if args.dry_run or not (changes or link_changes):
        return
    state.mkdir(parents=True, exist_ok=True)
    lock = state / 'install.lock'
    try:
        lock.mkdir()
    except FileExistsError:
        fail('Another install or interrupted operation owns ' + str(lock))
    backup = None
    journal = []
    touched = set()
    keep_marker = False

    def begin_change(path):
        no_symlink_parents(path.parent)
        if file_state(path) != watched[path]:
            fail('File changed during install: ' + str(path))
        touched.add(str(path))

    try:
        if not args.uninstall and not release.exists():
            stage = Path(tempfile.mkdtemp(prefix='.release-', dir=state))
            try:
                shutil.copytree(release_source, stage / 'content', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
                if tree_hash(stage / 'content') != release_id:
                    fail('Staged release hash differs from its content id')
                (state / 'releases').mkdir(exist_ok=True)
                os.replace(stage / 'content', release)
            finally:
                shutil.rmtree(stage)
        for path, before in watched.items():
            if file_state(path) != before:
                fail('File changed during install planning: ' + str(path))
        backup, journal = journal_save(state, list(changes) + list(link_changes))
        atomic(lock / 'backup', str(backup))
        print('recovery journal:', backup, flush=True)
        count = 0
        for path, text in changes.items():
            if path == manifest_path:
                continue
            begin_change(path)
            atomic(path, text)
            count += 1
            if os.environ.get('HARNESS_TEST_FAIL_AFTER') == str(count):
                raise OSError('Injected installation failure')
        for path, target in link_changes.items():
            begin_change(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_symlink():
                path.unlink()
            if target is not None:
                path.symlink_to(target)
        if manifest_path in changes:
            begin_change(manifest_path)
            if changes[manifest_path] is None:
                manifest_path.unlink()
            else:
                atomic(manifest_path, changes[manifest_path])
    except BaseException:
        if backup is not None:
            keep_marker = True
            journal_apply(backup, [entry for entry in journal if entry['path'] in touched])
            keep_marker = False
        raise
    finally:
        if not keep_marker:
            (lock / 'backup').unlink(missing_ok=True)
            lock.rmdir()
    print('backup:', backup)
    if not args.uninstall:
        print('Restart Codex; review and trust the installed definitions with /hooks. No trust records or sandbox settings were changed.')


def re_release(value):
    return len(value) == 24 and all(c in '0123456789abcdef' for c in value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--uninstall', action='store_true')
    parser.add_argument('--restore')
    parser.add_argument('--release')
    args = parser.parse_args()
    if sum([args.uninstall, bool(args.restore), bool(args.release)]) > 1:
        fail('Choose one operation')
    home = Path(os.path.abspath(os.environ.get('CODEX_HOME', Path.home() / '.codex')))
    skills = Path(os.path.abspath(os.environ.get('AGENTS_SKILLS_HOME', Path.home() / '.agents/skills')))
    if skills != Path.home() / '.agents/skills':
        fail('AGENTS_SKILLS_HOME must be the native discovery root HOME/.agents/skills; use an isolated HOME for a separate installation')
    locks = sorted({hashlib.sha256(str(p).encode()).hexdigest() for p in (home, skills)})
    descriptors = []
    try:
        for name in locks:
            path = Path('/tmp').resolve() / ('ai-harness-install-' + str(os.getuid()) + '-' + name + '.lock')
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            descriptors.append(fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fail('Another install owns this Codex home or skills directory')
        with tempfile.TemporaryDirectory(prefix='harness-plan-') as temp:
            install(args, home, skills, Path(temp))
    finally:
        for fd in descriptors:
            os.close(fd)


def interrupted(signum, frame):
    raise InterruptedError('Installation interrupted by signal ' + str(signum))


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupted)
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError) as error:
        print('install-codex:', error, file=sys.stderr)
        raise SystemExit(1)
