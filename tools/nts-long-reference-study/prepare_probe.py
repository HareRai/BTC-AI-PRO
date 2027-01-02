"""Derive a disposable Linux SOURCE-only probe from exact approved NTS code.
No app/runtime changes. No market access, no credentials. One predeclared
bounded series with 365 queries and at least 20s between requests.
"""
import hashlib,pathlib,shutil,sys

def prepare(src,dest):
    src,dest=pathlib.Path(src),pathlib.Path(dest)
    raw=(src/'main.go').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='b9f123b5b6ea8aafb3a715e0a6e2af023981a5f0650faf3d3daa55624e42c585','approved source changed; review, do not silently patch'
    s=raw.decode()
    changes=(
        ('} else if len(os.Args) != 1 {','''} else if len(os.Args) == 2 && os.Args[1] == "--bounded-long-reference" {
        // Time-only public NTS feasibility, no market or runtime mode.
        count = 365
    } else if len(os.Args) != 1 {'''),
        ('count != 1 && count != 5 && count != 9','count != 1 && count != 5 && count != 9 && count != 365'),
        ('end := time.Now().Add(gap)','if count == 365 && gap < 20*time.Second {\n                    gap = 20*time.Second\n                }\n                end := time.Now().Add(gap)')
    )
    for old,new in changes:
        assert s.count(old)==1,'unexpected source shape'
        s=s.replace(old,new)
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'main.go').write_text(s)
    for name in ('main_test.go','go.mod','go.sum'):shutil.copyfile(src/name,dest/name)

if __name__=='__main__':prepare(*sys.argv[1:])
