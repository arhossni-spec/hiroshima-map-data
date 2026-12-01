"""Download public-domain 1945 aerial photographs of Hiroshima (US Strategic Bombing Survey / National Archives)."""
import re, os, json, urllib.request, urllib.parse
UA = {'User-Agent': 'HiroshimaDocMap/1.0 (https://github.com/arhossni-spec; research) python-urllib', 'Accept': 'application/json,*/*'}
os.makedirs('data/1945', exist_ok=True)
log = {'errors': [], 'found': []}
def get(u):
    try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
    except Exception as e: log['errors'].append([u, str(e)]); return None
def save(name, u):
    b = get(u)
    if b and len(b) > 50000:
        fn = 'data/1945/' + re.sub(r'[^A-Za-z0-9._-]', '_', name)[:100]; open(fn, 'wb').write(b); log['found'].append([fn, u, len(b)])
# National Archives catalog (front-end proxy), pre-attack mosaic 13 Apr 1945 = NAID 540225, plus related USSBS Hiroshima photos
for naid in ['540225', '540226', '22345671']:
    b = get(f'https://catalog.archives.gov/proxy/records/search?naId={naid}')
    if not b: continue
    txt = b.decode('utf8', 'ignore'); open(f'data/1945/nara_{naid}.json', 'w').write(txt[:200000])
    for u in set(re.findall(r'https://[^"\s]+?\.(?:jpg|jpeg|tif|tiff|png)', txt, re.I)):
        save(f'nara_{naid}_' + os.path.basename(urllib.parse.urlparse(u).path), u)
# Wikimedia Commons
api = 'https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=30&prop=imageinfo&iiprop=url|size&gsrsearch='
cands = []
for q in ['Hiroshima aerial 1945 before', 'Hiroshima pre-attack', 'Hiroshima reconnaissance 1945', 'Hiroshima mosaic 1945', 'Hiroshima before atomic bomb aerial', 'Strategic Bombing Survey Hiroshima']:
    b = get(api + urllib.parse.quote(q))
    if not b: continue
    for p in json.loads(b).get('query', {}).get('pages', {}).values():
        ii = (p.get('imageinfo') or [{}])[0]; u = ii.get('url')
        if u and re.search(r'\.(jpe?g|png|tiff?)$', u, re.I): cands.append([p['title'], u, ii.get('width') or 0, ii.get('height') or 0])
log['commons'] = cands
seen = set()
for t, u, w, h in sorted(cands, key=lambda r: -r[2] * r[3]):
    if u in seen or len(seen) >= 15: continue
    seen.add(u); save('commons_' + t.replace('File:', ''), u)
json.dump(log, open('data/1945/log.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in log.items() if k != 'commons'}, indent=1)[:3000]); print(len(cands), 'commons candidates')
