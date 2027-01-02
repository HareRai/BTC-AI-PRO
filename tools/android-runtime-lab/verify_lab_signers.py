"""Strict disposable app/instrumentation signer identity check.
apksigner 37 can label identical X.509 certificates V2 vs V3.0; compare
complete SHA-256 hex fingerprints, not the signing scheme's prefix.
Not the user's installed certificate or coverage-installation proof.
"""
import pathlib,re,sys,json

SIGNER=re.compile(r"(?:Signer #[1-9][0-9]*|V(?:1|2|3(?:\.0|\.1)?|4) Signer): certificate SHA-256 digest: ([0-9a-fA-F]{64})")
USER_V16="8c156aaa867ab014b2dd6f310109244bfd0fccf1d9e352dc5be0409b5bfc2311"

def digest(text):
    seen=set()
    for line in text.splitlines():
        if "certificate SHA-256 digest:" not in line:continue
        match=SIGNER.fullmatch(line.strip())
        if match is None:raise ValueError("unexpected certificate digest record")
        seen.add(match.group(1).lower())
    if len(seen)!=1:raise ValueError("must have exactly one certificate fingerprint")
    return seen.pop()

def compare(app,test):
    a,b=digest(app),digest(test)
    if a!=b:raise ValueError("disposable app and instrumentation certificates DIFFER")
    if a==USER_V16:raise ValueError("unexpected user certificate in disposable lab")
    return {"isolated_app_instrumentation_certificate_match":True,
            "certificate_sha256":a,"matches_user_v16":False,
            "delivery_apk":False}

if __name__=='__main__':
    print(json.dumps(compare(*(pathlib.Path(p).read_text() for p in sys.argv[1:])),indent=2))
