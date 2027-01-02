"""Isolated disposable new-owner study. Exact conservative50 and two-fresh-anchor union.
All original market, clock age, raw pacing, deadline and risk source bytes stay intact.
"""
import hashlib,json,pathlib,sys
h=lambda b:hashlib.sha256(b).hexdigest()
root=pathlib.Path(__file__).resolve().parent
ledger,initial,asset=map(pathlib.Path,sys.argv[1:]);old_ledger,old_initial,old_asset=(p.read_bytes() for p in (ledger,initial,asset))
assert h(old_ledger)=='eecce809131980fcc56f1565d7e460252041601505ba2b15d2f872088088d960'
assert h(old_initial)=='35f9f27c12171cf750d99bb79500027ba99a54cfbb424518e1cf6f52f3b51c5c'
assert h(old_asset)=='630aa14216649ab9e7ad6d5403cec4654e4c7c4fc757a5576f8b43aa37e9dec5'
l=(root/'NtsTimeLedger.candidate.java').read_bytes();assert h(l)=='ef03e2d59c9aff48a8fdce867e58d3866a523760e87ffab15f9564f8beae4674'
a=b'provider.openFixedStudy(session,origin.wall,origin.mono,40L)';assert old_initial.count(a)==1;n=old_initial.replace(a,b'provider.openFixedStudy(session,origin.wall,origin.mono,50L)')
s=json.loads(old_asset)
for name,old,new in [('prior_point_envelope.py','e72c6c9500f3baab659dd67ebedf8c29cd0bf7665f5b697e9d5b78954ebfee2d','f9bb83d83b61cffc0d1423c55bbd6d56cadde8ff93a7ca6ca20b2b286108abce'),('product_rolling_worker_base.py','438a1dbab383218baa998b97248dcb168ce9b6d8fbbfc24b926f6b215a696958','b113431b6add60fa30a6132039de8679791a08f123fa9bdea81373a7f039eee8')]:
 assert h(s[name].encode())==old;v=(root/name).read_bytes();assert h(v)==new;compile(v,name,'exec');s[name]=v.decode()
b=json.dumps(s,ensure_ascii=False).encode();ledger.write_bytes(l);initial.write_bytes(n);asset.write_bytes(b);print(h(l),h(n),h(b))
