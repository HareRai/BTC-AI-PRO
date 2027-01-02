import copy,unittest
from acquisition_timeline import validate,STAGES
T=1798878000000
def point(e):return dict(wall=T+e,elapsed=e)
def fixture():
 t=dict(ownerJob=2,ownerGeneration=1,claimElapsed=1000,marketAcquisitionElapsed=210000,ready=False,publish=False,
  stages=[dict(stage=s,**point(e)) for s,e in zip(STAGES,[1020,8000,8001,180000,180001,201000,209999,210000])])
 r=dict(ownerJob=2,ownerGeneration=1,source='actual',network='net',start=point(211000),initialCutoff=point(281000),handoff=point(284000),firstCurrent=point(285000))
 initial=dict(ownerJob=2,ownerGeneration=1,claimElapsed=1000,acquisitionElapsed=210000,point=point(525100))
 claim=dict(ownerJob=2,ownerGeneration=1,claimElapsed=1000,point=point(1010))
 os=dict(osElapsed=200000,observedElapsed=200001,generation='actual',network='net')
 warm=dict(wall_before=T+2000,wall_after=T+5000);cfg=dict(wall_before=T+5001,wall_after=T+7000)
 return [t,r,initial,claim,os,warm,cfg]
class Timeline(unittest.TestCase):
 def test_distinct(self):
  out=validate(*fixture());self.assertEqual(out['precollection_ms'],209000)
 def test_reject(self):
  changes=[
   lambda f:f[0].update(marketAcquisitionElapsed=1000),
   lambda f:f[0].update(claimElapsed=210000),
   lambda f:f[3].update(claimElapsed=1001),
   lambda f:f[2].update(acquisitionElapsed=210001),
   lambda f:f[0].update(ownerJob=3),
   lambda f:f[0]['stages'].pop(3),
   lambda f:f[0]['stages'].insert(2,copy.deepcopy(f[0]['stages'][2])),
   lambda f:f[0]['stages'][3].update(wall=T+180100),
   lambda f:f[4].update(osElapsed=180000),
   lambda f:f[4].update(observedElapsed=201001),
   lambda f:f[4].update(network='other'),
   lambda f:f[0]['stages'][7].update(elapsed=211001,wall=T+211001),
   lambda f:f[1].update(handoff=point(305000)),
   lambda f:f[5].update(wall_before=T+1019),
   lambda f:f[5].update(wall_after=T+5002),
   lambda f:f[3].update(point=point(999)),
   lambda f:f[0].update(publish=True),
   lambda f:f[0]['stages'][6].update(elapsed=210001,wall=T+210001),
   lambda f:f[1].update(start=point(209999)),
  ]
  for i,fn in enumerate(changes):
   with self.subTest(i=i):
    f=fixture();fn(f)
    with self.assertRaises((ValueError,KeyError)):validate(*f)
if __name__=='__main__':unittest.main()
