import unittest
from pathlib import Path

from pypdf import PdfReader

from scripts.matching_features import compare, profile, values
from scripts.professional_cv import professional_text


class MatchingFeatureTests(unittest.TestCase):
    def test_heldout_pdf_role_tenures(self):
        path = Path(__file__).resolve().parents[1] / "frontend/public/demos/heldout-software-development-7aced869.pdf"
        cv = profile(professional_text("\n".join(p.extract_text() for p in PdfReader(path).pages)), "cv")
        self.assertEqual([(f["role"], f["years"]) for f in cv["experience"]], [
            ("application software delivery advisor", 2), ("applications development consultant", 5),
            ("application software developer", 6),
        ])
        jd = profile("Required: 4 years as a software engineer.", "jd")
        self.assertEqual(compare(cv, jd)["min_stated_years_difference"], 2)

    def test_role_headers_respect_context_and_qualifiers(self):
        text = ("Work history\r\n  Payroll Advisor | at least 2 years\r\nData Analyst - 3 to 4 years\r\n"
                "Reports to payroll advisor | 10 years\r\nEducation\r\nData Analyst | 4 years")
        facts = profile(text, "cv")["experience"]
        self.assertEqual([(f["role"], f["years"], f["upper"], f["minimum"]) for f in facts],
                         [("payroll advisor", 2, None, True), ("data analyst", 3, 4, False)])
        self.assertEqual(profile("Professional experience\nPayroll Advisor | 5 years", "jd")["experience"], [])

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

    def test_jd_field_and_glued_requirements_preserve_scope_and_offsets(self):
        jd = ("Years of experience: 15+ years.Bachelors degree (STEM).12+ years of experience in "
              "architecture, software design and cloud technologies. A related field.5+ years of "
              "technical resource supervision or management experience.10+ years of hands-on professional coding experience.")
        facts = profile(jd, "jd")["experience"]
        self.assertEqual([(f["scope"], f["years"], f["minimum"]) for f in facts], [
            ("_overall", 15, True), ("architecture, software design and cloud technologies", 12, True),
            ("technical resource supervision or management", 5, True), ("coding", 10, True),
        ])
        for f in facts:
            start, end = f["span"]
            self.assertEqual(jd[start:end], f'{int(f["years"])}+ years')
        self.assertEqual(profile("Years of experience: 3 years in accounting.", "jd")["experience"][0]["scope"], "accounting")

    def test_jd_qualifiers_decimals_and_grouped_skills(self):
        facts = profile("A related field.2.5 to 4 years of coding experience preferred. "
                        "Preferred: 3+ years of technical resource supervision or management experience.", "jd")["experience"]
        self.assertEqual([(f["years"], f["upper"], f["status"]) for f in facts],
                         [(2.5, 4, "preferred"), (3, None, "preferred")])
        self.assertFalse(profile("5 years of coding experience is not needed. "
                                 "Our company has 20 years of cloud technologies experience.", "jd")["experience"])
        cv = profile("6 years with SQL.", "cv")
        jd = profile("3 years of experience with SQL and Python.", "jd")
        self.assertEqual([f["scope"] for f in jd["experience"]], ["sql and python"])
        self.assertIsNone(compare(cv, jd)["min_stated_years_difference"])
