#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 ]] || { echo 'Run as root on the VPS' >&2; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(uname -m) == x86_64 ]] || { echo 'Ubuntu 24.04 amd64 required' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get -y -o Dpkg::Options::=--force-confold upgrade
apt-get install -y --no-install-recommends ca-certificates curl gnupg python3-venv ufw unattended-upgrades
install -d -m 755 /etc/apt/keyrings /etc/teza /opt/teza /var/lib/teza/acme
key=$(mktemp)
trap 'rm -f -- "$key"' EXIT
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o "$key"
fingerprint=$(gpg --show-keys --with-colons "$key" 2>/dev/null | awk -F: '$1=="fpr" {print $10;exit}')
[[ $fingerprint == 9DC858229FC7DD38854AE2D88D81803C0EBFCD88 ]] || { echo 'Unexpected Docker signing key' >&2; exit 1; }
install -m 644 "$key" /etc/apt/keyrings/docker.asc
cat > /etc/apt/sources.list.d/docker.sources <<'SOURCES'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Architectures: amd64
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
SOURCES
apt-get update -qq
apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker.service
if [[ ! -x /opt/teza/certbot/bin/certbot ]]; then python3 -m venv /opt/teza/certbot; fi
/opt/teza/certbot/bin/pip install --disable-pip-version-check certbot==5.10.0
install -d -m 755 /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/00-teza-key-only.conf <<'SSH'
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
SSH
/usr/sbin/sshd -t
systemctl reload ssh.service
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw default deny incoming
ufw default allow outgoing
ufw --force enable
printf 'Bootstrap complete. Application and public HTTPS still need deployment.\n'
