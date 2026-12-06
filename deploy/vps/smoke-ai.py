"""One real Novita acceptance pass on explicitly synthetic maps only; no secrets printed."""
import http.cookiejar
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

base = sys.argv[1].rstrip('/')
assert base.startswith('https://')
config = dict(line.split('=', 1) for line in Path('/etc/teza/compose.env').read_text().splitlines() if '=' in line)
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
guest = urllib.request.build_opener()
token = None

def request(path, method='GET', body=None, status=200, anonymous=False, form=False):
    time.sleep(.3)
    headers = {'Accept': 'application/json'}
    if token and method != 'GET': headers[token['headerName']] = token['token']
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        data = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    req = urllib.request.Request(base + '/api/v1' + path, data=data, method=method, headers=headers)
    try: response = (guest if anonymous else client).open(req, timeout=25)
    except urllib.error.HTTPError as error: response = error
    with response:
        assert response.code == status, f'{method}: expected {status}, got {response.code}'
        raw = response.read()
        return json.loads(raw) if raw else None

def wait(map_id, job=None):
    path = '/knowledge/maps/' + map_id + '/ai-jobs'
    for _ in range(90):
        rows = [request(path + '/' + job['id'])] if job else request(path)
        if not rows: return None
        result = rows[0]
        if result['status'] not in ('queued', 'running'):
            if result['status'] != 'succeeded': raise RuntimeError(result['message'])
            return result
        time.sleep(1.5)
    raise RuntimeError('AI job exceeded acceptance timeout; no paid retry made')

def start(m, operation, **extra):
    job = request('/knowledge/maps/' + m['id'] + '/ai-jobs', 'POST', {'version':m['version'], 'operation':operation, **extra}, status=202)
    result = wait(m['id'], job)
    print('PASS:', operation, result['message'], flush=True)
    return request('/knowledge/maps/' + m['id'])

def visibility(m, value):
    changed = request('/knowledge/maps/' + m['id'] + '/visibility', 'PATCH', {'version':m['version'], 'visibility':value})
    wait(m['id'])
    return changed

token = request('/auth/csrf')
request('/auth/login', 'POST', {'username':config.get('EDITOR_USERNAME','editor'), 'password':config['EDITOR_PASSWORD']}, status=204, form=True)
token = request('/auth/csrf')
marker = Path('/root/teza-ai-smoke.json')
if marker.exists():
    assert '--resume' in sys.argv, 'Acceptance already started; resume explicitly without repeating generation'
    saved = json.loads(marker.read_text())
    assert not saved.get('resumed') and not saved.get('b'), 'Resume already used; inspect existing maps instead of repeating paid calls'
    saved['resumed'] = True
    marker.write_text(json.dumps(saved))
    a = request('/knowledge/maps/' + saved['a'])
    assert a['arguments'] and all(x['origin']=='ai' for x in a['arguments'])
    print('PASS: reused previously saved generation; no repeated chat call', flush=True)
else:
    a = request('/knowledge/maps', 'POST', {'questionTitle':'Синтетическая AI-проверка: стоит ли сначала испытывать городские изменения в пилотном районе?'}, status=201)
    marker.write_text(json.dumps({'a':a['id']})); marker.chmod(0o600)
    a = start(a, 'generate')
assert 1 <= len(a['arguments']) <= 6 and all(x['origin']=='ai' for x in a['arguments'])
assert len(a['relations']) <= 12
before = list(a['arguments'])
a = start(a, 'extract', text='Синтетическая дискуссия. Пилотное изменение в одном районе помогает проверить последствия: можно измерить время поездок до и после. Но результаты одного района нельзя переносить на весь город, поскольку районы различаются по транспортной доступности.', sourceType='synthetic', preparationNote='Созданный для технической проверки пример, без участников и личных сведений.', preparedTextConfirmed=True)
assert all(x in a['arguments'] for x in before)
assert any(x['origin']=='social' for x in a['arguments'])
assert request('/knowledge/maps/'+a['id']) == a
sample = before[0]
b = request('/knowledge/maps', 'POST', {'questionTitle':'Синтетическая AI-проверка: как проверить последствия пилотного решения?'}, status=201)
marker.write_text(json.dumps({'a':a['id'],'b':b['id'],'questionId':a['questionId'],'resumed':'--resume' in sys.argv}))
b = request('/knowledge/maps/'+b['id']+'/arguments', 'POST', {'version':b['version'], **{k:sample[k] for k in ('conclusion','premises','conditions')} })
wait(b['id'])
assert request('/knowledge/public/arguments/'+sample['id']+'/similar', anonymous=True)==[]
a=visibility(a,'public'); b=visibility(b,'public')
similar=request('/knowledge/public/arguments/'+sample['id']+'/similar', anonymous=True)
assert any(s['argumentId']==b['arguments'][0]['id'] and s['questionId']==b['questionId'] and s['type']=='similar_to' and s['score']>.99 for s in similar)
print('PASS: cached embeddings, cosine similarity and public question navigation', flush=True)
b=visibility(b,'private')
assert not any(s['argumentId']==b['arguments'][0]['id'] for s in request('/knowledge/public/arguments/'+sample['id']+'/similar',anonymous=True))
a=visibility(a,'private')
assert request('/knowledge/public/arguments/'+sample['id']+'/similar',anonymous=True)==[]
assert request('/knowledge/maps/'+a['id']) == a
# Inspect metadata only, never dump vectors or source text.
query="select count(*) from arguments where case_id='%s' and origin='social' and extraction_method='ai'" % a['id']
count=subprocess.check_output(['/usr/local/bin/teza-compose','exec','-T','db','psql','-U','postgres','-d','teza','-Atc',query],text=True).strip()
assert int(count)>0
cookies=[{'name':c.name,'value':c.value,'domain':c.domain,'path':c.path,'secure':c.secure,'httpOnly':True,'sameSite':'Lax'} for c in jar]
session=Path('/root/teza-ai-browser-session.json');session.write_text(json.dumps({'cookies':cookies,'mapId':a['id']}));session.chmod(0o600)
print('PASS: social origin / AI extraction stored separately; private exclusion; persisted graph. Synthetic maps left private.',flush=True)
