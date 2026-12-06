"""Authenticated synthetic acceptance check. Reads secrets locally, never prints them."""
import http.cookiejar
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

base = sys.argv[1].rstrip('/')
if not base.startswith('https://'):
    raise ValueError('Use the trusted public HTTPS address')
config = dict(line.split('=', 1) for line in Path('/etc/teza/compose.env').read_text().splitlines() if '=' in line)
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def request(path, method='GET', body=None, token=None, status=200, form=False):
    headers = {'Accept': 'application/json'}
    if token:
        headers[token['headerName']] = token['token']
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        body = (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        response = client.open(req, timeout=20)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        if response.code != status:
            raise RuntimeError(f'{method} {path}: expected {status}, received {response.code}')
        data = response.read()
        return json.loads(data) if data else None


token = request('/api/v1/auth/csrf')
cookie = next(c for c in jar if c.name == 'JSESSIONID')
assert cookie.secure and cookie.has_nonstandard_attr('HttpOnly')
request('/api/v1/auth/login', 'POST', {'username': 'editor', 'password': config['EDITOR_PASSWORD']}, token, status=204, form=True)
token = request('/api/v1/auth/csrf')
question = next((item for item in request('/api/v1/questions')['items']
                 if item['title'] == 'Синтетическая проверка веб-стенда — успешно'), None)
if question is None:
    question = request('/api/v1/questions', 'POST', {'title': 'Синтетическая проверка веб-стенда — успешно',
                       'description': 'Технические тестовые данные, не исследовательский материал.',
                       'type': 'practical'}, token, status=201)
path = '/api/v1/questions/' + question['id'] + '/analyses'
text = '\nПосылка: товар отсутствует в продаже. 🧪\r\nВывод: спрос отсутствует.\n'
title = 'Синтетическая проверка закрытого разбора'
items = request(path)['items']
existing = next((item for item in items if item['title'] == title), None)
if existing:
    saved = request(path + '/' + existing['id'])
else:
    saved = request(path, 'POST', {'title': title, 'text': text, 'sourceType': 'synthetic',
                    'preparationNote': 'Собственный синтетический пример для технической проверки; не исследовательский материал.',
                    'preparedTextConfirmed': True}, token, status=201)
assert saved['status'] == 'draft' and saved['source']['text'] == text
assert request(path + '/' + saved['id'])['source']['text'] == text
assert all('source' not in item and 'text' not in item for item in request(path)['items'])
request(path, 'POST', {'title': 'Без подтверждения', 'text': text, 'sourceType': 'synthetic',
        'preparationNote': 'Синтетический пример', 'preparedTextConfirmed': False}, token, status=400)
request(path, 'POST', {}, status=403)
request('/api/v1/auth/logout', 'POST', token=token, status=204)
request(path + '/' + saved['id'], status=401)
print('PASS: private draft, exact text, metadata list, validation, CSRF, logout and anonymous denial')
print('Synthetic analysis:', saved['id'])
