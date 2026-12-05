#!/bin/sh
set -eu
/usr/local/bin/teza-compose exec -T web nginx -c /etc/teza/nginx/nginx.conf -t
/usr/local/bin/teza-compose exec -T web nginx -c /etc/teza/nginx/nginx.conf -s reload
