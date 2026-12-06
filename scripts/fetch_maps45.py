"""Fetch scanned 1945 US Army maps (public domain / copyright expired) for the period-map version of the route film."""
import urllib.request, os, time
os.makedirs('data/maps45', exist_ok=True)
J = [
 ('L471 Hiroshima 500K 1945.jpg', 'https://digitalcollections.anu.edu.au/bitstreams/f0710826-2ee8-4119-b461-3099f7a82f52/download'),
 ('L302 Central Japan 1M 1945.jpg', 'https://digitalcollections.anu.edu.au/bitstreams/a7deb4e4-caf1-4e6b-b0e7-0fc4a1eb73f5/download'),
 ('Map of Japan 1267-2 1M 1945.jpg', 'https://dspace-prod.anu.edu.au/bitstreams/ad2ead96-66ee-4c5d-8001-d5183fe40499/download'),
 ('L902 Hiroshima city plan 12500 1946.jpg', 'https://stacks.stanford.edu/image/iiif/tg289tg2255%2Ftg289tg2255_0001/full/full/0/default.jpg'),
]
for fn, url in J:
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 hiroshima-doc-map'})
            b = urllib.request.urlopen(req, timeout=300).read()
            open('data/maps45/' + fn.replace(' ', '_'), 'wb').write(b); print(fn, len(b)); break
        except Exception as e: print('fail', fn, e); time.sleep(5)
