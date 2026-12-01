"""Download open satellite imagery and terrain tiles and stitch them into mosaics.
Imagery: Sentinel-2 cloudless 2016 by EOX (CC BY 4.0, contains modified Copernicus Sentinel data 2016).
Terrain: AWS Open Data Terrain Tiles (Terrarium encoding)."""
import math, io, json, os, time, urllib.request
from PIL import Image

OUT = 'data'; os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'hiroshima-documentary-map/1.0 (research)'}

def tile_xy(lon, lat, z):
    n = 2 ** z; x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y

def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: return r.read()
        except Exception as e:
            print('retry', url, e); time.sleep(2 + 3 * i)
    return None

SOURCES = {
  'eox': 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg',
  'eox2020': 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2020_3857/default/g/{z}/{y}/{x}.jpg',
  'esri': 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  'terrain': 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png',
}

def mosaic(name, src, z, lon0, lat0, lon1, lat1):
    xa, ya = tile_xy(lon0, lat1, z); xb, yb = tile_xy(lon1, lat0, z)
    x0, y0, x1, y1 = int(xa), int(ya), int(xb), int(yb)
    W, H = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    img = Image.new('RGB', (W, H)); ok = 0
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            b = get(SOURCES[src].format(z=z, x=tx, y=ty))
            if not b: continue
            try:
                t = Image.open(io.BytesIO(b)).convert('RGB')
                if t.size != (256, 256): t = t.resize((256, 256))
                img.paste(t, ((tx - x0) * 256, (ty - y0) * 256)); ok += 1
            except Exception as e: print('bad tile', e)
    fn = f'{OUT}/{name}.png' if src == 'terrain' else f'{OUT}/{name}.jpg'
    if src == 'terrain': img.save(fn)
    else: img.save(fn, quality=90)
    meta = dict(name=name, source=src, z=z, tile_x0=x0, tile_y0=y0, tiles_w=x1 - x0 + 1, tiles_h=y1 - y0 + 1, ok=ok)
    print(meta); return meta

jobs = [
  ('tinian_sat_z15', 'esri', 15, 145.55, 14.90, 145.70, 15.11),
  ('tinian_dem_z12', 'terrain', 12, 145.50, 14.85, 145.75, 15.16),
  ('iwo_sat_z15', 'esri', 15, 141.26, 24.73, 141.36, 24.81),
  ('iwo_dem_z12', 'terrain', 12, 141.20, 24.70, 141.40, 24.84),
]
metas = [mosaic(*j) for j in jobs]
json.dump(metas, open(f'{OUT}/islands.json', 'w'), indent=1)
