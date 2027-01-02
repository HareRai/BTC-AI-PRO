import copy,json,unittest
from audit_refresh_order import audit_order,order
from wait_target_4h import T
def fixture():
 rows=[]
 for i in range(25):
  wall=T+[3000,10000,23000,30000][i] if i<4 else T+31000+i*1000
  names=[['period:4h','period:1h'],['period:4h'],['period:4h'],[]][i] if i<4 else []
  selected=['period:1h','','period:4h',''][i] if i<4 else ''
  updates=[{'kind':'period','name': '1h' if i==1 else '4h'}] if i in (1,3) else []
  elapsed=wall-T+100000
  proof={'fixed':{'originElapsed':100000,'low':T+10,'high':T+100}}
  rows.extend([
   {'mode':'step','raw':json.dumps({'data':{'packet':{'wall':wall,'elapsed':elapsed,'updates':updates},'proof':proof}}),'result':{'needs':names}},
   {'event':'prior_slice_binding','mode':'step'}, # real recorder event must never replace actual worker row
   {'event':'step','wall':wall,'elapsed':elapsed,'original_needs':names,'ordered_needs':order(names,wall,wall+10,wall+100),'selected_refresh':selected,'pending':i in (0,2)}
  ])
 return rows
def lines(rows):return map(json.dumps,rows)
class NativeOrder(unittest.TestCase):
 def test_order(self):
  r=audit_order(lines(fixture()),T);self.assertTrue(r['actual_order_pass']);self.assertEqual(r['actual_refresh_count'],2)
 def test_mutations(self):
  for f in (lambda x:x[2].update(selected_refresh='period:4h'),lambda x:x[2].update(ordered_needs=['period:1h']),lambda x:x[2].update(pending=False),lambda x:x[5].update(selected_refresh='period:4h'),lambda x:x[2].update(original_needs=['period:1h'])):
   a=fixture();f(a)
   with self.assertRaises(ValueError):audit_order(lines(a),T)
