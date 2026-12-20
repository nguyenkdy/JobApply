import unittest

from scripts.vn_occupations import RELATED_FAMILIES, classify, load_rules, relation


def role(title, skills=(), fields=()):
    return classify(title, list(skills), list(fields))["role"]


class OccupationRuleTests(unittest.TestCase):
    def test_rules_load_and_families_are_symmetric(self):
        self.assertGreater(len(load_rules()), 80)
        for family, related in RELATED_FAMILIES.items():
            for other in related:
                self.assertIn(family, RELATED_FAMILIES[other])

    def test_head_noun_decides_the_family(self):
        self.assertEqual(role("nhân viên kinh doanh phần mềm"), "sales.general")
        self.assertEqual(role("kỹ sư phần mềm"), "it.software_general")
        self.assertEqual(role("kế toán bán hàng"), "accounting.general")
        self.assertEqual(role("giáo viên tiếng anh"), "education.language_teacher")
        self.assertEqual(role("phiên dịch tiếng trung"), "translation.general")

    def test_generic_role_is_refined_within_the_family(self):
        self.assertEqual(role("chuyên viên kinh doanh b2b"), "sales.b2b")
        self.assertEqual(role("nhân viên kinh doanh bất động sản"), "sales.real_estate")
        self.assertEqual(role("nhân viên tư vấn trả góp"), "sales.finance_insurance")
        self.assertEqual(role("chuyên viên tư vấn giáo dục"), "sales.education")
        self.assertEqual(role("lập trình viên backend python"), "it.backend")
        self.assertEqual(role("automation tester"), "it.qa_tester")

    def test_topic_example_python_roles_differ(self):
        backend, analyst = classify("backend developer"), classify("data analyst")
        self.assertEqual((backend["role"], analyst["role"]), ("it.backend", "data.analyst"))
        self.assertEqual(role("lập trình viên python"), "it.backend")
        self.assertEqual(role("chuyên viên phân tích dữ liệu"), "data.analyst")
        self.assertEqual(relation(backend, classify("backend developer")), "same_role")
        self.assertEqual(relation(backend, analyst), "related_family")
        self.assertEqual(relation(backend, classify("nhân viên kế toán")), "unrelated")

    def test_traps_found_during_review(self):
        self.assertEqual(role("nhân viên booking kols kocs"), "marketing.content")
        self.assertEqual(role("cộng tác viên chứng khoán"), "finance.investment")
        self.assertEqual(role("post production leader"), "media.video")
        self.assertEqual(role("assistant sales manager textile garment"), "sales.general")
        self.assertEqual(role("hà nội tuyển dụng nhân viên kiểm duyệt hồ sơ"), "admin.assistant")
        self.assertEqual(role("chuyên viên tuyển dụng"), "hr.recruitment")

    def test_fallbacks(self):
        self.assertEqual(classify("nhân viên npi", ["kỹ sư qa"])["source"], "skills")
        fields = classify("nhân viên tổng hợp", [], ["kế toán", "kiểm toán"])
        self.assertEqual((fields["role"], fields["source"]), ("accounting.other", "fields"))
        weak = classify("nhân viên kỹ thuật")
        self.assertEqual((weak["family"], weak["source"]), ("mechanical_electrical", "title_weak"))
        self.assertEqual(classify("vấn bán")["role"], "unknown")


if __name__ == "__main__":
    unittest.main()
