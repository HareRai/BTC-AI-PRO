"""Host-only audit transport for a future bounded 120-minute study.

Preserve original JSONL bytes exactly. No market requests, new timestamps,
readiness inference, or modifications to the original runtime. Each part is
small enough for separately compressed artifact transfer. Original worker
replay consumes all lines from the verified stream, never just the manifest.
"""
import hashlib,json,pathlib,os,re,tempfile

LONG_MAX=512*1024*1024
PART_MAX=24*1024*1024
RECORD_MAX=PART_MAX
MAX_PARTS=64

def require(ok,why):
    if not ok:raise ValueError(why)

def records(f):
    while True:
        b=f.readline(RECORD_MAX+1)
        if not b:return
        require(len(b)<=RECORD_MAX and b.endswith(b'\n'),'oversize or incomplete audit record')
        # Integrity depends on exact bytes, not JSON reserialization.
        require(type(json.loads(b)) is dict,'audit JSON object')
        yield b

def split(source,dest,*,target=PART_MAX):
    source=pathlib.Path(source);dest=pathlib.Path(dest)
    require(source.is_file() and not source.is_symlink() and not dest.exists(),'immutable input and fresh destination')
    require(type(target) is int and 1<=target<=PART_MAX,'bounded target')
    require(0<source.stat().st_size<=LONG_MAX,'bounded long audit bytes')
    tmp=pathlib.Path(tempfile.mkdtemp(prefix='.audit-',dir=dest.parent))
    whole=hashlib.sha256();nbytes=nrecords=0;parts=[];out=None
    size=count=0;ph=None
    def finish():
        nonlocal out
        if out is not None:
            out.close();out=None
            parts.append(dict(name=f'part-{len(parts):03d}.jsonl',bytes=size,records=count,sha256=ph.hexdigest()))
    try:
        with source.open('rb') as f:
            before=os.fstat(f.fileno())
            for line in records(f):
                nbytes+=len(line);nrecords+=1;whole.update(line)
                require(nbytes<=LONG_MAX,'long evidence size exceeded')
                if out is not None and size+len(line)>target:finish()
                if out is None:
                    require(len(parts)<MAX_PARTS,'too many evidence parts')
                    out=(tmp/f'part-{len(parts):03d}.jsonl').open('xb');size=count=0;ph=hashlib.sha256()
                out.write(line);size+=len(line);count+=1;ph.update(line)
                require(size<=PART_MAX,'part size exceeded')
            after=os.fstat(f.fileno())
        finish()
        require(before.st_size==after.st_size==nbytes and before.st_mtime_ns==after.st_mtime_ns and nrecords>0,'input modified during split')
        manifest=dict(format='exact-raw-jsonl-parts-v1',bytes=nbytes,records=nrecords,sha256=whole.hexdigest(),parts=parts)
        (tmp/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        verify(tmp)
        os.replace(tmp,dest)
        return manifest
    except BaseException:
        if out is not None:out.close()
        import shutil;shutil.rmtree(tmp,ignore_errors=True)
        raise

def load(root):
    root=pathlib.Path(root);mp=root/'manifest.json'
    require(mp.is_file() and not mp.is_symlink() and 0<mp.stat().st_size<=64*1024,'manifest shape/cap')
    m=json.loads(mp.read_text())
    require(type(m) is dict and set(m)=={'format','bytes','records','sha256','parts'} and m['format']=='exact-raw-jsonl-parts-v1','manifest format')
    require(type(m['bytes']) is int and 0<m['bytes']<=LONG_MAX and type(m['records']) is int and 0<m['records']<=m['bytes'] and
            type(m['sha256']) is str and re.fullmatch('[0-9a-f]{64}',m['sha256']) is not None,'manifest whole totals')
    ps=m['parts'];require(type(ps) is list and 1<=len(ps)<=MAX_PARTS,'bounded parts')
    for i,p in enumerate(ps):
        require(type(p) is dict and set(p)=={'name','bytes','records','sha256'} and p['name']==f'part-{i:03d}.jsonl' and
                type(p['bytes']) is int and 0<p['bytes']<=PART_MAX and type(p['records']) is int and 0<p['records']<=p['bytes'] and
                type(p['sha256']) is str and re.fullmatch('[0-9a-f]{64}',p['sha256']) is not None,'part order/shape')
    require(sum(p['bytes'] for p in ps)==m['bytes'] and sum(p['records'] for p in ps)==m['records'],'part total mismatch')
    require({p.name for p in root.iterdir()}=={'manifest.json',*(p['name'] for p in ps)},'unexpected or missing evidence part')
    return m

def iter_lines(root):
    """Yield EXACT binary records; all verifications must reach EOF.
    Caller uses original replay/json.loads; any early failure remains failure.
    """
    root=pathlib.Path(root);m=load(root);whole=hashlib.sha256();nb=nr=0
    for p in m['parts']:
        fpath=root/p['name']
        require(fpath.is_file() and not fpath.is_symlink() and fpath.stat().st_size==p['bytes'],'part file size/identity')
        h=hashlib.sha256();b=n=0
        with fpath.open('rb') as f:
            for row in records(f):
                b+=len(row);n+=1;nb+=len(row);nr+=1
                require(b<=p['bytes'] and n<=p['records'] and nb<=m['bytes'] and nr<=m['records'],'part expanded limit')
                h.update(row);whole.update(row);yield row
        require((b,n,h.hexdigest())==(p['bytes'],p['records'],p['sha256']),'part digest/record count')
    require((nb,nr,whole.hexdigest())==(m['bytes'],m['records'],m['sha256']),'whole exact data mismatch')

def verify(root):
    for _ in iter_lines(root):pass
    return load(root)
