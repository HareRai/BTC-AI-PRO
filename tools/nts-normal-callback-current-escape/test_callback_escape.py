"""Synthetic refusal classifier controls. No live receipt or acceptance."""
import copy,json,unittest
from replay_callback_escape import callback_refusal
class CallbackEscapeControls(unittest.TestCase):
 def test_exact_and_reject_mutations(self):
  # actual terminal receipt SHAPE only, synthetic coordinates.
  w=1798000000000;m=100000
  action={'mode':'step','result':{'serial':7}}
  step={'wall':w,'elapsed':m,'first':20,'next':23}
  callback={'after_us':100015900,'wall_after':w+15}
  opened={'ownerJob':1,'ownerGeneration':2}
  prior={'generation':'test_source','network':'test_network','acceptedCount':12}
  d={'phase':'rolling_current_batch','stage':'fixed_current','session':1,'generation':'test_source','network':'test_network',
     'ledgerReason':'conditional reference available','fixedReason':'current batch fixed escape actual=[1798000000015,1798000000026] fixed=[1798000000016,1798000000026]',
     'acceptedCount':12,'batchWall':w,'batchElapsed':m,'pointElapsed':m+16,'pointWall':w+16,'priorDeliveryElapsed':m-20000,'priorDeliveryWall':w-20000}
  e={'event':'source_callback_refused','serial':7,'mode':'step','session':1,'ownerJob':1,'ownerGeneration':2,'wall':w,'elapsed':m,'first':20,'next':23,'deadline':m+2000,
     'diagnostic':{'active':True,'sourceReason':'conditional reference available','acceptedCount':12,'denialEvidence':json.dumps(d)}}
  def check(x,**kw):return callback_refusal(x,action,step,7,callback,opened,prior,kw.get('checks',6),kw.get('actions',7),6,1)
  self.assertEqual(check(e),d)
  for key,val in [('serial',8),('ownerGeneration',3),('next',24),('mode','prepare'),('deadline',m+2001)]:
   x=copy.deepcopy(e);x[key]=val
   with self.assertRaises(ValueError,msg=key):check(x)
  for key,val in [('stage','raw'),('phase','rolling_proof'),('session',2),('generation','foreign'),('network','foreign'),('ledgerReason','revoked'),('fixedReason','current batch raw/identity/deadline refusal'),('batchElapsed',m+1),('pointElapsed',m+2001),('pointWall',w+100),('priorDeliveryElapsed',m+16),('acceptedCount',13)]:
   x=copy.deepcopy(e);z=copy.deepcopy(d);z[key]=val;x['diagnostic']['denialEvidence']=json.dumps(z)
   with self.assertRaises(ValueError,msg=key):check(x)
  for checks,actions in [(7,7),(5,7),(6,8)]:
   with self.assertRaises(ValueError):check(e,checks=checks,actions=actions)
  for k,v in [('active',False),('sourceReason','network revoked'),('acceptedCount',11)]:
   x=copy.deepcopy(e);x['diagnostic'][k]=v
   with self.assertRaises(ValueError,msg=k):check(x)
if __name__=='__main__':unittest.main()
