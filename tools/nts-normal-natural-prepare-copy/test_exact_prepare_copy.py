import unittest
from copy import deepcopy
from decimal import Decimal
from exact_closed_cache import copy_closed_records,_copy_decoded_rows,_copy_anchors,_copy_series,_scalar_dict
from app.analysis.indicators import Series
from app.analysis.config import DEFAULT
class CopyControls(unittest.TestCase):
    def test_records_detached_immutable(self):
        a={'1m':[('confirmed','{"x":1}',10)],'1d':[('confirmed','{}',20)]}
        b=copy_closed_records(a);self.assertEqual(b,deepcopy(a));self.assertIsNot(b,a)
        self.assertIsNot(b['1m'],a['1m']); b['1m'].append(('confirmed','{}',11));self.assertEqual(len(a['1m']),1)
    def test_unknown_nested_fallback(self):
        for a in [{'x':[('confirmed',{'v':[]},1)]},{'x':[['confirmed','{}',1]]},{'x':[('confirmed','{}',True)]},{0:[('confirmed','{}',1)]}]:
            b=copy_closed_records(a);self.assertEqual(b,deepcopy(a));self.assertIsNot(b,a)
            if isinstance(a.get('x',[None])[0],tuple) and type(a['x'][0][1]) is dict:
                b['x'][0][1]['v'].append(1);self.assertEqual(a['x'][0][1]['v'],[])
            if isinstance(a.get('x',[None])[0],list):
                b['x'][0].append('changed');self.assertEqual(len(a['x'][0]),3)
    def test_decoded_rows_and_anchors(self):
        a=[{'x':Decimal('5.5'),'t':1}]
        b=_copy_decoded_rows(a);self.assertEqual(a,b);b[0]['t']=2;self.assertEqual(a[0]['t'],1)
        b=_copy_anchors({'prior':a[0]});b['prior']['x']=0;self.assertEqual(a[0]['x'],Decimal('5.5'))
        a=[{'x':[]}];b=_copy_decoded_rows(a);b[0]['x'].append(2);self.assertEqual(a[0]['x'],[])
        a={'prior':{'x':[]}};b=_copy_anchors(a);b['prior']['x'].append(2);self.assertEqual(a['prior']['x'],[])
    def test_series_copies(self):
        a=Series('1m',DEFAULT);a.data={'a':[None,1,Decimal('1.2'),False]};a.state={'a':0.1};a.points=[{'a':1}, {'a':3.5}]
        b=_copy_series(a);self.assertEqual(vars(a),vars(b));b.data['a'].append(4);b.points[0]['a']=0;b.state['a']=2
        self.assertEqual(len(a.data['a']),4);self.assertEqual(a.points[0]['a'],1);self.assertEqual(a.state['a'],0.1)
        a.points[0]['nested']=[];b=_copy_series(a);b.points[0]['nested'].append(1);self.assertEqual(a.points[0]['nested'],[])
    def test_scalar_equivalence(self):
        class S(str):pass
        for a in [{},{'v':None},{'v':False},{'v':Decimal('1.23')},{S('key'):1},{'v':S('str')},{'v':[]},{1:'s'},[]]:
            expected=type(a) is dict and all(type(k) is str and type(v) in (type(None),bool,int,float,str,Decimal) for k,v in a.items())
            self.assertEqual(_scalar_dict(a),expected)
if __name__=='__main__':unittest.main()
