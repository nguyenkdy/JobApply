import random
import unittest

from scripts.professional_cv import professional_text
from scripts.vn_occupations import classify
from scripts.vn_pairs_build import RoleStats, label_pair, make_cv, plain_title, split_of, years_phrase


def cv(role, family, level=1, years=2.0, **extra):
    return {"role": role, "family": family, "level": level, "years": years, **extra}


def jd(title, level_min=1, level_max=1, exp_min=None):
    occ = classify(title)
    return {"role": occ["role"], "family": occ["family"], "level_min": level_min, "level_max": level_max,
            "exp_min": exp_min, "exp_status": "required" if exp_min else "none"}


class LabelRuleTests(unittest.TestCase):
    def test_topic_example_python_django_two_years(self):
        candidate = cv("it.backend", "it_software", level=1, years=2)
        backend_junior = jd("lập trình viên python django", level_min=1, exp_min=1)
        data_analyst = jd("chuyên viên phân tích dữ liệu", level_min=1, exp_min=1)
        accountant = jd("nhân viên kế toán", level_min=1, exp_min=1)
        self.assertEqual(label_pair(candidate, backend_junior)["label"], "Good Fit")
        self.assertEqual(label_pair(candidate, data_analyst)["label"], "Potential Fit")
        self.assertEqual(label_pair(candidate, accountant)["label"], "No Fit")

    def test_experience_and_level_gaps(self):
        candidate = cv("it.backend", "it_software", level=1, years=2)
        self.assertEqual(label_pair(candidate, jd("backend developer", exp_min=3))["label"], "Potential Fit")
        self.assertEqual(label_pair(candidate, jd("backend developer", exp_min=5))["label"], "No Fit")
        self.assertEqual(label_pair(candidate, jd("backend developer", 3, 3, exp_min=1))["label"], "No Fit")
        manager = cv("it.backend", "it_software", level=3, years=8)
        self.assertEqual(label_pair(manager, jd("backend developer", 1, 1, exp_min=1))["label"], "Potential Fit")
        self.assertEqual(label_pair(manager, jd("backend developer", 1, 2, exp_min=1))["label"], "Good Fit")

    def test_career_changer_keeps_previous_role(self):
        changer = cv("sales.general", "sales", years=3, prev_role="accounting.general", prev_family="accounting",
                     prev_years=2)
        self.assertEqual(label_pair(changer, jd("nhân viên kế toán", exp_min=2))["label"], "Potential Fit")
        self.assertEqual(label_pair(changer, jd("nhân viên kế toán", exp_min=3))["label"], "No Fit")


class GenerationTests(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(years_phrase(4.5), "4 năm 6 tháng")
        self.assertEqual(years_phrase(0.5), "6 tháng")
        self.assertEqual(years_phrase(3), "3 năm")
        self.assertEqual(plain_title("junior senior backend nodejs developer"), "backend nodejs developer")
        self.assertEqual(plain_title("nhân viên hành chính"), "nhân viên hành chính")
        self.assertEqual(plain_title("trưởng phòng"), "trưởng phòng")
        self.assertEqual(split_of("abc"), split_of("abc"))

    def test_cv_text_has_no_personal_fields_and_filter_agrees(self):
        train = [{"job_id": str(i), "title": "backend developer", "role": "it.backend", "family": "it_software",
                  "level_min": 1, "skills": ["python", "django", "postgresql"]} for i in range(5)]
        train += [{"job_id": f"k{i}", "title": "nhân viên kế toán", "role": "accounting.general",
                   "family": "accounting", "level_min": 1, "skills": ["misa", "kế toán thuế"]} for i in range(30)]
        generated = make_cv("t-1", "it.backend", "test", RoleStats(train), ["hà nội"], random.Random(1))
        personal = generated["personal"]
        for value in (personal["name"], personal["gender"], str(personal["birth_year"]), "@example.com"):
            self.assertNotIn(value, generated["cv_text"])
            self.assertIn(value, generated["cv_text_full"])
        self.assertEqual(professional_text(generated["cv_text_full"]).strip(), generated["cv_text"])
        self.assertTrue({"python", "django", "postgresql"} & set(generated["skills"]))
        self.assertNotIn("misa", generated["skills"][:3])  # role skills come first; off-role noise only after


if __name__ == "__main__":
    unittest.main()
