"""Fetch OpenStreetMap buildings (footprints + heights) for central Hiroshima. Data (c) OpenStreetMap contributors, ODbL."""
import json, urllib.request, urllib.parse, time
BBOX = (34.365, 132.425, 34.425, 132.495)  # s, w, n, e
Q = f"""[out:json][timeout:180];(way["building"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]}););out tags geom;"""
for url in ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter']:
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': 'hiroshima-doc-map/1.0'})
        d = json.load(urllib.request.urlopen(req, timeout=300)); break
    except Exception as e: print('fail', url, e); time.sleep(5)
out = []
for el in d['elements']:
    g = el.get('geometry'); tg = el.get('tags', {})
    if not g or len(g) < 4: continue
    h = None
    try: h = float(str(tg.get('height', '')).replace('m', '').strip())
    except: pass
    if h is None:
        try: h = float(tg.get('building:levels')) * 3.2
        except: h = None
    out.append({'c': [[round(p['lon'], 6), round(p['lat'], 6)] for p in g], 'h': h, 'b': tg.get('building')})
json.dump(out, open('data/buildings.json', 'w'))
print(len(out), 'buildings', sum(1 for o in out if o['h']), 'with height')
