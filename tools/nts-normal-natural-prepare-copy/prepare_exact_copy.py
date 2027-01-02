"""Isolated byte-pinned optimization of copying only. All business validation,
indicator computation, full fingerprints, cache metrics, and dual evaluations
remain original. Fallback to deepcopy on every unrecognized shape."""
import pathlib,sys,json,hashlib
BASE='1fd19b67f56597228a98827fdf087c42b582826a0158258073266b5e2e68ac2b'
def apply(raw):
    assert hashlib.sha256(raw).hexdigest()==BASE
    d=json.loads(raw)
    before=dict(d)
    def patch(name,a,b):
        assert d[name].count(a)==1,(name,a)
        d[name]=d[name].replace(a,b)
    patch('exact_closed_cache.py','_SCALAR=(type(None),bool,int,float,str,Decimal)','_SCALAR=frozenset((type(None),bool,int,float,str,Decimal))')
    patch('exact_closed_cache.py','    return type(value) is dict and all(type(k) is str and type(v) in _SCALAR for k,v in value.items())','    return (type(value) is dict and set(map(type,value.keys())) <= {str} and\n            set(map(type,value.values())) <= _SCALAR)')
    patch('exact_closed_cache.py','all(type(k) is str and type(v) is list and all(type(x) in _SCALAR for x in v) for k,v in value.data.items())','all(type(k) is str and type(v) is list and set(map(type,v)) <= _SCALAR for k,v in value.data.items())')
    # Records are exact immutable triples (state, raw JSON string, seen int).
    # Copy only list/dict containers; on any unknown type use original deepcopy.
    patch('exact_closed_cache.py','def _copy_series(value):','''def copy_closed_records(value):
    if (type(value) is dict and all(type(k) is str and type(rows) is list and
            all(type(r) is tuple and len(r)==3 and type(r[0]) is str and
                type(r[1]) is str and type(r[2]) is int for r in rows)
            for k,rows in value.items())):
        return {k:list(rows) for k,rows in value.items()}
    return deepcopy(value)

def _copy_decoded_rows(rows):
    if type(rows) is list and all(_scalar_dict(r) for r in rows):
        return [r.copy() for r in rows]
    return deepcopy(rows)

def _copy_anchors(anchors):
    if type(anchors) is dict and all(type(k) is str and _scalar_dict(v) for k,v in anchors.items()):
        return {k:v.copy() for k,v in anchors.items()}
    return deepcopy(anchors)

def _copy_series(value):''')
    patch('exact_closed_cache.py','deepcopy(entry[1]),deepcopy(entry[2])','_copy_decoded_rows(entry[1]),_copy_anchors(entry[2])')
    patch('live_observation.py','            result.update(records=deepcopy(self.records), quote=deepcopy(quote))','            from exact_closed_cache import copy_closed_records\n            result.update(records=copy_closed_records(self.records), quote=deepcopy(quote))')
    patch('two_phase_eval.py','        svc.capture=lambda *_:(captured["at"],captured["at"],deepcopy(captured["records"]))','        from exact_closed_cache import copy_closed_records\n        svc.capture=lambda *_:(captured["at"],captured["at"],copy_closed_records(captured["records"]))')
    patch('continuous_observation.py','        from two_phase_eval import original_analysis\n        try:','        from two_phase_eval import original_analysis\n        from exact_closed_cache import copy_closed_records\n        try:')
    patch('continuous_observation.py','records=deepcopy(captured["records"]), risk=deepcopy(risk),','records=copy_closed_records(captured["records"]), risk=deepcopy(risk),')
    assert {k for k in d if d[k]!=before[k]}=={'exact_closed_cache.py','live_observation.py','two_phase_eval.py','continuous_observation.py'}
    return json.dumps(d,ensure_ascii=False).encode()
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1]);out=apply(p.read_bytes());p.write_bytes(out);print(hashlib.sha256(out).hexdigest())
