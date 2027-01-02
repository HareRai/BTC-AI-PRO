import copy,unittest
from app.analysis.indicators import Series
from exact_closed_cache import _copy_series
class CopyControls(unittest.TestCase):
    def test_full_scalar_copy_isolation(self):
        v=Series('1m');v.points=[{'v':1.25,'none':None}];v.data={'number':[1,2.5,None]};v.state={'x':0.5}
        a=_copy_series(v);self.assertEqual(vars(a),vars(copy.deepcopy(v)))
        a.points[0]['v']=2;a.data['number'].append(3);a.state['x']=9
        self.assertEqual(v.points,[{'v':1.25,'none':None}]);self.assertEqual(v.data,{'number':[1,2.5,None]});self.assertEqual(v.state,{'x':0.5})
    def test_unknown_nested_falls_back_without_alias(self):
        v=Series('1m');v.points=[{'nested':{'list':[1]}}]
        a=_copy_series(v);a.points[0]['nested']['list'].append(2)
        self.assertEqual(v.points[0]['nested']['list'],[1])
    def test_extra_attr_falls_back(self):
        v=Series('1m');v.extra={'x':[1]};a=_copy_series(v);a.extra['x'].append(2);self.assertEqual(v.extra,{'x':[1]})
