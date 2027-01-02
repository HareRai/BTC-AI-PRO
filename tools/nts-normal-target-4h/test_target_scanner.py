"""Synthetic scanner-only controls; do NOT constitute an actual replay."""
import copy,json,unittest
from audit_normal_target import scan,T

def fixture():
    rows=[];n=0;origin=T-120000
    def step(w,update=None,current=False):
        nonlocal n;n+=1
        p={'session':1,'wall':w,'elapsed':w-origin+10000,'updates':[] if update is None else [update]}
        proof={'fixed':{'originElapsed':10000,'low':origin+20,'high':origin+100}}
        rows.extend([{'mode':'step','raw':json.dumps({'data':{'packet':p,'proof':proof}}),'result':{'serial':n,'next_frame':n,'conditional_current':current}},
                     {'mode':'callback','raw':json.dumps({'serial':n}),'result':{'callback_verified':True}},
                     {'event':'step','wall':w,'elapsed':p['elapsed'],'accepted':True,'next':n,'current':current,'caught_up':True,'prepared':False,'action':'none'}])
    step(T-115000,current=True);rows.append({'event':'completed','minute':T//60000-2})
    step(T-50000,current=True);rows.append({'event':'completed','minute':T//60000-1})
    step(T+1000)
    for k,phase in [('1m',2500),('4h',22000),('1h',29000),('30m',36000),('15m',43000),('5m',50000)]:
        pages=[{'end':T,'requested':T+phase+d,'received':T+phase+d+200,'requestedElapsed':120000+10000+phase+d,'receivedElapsed':120000+10000+phase+d+200} for d in (0,3500)]
        step(T+phase+3800,{'kind':'period','name':k,'pair':pages})
    step(T+55000,current=True);rows.append({'event':'completed','minute':T//60000})
    step(T+70000,current=True);return rows

def lines(rows):return (json.dumps(x) for x in rows)

class AuditChecks(unittest.TestCase):
    def test_full_target(self):
        r=scan(lines(fixture()),T);self.assertTrue(r['boundary_pair_restoration_pass']);self.assertTrue(r['strict_full_minutes_pass']);self.assertEqual(len(r['all_six_pairs']),6)
    def test_missing_completion_not_hidden(self):
        rows=[x for x in fixture() if not(x.get('event')=='completed' and x['minute']==T//60000-1)]
        r=scan(lines(rows),T);self.assertFalse(r['strict_full_minutes_pass']);self.assertEqual(r['missing_full_minutes'],[T//60000-1])
    def test_missing_pair_or_early_current(self):
        rows=fixture();i=next(i for i,x in enumerate(rows) if x.get('mode')=='step' and x['result']['serial']==5)
        self.assertRaises(ValueError,scan,lines(rows[:i]+rows[i+3:]),T)
        rows=fixture();i=next(i for i,x in enumerate(rows) if x.get('mode')=='step' and x['result']['serial']==3);rows[i]['result']['conditional_current']=True;rows[i+2]['current']=True
        self.assertRaises(ValueError,scan,lines(rows),T)
    def test_early_first_four_hour(self):
        rows=fixture()
        for x in rows:
            if x.get('mode')=='step':
                d=json.loads(x['raw']);us=d['data']['packet']['updates']
                if us and us[0]['name']=='4h':
                    q=us[0]['pair'][0];q['requested']-=1;q['requestedElapsed']-=1;x['raw']=json.dumps(d)
        self.assertRaises(ValueError,scan,lines(rows),T)
    def test_callback_missing(self):
        rows=fixture();del rows[1];self.assertRaises(ValueError,scan,lines(rows),T)
if __name__=='__main__':unittest.main()
