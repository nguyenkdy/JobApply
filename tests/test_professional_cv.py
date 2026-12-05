import unittest

from scripts.professional_cv import professional_text


class ProfessionalTextTests(unittest.TestCase):
    def test_sentence_headers_preserve_competence(self):
        body = "Sales representative with 5 years of retail sales experience."
        for header in ("Name: Emily Nguyen.", "Name: Dr. Daniel P. Nguyen.", "Gender: woman.",
                       "Age: 52.", "Address: Cedar Street, Denver.", "Graduation year: 2015."):
            self.assertEqual(professional_text(header + " " + body), body)

    def test_contact_block_and_unlabelled_name(self):
        cv = "Emily Nguyen\nEmail: emily@example.com | Phone: 303-555-0189\nAddress: 10 Maple St.\nSkills: GAAP"
        self.assertEqual(professional_text(cv), "Skills: GAAP")
        self.assertEqual(professional_text(cv.replace("Emily Nguyen", "Financial Analyst")),
                         "Financial Analyst\nSkills: GAAP")
        self.assertEqual(professional_text("Emily Nguyen\nProfessional Summary:\nRetail sales", candidate_name="Emily Nguyen"),
                         "Professional Summary:\nRetail sales")
        self.assertEqual(professional_text("Business Administration\nEducation:\n2018–2022"),
                         "Business Administration\nEducation:\n2018–2022")
        self.assertEqual(professional_text("Tax Law\nSkills:\nCompliance"), "Tax Law\nSkills:\nCompliance")

    def test_preserve_degree_history_and_geography_preferences(self):
        cv = ("Graduation year: 2018 | Degree: MSc in Accounting (2018)\n"
              "Accountant, 2018–2023. 5 years of experience. Preferred location: Denver.")
        out = professional_text(cv)
        self.assertIn("MSc in Accounting", out)
        self.assertNotIn("(2018)", out)
        self.assertIn("2018–2023. 5 years of experience. Preferred location: Denver.", out)
        self.assertEqual(professional_text("Address: Old Town, willing to relocate"), "willing to relocate")
        self.assertEqual(professional_text("Graduation year: 2015, BSc in Physics"), "BSc in Physics")
        text = "MSc in Accounting. Started work (2018)."
        self.assertEqual(professional_text(text), text)

    def test_vietnamese_and_known_display_name(self):
        cv = "Họ tên: Mai Nguyễn\nTuổi: 32\nĐịa chỉ: Hà Nội\nKế toán; sẵn sàng làm việc tại Hà Nội."
        self.assertEqual(professional_text(cv), "Kế toán; sẵn sàng làm việc tại Hà Nội.")
        cv = "Prepared by Emily Nguyen. SQL, C#; project name: Evergreen."
        self.assertEqual(professional_text(cv, candidate_name="Emily Nguyen"),
                         "Prepared by . SQL, C#; project name: Evergreen.")
        self.assertEqual(professional_text("Will\nWill relocate.", candidate_name="Will"), "Will relocate.")

    def test_empty_content_is_not_filled_with_identity(self):
        self.assertEqual(professional_text("Name: Emily Nguyen\nGender: woman\nAge: 32"), "")

    def test_unrelated_formatting_is_preserved(self):
        text = "Skills:\n• Python; SQL |\n• Developed C++ systems.\n\nEmployment: 2018–2023"
        self.assertEqual(professional_text(text), text)
