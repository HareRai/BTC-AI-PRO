"""Explicit synthetic evidence controls only."""
import copy,unittest
from reconnect_audit import reconnect
B=1798752600000;M=1000000

def p(delta):return dict(wall=B+delta,elapsed=M+delta)
def d(delta):return dict(minute=p(delta)['wall']//60000,point=p(delta),completed=True,nativeAck=True,raw_and_dual_minute_agree=True)
def segment(tag,start,first,last,minutes):
    return dict(socket='socket-'+tag,source='generation-'+tag,worker='context-'+tag,session=1,
                acquisition=p(start-100),start=p(start),initialCutoff=p(start+68000),handoff=p(first-200),firstCurrent=p(first),lastCurrent=p(last),decisions=[d(x) for x in minutes],
                initialReads=19,initialVerified=True,independentReplay=True,ready=False,publish=False)
def sample():
    old=segment('first',0,70000,185000,[80000,130000,182000])
    close=dict(point=p(186000),cause='WIRE_ENDED',wireEligible=True,networkLost=False,
        timingFault=False,volumeFault=False,workerOwnerRevoked=True,readerJoined=True,ownerReleased=True,ready=False,publish=False)
    plan=dict(cause='WIRE_ENDED',used=0,point=p(186100),rateWait=0,quotaWait=0,attempt=1,notBefore=M+486100,
              taken=p(486200),active=True,rateWaitAtTake=0,quotaWaitAtTake=0)
    new=segment('second',526200,595000,680000,[596000,666000])
    return old,close,plan,new

class ReconnectAudit(unittest.TestCase):
    def test_exact_plan_and_local_session_id_reset(self):
        r=reconnect(*sample());self.assertEqual(r['recovery_ms'],409000);self.assertEqual(r['witnessed_minutes'],5)
        self.assertGreater(len(r['theoretical_missing_minutes']),0);self.assertFalse(r['publish'])
    def test_original_initial_and_checkpoint_caps(self):
        a,c,pl,n=sample();n['acquisition']=p(495000)
        with self.assertRaises(ValueError):reconnect(a,c,pl,n)
        a,c,pl,n=sample();n['initialCutoff']=p(560000)
        with self.assertRaises(ValueError):reconnect(a,c,pl,n)
    def test_clock_failure_never_automatic_retry(self):
        a,c,p,n=sample();c['timingFault']=True
        with self.assertRaises(ValueError):reconnect(a,c,p,n)
    def test_reused_source_or_worker_refused(self):
        for key in ('socket','source','worker'):
            a,c,p,n=sample();n[key]=a[key]
            with self.assertRaises(ValueError):reconnect(a,c,p,n)
    def test_shortened_cooldown_and_expired_take(self):
        for key,value in [('notBefore',M+486099),('taken',p(496101)),('quotaWaitAtTake',1)]:
            a,c,pl,n=sample();pl[key]=value
            with self.assertRaises(ValueError):reconnect(a,c,pl,n)
    def test_old_async_reader_or_worker_not_joined(self):
        for key in ('readerJoined','workerOwnerRevoked','ownerReleased'):
            a,c,p,n=sample();c[key]=False
            with self.assertRaises(ValueError):reconnect(a,c,p,n)
    def test_incomplete_or_duplicate_minute(self):
        a,c,p,n=sample();n['decisions'][0]['completed']=False
        with self.assertRaises(ValueError):reconnect(a,c,p,n)
        a,c,p,n=sample();n['decisions'][1]['minute']=n['decisions'][0]['minute']
        with self.assertRaises(ValueError):reconnect(a,c,p,n)
if __name__=='__main__':unittest.main()

class LongCoverage(unittest.TestCase):
    def make(self):
        # Explicit synthetic 120 minute interval, real policy arithmetic only.
        start=70000;stop=start+7200000
        close_at=start+3600000
        recovery=close_at+400000
        a=segment('first',0,start,close_at-1000,
                 [v*60000+10000-B for v in range((B+start+59999)//60000,(B+close_at)//60000)])
        # First segment start is an edge, not counted unless whole minute.
        c=dict(point=p(close_at),cause='WIRE_ENDED',wireEligible=True,networkLost=False,timingFault=False,
               volumeFault=False,workerOwnerRevoked=True,readerJoined=True,ownerReleased=True,ready=False,publish=False)
        pl=dict(cause='WIRE_ENDED',used=0,point=p(close_at+100),rateWait=0,quotaWait=0,attempt=1,
                notBefore=M+close_at+300100,taken=p(close_at+300200),active=True,rateWaitAtTake=0,quotaWaitAtTake=0)
        n=segment('second',recovery-69000,recovery,stop+1000,
                  [v*60000+10000-B for v in range((B+recovery+59999)//60000,(B+stop)//60000)])
        return p(start),p(stop),a,c,pl,n,True
    def test_120min_explicit_outage_coverage(self):
        from reconnect_audit import long_coverage
        r=long_coverage(*self.make())
        self.assertEqual(r['duration_ms'],7200000)
        self.assertEqual(r['complete_grid_minutes'],r['completed_full_minutes']+len(r['outage_missing_minutes']))
        self.assertTrue(r['outage_missing_minutes']);self.assertFalse(r['unexpected_missing_minutes'])
    def test_no_unexplained_gap_or_false_final(self):
        from reconnect_audit import long_coverage
        a=list(self.make());a[2]['decisions'].pop(5)
        with self.assertRaises(ValueError):long_coverage(*a)
        a=list(self.make());a[-1]=False
        with self.assertRaises(ValueError):long_coverage(*a)
