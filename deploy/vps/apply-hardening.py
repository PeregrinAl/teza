"""Apply nginx and SSH limits only after syntax checks, restoring files on failure."""
import ipaddress
from pathlib import Path
import shutil
import subprocess
import sys
import time


def apply(public_ip):
    public_ip = str(ipaddress.IPv4Address(public_ip))
    source = Path(__file__).parent
    nginx = Path('/opt/teza/stack/nginx')
    ssh = Path('/etc/ssh/sshd_config.d/00-teza-key-only.conf')
    backup = Path('/var/backups/teza/hardening') / time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    backup.mkdir(parents=True, mode=0o700)
    backup.parent.chmod(0o700)
    files = {nginx / 'nginx.conf': backup / 'nginx.conf', nginx / 'routes.conf': backup / 'routes.conf', ssh: backup / 'ssh.conf'}
    for target, old in files.items():
        shutil.copyfile(target, old)
    try:
        (nginx / 'nginx.conf').write_text((source / 'nginx.conf.template').read_text().replace('@PUBLIC_IP@', public_ip))
        shutil.copyfile(source / 'nginx-routes.conf', nginx / 'routes.conf')
        shutil.copyfile(source / 'ssh-key-only.conf', ssh)
        subprocess.run(['/usr/sbin/sshd', '-t'], check=True)
        subprocess.run(['/usr/local/lib/teza/reload-web.sh'], check=True)
        subprocess.run(['systemctl', 'reload', 'ssh.service'], check=True)
    except Exception:
        for target, old in files.items():
            shutil.copyfile(old, target)
        subprocess.run(['/usr/local/lib/teza/reload-web.sh'], check=True)
        raise
    print('PASS: nginx and SSH limits validated and reloaded')


if __name__ == '__main__':
    apply(sys.argv[1])
