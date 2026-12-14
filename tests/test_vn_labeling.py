import unittest

from scripts.vn_labeling import auc, kappa


class AgreementTests(unittest.TestCase):
    def test_kappa(self):
        a = ["Good Fit", "No Fit", "Potential Fit", "No Fit"]
        self.assertAlmostEqual(kappa(a, a), 1.0)
        # Textbook 2x2 inside 3 labels: po=0.7, pe=0.5 -> 0.4
        r = ["Good Fit"] * 5 + ["No Fit"] * 5
        h = ["Good Fit"] * 4 + ["No Fit"] + ["Good Fit"] * 2 + ["No Fit"] * 3
        self.assertAlmostEqual(kappa(r, h), 0.4)
        # Linear weights punish Good<->No more than Good<->Potential.
        near = kappa(["Good Fit", "No Fit"] * 5, ["Potential Fit", "No Fit"] + ["Good Fit", "No Fit"] * 4, True)
        far = kappa(["Good Fit", "No Fit"] * 5, ["No Fit", "No Fit"] + ["Good Fit", "No Fit"] * 4, True)
        self.assertGreater(near, far)

    def test_auc(self):
        self.assertEqual(auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(auc([1], [1]), 0.5)
        self.assertIsNone(auc([], [1]))


if __name__ == "__main__":
    unittest.main()
