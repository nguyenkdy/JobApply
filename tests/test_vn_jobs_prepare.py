import unittest

from scripts.vn_jobs_prepare import (
    clean_title, compose_jd_text, demographic_flags, normalize, parse_city, parse_experience, parse_level,
    parse_salary, scrub_demographics, split_terms,
)


class ExperienceTests(unittest.TestCase):
    def check(self, raw, low, high, status):
        exp = parse_experience(raw)
        self.assertEqual((exp["min"], exp["max"], exp["status"]), (low, high, status), raw)

    def test_common_forms(self):
        self.check("1 - 2 năm", 1, 2, "required")
        self.check("trên 02 năm", 2, None, "required")
        self.check("dưới 1 năm", 0, 1, "required")
        self.check("lên đến 3 năm", 0, 3, "required")
        self.check("trên 0.5 năm", 0.5, None, "required")
        self.check("2 năm", 2, None, "required")
        self.check("không yêu cầu", 0, None, "none")
        self.check("chưa có kinh nghiệm", 0, None, "none")
        self.check("0 - 0 năm", 0, 0, "none")

    def test_broken_values_are_invalid_not_guessed(self):
        self.check("6 - 1 năm", None, None, "invalid")  # min > max
        self.check("27 - 35 năm", None, None, "invalid")  # looks like an age range
        self.check("error", None, None, "missing")

    def test_trailing_text_and_carriage_return(self):
        exp = parse_experience("trên 2 năm\r\n- nhanh nhẹn.\n- độ tuổi: 25-35 tuổi.")
        self.assertEqual((exp["min"], exp["status"]), (2, "required"))
        self.assertIn("nhanh nhẹn", exp["note"])


class DemographicTests(unittest.TestCase):
    def test_detects_requirements(self):
        self.assertEqual(demographic_flags("độ tuổi: 25-35 tuổi"), ["age"])
        self.assertEqual(demographic_flags("nhân viên kho ưu tiên nam"), ["gender"])
        self.assertEqual(demographic_flags("nữ nhân viên cskh"), ["gender"])
        self.assertEqual(demographic_flags("nhân viên kinh doanh nam hoặc nữ"), ["gender"])
        self.assertIn("appearance", demographic_flags("giới tính: nữ, có ngoại hình"))

    def test_places_and_professions_are_not_gender(self):
        for text in ("nhân viên kinh doanh nam định", "kế toán tại nam từ liêm", "giám sát bán hàng miền nam",
                     "nữ hộ sinh", "công ty việt nam", "trưởng phòng kinh doanh khu vực nam bộ",
                     "kế toán 5 năm kinh nghiệm"):
            self.assertEqual(demographic_flags(text), [], text)

    def test_scrub_keeps_the_job(self):
        self.assertEqual(scrub_demographics("nữ nhân viên cskh"), "nhân viên cskh")
        self.assertEqual(scrub_demographics("nhân viên kho ưu tiên nam"), "nhân viên kho")
        self.assertEqual(scrub_demographics("nhân viên kinh doanh nam hoặc nữ"), "nhân viên kinh doanh")
        self.assertEqual(scrub_demographics("nữ hộ sinh"), "nữ hộ sinh")
        self.assertEqual(scrub_demographics("nhân viên thiết kế ưu tiên tuyển nữ"), "nhân viên thiết kế")


class FieldTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(parse_level("nhân viên, chuyên viên")["level_min"], 1)
        level = parse_level("trưởng nhóm, trưởng phòng")
        self.assertEqual((level["level_min"], level["level_max"]), (2, 3))
        self.assertEqual(parse_level("mới tốt nghiệp, thực tập sinh")["level"], "intern_fresher")
        self.assertEqual(parse_level("giám đốc và cấp cao hơn")["level_min"], 4)
        self.assertEqual(parse_level("quản lý")["level_min"], 3)
        self.assertIsNone(parse_level("chưa cập nhật")["level_min"])

    def test_cities(self):
        self.assertEqual(parse_city("hà hội")["province"], "hà nội")
        self.assertEqual(parse_city("ho chi minh city")["province"], "hồ chí minh")
        self.assertEqual(parse_city("q bình thạnh")["province"], "hồ chí minh")
        self.assertEqual(parse_city("quận 7")["province"], "hồ chí minh")
        self.assertEqual(parse_city("biên hòa")["province"], "đồng nai")
        self.assertEqual(parse_city("bà rịa  vũng tàu")["region"], "south")
        self.assertEqual(parse_city("nam định")["province"], "nam định")
        self.assertEqual(parse_city("toàn quốc")["location_kind"], "nationwide")
        self.assertEqual(parse_city("nhật bản")["location_kind"], "abroad")

    def test_terms(self):
        self.assertEqual(split_terms("qc), quản lý chất lượng (qa, sản xuất"),
                         ["quản lý chất lượng (qa/qc)", "sản xuất"])
        self.assertEqual(split_terms(", bán hàng - kinh doanh, kinh doanh", split_dash=True),
                         ["bán hàng", "kinh doanh"])
        self.assertEqual(split_terms("bán hàng qua điện thoại (telesale), tư vấn"),
                         ["bán hàng qua điện thoại (telesale)", "tư vấn"])

    def test_titles(self):
        self.assertEqual(clean_title("chuyên viên tư vấn giáo dục thu nhập từ 13 triệu tháng phỏng vấn đi làm ngay"),
                         "chuyên viên tư vấn giáo dục")
        self.assertEqual(clean_title("tuyển gấp thực tập sinh chia số"), "thực tập sinh chia số")
        self.assertEqual(clean_title("phó phòng quản lý chất lượng lcb 20 25tr tháng"),
                         "phó phòng quản lý chất lượng")
        self.assertEqual(clean_title("phú thọ nhân viên tư vấn trả góp"), "nhân viên tư vấn trả góp")
        self.assertEqual(clean_title("bắc ninh lào cai thanh hóa chuyên viên quản lý khách hàng ưu tiên"),
                         "chuyên viên quản lý khách hàng ưu tiên")
        self.assertEqual(clean_title("nam nhân viên kinh doanh làm việc tại quận gò vấp"), "nhân viên kinh doanh")
        self.assertEqual(clean_title("lập trình viên python"), "lập trình viên python")

    def test_salary(self):
        self.assertEqual(parse_salary({"salary_min": "800", "salary_max": "1500", "unit": "usd"}),
                         {"salary_min_m_vnd": 20.0, "salary_max_m_vnd": 37.5})
        self.assertEqual(parse_salary({"salary_min": "10.0", "salary_max": "0.0", "unit": "vnd"}),
                         {"salary_min_m_vnd": 10.0, "salary_max_m_vnd": None})


class JdTextTests(unittest.TestCase):
    def test_matching_text_has_no_location_salary_or_demographics(self):
        job = normalize({
            "job_title": "Nữ nhân viên kinh doanh tại Hà Nội thu nhập 15 triệu",
            "job_type": "full-time", "position_level": "nhân viên", "city": "hà nội",
            "experience": "1 - 2 năm\n- độ tuổi: 22-30 tuổi\n- giao tiếp tốt",
            "skills": "tư vấn bán hàng, nhân viên kinh doanh ưu tiên nữ", "job_fields": "bán hàng - kinh doanh",
            "salary": "15 triệu", "salary_min": "15", "salary_max": "15", "unit": "vnd",
        })
        self.assertEqual(job["demographic_flags"], ["age", "gender"])
        self.assertEqual(job["province"], "hà nội")
        text = job["jd_text"]
        for leaked in ("nữ", "tuổi", "hà nội", "15"):
            self.assertNotIn(leaked, text)
        self.assertIn("Vị trí: nhân viên kinh doanh", text)
        self.assertIn("Kinh nghiệm: 1 - 2 năm kinh nghiệm", text)
        self.assertIn("giao tiếp tốt", text)
        self.assertEqual(text, compose_jd_text(job))


if __name__ == "__main__":
    unittest.main()
