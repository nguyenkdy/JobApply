import unittest

from scripts.matching_features import compare, profile, values


class MatchingFeatureTests(unittest.TestCase):
    def test_english_terms_and_explicit_durations(self):
        cv = profile("Data analyst. Four years of experience in data analysis. "
                     "At least 2.5 years with SQL. 2 to 3 years with Power BI. "
                     "Reports to the accounting manager. No Java experience.", "cv")
        self.assertEqual(values(cv["titles"]), {"data analyst"})
        self.assertEqual(values(cv["skills"]), {"data analysis", "sql", "power bi"})
        self.assertEqual([(f["scope"], f["years"], f["upper"], f["minimum"]) for f in cv["experience"]],
                         [("data analysis", 4, None, False), ("sql", 2.5, None, True), ("power bi", 2, 3, False)])
        other = profile("Staff accountant. Bank reconciliation. Electrical engineer. Electrical design. "
                        "2 years with SQL and Python. Our company has 8 years of electrical design experience.", "cv")
        self.assertEqual(values(other["titles"]), {"staff accountant", "electrical engineer"})
        self.assertTrue({"bank reconciliation", "electrical design"} <= values(other["skills"]))
        self.assertFalse(other["experience"])

    def test_aliases_and_boundaries_across_industries(self):
        text = "QuickBooks, bank reconciliations, JavaScript, C++, PLC and point-of-sale. I excel at teamwork."
        found = values(profile(text, "cv")["skills"])
        self.assertEqual(found, {"quickbooks", "bank reconciliation", "javascript", "c++", "plc", "point of sale"})

    def test_titles_remain_distinct_from_references_and_certificates(self):
        result = profile("Electrical engineer. Reports to the accounting manager. Certified Public Accountant.", "cv")
        self.assertEqual(values(result["titles"]), {"electrical engineer"})
        self.assertIn("cpa", values(result["skills"]))
        self.assertIsNone(compare(result, profile("No target role listed.", "jd"))["title_mention_coverage"])

    def test_requirements_preferences_and_alternatives(self):
        result = profile("Required: GAAP and Excel; CPA preferred. Must have Python or Java. No QuickBooks required.", "jd")
        self.assertEqual(values(result["skills"], "required"), {"gaap", "microsoft excel"})
        self.assertEqual(values(result["skills"], "preferred"), {"cpa"})
        self.assertEqual(values(result["skills"], "mentioned"), {"python", "java"})

    def test_scoped_years(self):
        cv = profile("Three years of JavaScript experience. 8 years of accounting experience.", "cv")
        jd = profile("2-4 years of JS experience. 15 years of accounting experience preferred.", "jd")
        self.assertEqual(compare(cv, jd)["min_stated_years_difference"], 1)
        for requirement in ("5 years of electrical engineering experience.", "5 years of experience.",
                            "5 years of Python or JavaScript experience."):
            self.assertIsNone(compare(cv, profile(requirement, "jd"))["min_stated_years_difference"])

    def test_ambiguous_durations_are_not_combined(self):
        cv = profile("2 years of bookkeeping experience. 4 years of bookkeeping experience.", "cv")
        self.assertIsNone(compare(cv, profile("3 years of bookkeeping experience.", "jd"))["min_stated_years_difference"])
        for text in ("Our firm has 20 years of accounting experience.", "4 years of electrical engineering education.",
                     "Age 35 years. 2-year contract."):
            self.assertFalse(profile(text, "jd")["experience"])
