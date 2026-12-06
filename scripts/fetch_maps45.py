"""Fetch scanned 1945 US Army maps (public domain / copyright expired) for the period-map version of the route film."""
import urllib.request, os, time
os.makedirs('data/maps45', exist_ok=True)
J = [
 ('L302 Southern Japan 1M 1945.jpg', 'https://dspace-prod.anu.edu.au/bitstreams/46751984-b1a4-48ea-ab5e-2aa54a9a26f5/download'),
 ('1201 East Asia North Pacific 4350K 1945.jpg', 'https://digitalcollections.anu.edu.au/bitstreams/5427a8a6-f3c1-4983-9664-4559fb824721/download'),
 ('L902 Hiroshima city plan 12500 1946.jpg', 'https://stacks.stanford.edu/image/iiif/tg289tg2255%2Ftg289tg2255_0001/full/!6000,6000/0/default.jpg'),
]
for fn, url in J:
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 hiroshima-doc-map'})
            b = urllib.request.urlopen(req, timeout=300).read()
            open('data/maps45/' + fn.replace(' ', '_'), 'wb').write(b); print(fn, len(b)); break
        except Exception as e: print('fail', fn, e); time.sleep(5)
