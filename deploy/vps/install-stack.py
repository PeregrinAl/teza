"""Install a Compose release and restore a verified initial snapshot once."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def install(snapshot, public_ip):
    assert os.geteuid() == 0
    public_ip = str(ipaddress.IPv4Address(public_ip))
    templates = Path(__file__).parent
    root = Path('/opt/teza/stack')
    nginx = root / 'nginx'
    nginx.mkdir(parents=True, exist_ok=True)
    config = Path('/etc/teza/compose.env')
    metadata = json.loads((snapshot / 'metadata.json').read_text())
    dump = snapshot / 'database.dump'
    assert hashlib.sha256(dump.read_bytes()).hexdigest() == metadata['dump_sha256']
    if not config.exists():
        editor = dict(line.split('=', 1) for line in (snapshot / 'editor.env').read_text().splitlines() if '=' in line)['EDITOR_PASSWORD']
        assert re.fullmatch('[A-Za-z0-9_-]{12,72}', editor), 'Unexpected credential format'
        images = Path('/etc/teza/images.env').read_text()
        old_mask = os.umask(0o077)
        try:
            config.write_text(images + f'POSTGRES_ADMIN_PASSWORD={secrets.token_urlsafe(36)}\nPOSTGRES_PASSWORD={secrets.token_urlsafe(36)}\nEDITOR_PASSWORD={editor}\n')
        finally:
            os.umask(old_mask)
    config.chmod(0o600)
    for filename in ('compose.yaml', 'init-db.sh'):
        shutil.copyfile(templates / filename, root / filename)
    (root / 'init-db.sh').chmod(0o755)
    shutil.copyfile(templates / 'nginx-routes.conf', nginx / 'routes.conf')
    (nginx / 'nginx.conf').write_text((templates / 'nginx.conf.template').read_text().replace('@PUBLIC_IP@', public_ip))
    shutil.copyfile(templates / 'teza-compose', '/usr/local/bin/teza-compose')
    Path('/usr/local/bin/teza-compose').chmod(0o755)
    compose = '/usr/local/bin/teza-compose'
    run([compose, 'config', '--quiet'])
    run([compose, 'up', '-d', '--wait', 'db'])
    marker = root / 'restored.sha256'
    if not marker.exists():
        existing = subprocess.check_output([compose, 'exec', '-T', 'db', 'psql', '-U', 'postgres', '-d', 'teza', '-Atc', "select to_regclass('public.questions') is not null"], text=True).strip()
        assert existing == 'f', 'Database already contains questions; refusing automatic restore'
        with dump.open('rb') as stream:
            run([compose, 'exec', '-T', 'db', 'pg_restore', '-U', 'postgres', '--role=teza', '-d', 'teza', '--no-owner', '--no-acl', '--exit-on-error'], stdin=stream)
        count = subprocess.check_output([compose, 'exec', '-T', 'db', 'psql', '-U', 'postgres', '-d', 'teza', '-Atc', 'select count(*) from questions'], text=True).strip()
        assert int(count) == metadata['questions'], 'Restored row count mismatch'
        marker.write_text(metadata['dump_sha256'] + '\n')
        print('Restored questions:', count)
    run([compose, 'up', '-d', '--wait'])
    helpers = Path('/usr/local/lib/teza')
    helpers.mkdir(parents=True, exist_ok=True)
    for filename in ('reload-web.sh', 'backup.sh', 'update-stack.py', 'deploy-release.py'):
        shutil.copyfile(templates / filename, helpers / filename)
        (helpers / filename).chmod(0o755)
    shutil.copyfile(templates / 'teza-release', '/usr/local/bin/teza-release')
    Path('/usr/local/bin/teza-release').chmod(0o755)
    for filename in ('teza-certbot.service', 'teza-certbot.timer', 'teza-backup.service', 'teza-backup.timer'):
        shutil.copyfile(templates / filename, Path('/etc/systemd/system') / filename)
    run(['systemctl', 'daemon-reload'])
    run(['systemctl', 'enable', '--now', 'teza-backup.timer'])
    print('Compose stack ready. Configure webroot renewal before enabling certificate timer.')


if __name__ == '__main__':
    install(Path(sys.argv[1]), sys.argv[2])
