import math
import unittest

from scripts.vn_matching_eval import BM25, cv_fields, evaluate, jd_fields, syllables


def row(cv, job, label, score, candidate="random"):
    return {"cv_id": cv, "job_id": job, "label": label, "s": score, "candidate": candidate}


class MetricTests(unittest.TestCase):
    def test_perfect_and_reversed_ranking(self):
        labels = ["Good Fit", "Potential Fit", "No Fit", "No Fit", "No Fit", "No Fit"]
        perfect = [row("a", f"j{i}", lab, -i) for i, lab in enumerate(labels)]
        result = evaluate(perfect, lambda r: r["s"])
        self.assertEqual((result["ndcg@5"], result["recall@5"], result["mrr"]), (1.0, 1.0, 1.0))
        reversed_ = [row("a", f"j{i}", lab, i, "hard_lexical" if lab == "No Fit" else "same_role")
                     for i, lab in enumerate(labels)]
        result = evaluate(reversed_, lambda r: r["s"])
        self.assertEqual(result["recall@5"], 0.0)
        self.assertAlmostEqual(result["mrr"], 1 / 6, places=4)
        self.assertEqual(result["hard_neg@5"], 0.8)
        # Potential Fit at rank 5 (gain 1) against ideal [2, 1, 0, 0, 0].
        self.assertAlmostEqual(result["ndcg@5"], (1 / math.log2(6)) / (2 + 1 / math.log2(3)), places=4)

    def test_cv_without_good_fit_is_not_evaluated(self):
        rows = [row("a", f"j{i}", "Good Fit" if i == 0 else "No Fit", -i) for i in range(6)]
        rows += [row("b", f"k{i}", "No Fit", -i) for i in range(6)]
        self.assertEqual(evaluate(rows, lambda r: r["s"])["cvs"], 1)


class TextTests(unittest.TestCase):
    def test_bm25_prefers_matching_document(self):
        bm25 = BM25([syllables("lập trình python"), syllables("kế toán thuế"), syllables("kế toán kho")])
        query = syllables("python django")
        self.assertGreater(bm25.score(query, syllables("lập trình python")), bm25.score(query, syllables("kế toán")))

    def test_field_extraction(self):
        cv = cv_fields("MỤC TIÊU NGHỀ NGHIỆP\nx\n\nTÓM TẮT\n2 năm 6 tháng kinh nghiệm ở vị trí trưởng nhóm kế toán."
                       "\n\nKỸ NĂNG\nmisa, kế toán thuế\n")
        self.assertEqual((cv["title"], cv["years"], cv["level"], cv["skills"]),
                         ("trưởng nhóm kế toán", 2.5, 2, ["misa", "kế toán thuế"]))
        fresh = cv_fields("MỤC TIÊU\nx\n\nTÓM TẮT\nSinh viên mới tốt nghiệp, định hướng làm kế toán.\n")
        self.assertEqual((fresh["years"], fresh["level"]), (0.0, 0))
        jd = jd_fields("Vị trí: backend developer\nCấp bậc: nhân viên / chuyên viên\n"
                       "Kinh nghiệm: 1 - 2 năm kinh nghiệm\nKỹ năng: python, django")
        self.assertEqual((jd["title"], jd["years"], jd["level"], jd["skills"]),
                         ("backend developer", 1.0, 1, ["python", "django"]))
        self.assertEqual(jd_fields("Vị trí: x\nKinh nghiệm: tối đa 3 năm kinh nghiệm")["years"], 0.0)


if __name__ == "__main__":
    unittest.main()
