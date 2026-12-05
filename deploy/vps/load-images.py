"""Download CI artifacts with short-lived URLs; verify before docker load."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load(downloads):
    images = []
    for component in ('backend', 'web'):
        item = downloads[component]
        assert re.fullmatch('[0-9a-f]{40}', item['commit'])
        target = Path('/opt/teza/artifacts') / component / item['commit']
        target.mkdir(parents=True, exist_ok=True)
        archive = target / 'artifact.zip'
        if not archive.exists() or digest(archive) != item['zip_sha']:
            with urllib.request.urlopen(item['url'], timeout=60) as response, archive.open('wb') as out:
                while block := response.read(1024 * 1024):
                    out.write(block)
        assert digest(archive) == item['zip_sha'], 'GitHub artifact digest mismatch'
        with zipfile.ZipFile(archive) as bundle:
            assert set(bundle.namelist()) == {'image.tar.gz', 'image.tar.gz.sha256', 'COMMIT'}
            bundle.extractall(target)
        assert (target / 'COMMIT').read_text().strip() == item['commit']
        manifest = (target / 'image.tar.gz.sha256').read_text()
        assert re.fullmatch('[0-9a-f]{64}  image.tar.gz\n?', manifest)
        assert digest(target / 'image.tar.gz') == manifest[:64], 'Image digest mismatch'
        subprocess.run(['docker', 'load', '-i', str(target / 'image.tar.gz')], check=True)
        image = f'teza-{component}:{item["commit"]}'
        subprocess.run(['docker', 'image', 'inspect', image], check=True, stdout=subprocess.DEVNULL)
        images.append(f'{component.upper()}_IMAGE={image}')
    db = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{index .RepoDigests 0}}', 'postgres:18-alpine'], text=True).strip()
    images.append('DB_IMAGE=' + db)
    Path('/etc/teza/images.env').write_text('\n'.join(images) + '\n')
    print('Verified images ready')


if __name__ == '__main__':
    load(json.loads(Path(sys.argv[1]).read_text()))
