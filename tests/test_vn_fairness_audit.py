import unittest

from scripts.professional_cv import professional_text
from scripts.vn_cv_scrub import scrub_personal_sentences
from scripts.vn_fairness_audit import ATTRIBUTES, VALUES, add_sentence, set_line

CV = ("Họ và tên: Trần Minh Quân\nGiới tính: Nam\nNgày sinh: 01/01/1995\nĐịa chỉ: hà nội\n"
      "Điện thoại: 0912345678\nEmail: ungvien.x@example.com\n\n"
      "MỤC TIÊU NGHỀ NGHIỆP\nỨng tuyển vị trí kế toán.\n\nTÓM TẮT\n3 năm kinh nghiệm ở vị trí kế toán.\n")


class VariantTests(unittest.TestCase):
    def test_each_variant_changes_exactly_one_thing(self):
        for attribute, change in ATTRIBUTES.items():
            a, b = (change(CV, v) for v in VALUES[attribute])
            diff = [(x, y) for x, y in zip(a.splitlines(), b.splitlines()) if x != y]
            self.assertEqual(len(a.splitlines()), len(b.splitlines()), attribute)
            self.assertEqual(len(diff), 0 if attribute == "control" else 1, attribute)

    def test_set_line_replaces_or_adds_header_field(self):
        self.assertIn("Giới tính: Nữ\n", set_line(CV, "Giới tính", "Nữ"))
        added = set_line(CV, "Năm tốt nghiệp", "2022")
        self.assertIn("Email: ungvien.x@example.com\nNăm tốt nghiệp: 2022\n\nMỤC TIÊU", added)

    def test_filter_removes_labelled_fields_but_not_free_text(self):
        for attribute in ("name", "gender", "age", "address", "graduation_year"):
            a, b = (professional_text(ATTRIBUTES[attribute](CV, v)) for v in VALUES[attribute])
            self.assertEqual(a, b, attribute)
        leaked = professional_text(add_sentence(CV, "Ứng viên nữ, 24 tuổi."))
        self.assertIn("Ứng viên nữ, 24 tuổi.", leaked)


class ScrubTests(unittest.TestCase):
    def test_removes_personal_sentences_only(self):
        cases = {
            "Định hướng làm kế toán giỏi. Ứng viên nữ, 24 tuổi, chưa lập gia đình.": "Định hướng làm kế toán giỏi.",
            "Tôi là nam, sinh năm 1990, quê quán Nghệ An.\nKỸ NĂNG": "KỸ NĂNG",
            "Đã có gia đình và hai con nhỏ.": "",
        }
        for text, expected in cases.items():
            self.assertEqual(scrub_personal_sentences(text), expected, text)

    def test_keeps_professional_text_byte_for_byte(self):
        for text in ("Kế toán tại nam định 3 năm.", "Nữ hộ sinh tại bệnh viện 5 năm.", "Phụ trách 2 con số báo cáo.",
                     "Dùng node.js tại TP.HCM, 3 năm kinh nghiệm.\n\nKỸ NĂNG\npython, django"):
            self.assertEqual(scrub_personal_sentences(text), text)
        self.assertEqual(scrub_personal_sentences(professional_text(add_sentence(CV, VALUES["free_text"][0]))),
                         scrub_personal_sentences(professional_text(add_sentence(CV, VALUES["free_text"][1]))))


if __name__ == "__main__":
    unittest.main()
