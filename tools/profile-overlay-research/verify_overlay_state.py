import re,json,sys
from pathlib import Path
d=Path(sys.argv[1])
def state(name):
 s=(d/name).read_text()
 def one(p):
  m=re.search(p,s);assert m,name+':'+p;return m.group(1).strip()
 return {'versionCode':one(r"\bversionCode=(\d+)"),'firstInstallTime':one(r"\bfirstInstallTime=([^\r\n]+)"),'uid':one(r"\b(?:userId|appId)=(\d+)")}
old=state('old-package.txt');new=state('new-package.txt')
assert old['versionCode']=='16' and new['versionCode']=='17' and old['uid']==new['uid'] and old['firstInstallTime']==new['firstInstallTime']
for name in ('old','new'):
 assert len([x for x in (d/f'{name}-launchers.txt').read_text().splitlines() if x.strip().startswith('com.btcaipro.app.previewhistory/')])==1
out={'old':old,'new':new,'exact_old_payload_re_signed_ephemeral':True,'original_user_signer_verified_for_candidate':False,'same_package_uid_and_first_install':True,'synthetic_ui_and_native_profile':True,'actual_normal_market':False,'strategy_published':False}
(d/'independent-overlay-state.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
