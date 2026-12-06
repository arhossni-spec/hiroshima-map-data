"""Fetch scanned 1944-45 maps (public domain) for the period-map version of the route film."""
import urllib.request, os, time, re
os.makedirs('data/maps45', exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()
J = [
 ('OSS Japan Pacific 1944.jpg', 'https://stacks.stanford.edu/image/iiif/rw523pr6947%2Frw523pr6947_0001/full/!6000,6000/0/default.jpg'),
 ('Izu Bonin Volcano 1944.jpg', 'https://stacks.stanford.edu/image/iiif/hh655mx4210%2Fhh655mx4210_0001/full/!6000,6000/0/default.jpg'),
]
for fn, url in J:
    for k in range(2):
        try: b = get(url); open('data/maps45/' + fn.replace(' ', '_'), 'wb').write(b); print(fn, len(b)); break
        except Exception as e: print('fail', fn, e); time.sleep(3)
# probe UT Austin pages for the 1:50,000 Hiroshima and Kure sheets (GeoTIFF / image links)
for nm, url in [('hiroshima50k', 'https://geodata.lib.utexas.edu/catalog/utlmaps:d05b2b38-b70f-49d5-b959-332adb13323f'),
                ('kure50k', 'https://geodata.lib.utexas.edu/catalog/utlmaps:94356cfc-599b-4a6d-9ec6-2c93005121dc'),
                ('hiroshima50k_c', 'https://collections.lib.utexas.edu/catalog/utlmaps:d05b2b38-b70f-49d5-b959-332adb13323f')]:
    try:
        h = get(url).decode('utf8', 'ignore')
        links = sorted(set(re.findall(r'https?://[^"\' >]+', h)))
        open('data/maps45/probe_' + nm + '.txt', 'w').write('\n'.join(l for l in links if any(k in l.lower() for k in ('tif', 'jpg', 'iiif', 'download', 'manifest', 'zip'))))
        print(nm, 'ok', len(h))
    except Exception as e: print('fail probe', nm, e)
