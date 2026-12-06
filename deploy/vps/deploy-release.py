"""Fetch public CI deployment releases directly on VPS; no GitHub token required."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.request


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'teza-deploy'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(2 * 1024 * 1024)


def download(url, target, expected):
    if target.exists() and sha(target) == expected:
        return
    partial = target.with_suffix('.partial')
    for attempt in range(3):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            headers = {'User-Agent': 'teza-deploy'}
            if offset:
                headers['Range'] = f'bytes={offset}-'
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=60) as response:
                with partial.open('ab' if response.status == 206 and offset else 'wb') as out:
                    while block := response.read(1024 * 1024):
                        out.write(block)
            if sha(partial) != expected:
                partial.unlink()
                raise ValueError('Image digest mismatch')
            partial.replace(target)
            return
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(1)


def fetch(component, commit):
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Use the complete verified commit SHA')
    repo = 'PeregrinAl/teza-' + component
    api = 'https://api.github.com/repos/' + repo
    runs = json.loads(read(api + '/actions/runs?head_sha=' + commit + '&event=push&per_page=20'))
    if not any(r['head_sha'] == commit and r['name'] == 'Verify' and r['status'] == 'completed'
               and r['conclusion'] == 'success' for r in runs['workflow_runs']):
        raise ValueError('No successful completed CI for requested commit')
    release = json.loads(read(api + '/releases/tags/deploy-' + commit))
    if release['draft'] or release['target_commitish'] != commit:
        raise ValueError('Release does not target the requested commit')
    assets = {item['name']: item for item in release['assets']}
    base = 'https://github.com/' + repo + '/releases/download/deploy-' + commit + '/'
    if read(base + 'COMMIT').decode().strip() != commit:
        raise ValueError('Release COMMIT mismatch')
    manifest = read(base + 'image.tar.gz.sha256').decode()
    if not re.fullmatch('[0-9a-f]{64}  image.tar.gz\n?', manifest):
        raise ValueError('Invalid image checksum manifest')
    expected = manifest[:64]
    if assets['image.tar.gz'].get('digest') != 'sha256:' + expected:
        raise ValueError('GitHub asset digest and manifest differ')
    target = Path('/opt/teza/artifacts') / component / commit
    target.mkdir(parents=True, exist_ok=True)
    archive = target / 'image.tar.gz'
    download(base + 'image.tar.gz', archive, expected)
    subprocess.run(['docker', 'load', '-i', str(archive)], check=True)
    reference = 'teza-' + component + ':' + commit
    subprocess.run(['docker', 'image', 'inspect', reference], check=True, stdout=subprocess.DEVNULL)
    print('Verified image:', reference, flush=True)
    return reference


def deploy(backend, web, load_only):
    if os.geteuid() != 0:
        raise PermissionError('Run on the VPS as root')
    with Path('/run/lock/teza-release.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backend_image = fetch('backend', backend)
        web_image = fetch('web', web)
        config = Path('/etc/teza/compose.env')
        if config.exists():
            database = dict(line.split('=', 1) for line in config.read_text().splitlines() if '=' in line)['DB_IMAGE']
        else:
            database = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{index .RepoDigests 0}}', 'postgres:18-alpine'], text=True).strip()
        temporary = Path('/etc/teza/images.next')
        temporary.touch(mode=0o600, exist_ok=True)
        temporary.chmod(0o600)
        temporary.write_text(f'BACKEND_IMAGE={backend_image}\nWEB_IMAGE={web_image}\nDB_IMAGE={database}\n')
        temporary.replace('/etc/teza/images.env')
        if not load_only:
            subprocess.run(['python3', str(Path(__file__).with_name('update-stack.py'))], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--load-only', action='store_true', help='Prepare images for a first installation')
    parser.add_argument('backend_commit')
    parser.add_argument('web_commit')
    args = parser.parse_args()
    deploy(args.backend_commit, args.web_commit, args.load_only)
