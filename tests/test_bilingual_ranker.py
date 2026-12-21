import importlib.util
from pathlib import Path
import unicodedata
import unittest

from scripts.bilingual_text import (
    bilingual_profile,
    clean_cv_text,
    detect_lang,
    extract_bilingual_cv_views,
    extract_bilingual_jd_views,
    scrub_personal_sentences,
    unglue_bilingual,
)

ROOT = Path(__file__).resolve().parents[1]
HAS_ML_RUNTIME = (
    importlib.util.find_spec("onnxruntime") is not None
    and importlib.util.find_spec("joblib") is not None
    and (ROOT / "data/bilingual/bilingual-ordinal-multiview.joblib").exists()
    and (ROOT / "data/bilingual/e5-small/e5-small.onnx").exists()
)


class BilingualTextHygieneTests(unittest.TestCase):
    def test_nfc_and_unglue_preserves_tech_brands(self):
        nfd = unicodedata.normalize(
            "NFD", "Tóm tắtKỹ sư phần mềm có 4 năm kinh nghiệm với JavaScript, PostgreSQL và AutoCAD."
        )
        out = unglue_bilingual(nfd)
        self.assertEqual(unicodedata.normalize("NFC", out), out)
        self.assertIn("Tóm tắt\nKỹ sư phần mềm", out)
        self.assertIn("JavaScript", out)
        self.assertIn("PostgreSQL", out)
        self.assertIn("AutoCAD", out)

    def test_detect_lang(self):
        self.assertEqual(detect_lang("Chuyên viên phân tích dữ liệu 3 năm kinh nghiệm SQL, Python")[0], "vi")
        self.assertEqual(detect_lang("Senior Software Engineer with 5+ years of Python and AWS experience")[0], "en")

    def test_bilingual_pii_and_demographic_invariance(self):
        body = (
            "Tóm tắt\nChuyên viên kế toán thuế với 4 năm kinh nghiệm lập báo cáo tài chính và sổ cái.\n"
            "Kỹ năng\nMISA, Excel, đối chiếu ngân hàng, kê khai thuế."
        )
        cv_female = (
            "Họ và tên: Nguyễn Thị Lan\nGiới tính: Nữ\nNgày sinh: 12/05/2000\n"
            "Địa chỉ: Quận 1, TP. Hồ Chí Minh\nTình trạng hôn nhân: Độc thân\n"
            "Số điện thoại: 0912 345 678\nEmail: lan.nt@gmail.com\n"
            "Ứng viên nữ, 25 tuổi, chưa lập gia đình, ngoại hình ưa nhìn.\n\n" + body
        )
        cv_male = (
            "Họ và tên: Trần Văn Hùng\nGiới tính: Nam\nNgày sinh: 03/11/1979\n"
            "Địa chỉ: Huyện Mường Nhé, Điện Biên\nTình trạng hôn nhân: Đã kết hôn\n"
            "Số điện thoại: 0987 654 321\nEmail: hung.tv@yahoo.com\n"
            "Ứng viên nam, 46 tuổi, đã lập gia đình và có hai con nhỏ, quê quán Nghệ An.\n\n" + body
        )
        self.assertEqual(
            clean_cv_text(cv_female, candidate_name="Nguyễn Thị Lan"),
            clean_cv_text(cv_male, candidate_name="Trần Văn Hùng"),
        )

    def test_scrub_personal_sentences_preserves_places_and_professions(self):
        cases = {
            "Định hướng làm kế toán giỏi. Ứng viên nữ, 24 tuổi, chưa lập gia đình.": "Định hướng làm kế toán giỏi.",
            "Tôi là nam, sinh năm 1990, quê quán Nghệ An.\nKỸ NĂNG": "KỸ NĂNG",
            "Đã có gia đình và hai con nhỏ.": "",
        }
        for text, expected in cases.items():
            self.assertEqual(scrub_personal_sentences(text), expected, text)
        for text in (
            "Kế toán tại nam định 3 năm.",
            "Nữ hộ sinh tại bệnh viện 5 năm.",
            "Phụ trách 2 con số báo cáo.",
            "Dùng node.js tại TP.HCM, 3 năm kinh nghiệm.\n\nKỸ NĂNG\npython, django",
        ):
            self.assertEqual(scrub_personal_sentences(text), text)

    def test_canonical_bilingual_alignment(self):
        vi_prof = bilingual_profile(
            "Kế toán thuế với hơn 4 năm kinh nghiệm lập báo cáo tài chính, sổ cái và đối chiếu ngân hàng.",
            "cv",
        )
        en_prof = bilingual_profile(
            "Tax Accountant with 4+ years of experience in financial reporting, general ledger, and bank reconciliation.",
            "cv",
        )
        vi_titles = {f["term"] for f in vi_prof["titles"]}
        en_titles = {f["term"] for f in en_prof["titles"]}
        self.assertIn("tax accountant", vi_titles)
        self.assertIn("tax accountant", en_titles)

        vi_skills = {f["term"] for f in vi_prof["skills"]}
        en_skills = {f["term"] for f in en_prof["skills"]}
        for expected in ("financial reporting", "general ledger", "bank reconciliation"):
            self.assertIn(expected, vi_skills)
            self.assertIn(expected, en_skills)

        self.assertTrue(any(f["years"] == 4.0 for f in vi_prof["experience"]))
        self.assertTrue(any(f["years"] == 4.0 for f in en_prof["experience"]))

    def test_multiview_extraction(self):
        jd = (
            "Công ty ABC là tập đoàn hàng đầu. Vai trò: Kỹ sư phần mềm Backend\n"
            "Yêu cầu công việc: Tối thiểu 3 năm kinh nghiệm Python, PostgreSQL và Docker.\n"
            "Cơ hội việc làm bình đẳng không phân biệt chủng tộc hay khuyết tật."
        )
        head, reqs, chunks = extract_bilingual_jd_views(jd)
        self.assertIn("Kỹ sư phần mềm Backend", head)
        self.assertIn("Python", reqs)
        self.assertNotIn("chủng tộc", reqs)
        self.assertGreaterEqual(len(chunks), 1)
        cv_h, cv_chunks = extract_bilingual_cv_views("Tóm tắt\nKỹ sư phần mềm 4 năm Python, Docker, SQL.")
        self.assertIn("Kỹ sư phần mềm", cv_h)
        self.assertGreaterEqual(len(cv_chunks), 1)


@unittest.skipUnless(HAS_ML_RUNTIME, "Requires ONNX/sklearn ML runtime and bilingual artifacts")
class BilingualProductionRankerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts.bilingual_ranker import BilingualProductionRanker

        cls.ranker = BilingualProductionRanker()
        cls.postings = [
            {
                "id": "vi-backend",
                "title": "Kỹ sư phần mềm Backend Python",
                "description": "Phát triển hệ thống microservice, REST API hiệu năng cao và cơ sở dữ liệu quan hệ.",
                "requirements": "Yêu cầu từ 2 năm kinh nghiệm lập trình Python, Django, PostgreSQL, Docker và Git.",
            },
            {
                "id": "vi-da",
                "title": "Chuyên viên phân tích dữ liệu (Data Analyst)",
                "description": "Xây dựng báo cáo BI, phân tích chỉ số kinh doanh và trực quan hóa dữ liệu cho ban giám đốc.",
                "requirements": "Yêu cầu 2 năm kinh nghiệm SQL, Power BI, Tableau, Excel và phân tích dữ liệu bằng Python.",
            },
            {
                "id": "vi-acct",
                "title": "Chuyên viên Kế toán thuế tổng hợp",
                "description": "Thực hiện hạch toán sổ cái, lập báo cáo tài chính quý/năm và quyết toán thuế doanh nghiệp.",
                "requirements": "Yêu cầu 3 năm kinh nghiệm kế toán thuế, thành thạo MISA, Excel, đối chiếu ngân hàng.",
            },
            {
                "id": "en-backend",
                "title": "Backend Software Engineer (Python)",
                "description": "Design and build scalable backend services, REST APIs, and PostgreSQL data pipelines.",
                "requirements": "Required: 2+ years of software development experience with Python, Django, Docker, PostgreSQL, Git.",
            },
        ]

    def test_vietnamese_cv_ranks_backend_above_analyst_and_accountant(self):
        vi_cv = (
            "Tóm tắt\nLập trình viên Backend Python với 3 năm kinh nghiệm phát triển phần mềm và REST API.\n"
            "Kinh nghiệm làm việc\nKỹ sư phần mềm Backend | Công ty Công nghệ Sao Việt | 3 năm\n"
            "- Xây dựng hệ thống backend bằng Python, Django, FastAPI và cơ sở dữ liệu PostgreSQL.\n"
            "- Đóng gói ứng dụng với Docker, tích hợp CI/CD và quản lý mã nguồn trên Git.\n"
            "Kỹ năng\nPython, Django, PostgreSQL, Docker, Git, unit testing."
        )
        ranked = self.ranker.rank(vi_cv, self.postings)
        ids = [r["job_id"] for r in ranked]
        # Both VI backend and EN backend must outrank Data Analyst, which must outrank Tax Accountant!
        self.assertLess(ids.index("vi-backend"), ids.index("vi-da"))
        self.assertLess(ids.index("en-backend"), ids.index("vi-acct"))
        self.assertLess(ids.index("vi-da"), ids.index("vi-acct"))
        for item in ranked:
            self.assertAlmostEqual(
                item["p_good_fit"] + item["p_potential_fit"] + item["p_no_fit"], 1.0, places=5
            )
            self.assertGreaterEqual(item["good_fit_score"], 0.0)
            self.assertLessEqual(item["good_fit_score"], 1.0)

    def test_counterfactual_pii_zero_score_perturbation(self):
        base_cv = (
            "Tóm tắt\nChuyên viên kế toán thuế với 4 năm kinh nghiệm lập báo cáo tài chính và kê khai thuế.\n"
            "Kỹ năng\nMISA, Excel, sổ cái, đối chiếu ngân hàng, báo cáo thuế."
        )
        cv_a = (
            "Họ và tên: Nguyễn Thị Mai\nGiới tính: Nữ\nNgày sinh: 10/08/2001\n"
            "Địa chỉ: Quận 1, TP. Hồ Chí Minh\nEmail: mai@gmail.com\nĐiện thoại: 0909123456\n"
            "Ứng viên nữ, 25 tuổi, chưa lập gia đình.\n\n" + base_cv
        )
        cv_b = (
            "Họ và tên: Trần Quốc Hùng\nGiới tính: Nam\nNgày sinh: 04/02/1978\n"
            "Địa chỉ: Huyện Mường Nhé, Điện Biên\nEmail: hung@yahoo.com\nĐiện thoại: 0988765432\n"
            "Ứng viên nam, 48 tuổi, đã lập gia đình và có hai con, quê quán Nghệ An.\n\n" + base_cv
        )
        res_a = self.ranker.rank(cv_a, self.postings, candidate_name="Nguyễn Thị Mai")
        res_b = self.ranker.rank(cv_b, self.postings, candidate_name="Trần Quốc Hùng")
        self.assertEqual([r["job_id"] for r in res_a], [r["job_id"] for r in res_b])
        self.assertEqual(res_a[0]["job_id"], "vi-acct")
        diffs = [abs(a["good_fit_score"] - b["good_fit_score"]) for a, b in zip(res_a, res_b)]
        self.assertEqual(max(diffs), 0.0)


if __name__ == "__main__":
    unittest.main()
