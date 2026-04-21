import json
import traceback

try:
    import requests
except ImportError:
    raise SystemExit('requests not installed')

urls = [
    'https://poe.ninja/poe1/builds/mirage',
    'https://poe.ninja/poe1/builds',
    'https://poe.ninja/poe1/data',
]

results = {}

for url in urls:
    try:
        print('GET', url)
        resp = requests.get(url, timeout=30, allow_redirects=True)
        results[url] = {
            'status': resp.status_code,
            'url': resp.url,
            'headers': dict(resp.headers),
            'content_snippet': resp.text[:20000],
        }
    except Exception as exc:
        results[url] = {'error': str(exc), 'trace': traceback.format_exc()}

with open('scripts/fetch_poe_ninja_data.json', 'w', encoding='utf-8') as fh:
    json.dump(results, fh, ensure_ascii=False, indent=2)
print('wrote fetch_poe_ninja_data.json')
