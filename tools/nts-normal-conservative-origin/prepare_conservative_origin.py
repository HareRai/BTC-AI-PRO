"""Isolated, byte-pinned predeclared outer envelope uncertainty experiment.
The original 300ms cap, authenticated sample bounds, original age/window,
actual raw timestamp and prior-only worker point values remain unchanged.
Both native and worker must independently derive the SAME predeclared
origin margin. No dynamic widening and no post-observation retiming.
"""
import hashlib,json,pathlib,sys
NATIVE='0d318a1770a21c6387d0cbd3cfe1b9563a338d4456e71d429199525b39e45c9a'
ASSET='a4c34cc1138786e3723109e3df34a27757bf98309d4f2d7f34f1fdb242926ce3'
def sha(b):return hashlib.sha256(b).hexdigest()
def apply(native,asset):
    if sha(native)!=NATIVE or sha(asset)!=ASSET:raise ValueError('mismatched original source bytes')
    a=b'provider.openFixedStudy(session,origin.wall,origin.mono,20L)'
    if native.count(a)!=1:raise ValueError('native origin anchor')
    n=native.replace(a,b'provider.openFixedStudy(session,origin.wall,origin.mono,40L)')
    src=json.loads(asset);name='product_rolling_worker_base.py';a='initial_envelope(self.chain.generation,session,o,prior,20)'
    if src[name].count(a)!=1:raise ValueError('worker origin anchor')
    src[name]=src[name].replace(a,'initial_envelope(self.chain.generation,session,o,prior,40)')
    compile(src[name],name,'exec')
    return n,json.dumps(src,ensure_ascii=False).encode()
if __name__=='__main__':
    n,a=map(pathlib.Path,sys.argv[1:]);x,y=apply(n.read_bytes(),a.read_bytes());n.write_bytes(x);a.write_bytes(y);print(sha(x),sha(y))
