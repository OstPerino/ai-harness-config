import argparse
import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / 'tests/fixtures/visual-review'


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def snapshot():
    return {str(p.relative_to(FIXTURES)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in FIXTURES.rglob('*') if p.is_file()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--node', default='node')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    before = snapshot()
    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=str(FIXTURES)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for variant, code in [('clean', 0), ('defective', 1)]:
            config = json.loads((FIXTURES / (variant + '.json')).read_text())
            config['base_url'] = f'http://127.0.0.1:{server.server_port}'
            config_path = output / (variant + '.json')
            config_path.write_text(json.dumps(config))
            artifacts = output / variant
            run = subprocess.run([args.node, str(ROOT / 'shared/skills/visual-review/scripts/capture.mjs'),
                                  '--config', str(config_path), '--artifacts', str(artifacts)],
                                 env=os.environ.copy(), capture_output=True, text=True, timeout=120)
            assert run.returncode == code, (variant, run.returncode, run.stdout, run.stderr)
            captured = json.loads((artifacts / 'capture.json').read_text())
            assert not captured['blocked'], variant
            assert len(captured['coverage']) == sum(len(r['states']) for r in config['routes']) * 3
            for row in captured['coverage']:
                assert row['viewed'] is False
                assert (artifacts / row['screenshot']).read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
            if variant == 'clean':
                assert all(row['status'] == 'PASSED' and not row.get('major_layout_defect') for row in captured['coverage'])
            else:
                assert any(row.get('major_layout_defect') and row['viewport'] == 'mobile' for row in captured['coverage'])
                assert any(row['status'] == 'FAILED' and row['state'] == 'feedback' for row in captured['coverage'])
            print(f'{variant}: browser checks and PNG evidence passed; no visual approval inferred')
        assert snapshot() == before, 'capture changed fixture sources'
        print('fixture sources unchanged; owned server cleaned up on exit')
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == '__main__':
    main()
