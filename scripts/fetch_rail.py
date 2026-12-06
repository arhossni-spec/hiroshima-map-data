"""Fetch OpenStreetMap railways around Hiroshima (most lines here predate 1945). Data (c) OpenStreetMap contributors, ODbL."""
import json, urllib.request, urllib.parse, time
b = '34.15,132.10,34.65,132.90'
Q = f"""[out:json][timeout:300];(way["railway"="rail"]["service"!~"."]({b}););out tags geom;"""
for url in ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']:
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': 'hiroshima-doc-map/1.0'})
        d = json.load(urllib.request.urlopen(req, timeout=400)); break
    except Exception as e: print('fail', url, e); time.sleep(5)
out = [{'c': [[round(p['lon'], 6), round(p['lat'], 6)] for p in el['geometry']], 'n': el.get('tags', {}).get('name:en', el.get('tags', {}).get('name', '')),
        'hs': el.get('tags', {}).get('highspeed', '')} for el in d['elements'] if el.get('geometry')]
json.dump(out, open('data/rail.json', 'w')); print(len(out), 'rail ways')
