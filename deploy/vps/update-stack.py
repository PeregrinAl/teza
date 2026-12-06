"""Apply already verified local CI images, backing up first and checking health."""
import fcntl
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

COMPOSE = '/usr/local/bin/teza-compose'
CONFIG = Path('/etc/teza/compose.env')
IMAGES = Path('/etc/teza/images.env')
BACKUPS = Path('/var/backups/teza/releases')


def run(*args):
    subprocess.run(args, check=True)


def write_config(content):
    temporary = CONFIG.with_suffix('.next')
    temporary.touch(mode=0o600, exist_ok=True)
    temporary.chmod(0o600)
    temporary.write_text(content)
    run('docker', 'compose', '--env-file', str(temporary), '-f', '/opt/teza/stack/compose.yaml', 'config', '--quiet')
    temporary.replace(CONFIG)


def check_proxy():
    for _ in range(10):
        try:
            urllib.request.urlopen('http://127.0.0.1:8090/api/v1/auth/me', timeout=5)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                return
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError('Web proxy did not reach the protected API')


def update():
    old = CONFIG.read_text()
    images = dict(line.split('=', 1) for line in IMAGES.read_text().splitlines() if '=' in line)
    for component in ('BACKEND', 'WEB'):
        reference = images[component + '_IMAGE']
        if not re.fullmatch('teza-' + component.lower() + ':[0-9a-f]{40}', reference):
            raise ValueError('Expected a verified commit image tag')
        subprocess.run(['docker', 'image', 'inspect', reference], check=True, stdout=subprocess.DEVNULL)
    lines = []
    replaced = set()
    for line in old.splitlines():
        key = line.split('=', 1)[0]
        if key in ('BACKEND_IMAGE', 'WEB_IMAGE'):
            line = key + '=' + images[key]
            replaced.add(key)
        lines.append(line)
    if replaced != {'BACKEND_IMAGE', 'WEB_IMAGE'}:
        raise ValueError('Existing release configuration is incomplete')
    new = '\n'.join(lines) + '\n'
    run(COMPOSE, 'config', '--quiet')
    run('/usr/local/lib/teza/backup.sh')
    recovery = BACKUPS / time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    recovery.mkdir(parents=True, mode=0o700)
    recovery.parent.chmod(0o700)
    shutil.copyfile(CONFIG, recovery / 'compose.env')
    (recovery / 'compose.env').chmod(0o600)
    try:
        write_config(new)
        run(COMPOSE, 'up', '-d', '--wait', '--wait-timeout', '180', 'backend', 'web')
        check_proxy()
    except Exception:
        print('Update failed; restoring previous image references. Database migrations are not undone.', flush=True)
        write_config(old)
        run(COMPOSE, 'up', '-d', '--wait', '--wait-timeout', '180', 'backend', 'web')
        raise
    print('PASS: release healthy; passwords, database image and volume preserved')


if __name__ == '__main__':
    with Path('/run/lock/teza-deploy.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update()
