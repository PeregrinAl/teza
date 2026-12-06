"""Small bounded rate-limit check on the local VPS; not a DDoS/load benchmark."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import time
import urllib.error
import urllib.request


def probe(_):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8090/api/v1/questions', timeout=5) as response:
            return response.code
    except urllib.error.HTTPError as error:
        error.close()
        return error.code


with ThreadPoolExecutor(max_workers=8) as pool:
    statuses = Counter(pool.map(probe, range(80)))
if statuses[429] == 0 or set(statuses) - {401, 429}:
    raise RuntimeError(f'Unexpected limit responses: {dict(statuses)}')
for attempt in range(10):
    time.sleep(1)
    if probe(None) == 401:
        break
else:
    raise RuntimeError('API did not recover after the bounded burst')
with urllib.request.urlopen('http://127.0.0.1:8080/actuator/health/readiness', timeout=5) as response:
    if json.load(response)['status'] != 'UP':
        raise RuntimeError('Backend readiness is not UP')
print('PASS: limited burst, recovery and readiness UP; statuses:', dict(statuses))
