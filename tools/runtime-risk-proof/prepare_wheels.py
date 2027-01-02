"""Acquire exactly five verified offline Pyodide wheels from pinned distribution.
No model service, arbitrary dependency resolution, or user data.
"""
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener, Request

LOCK = {
 "annotated_types-0.7.0-py3-none-any.whl":"6541523b4b16c1953d2fc9b82fb86c540eea9f78fca329ab371ed13a8b0faa51",
 "typing_extensions-4.15.0-py3-none-any.whl":"4fec68770a05408e668a4fa53d6bf4f0f684b9dacf820c7c5d6e97d3ad225e29",
 "typing_inspection-0.4.2-py3-none-any.whl":"deb989630985f7a7296b90357a947a804a7612cecbb6439d6e71128e01f61051",
 "pydantic_core-2.41.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl":"54703fa42a0d4d574283cfb8f08050ba7820c9a42b0a21bc1286407d9a9e54da",
 "pydantic-2.12.5-py3-none-any.whl":"04854875001e07a8a74d87b7c80296cba168773d8c9804e232d695f82484d7d7",
}
BASE="https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def main(out,cache=None):
    lock=json.loads((out/"pyodide-lock.json").read_text())["packages"]
    upstream={p["file_name"]:p["sha256"] for p in lock.values()}
    for name,sha in LOCK.items():
        assert upstream.get(name)==sha, name+" lock differs"
        if cache is not None:
            # Local verification only uses exact previously downloaded package bytes.
            data=(cache/name).read_bytes()
        else:
            with build_opener(NoRedirect()).open(Request(BASE+name),timeout=30) as response:
                assert response.status==200
                data=response.read(4*1024*1024+1)
        if len(data)>4*1024*1024 or hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("wheel integrity mismatch: "+name)
        (out/name).write_bytes(data)
        print(name,sha,len(data))
    print("Five exact offline wheels verified; no dependency version change to backend.")

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
