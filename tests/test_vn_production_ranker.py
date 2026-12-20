import math
import unittest

from scripts.vn_matching_eval import BM25, vi_words
from scripts.vn_production_ranker import bm25_score, bm25_stats, posting_jd_text, tfidf_vector
from scripts.vn_publish_jobs import posting, web_level

JOB = {"job_id": "x", "title": "lập trình viên backend python", "level_min": 1, "experience": {"min": 2},
       "province": "hồ chí minh", "salary_raw": "15 tr - 25 tr vnd",
       "jd_text": "Vị trí: lập trình viên backend python\nCấp bậc: nhân viên / chuyên viên\n"
                  "Kinh nghiệm: từ 2 năm kinh nghiệm\nKỹ năng: python, django\nLĩnh vực: công nghệ thông tin"}


class PostingTests(unittest.TestCase):
    def test_round_trip_to_training_text(self):
        post = posting(JOB)
        self.assertEqual(post["title"], "Lập trình viên backend python")
        self.assertEqual((post["location"], post["level"]), ("Hồ Chí Minh", "Middle"))
        self.assertNotIn("Vị trí", post["description"] + post["requirements"])
        self.assertEqual(posting_jd_text(post), JOB["jd_text"])

    def test_english_posting_is_skipped(self):
        self.assertIsNone(posting_jd_text({"title": "Accountant", "description": "Month-end closing and VAT.",
                                           "requirements": "3 years accounting experience."}))

    def test_web_level(self):
        for tier, years, level in ((0, 0, "Intern"), (1, 0, "Junior"), (1, 3, "Middle"), (1, 6, "Senior"),
                                   (3, 5, "Lead")):
            self.assertEqual(web_level({"level_min": tier, "experience": {"min": years}}), level)


class FrozenStatisticsTests(unittest.TestCase):
    DOCS = [["kế", "toán", "thuế"], ["lập", "trình", "python"], ["kế", "toán", "tổng", "hợp", "kế"]]

    def test_bm25_matches_eval_implementation(self):
        stats, reference = bm25_stats(self.DOCS), BM25(self.DOCS)
        for doc in self.DOCS:
            self.assertAlmostEqual(bm25_score(stats, ["kế", "toán", "python"], doc),
                                   reference.score(["kế", "toán", "python"], doc))

    def test_tfidf_matches_sklearn(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        docs = ["kế toán thuế", "lập trình python", "kế toán tổng hợp kế toán", "kế toán python"]
        vectorizer = TfidfVectorizer(analyzer=vi_words, sublinear_tf=True).fit(docs)
        stats = {"vocabulary": vectorizer.vocabulary_, "idf": vectorizer.idf_.tolist()}
        a, b = "kế toán tổng hợp, python", "kế toán thuế"
        expected = float(vectorizer.transform([a]).multiply(vectorizer.transform([b])).sum())
        va, vb = tfidf_vector(stats, a), tfidf_vector(stats, b)
        self.assertTrue(math.isclose(sum(w * vb.get(t, 0) for t, w in va.items()), expected, rel_tol=1e-9))


if __name__ == "__main__":
    unittest.main()
