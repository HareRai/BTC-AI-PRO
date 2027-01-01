"""Apply exact isolated candidate overlay to disposable CI checkout only."""
import pathlib,hashlib,sys
root=pathlib.Path(sys.argv[1]);src=pathlib.Path(__file__).resolve().parent
pairs=[
('apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/RollingRequestPacer.java', 'RollingRequestPacer.java', 'cd6fd99b2c834cf8cec5227aded9c97e4086e9dd5f3b88e39e4b0476f587c82e', '7e378997b7901e7b0b504e1bd486e70b3cde9fed9ccd08837481a96cb2bb65e8'),
('apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/NtsFixedSessionStudy.java', 'NtsFixedSessionStudy.java', 'a9e32134cf5e4e03f55398e0b2c8a0b858c83117681b8d0e8926e2a26030a0e0', 'f381eeca1c460bfb18251bee88f2b25509256b091f419cf4dfe5afdcbe96d57b'),
('apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/NtsInitialEvidenceCapture.java', 'NtsInitialEvidenceCapture.java', 'd05e399e986e39b62ef2e8849e2f6949d4db7fe99eaaed3f216b5a1f7a0e387d', 'debb6f7e0f0b23e039615aa2c73384741ec05e53ea00ef4f4329c79924f9e14b'),
('tools/nts-rolling-study/rolling_worker_protocol.py', 'rolling_worker_protocol.py', 'c109ed6a9fc8d1ad47b7cc2a1851c3d813a828f48248f3fd8290075023cf3490', '49b53289edd4055982cb214540adffe876b86d657ca092708a9ba0bd73b2acb2'),
]
for rel,name,expected,replacement in pairs:
    target=root/rel;data=(src/name).read_bytes()
    assert hashlib.sha256(target.read_bytes()).hexdigest()==expected,rel
    assert hashlib.sha256(data).hexdigest()==replacement,name
for rel,name,expected,replacement in pairs:
    (root/rel).write_bytes((src/name).read_bytes())
print("Exact four-file disposable overlay staged; no baseline source committed or runtime publication.")
