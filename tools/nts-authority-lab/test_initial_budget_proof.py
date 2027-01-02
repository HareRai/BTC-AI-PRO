import unittest
from initial_budget_proof import prove
from interval_study import quota, MAX_AGE

class BudgetProof(unittest.TestCase):
    def test_original_infeasible(self):
        r=prove(); self.assertTrue(r.shared_reference_infeasible)
        self.assertEqual(r.latest_prior_reference_age_lower_bound_ms,87000)
        self.assertFalse(r.ready); self.assertFalse(r.publish)
    def test_best_case_prior_already_stale(self):
        starts=[i*3500 for i in range(19)]; last=starts[-1]
        reference=last-95000
        quota([reference]+starts)
        self.assertGreater(last-(reference+8000),MAX_AGE)
        with self.assertRaises(ValueError): quota([reference+1]+starts)
    def test_post_last_cannot_fit(self):
        starts=[i*3500 for i in range(19)]
        for t in (66500,80000,94999):
            with self.assertRaises(ValueError): quota(starts+[t])
        quota(starts+[95000]) # deadline equality is too late for admission
    def test_cannot_generalize_to_changed_conditions(self):
        for kw in ({'reads':18},{'cap':20},{'deadline':95001},{'max_age':87000}):
            self.assertFalse(prove(**kw).shared_reference_infeasible) # inconclusive only
    def test_invalid(self):
        with self.assertRaises(ValueError): prove(reads=True)

if __name__=='__main__': unittest.main()
