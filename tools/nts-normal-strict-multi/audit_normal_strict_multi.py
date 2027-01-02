"""Independent replay of actual strict-duration natural+wire study only.
Keeps the original two-epoch wire-only acceptance separate. No publication.
"""
import json,pathlib,re,sys
from interval_study import require
from reconnect_audit import between
from replay_callback_escape import replay
from acquisition_timeline import verify_acquisition
from audit_acquisition_proof import reproduce_escape
from multi_epoch_coverage import Point,Outage,coverage
from audit_normal_strict120 import host_cut

def rows(root):
    lines=(root/'market-online.txt').read_text().splitlines()
    require(any('NORMAL_FOREGROUND_MULTI120_OBSERVED ready=false publish=false' in l for l in lines) and not any('NORMAL_FOREGROUND_MULTI120_REFUSED' in l for l in lines),'actual instrumentation outcome')
    ev=[json.loads(l) for l in lines if l.startswith('{')]
    require(all(x['ready'] is False and x['publish'] is False for x in ev),'no publication')
    for a,b in zip(ev,ev[1:]):between(a['point'],b['point'])
    return ev

def parse(ev):
    """Strict event grammar. No known terminal branch can be silently omitted."""
    require(type(ev) is list and ev and ev[0].get('event')=='epoch_current','initial typed current')
    names=[x.get('event') for x in ev]
    source=['source_plan_seen','fresh_owner_claimed','epoch_current'];wire=['cut_request','actual_network_lost','wire_plan_seen','actual_network_restored','fresh_owner_claimed','epoch_current'];tail=['study_end','final_cleanup']
    valid=[['epoch_current']+wire+tail,['epoch_current']+source+wire+tail,['epoch_current']+wire+source+tail]
    require(names in valid,'exact one wire, at most one natural, exact lifecycle')
    cur=[ev[0]];trans=[];pos=1
    while pos<len(ev)-2:
        if ev[pos]['event']=='source_plan_seen':
            p,c,n=ev[pos:pos+3];trans.append(dict(kind='FIXED_ESCAPE',plan=p,claim=c,next=n));pos+=3
        else:
            cut,lost,p,up,c,n=ev[pos:pos+6];trans.append(dict(kind='WIRE_ENDED',cut=cut,lost=lost,plan=p,up=up,claim=c,next=n));pos+=6
        cur.append(n)
    return cur,trans,ev[-2],ev[-1]

def coords(r):return {k:r[k] for k in ('wall','elapsed')}
def pt(r):return Point(r['wall'],r['elapsed'])
def owner(x,r):return x['ownerJob']==r['ownerJob'] and x['ownerGeneration']==r['ownerGeneration']

def verify(root):
    cur,trans,end,stop=parse(rows(root));offline=host_cut(root)
    paths=sorted(root.glob('epoch-*'),key=lambda p:tuple(map(int,p.name.split('-')[1:])))
    require(len(paths)==len(cur) in (2,3) and all(p.is_dir() and not p.is_symlink() for p in paths),'exact actual owner captures')
    segments=[replay(p) for p in paths];require(all(r['independentReplay'] is True and r['ready'] is False and r['publish'] is False for r in segments),'original independent raw replay all epochs')
    require([x['ownerJob'] for x in cur]==[r['ownerJob'] for r in segments] and len({r['ownerJob'] for r in segments})==len(segments) and all(a['ownerJob']<b['ownerJob'] for a,b in zip(segments,segments[1:])) and len({r['ownerGeneration'] for r in segments})==1,'exact typed owner lineage')
    for field in ('socket','source','worker'):require(len({r[field] for r in segments})==len(segments),'reused native identity')
    phases=[];outages=[];actual_escapes=[];wire_cut=None;quiet=[]
    for i,(current,r,path) in enumerate(zip(cur,segments,paths)):
        claim=cur[0] if i==0 else trans[i-1]['claim'];require(owner(current,r) and owner(claim,r),'typed capture observation')
        require(current['defaultValidated'] is True and current['initialReads']==r['initialReads']==19 and current['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and r['firstCurrent']['elapsed']<=current['lastCertifiedCurrentElapsed']<=r['lastCurrent']['elapsed'] and 4<=current['completed']<=len(r['decisions']),'actual certified current and count')
        phases.append(verify_acquisition(path,r,current,claim));acq=current['acquisitionElapsed'];require(acq<=r['start']['elapsed']<=r['initialCutoff']['elapsed']<=r['handoff']['elapsed'] and r['handoff']['elapsed']-acq<95000 and 0<=between(r['initialCutoff'],r['firstCurrent'])<=25000,'original acquisition/handoff limits')
        mm=[d['minute'] for d in r['decisions']];require(len(mm)>=4 and mm==list(range(mm[0],mm[-1]+1)),'no internal completed minute omission')
        if i==len(trans):break
        t=trans[i];p=t['plan'];c=t['claim'];n=segments[i+1];require(owner(p,r) and owner(c,n) and r['endKind']==t['kind'] and c['kind']==t['kind'],'exact terminal/recovery kind and ownership')
        require(all(p[k] is True for k in ('oldCleanup','oldOwnerReleased','sourceRevoked','socketRevoked')) and p['attempt']==1 and c['defaultValidated'] is True,'actual original revocation and one-use retry')
        if t['kind']=='FIXED_ESCAPE':
            require(r['turnover'] is not None and r['refusal'] is not None and r['turnover']['kind']=='ACTUAL_FIXED_ESCAPE' and r['network']==n['network'] and r['cleanup']['networkEnded'] is False and p['defaultValidated'] is True,'not a wire substitute')
            actual_escapes.append(reproduce_escape(r,path));ended=coords(r['turnover'])
        else:
            require(r['turnover'] is None and r['refusal'] is None and r['cleanup']['networkEnded'] is True and 'wire_eligible=true' in r['cleanup']['termination'],'actual wire loss, not source retirement')
            match=re.search(r' elapsed=(\d+) wall=(\d+) ',r['cleanup']['termination']);require(match is not None,'actual wire termination coordinate');ended=dict(elapsed=int(match[1]),wall=int(match[2]))
            cut,lost,up=t['cut'],t['lost'],t['up'];require(owner(cut,r) and cut['defaultValidated'] is True and lost['defaultValidated'] is False and up['defaultValidated'] is True and 0<=between(cut['point'],lost['point'])<=20000 and 0<=between(cut['point'],ended)<=90000,'actual device loss and restored network')
            require(cut['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and cut['lastCertifiedCurrentElapsed']>=r['firstCurrent']['elapsed']+240000 and cut['lastCertifiedCurrentElapsed']<=r['lastCurrent']['elapsed'] and 0<=cut['point']['elapsed']-cut['lastCertifiedCurrentElapsed']<=2000 and 4<=cut['completed']<=len(r['decisions']) and cut['acquisitionElapsed']==current['acquisitionElapsed'] and cut['claimElapsed']==current['claimElapsed'],'actual certified owner at cut')
            require(cut['studyTargetElapsed']==cur[0]['studyTargetElapsed'],'immutable target');wire_cut=pt(cut['point'])
        require(type(p['notBefore']) is int and 300000<=p['notBefore']-ended['elapsed']<=1810000 and p['point']['elapsed']<p['notBefore'] and c['notBefore']==p['notBefore'] and 0<=c['point']['elapsed']-p['notBefore']<=10000 and c['claimElapsed']>=p['notBefore'] and c['claimElapsed']<=c['point']['elapsed'] and n['start']['elapsed']>=p['notBefore'],'original quiet and auto-claim')
        for a,b in ((r['lastCurrent'],ended),(ended,p['point']),(p['point'],c['point']),(c['point'],n['start']),(n['start'],n['firstCurrent'])):between(a,b)
        quiet.append(p['notBefore']-ended['elapsed']);outages.append(Outage(t['kind'],pt(ended),pt(n['firstCurrent'])))
        require(n['decisions'][0]['minute']>r['decisions'][-1]['minute'],'chronological disjoint actual minutes')
    first=segments[0];final=segments[-1];start=first['firstCurrent'];last=final['lastCurrent'];target=start['elapsed']+7205000
    require(final['endKind']=='STOPPED' and final['turnover'] is None and final['refusal'] is None and final['cleanup']['networkEnded'] is False and owner(end,final) and owner(stop,final),'actual final Stop, not a failed source')
    require(end['defaultValidated'] is True and end['initialReads']==19 and end['claimElapsed']==cur[-1]['claimElapsed'] and end['acquisitionElapsed']==cur[-1]['acquisitionElapsed'] and end['firstCurrentElapsed']==final['firstCurrent']['elapsed'] and end['lastCertifiedCurrentElapsed']>=target and end['lastCertifiedCurrentElapsed']<=last['elapsed'] and last['elapsed']-final['firstCurrent']['elapsed']>=240000 and 4<=end['completed']<=len(final['decisions']),'actual final certified current, four minutes and full original result')
    require(cur[0]['studyStartElapsed']==start['elapsed'] and cur[0]['studyTargetElapsed']==end['studyTargetElapsed']==target and 0<=between(last,end['point'])<=2000,'immutable exact certified study endpoint')
    require(stop['ownerReleased'] is True and stop['nativeActive'] is False and stop['noRetry'] is True and stop['wireRetries']==1 and stop['sourceRenewals']==len(trans)-1,'actual final release and exact original one-use counts')
    observed=[d['minute'] for r in segments for d in r['decisions'] if start['elapsed']<=d['point']['elapsed']<=last['elapsed']];require(wire_cut is not None,'real mandatory wire cut')
    result=coverage(pt(start),pt(last),outages,observed,wire_cut)
    return dict(actual_combined_strict120=True,actual_120m_reconnect=False,actual_normal_wire_recovery=True,actual_natural_recovery=bool(actual_escapes),actual_callback_target_witnessed=any(e['refusal_event']=='source_callback_refused' for e in actual_escapes),coverage=result,actual_offline_host_seconds=offline,original_quiet_ms=quiet,acquisition_phases=phases,actual_fixed_escapes=actual_escapes,epochs=segments,cryptographic_reauthentication=False,ready=False,publish=False)

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1]);
    try:r=verify(root)
    except Exception as e:r=dict(actual_combined_strict120=False,actual_120m_reconnect=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-normal-strict-multi-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r['actual_combined_strict120'] is True else 1)
