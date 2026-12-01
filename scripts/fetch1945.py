"""Download public-domain 1945 aerial photographs of Hiroshima (US Strategic Bombing Survey / National Archives)."""
import re, os, json, urllib.request, urllib.parse
UA = {'User-Agent': 'Mozilla/5.0 (documentary research)'}
os.makedirs('data/1945', exist_ok=True)
def get(u):
    try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
    except Exception as e: print('fail', u, e); return None
log = {}
# 1) OSTI Manhattan Project gallery page (before 13 Apr 1945 / after 11 Aug 1945)
pg = 'https://www.osti.gov/opennet/manhattan-project-history/Resources/photo_gallery/hiroshima_images.htm'
h = get(pg)
if h:
    for src in set(re.findall(rb'src="([^"]+\.(?:jpg|jpeg|png|gif))"', h, re.I)):
        u = urllib.parse.urljoin(pg, src.decode()); b = get(u)
        if b and len(b) > 20000: fn = 'data/1945/osti_' + os.path.basename(u); open(fn, 'wb').write(b); log[fn] = u
    for href in set(re.findall(rb'href="([^"]+\.(?:jpg|jpeg|png|tif|tiff))"', h, re.I)):
        u = urllib.parse.urljoin(pg, href.decode()); b = get(u)
        if b and len(b) > 20000: fn = 'data/1945/osti_big_' + os.path.basename(u); open(fn, 'wb').write(b); log[fn] = u
# 2) Wikimedia Commons search for pre-attack aerial mosaics
api = 'https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=20&prop=imageinfo&iiprop=url|size&gsrsearch='
for q in ['Hiroshima aerial before bombing', 'Hiroshima pre-attack mosaic', 'Hiroshima 1945 aerial photograph before', 'Hiroshima April 1945 aerial']:
    b = get(api + urllib.parse.quote(q))
    if not b: continue
    for p in json.loads(b).get('query', {}).get('pages', {}).values():
        ii = p.get('imageinfo', [{}])[0]; u = ii.get('url'); 
        if not u or not re.search(r'\.(jpe?g|png|tiff?)$', u, re.I): continue
        log.setdefault('commons_list', []).append([p['title'], u, ii.get('width'), ii.get('height')])
json.dump(log, open('data/1945/log.json', 'w'), indent=1)
# download the larger Commons candidates (max 12)
seen = 0
for t, u, w, hh in sorted(log.get('commons_list', []), key=lambda r: -(r[2] or 0) * (r[3] or 0)):
    if seen >= 12: break
    b = get(u)
    if b and len(b) > 30000:
        fn = 'data/1945/commons_' + re.sub(r'[^A-Za-z0-9._-]', '_', t.replace('File:', ''))[:90]; open(fn, 'wb').write(b); seen += 1
print(json.dumps(log, indent=1)[:4000])
# run 1796128278
