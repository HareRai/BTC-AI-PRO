"""Compare native helper's two synthetic outputs with original Python math."""
import pathlib,sys
from fixed_envelope_study import FixedEnvelope
from prior_point_envelope import PriorPointEnvelope
from projection_study import Point,Receipt
W=1798790000000;M=100000;G='synthetic_generation'

def sample(i,offset=0,half=5):
 d=20000*i
 return Receipt(G,f'{i+1:064x}',M+d,W+d,W+d+offset-half,W+d+offset+half,M+d+1,W+d+1)

def independent(offset,half):
 refs=[sample(i) for i in range(3)]
 origin=Point(W+42000,M+42000)
 env=PriorPointEnvelope(FixedEnvelope(G,1,origin,W+42000-26,W+42000+26))
 env.verify(1,[origin],refs)
 refs.append(sample(3,offset,half))
 lo=Point(W+60002,M+60001);hi=Point(W+60002,M+60003)
 env.verify(1,[lo,hi],refs)
 return env.observed_range(lo,hi,refs)

expected={'SYNTHETIC_EARLIEST':independent(3,3),'SYNTHETIC_WIDER':independent(0,12)}
assert expected=={'SYNTHETIC_EARLIEST':(W+59993,W+60011),'SYNTHETIC_WIDER':(W+59993,W+60016)},expected
if len(sys.argv)>1:
 got={}
 for row in pathlib.Path(sys.argv[1]).read_text().splitlines():
  parts=row.split()
  if parts and parts[0] in expected:
   assert len(parts)==3 and parts[0] not in got
   got[parts[0]]=tuple(map(int,parts[1:]))
 assert got==expected,(got,expected)
 print('SYNTHETIC NATIVE/ORIGINAL PYTHON MATCH',expected)
else:print('Original Python synthetic expectations only',expected)
