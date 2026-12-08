"""Check provenance, caps, numerical validity, and aggregate reconstruction."""
import numpy as np
from pipeline import ROOT, DATA, load, cache_path

s=load(DATA/'selection.json')
rows=s['passages']
assert len(rows)<=24 and len({r['id'] for r in rows})==len(rows)
corpus={r['id']:r for r in load(DATA/'paragraphs.json')}
for r in rows:
    assert corpus[r['id']]==r
    assert cache_path(r['text']).exists()
v=load(DATA/'character_vectors.json')
assert len(v)==len(s['memberships'])
for c in v:
    ids=c['passage_ids']
    assert 1<=len(ids)<=6
    assert ids==s['memberships'][c['name']]
    parts=[]
    for pid in ids:
        r=corpus[pid]
        assert c['name'] in r['characters']
        p=load(cache_path(r['text']))
        x=np.array(p['response']['embedding']['values'])
        assert np.isfinite(x).all() and len(x)==c['dimension']
        parts.append(x/np.linalg.norm(x))
    mean=np.mean(parts,axis=0); mean/=np.linalg.norm(mean)
    np.testing.assert_allclose(mean,c['vector'],atol=1e-12)
a=load(DATA/'analysis.json')
for method,coords in a['coordinates'].items():
    x=np.array(coords)
    assert x.shape==(len(v),3) and np.isfinite(x).all()
    if method=='PCA radial sphere': np.testing.assert_allclose(np.linalg.norm(x,axis=1),1)
assert (ROOT/'alice_3d.html').stat().st_size>100000
print('PASS: source provenance, unique-passage cap, membership cap, cached real vectors, reconstructed character vectors, projection shapes, unit sphere, offline HTML.')
