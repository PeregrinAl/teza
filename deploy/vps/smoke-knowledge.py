"""Real HTTPS slice acceptance. Uses only its explicitly synthetic map, no secret output."""
import http.cookiejar
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

base = sys.argv[1].rstrip('/')
if not base.startswith('https://'):
    raise ValueError('Trusted HTTPS URL required')
config = dict(line.split('=', 1) for line in Path('/etc/teza/compose.env').read_text().splitlines() if '=' in line)
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
guest = urllib.request.build_opener()
token = None

def request(path, method='GET', body=None, status=200, anonymous=False, csrf=True, form=False):
    time.sleep(.27)  # Keep below the configured API rate limit.
    headers = {'Accept': 'application/json'}
    if token and csrf and method != 'GET': headers[token['headerName']] = token['token']
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    req = urllib.request.Request(base + '/api/v1' + path, data=data, method=method, headers=headers)
    try: response = (guest if anonymous else client).open(req, timeout=25)
    except urllib.error.HTTPError as err: response = err
    with response:
        if response.code != status: raise RuntimeError(f'{method} {path}: expected {status}, got {response.code}')
        raw = response.read()
        return json.loads(raw) if raw else None

token = request('/auth/csrf')
request('/auth/login', 'POST', {'username': config.get('EDITOR_USERNAME','editor'), 'password': config['EDITOR_PASSWORD']}, status=204, form=True)
token = request('/auth/csrf')
cookie = next(c for c in jar if c.name == 'JSESSIONID')
assert cookie.secure and cookie.has_nonstandard_attr('HttpOnly')
marker = Path('/root/teza-knowledge-smoke.json')
if marker.exists():
    ident = json.loads(marker.read_text())['id']
    m = request('/knowledge/maps/' + ident)
else:
    m = request('/knowledge/maps', 'POST', {'questionTitle': 'Синтетическая проверка карты — технический пример'}, status=201)
    marker.write_text(json.dumps({'id':m['id'],'questionId':m['questionId']})); marker.chmod(0o600)
path = '/knowledge/maps/' + m['id']
public = '/knowledge/public/questions/' + m['questionId']
def visibility(value):
    global m
    m = request(path + '/visibility', 'PATCH', {'version':m['version'],'visibility':value})
def add(text):
    global m
    m = request(path + '/arguments', 'POST', {'version':m['version'],'conclusion':text,'premises':'Синтетическое основание','conditions':''})
# Repeated runs touch only this map and clean only their test arguments.
if m['visibility'] != 'private': visibility('private')
for a in list(m['arguments']):
    m = request(path + '/arguments/' + a['id'] + '?version=' + str(m['version']), 'DELETE')
request(public, status=404, anonymous=True)
add('Пробный период помогает проверить последствия решения')
a = m['arguments'][0]['id']; add('Пробный период должен учитывать доступность альтернатив'); b = m['arguments'][1]['id']
m = request(path + '/relations', 'POST', {'version':m['version'],'fromId':b,'toId':a,'type':'undercuts'})
assert request(path)['arguments'] == m['arguments']
visibility('public')
visible = request(public, anonymous=True)
assert len(visible['arguments']) == 2 and len(visible['relations']) == 1
assert not {'id','title','visibility','createdBy','source','version'} & visible.keys()
assert m['id'] not in json.dumps(visible)
rows = request('/knowledge/public/questions?q=' + urllib.parse.quote('Синтетическая проверка карты'), anonymous=True)
assert any(q['id']==m['questionId'] and q['argumentCount']==2 for q in rows)
visibility('private')
request(public, status=404, anonymous=True)
assert not any(q['id']==m['questionId'] for q in request('/knowledge/public/questions?q=' + urllib.parse.quote('Синтетическая проверка карты'), anonymous=True))
request(path + '/visibility','PATCH',{'version':m['version'],'visibility':'public'},status=403,csrf=False)
request(path, anonymous=True, status=401)
request(path + '/arguments/' + a,'PATCH',{'version':0,'conclusion':'Устаревшая правка','premises':'','conditions':''},status=409)
m = request(path + '/arguments/' + a,'PATCH',{'version':m['version'],'conclusion':'Уточнённый синтетический довод','premises':'Основание','conditions':''})
r = m['relations'][0]['id']
m = request(path + '/relations/' + r + '?version=' + str(m['version']), 'DELETE')
m = request(path + '/relations', 'POST', {'version':m['version'],'fromId':b,'toId':a,'type':'rebuts'})
m = request(path + '/arguments/' + a + '?version=' + str(m['version']), 'DELETE')
assert not m['relations'] and len(m['arguments']) == 1
# Leave a clearly labeled private example for browser verification and repeat opening.
assert request(path)['arguments'][0]['id'] == b
request('/auth/logout','POST',status=204)
request(path,status=401)
print('PASS: real HTTPS login/CSRF, private default, CRUD, directed relations, reopen, public projection, visibility withdrawal, conflict and logout')
print('Synthetic private map:',m['id'])
