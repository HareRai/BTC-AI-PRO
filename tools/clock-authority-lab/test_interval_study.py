import copy
import json
import unittest
from interval_study import *

W=1798760000000
M=100000
def fixture():
    rows=[]
    for g in range(3):
        base=M+g*40000
        def network(m,phase):
            return dict(kind="network",group=g,phase=phase,m0=m,m1=m+1,
                        w0=W+m-M,w1=W+m-M+1,network=W+m-M+700)
        rows.append(network(base,"before"))
        for i in range(5):
            m=base+10+3700*i; w=W+m-M; n=g*5+i+1
            server=w+750
            rows.append(dict(kind="attempt",attempt=n,m0=m,w0=w))
            rows.append(dict(kind="https",group=g,index=i,attempt=n,m0=m,m1=m+100,w0=w,w1=w+100,
                             url=ENDPOINT,finalUrl=ENDPOINT,status=200,tls="TLS_TEST_ONLY",ok=True,headers={},
                             server=server,body=json.dumps({"code":0,"data":{"serverTime":server}})))
        rows.append(network(base+14920,"after"))
    return rows

class IntervalStudy(unittest.TestCase):
    def reject(self, rows):
        with self.assertRaises(ValueError): study(rows)

    def test_consistency(self):
        self.assertEqual(len(study(fixture())),3)
    def test_no_narrowing_from_os(self):
        rows=fixture(); expected=study(rows)
        for row in rows:
            if row["kind"]=="network":row["network"]+=150
        self.assertEqual(study(rows),expected)
    def test_os_conflict(self):
        rows=fixture();rows[0]["network"]+=1000;self.reject(rows)
    def test_os_jump(self):
        rows=fixture();rows[11]["network"]+=35;self.reject(rows)
    def test_wall_jump(self):
        rows=fixture();rows[2]["w1"]+=50;self.reject(rows)
    def test_missing(self):
        self.reject(fixture()[:-1])
    def test_duplicate(self):
        rows=fixture();rows[2]["body"]='{"code":0,"code":0,"data":{"serverTime":'+str(rows[2]["server"])+'}}';self.reject(rows)
    def test_age(self):
        rows=fixture();rows[2]["headers"]={"age":["1"]};self.reject(rows)
    def test_redirect(self):
        rows=fixture();rows[2]["finalUrl"]="https://example.invalid/";self.reject(rows)
    def test_rate_limit(self):
        rows=fixture();rows[2]["headers"]={"x-ratelimit-requests-remain":["0"]};self.reject(rows)
    def test_wide(self):
        with self.assertRaises(ValueError):Interval(M,W,W+300).at(M+1)
    def test_expiry(self):
        with self.assertRaises(ValueError):Interval(M,W,W+20).at(M+45001)
    def test_conflict(self):
        rows=fixture();r=rows[2];r["server"]+=500;r["body"]=json.dumps(dict(code=0,data=dict(serverTime=r["server"])));self.reject(rows)
    def test_future_by_1(self):
        with self.assertRaises(ValueError):market_bounds(W,W+100,W+1,30000)
    def test_equal_lower(self):
        market_bounds(W,W+100,W,100)
    def test_stale_by_1(self):
        with self.assertRaises(ValueError):market_bounds(W,W+100,W-1,100)
    def test_all_eight(self):
        self.assertEqual(len(closed_boundaries(W,W+1)),8)
    def test_boundaries(self):
        for p in PERIODS:
            b=boundary(p,W)
            with self.subTest(p=p),self.assertRaises(ValueError):closed_boundaries(b-1,b)
    def test_settlement(self):
        with self.assertRaises(ValueError):funding_boundary(W-1,W,W)
    def test_quota(self):
        quota(list(range(0,19*3500,3500)))
        with self.assertRaises(ValueError):quota(list(range(0,20*3500,3500)))
    def test_naive_reference_plus_initial_reads(self):
        # Existing 19 market slots cannot be simply supplemented by 3 reference reads.
        with self.assertRaises(ValueError):quota([-30000,-26500,-23000]+[i*3500 for i in range(19)])
    def test_old_reference_cannot_buy_quota(self):
        # Reference moved outside the rolling window is stale by the final market reads.
        quota([-110000,-106500,-103000]+[i*3500 for i in range(19)])
        with self.assertRaises(ValueError):Interval(0,W,W+20).at(63000)

if __name__=="__main__":
    unittest.main()
