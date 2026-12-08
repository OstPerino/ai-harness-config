#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from visual_review import config


def run(config_path, artifacts, node, start=False):
    c=config(config_path)
    child=None
    try:
        if start:
            if not c.get('start_command'):
                raise ValueError('Start command absent')
            child=subprocess.Popen(c['start_command'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            deadline=time.monotonic()+c.get('start_timeout_seconds',30)
            while True:
                if child.poll() is not None:
                    raise ValueError('Application exited before readiness')
                try:
                    with urllib.request.urlopen(c['base_url'],timeout=1) as response:
                        if response.status<400:
                            break
                except (OSError,urllib.error.URLError):
                    pass
                if time.monotonic()>=deadline:
                    raise ValueError('Application readiness timeout')
                time.sleep(.1)
        return subprocess.run([node,str(Path(__file__).with_name('capture.mjs')),'--config',config_path,'--artifacts',artifacts],check=False).returncode
    finally:
        if child is not None:
            try:
                os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:
                pass
            deadline=time.monotonic()+3
            while time.monotonic()<deadline:
                child.poll()
                try:
                    os.killpg(child.pid,0)
                except ProcessLookupError:
                    break
                time.sleep(.05)
            try:
                os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=3)



def main():
    p=argparse.ArgumentParser()
    p.add_argument('--config',required=True);p.add_argument('--artifacts',required=True)
    p.add_argument('--node',default='node');p.add_argument('--start',action='store_true')
    a=p.parse_args()
    def stop(signum,frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        return run(a.config,a.artifacts,a.node,a.start)
    except (OSError,ValueError,KeyboardInterrupt):
        print('BLOCKED: capture or application startup unavailable',file=sys.stderr)
        return 2

if __name__=='__main__':
    sys.exit(main())
