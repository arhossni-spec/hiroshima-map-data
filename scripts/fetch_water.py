"""Fetch OpenStreetMap water areas and rivers around Hiroshima. Data (c) OpenStreetMap contributors, ODbL."""
import json, urllib.request, urllib.parse, time
BBOX = (34.20, 132.15, 34.62, 132.80)  # s, w, n, e
b = ','.join(map(str, BBOX))
Q = f"""[out:json][timeout:300];(
way["natural"="water"]({b});relation["natural"="water"]({b});
way["waterway"="riverbank"]({b});relation["waterway"="riverbank"]({b});
way["waterway"~"^(river|canal)$"]({b});
);out tags geom;"""
d = None
for url in ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter']:
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': 'hiroshima-doc-map/1.0'})
        d = json.load(urllib.request.urlopen(req, timeout=400)); break
    except Exception as e: print('fail', url, e); time.sleep(5)
polys, lines, rels = [], [], []
for el in d['elements']:
    tg = el.get('tags', {})
    if el['type'] == 'way':
        g = [[round(p['lon'], 6), round(p['lat'], 6)] for p in el.get('geometry', [])]
        if len(g) < 2: continue
        if tg.get('waterway') in ('river', 'canal'): lines.append({'c': g, 'w': tg.get('waterway'), 'n': tg.get('name:en', tg.get('name', ''))})
        else: polys.append(g)
    elif el['type'] == 'relation':
        outer, inner = [], []
        for m in el.get('members', []):
            g = [[round(p['lon'], 6), round(p['lat'], 6)] for p in m.get('geometry', []) or []]
            if len(g) < 2: continue
            (inner if m.get('role') == 'inner' else outer).append(g)
        rels.append({'outer': outer, 'inner': inner})
json.dump({'polys': polys, 'rels': rels, 'lines': lines}, open('data/water.json', 'w'))
print(len(polys), 'polys', len(rels), 'rels', len(lines), 'lines')
