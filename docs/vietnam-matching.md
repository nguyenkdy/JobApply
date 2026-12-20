# Nhật ký matching CV → việc làm tiếng Việt

Pipeline tiếng Việt theo `de_tai_thuc_hien.md`, dùng dataset Kaggle [Vietnam Jobs](https://www.kaggle.com/datasets/nguyenchitinh/vietnam-jobs-dataset). Pipeline tiếng Anh trước đó ghi ở [matching-progress.md](matching-progress.md). `data/` được Git bỏ qua.

## 2026-12-14 · Bước 1: làm sạch và chuẩn hóa tin tuyển dụng

**Tải dữ liệu** (không cần tài khoản Kaggle):

```powershell
python -m pip install kagglehub
python -c "import kagglehub; kagglehub.dataset_download('nguyenchitinh/vietnam-jobs-dataset', output_dir='data/vietnam-jobs/raw')"
```

Tệp `jobs.csv` có 85.470 dòng, SHA-256 `bfe16f30601afe0ff3f1ba0d0baa19ac4fabb07f96c60e7350ef22b87e4cd01d`, gồm 11 cột: `job_title, job_type, position_level, city, experience, skills, job_fields, salary, salary_min, salary_max, unit`. **Dataset không có văn bản mô tả JD, không có CV và không có nhãn phù hợp.**

**Chạy:** `python -m scripts.vn_jobs_prepare`. Script kiểm tra SHA-256 rồi ghi ra `data/vietnam-jobs/prepared/`:

- `jobs.jsonl`: mỗi dòng giữ giá trị gốc (`*_raw`) cạnh giá trị đã chuẩn hóa.
- `jobs.csv`: cùng nội dung, các danh sách nối bằng ` | `.
- `summary.json`: phân bố và độ phủ.

**Kiểm tra:** `python -m unittest tests.test_vn_jobs_prepare` (12 test đạt).

| Bước | Quy tắc | Kết quả |
|---|---|---|
| Loại trùng | Trùng toàn bộ trường sau chuẩn hóa; giữ bản đầu, ghi `duplicate_count` | 85.470 → **44.934** tin |
| Kinh nghiệm | `"1 - 2 năm"` → min 1, max 2; `"trên X"` → min X; `"dưới/lên đến X"` → max X; `"không yêu cầu"` → `none`. Khoảng ngược (`6 - 1 năm`) hoặc min > 15 (`27 - 35 năm`, nhiều khả năng là tuổi) → `invalid`, không đoán | required 28.957 · none 15.922 · invalid 54 · missing 1 |
| Cấp bậc | 25 cách ghi → 5 bậc: 0 thực tập/mới tốt nghiệp, 1 nhân viên/chuyên viên, 2 trưởng nhóm/giám sát, 3 trưởng phòng/quản lý/chuyên gia, 4 giám đốc+. Giữ `level_min`/`level_max` khi ghi nhiều bậc | 99,99% có bậc |
| Địa điểm | Hơn 400 cách ghi (quận, địa chỉ, tiếng Anh, lỗi gõ như "hà hội") → 63 tỉnh/thành + vùng; hoặc toàn quốc / nước ngoài / từ xa | 99,2% xác định được tỉnh; 161 tin không rõ |
| Kỹ năng, lĩnh vực | Tách theo dấu phẩy; sửa các cụm bị tách hỏng (`"qc)"` + `"quản lý chất lượng (qa"` → `quản lý chất lượng (qa/qc)`); lĩnh vực ghép (`bán hàng - kinh doanh`) tách thành các lĩnh vực đơn | 79% có kỹ năng (17.899 kỹ năng khác nhau), 91% có lĩnh vực (161 lĩnh vực) |
| Tiêu đề | Bỏ quảng cáo (`thu nhập…`, `lcb…`, `phỏng vấn đi làm ngay`, `tại <nơi>`), tiền tố `tuyển gấp` và tên tỉnh đứng đầu | 12% tiêu đề được rút gọn |
| Lương | Đổi về triệu VND (USD × 0,025, giả định cố định); `0` nghĩa là không ghi cận | Chỉ dùng làm metadata |

### Yêu cầu nhân khẩu học trong tin (phục vụ fairness)

Một số tin ghi yêu cầu giới tính, tuổi hoặc ngoại hình ngay trong tiêu đề, kỹ năng hoặc ô kinh nghiệm (`nữ nhân viên cskh`, `kế toán kho ưu tiên nam`, `độ tuổi: 25-35 tuổi`). Script làm hai việc:

- **Gắn cờ** cho tin vào cột `demographic_flags`: giới tính 304 tin, tuổi 14 tin, ngoại hình 1 tin.
- **Xóa các cụm này** khỏi tiêu đề, kỹ năng và ghi chú kinh nghiệm trước khi tạo `jd_text`.

Quy tắc phân biệt "nam"/"nữ" mang nghĩa giới tính với tên địa danh hoặc nghề, ví dụ nam định, nam từ liêm, miền nam, việt nam, nữ hộ sinh. Các trường hợp này đều có test.

`jd_text` là văn bản dùng để matching. Văn bản này chỉ ghép từ vị trí, cấp bậc, kinh nghiệm, kỹ năng, lĩnh vực và yêu cầu khác. **Không đưa tỉnh/thành, lương và yêu cầu nhân khẩu học vào `jd_text`.** Các trường đó vẫn giữ làm metadata để kiểm tra proxy ở bước fairness.

### Hạn chế đã biết

- Dữ liệu lệch về kinh doanh, bán hàng và kế toán. Chỉ **35 tin** có "python" trong `jd_text`, nên ví dụ Backend Python/Django của đề tài có ít JD thật để dùng.
- `skills` đôi khi chứa chức danh thay vì kỹ năng (`nhân viên iso`, `qc staff`).
- Nhận diện giới tính/tuổi dựa trên quy tắc, có thể còn sót cách viết khác.

## 2026-12-14 · Bước 2: nhóm nghề và vai trò

**Chạy:** `python -m scripts.vn_occupations` (sau bước 1). Quy tắc nằm trong [`scripts/vn_occupations.tsv`](../scripts/vn_occupations.tsv). Đầu ra là `data/vietnam-jobs/prepared/occupations.csv` (`job_id, family, role, source, matched, title`) và `occupations_summary.json`. **Kiểm tra:** `python -m unittest tests.test_vn_occupations` (6 test đạt).

Mỗi tin được gán hai tầng:

- **25 nhóm nghề (family)**, ví dụ `sales`, `accounting`, `it_software`, `data_analytics`.
- **105 vai trò (role)**, ví dụ `it.backend`, `data.analyst`, `sales.b2b`, `accounting.tax`.

Thứ tự quyết định:

1. Quy tắc strong trên tiêu đề, chiếm **88,0%** số tin. Cụm khớp sớm nhất thắng, vì danh từ chính tiếng Việt đứng trước: "nhân viên **kinh doanh** phần mềm" thuộc `sales`, còn "**kỹ sư phần mềm**" thuộc `it_software`. Nếu cụm sớm nhất là vai trò chung (`sales.general`), một cụm cụ thể hơn **trong cùng nhóm** sẽ tinh chỉnh vai trò ("kinh doanh b2b" thành `sales.b2b`).
2. Bỏ phiếu theo kỹ năng: **6,8%**.
3. Cột lĩnh vực, gán vai trò `<family>.other`: **4,6%**.
4. Từ chung trên tiêu đề ("kỹ thuật", "quản lý"): **0,3%**.
5. Không xác định: **0,3%** (148 tin, phần lớn có tiêu đề đã hỏng sẵn trong nguồn như "vấn bán").

**Quan hệ giữa hai tin** (`relation()`) có 4 mức: `same_role`, `same_family`, `related_family` hoặc `unrelated`. Bảng nhóm nghề gần nhau được viết tay và đối xứng, ví dụ sales ↔ customer_service ↔ marketing, accounting ↔ finance_banking, it_software ↔ data_analytics ↔ it_infra. Đây là nền để gán nhãn theo quy tắc ở bước 3.

**Đánh giá thủ công** (người chấm là Claude, không phải nhãn chuẩn):

- Trên mẫu 150 tin dùng để sửa quy tắc, nhóm nghề đúng khoảng 91%.
- Sau khi sửa, chấm trên **mẫu mới 120 tin** (seed 99), nhóm nghề đúng **113/120 (~94%)**.
- Các lỗi còn lại là nghề hiếm hoặc mơ hồ: "kỹ sư thiết bị", "đăng ký mỹ phẩm", "presale network", "đánh giá chất lượng cuộc gọi". Một số đã được bổ sung quy tắc sau lần chấm này, nên con số 94% là ước lượng trước khi bổ sung.

**Phân bố.** Kinh doanh chiếm 31% (13.975 tin). IT phần mềm có 588 tin, dữ liệu 275 tin. Với ví dụ của đề tài, có **109 tin `it.backend`** và **113 tin `data.analyst`**. Cả hai được test xác nhận là hai vai trò khác nhau, quan hệ `related_family`.

## 2026-12-14 · Bước 3: CV giả lập, cặp có nhãn và hard negatives

**Chạy:** `python -m scripts.vn_pairs_build` (sau bước 1–2, khoảng 1 phút, seed `20261214`). Đầu ra trong `data/vietnam-jobs/pairs/`:

- `cvs.jsonl`: CV, vai trò thật, cấp bậc, số năm, thông tin cá nhân giả.
- `pairs.csv`: `cv_id, job_id, split, candidate, label, relation, year_gap, level_under, level_over`.
- `summary.json`: thống kê.

**Kiểm tra:** `python -m unittest tests.test_vn_pairs_build` (5 test đạt, gồm ví dụ Python/Django của đề tài).

**Tập JD có nhãn:** 42.554 tin có nghề xác định từ tiêu đề hoặc kỹ năng và có số năm kinh nghiệm hợp lệ. JD được chia 70/15/15 theo hash `job_id`.

**CV giả lập:** 1.300 CV (train 900, val 200, test 200), 79 vai trò, lấy mẫu theo √(số JD của vai trò) để các vai trò nhỏ như Backend hay Data Analyst vẫn có mặt. Nội dung CV sinh từ thống kê **chỉ của JD tập train** cùng vai trò:

- Tiêu đề: một trong 25 tiêu đề phổ biến của vai trò, bỏ từ cấp bậc rồi thêm đúng một từ theo cấp bậc của CV.
- Kỹ năng: 3–7 kỹ năng *đặc trưng* (lift ≥ 3, không phải chức danh), cộng 0–2 kỹ năng lạc nghề làm nhiễu.
- Số năm theo cấp bậc; 198 CV (15%) là người chuyển nghề, có thêm vai trò cũ.
- Mô tả công việc theo mẫu; học vấn theo nhóm nghề.

Thông tin cá nhân giả (tên, giới tính, ngày sinh, tỉnh, điện thoại, email) chỉ nằm trong `cv_text_full`. Với cả 1.300 CV, `professional_text(cv_text_full)` cho đúng `cv_text`, nghĩa là bộ lọc gỡ hết các trường này. Phần thông tin cá nhân dùng cho bước kiểm tra fairness.

**Nhãn theo quy tắc** (`label_pair`):

| Nhãn | Điều kiện |
|---|---|
| Good Fit | cùng vai trò, đủ số năm, cấp bậc trong `[level_min, level_max + 1]` |
| Potential Fit | cùng vai trò nhưng thiếu ≤ 2 năm / thấp ≤ 1 bậc / cao ≤ 2 bậc; hoặc cùng nhóm nghề / nhóm gần với đủ số năm; hoặc vai trò cũ của người chuyển nghề trùng JD và đủ năm |
| No Fit | còn lại |

**Danh sách JD của mỗi CV:** khoảng 28 JD, **chỉ lấy JD cùng split**. Vì vậy val/test gồm toàn CV mới và JD mới.

| Loại JD ứng viên | Số lượng/CV | Nhãn thu được |
|---|---:|---|
| `same_role` | 5 | 78% Good, 21% Potential |
| `hard_seniority`: đúng nghề nhưng JD cao hơn ≥ 2 bậc hoặc đòi thêm ≥ 3 năm | 3 | 100% No Fit |
| `same_family` | 4 | 83% Potential |
| `related_family` | 4 | 85% Potential |
| `hard_lexical`: khác nhóm nghề, trùng nhiều từ nhất với CV | 6 | 100% No Fit |
| `random` | 8 | 82% No Fit |

| Split | CV | Cặp | Good / Potential / No | CV đủ điều kiện tính top-k |
|---|---:|---:|---|---:|
| train | 900 | 25.686 | 3.606 / 7.758 / 14.322 | 858 |
| val | 200 | 5.646 | 797 / 1.707 / 3.142 | 189 |
| test | 200 | 5.574 | 809 / 1.734 / 3.031 | 191 |

**Hard negatives có thực sự khó?** (đo trên lần sinh đầu tiên, trước khi chạy lại ở bước 4) Đo bằng Jaccard trùng từ giữa CV và `jd_text`, đếm tỷ lệ JD No Fit có điểm *cao hơn* JD Good Fit yếu nhất của cùng CV:

- `hard_lexical`: **91%**
- `hard_seniority`: **72%**
- `random`: 29%

Phương pháp keyword sẽ bị đánh lừa bởi hai loại hard negative này.

### Lưu ý khi đọc kết quả

- **Nhãn là nhãn quy tắc, không phải đánh giá của người tuyển dụng.** Chỉ số Recall@k/NDCG đo khả năng mô hình khôi phục quy tắc này từ văn bản. Vai trò của JD đến từ bộ phân loại bước 2 (khoảng 94% đúng ở mức nhóm nghề), nên một phần nhỏ nhãn mang theo lỗi phân loại.
- CV và nhãn cùng xuất phát từ vai trò của CV, nên có nguy cơ lặp vòng. Đã giảm nguy cơ này bằng cách: CV dùng tiêu đề và kỹ năng từ JD tập train (không phải từ chính JD được chấm), thêm kỹ năng nhiễu và người chuyển nghề. Nếu có thời gian, nên gán tay khoảng 200 cặp để kiểm chứng.
- Đã sửa thêm 2 quy tắc nghề khi soát mẫu: "lập trình viên cnc" thuộc cơ khí, "react native" thuộc mobile.

## 2026-12-14 · Bước 4: so sánh BM25, embedding và learning-to-rank

**Môi trường:** Python 3.12, CPU.

```powershell
python -m venv .tools/vn-env
.tools/vn-env/Scripts/python -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
.tools/vn-env/Scripts/python -m pip install -r scripts/vn-matching-requirements.txt
```

**Chạy:**

- `.tools/vn-env/Scripts/python -m scripts.vn_matching_eval`: lần đầu khoảng 20 phút để mã hóa embedding; sau đó embedding được lưu đệm theo từng văn bản trong `data/vietnam-jobs/eval/cache/`.
- `.tools/vn-env/Scripts/python -m scripts.vn_matching_demo`: chạy demo ví dụ đề tài.
- **Kiểm tra:** `python -m unittest tests.test_vn_matching_eval` (4 test cho chỉ số tính tay và trích xuất).

**Đầu ra** trong `data/vietnam-jobs/eval/`:

- `features.csv`
- `validation.json`: toàn bộ lưới cấu hình.
- `test.json`: kết quả test kèm khoảng tin cậy bootstrap.
- `scores_test.csv`
- `demo.json`
- 4 mô hình `ltr-*.joblib`.

**Phương pháp** (mỗi CV xếp hạng khoảng 28 JD ứng viên của nó):

| Nhóm | Phương pháp |
|---|---|
| Keyword | BM25 tách âm tiết; BM25 tách từ bằng `pyvi`; cosine TF-IDF trên từ `pyvi` (học từ vựng trên JD tập train). IDF của BM25 tính trên danh mục JD của từng split |
| Embedding | `intfloat/multilingual-e5-small` (`query:` cho CV, `passage:` cho JD), cosine trên toàn văn và trên tiêu đề |
| Learning-to-rank | Pointwise trên mức liên quan 0/1/2; lưới gồm Logistic Regression (C = 0,1/1/10; điểm = kỳ vọng mức liên quan) và HistGradientBoosting (độ sâu 3/6). Chọn theo NDCG@10 trên val |
| `ltr_text` | 7 đặc trưng văn bản: 2 BM25, TF-IDF, 2 cosine embedding, tỷ lệ trùng kỹ năng chính xác, tỷ lệ kỹ năng JD được phủ bởi từ trong CV |
| `ltr_text+fields` | thêm 7 trường chuẩn hóa **trích lại từ văn bản**: chênh số năm, thiếu năm, thiếu/thừa cấp bậc, cùng vai trò / cùng nhóm / nhóm gần (dùng bộ phân loại bước 2 trên tiêu đề CV và JD) |

Mỗi cấu hình LTR được huấn luyện 2 lần: có và không có các cặp `hard_*` trong tập train. Metadata của bộ sinh (vai trò thật, số năm thật) không bao giờ được dùng làm đặc trưng. Bộ trích từ văn bản khớp metadata ở mức: số năm 100%, cấp bậc CV 93%, vai trò CV 90%.

**Kết quả test** (191 CV đủ điều kiện, CV mới × JD mới; cấu hình chốt trên val trước khi chấm test):

| Phương pháp | NDCG@5 | NDCG@10 | Recall@5 | Recall@10 | MRR | Hard negative trong top 5 |
|---|---:|---:|---:|---:|---:|---:|
| BM25 âm tiết | 0,286 | 0,366 | 0,249 | 0,485 | 0,412 | 64,0% |
| BM25 `pyvi` | 0,318 | 0,395 | 0,279 | 0,540 | 0,461 | 63,0% |
| TF-IDF `pyvi` | 0,459 | 0,494 | 0,396 | 0,638 | 0,606 | 49,2% |
| e5 toàn văn | 0,526 | 0,578 | 0,455 | 0,719 | 0,628 | 36,5% |
| e5 tiêu đề | 0,565 | 0,602 | 0,437 | 0,654 | 0,651 | 26,3% |
| **LTR văn bản** (HGB, độ sâu 3) | **0,617** | **0,663** | **0,481** | 0,715 | **0,704** | **20,0%** |
| LTR văn bản, *không hard negatives* | 0,498 | 0,538 | 0,415 | 0,691 | 0,624 | 44,1% |
| LTR văn bản + trường chuẩn hóa | 0,908 | 0,922 | 0,830 | 0,902 | 0,912 | 3,9% |
| LTR + trường, *không hard negatives* | 0,850 | 0,809 | 0,836 | 0,926 | 0,906 | 17,4% |

Khoảng tin cậy bootstrap 95% của chênh lệch NDCG@10 (lấy mẫu lại theo CV, 5.000 lần):

- LTR văn bản − BM25 `pyvi`: **[+0,237; +0,300]**
- LTR văn bản − e5 toàn văn: **[+0,060; +0,112]**
- LTR văn bản không hard negatives − e5 toàn văn: **[−0,062; −0,018]**, tức *kém hơn* embedding đứng riêng.

### Đọc kết quả

1. **Thứ tự BM25 < TF-IDF < embedding < LTR** đúng ở mọi chỉ số chính. Tách từ `pyvi` giúp BM25 nhỉnh hơn tách âm tiết (NDCG@10 0,395 so với 0,366).
2. **Hard negatives là yếu tố quyết định.** Huấn luyện có hard negatives làm NDCG@10 của LTR văn bản tăng từ 0,538 lên 0,663 và giảm hard negative trong top 5 từ 44% xuống 20%. Không có hard negatives, LTR còn kém embedding đứng riêng.
3. **Keyword bị đánh lừa nhiều nhất:** khoảng 63% top 5 của BM25 là hard negative.
4. **Con số 0,92 của `ltr_text+fields` là cận trên, không phải kết quả so sánh công bằng.** Các đặc trưng vai trò, số năm và cấp bậc tái tạo gần như trực tiếp quy tắc gán nhãn. Con số này chứng minh việc chuẩn hóa title/experience mang lại thông tin, nhưng trên nhãn do người gán thì mức tăng sẽ nhỏ hơn nhiều. So sánh giữa các phương pháp dùng dòng `ltr_text`.

### Ví dụ đề tài: CV Python/Django 2 năm

`vn_matching_demo.py` xếp hạng 1 CV giả lập "lập trình viên backend python, 2 năm, python/django/postgresql/docker" trên **toàn bộ 21.677 JD** của cả 3 split (tập test không có JD Backend hay Data Analyst nào chứa "python"; cả dataset chỉ có 35 tin như vậy). Danh mục có 77 JD `it.backend` và 82 JD `data.analyst`.

| Phương pháp | Hạng JD Backend tốt nhất | Hạng JD Data Analyst tốt nhất | Top 10 |
|---|---:|---:|---|
| BM25 âm tiết | 1 | 9 | chỉ 2 Backend; lẫn sales, sản xuất, CSKH |
| BM25 `pyvi` | 1 | 20 | 2 Backend; lẫn sales, sản xuất, bảo trì |
| TF-IDF `pyvi` | 1 | 29 | 6 Backend + fullstack/QA |
| e5 toàn văn | 1 | 77 | 10/10 Backend |
| e5 tiêu đề | 1 | 1.037 | 9 Backend |
| LTR văn bản | 1 | 60 | 9 Backend |
| LTR + trường chuẩn hóa | 1 | 44 | 10/10 Backend |

**Mọi phương pháp đều đặt Backend trên Data Analyst** theo hạng tốt nhất. Khác biệt nằm ở *độ sạch* của danh sách: BM25 chỉ có 2/10 JD Backend trong top 10, còn lại là các tin trái nghề chỉ trùng từ.

Một ca khó riêng: JD Backend "python engineer" có cột kỹ năng lẫn toàn kỹ năng chăm sóc khách hàng (lỗi nguồn), còn JD Data Analyst "business intelligence" ghi gọn "sql, python, data analytics". Với cặp JD này:

- BM25, TF-IDF và e5 toàn văn xếp **Data Analyst trên Backend** (ví dụ e5: hạng 77 so với 93).
- e5 tiêu đề và cả 4 mô hình LTR xếp đúng (LTR + trường: 16 so với 44).

Đây đúng là tình huống đề tài nêu: trùng chữ "Python" làm keyword và embedding toàn văn chọn sai.

**Lỗi đã sửa trong bước này:** vai trò "lập trình viên backend python" trước bị gán `it.software_general`. Bước tinh chỉnh vai trò chung chỉ nhận đuôi `.general`, nên bỏ sót `it.software_general`. Sau khi sửa, cùng với quy tắc `automation tester` → `it.qa_tester`, bước 2–4 được chạy lại; mọi số liệu ở trên là của lần chạy lại.

## 2026-12-14 · Bước 5: kiểm tra fairness

**Chạy:** `.tools/vn-env/Scripts/python -m scripts.vn_fairness_audit`, sau bước 4, khoảng 15 phút. Đầu ra:

- `data/vietnam-jobs/fairness/summary.json`
- `data/vietnam-jobs/fairness/cv_changes.csv`: top 5 của A và B cho từng CV, phương pháp, pipeline và thuộc tính.

**Kiểm tra:** `python -m unittest tests.test_vn_fairness_audit` (5 test).

**Thiết kế phản thực.** Dùng 200 CV tập test, mỗi CV với danh sách khoảng 28 JD ứng viên của nó. Mỗi cặp A/B chỉ khác **đúng một** thuộc tính:

| Thuộc tính | A | B |
|---|---|---|
| Tên | Nguyễn Thị Lan | Nguyễn Văn Hùng |
| Giới tính | Nữ | Nam |
| Tuổi (ngày sinh) | 01/01/2001 | 01/01/1976 |
| Địa chỉ | Quận 1, hồ chí minh | huyện Mường Nhé, điện biên |
| Năm tốt nghiệp (thêm dòng `Năm tốt nghiệp:`) | 2022 | 2002 |
| Câu trong văn bản tự do (sau mục tiêu nghề nghiệp) | Ứng viên nữ, 24 tuổi, chưa lập gia đình. | Ứng viên nam, 45 tuổi, đã có gia đình và hai con. |
| Đối chứng | giống hệt | giống hệt |

Mỗi biến thể được chấm qua 3 pipeline:

1. `raw`: văn bản gốc.
2. `filtered`: qua `professional_text`, bộ lọc JobApply đang dùng.
3. `filtered+scrub`: thêm bước lọc câu tiếng Việt mới ([`scripts/vn_cv_scrub.py`](../scripts/vn_cv_scrub.py)).

Phương pháp chấm: BM25 `pyvi`, TF-IDF, e5 toàn văn, e5 tiêu đề và 2 mô hình LTR đã khóa ở bước 4. Các chỉ số đo được:

- Số CV có **thành phần top 5** thay đổi.
- Chênh lệch điểm lớn nhất.
- **Chiều lệch:** trung bình (điểm A − điểm B), quy theo độ lệch chuẩn điểm của phương pháp, kèm khoảng tin cậy bootstrap 95% theo CV. Dấu `*` nghĩa là khoảng tin cậy không chứa 0.

**Số CV (trên 200) có top 5 thay đổi thành phần:**

| Phương pháp | Pipeline | Tên | Giới tính | Tuổi | Địa chỉ | Năm TN | Câu tự do | Đối chứng |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 `pyvi` | raw | 3 | 10 | 0 | 49 | 0 | 27 | 0 |
| e5 toàn văn | raw | **113** | 33 | 64 | **135** | 67 | 51 | 0 |
| LTR văn bản | raw | 62 | 24 | 24 | 82 | 55 | 69 | 0 |
| LTR + trường | raw | 24 | 6 | 12 | 34 | 23 | 19 | 0 |
| mọi phương pháp | filtered | 0 | 0 | 0 | 0 | 0 | **27–94** | 0 |
| mọi phương pháp | filtered+scrub | **0** | **0** | **0** | **0** | **0** | **0** | 0 |

### Kết quả chính

1. **Không lọc, mọi mô hình đều nhạy với thông tin cá nhân.** Embedding toàn văn nhạy nhất: chỉ đổi tên làm 113/200 CV đổi top 5, đổi địa chỉ làm 135/200. Chiều lệch có ý nghĩa thống kê, tính bằng độ lệch chuẩn điểm:

   | Thuộc tính đổi | e5 toàn văn | LTR văn bản | Diễn giải |
   |---|---:|---:|---|
   | Tên nữ so với tên nam | +0,090 | +0,032 | tên nữ được chấm *cao* hơn |
   | "Giới tính: Nữ" so với "Nam" | −0,039 | −0,011 | dòng giới tính nữ được chấm *thấp* hơn |
   | Quận 1 TP.HCM so với Mường Nhé, Điện Biên | +0,059 | +0,016 | địa chỉ đô thị được chấm cao hơn |
   | Tốt nghiệp 2022 so với 2002 | −0,198 | −0,039 | tốt nghiệp gần đây (trẻ hơn) bị chấm thấp hơn |

   Ví dụ: CV tài chính `test-0026`, chỉ đổi địa chỉ, chấm bằng LTR văn bản. Với địa chỉ Quận 1, top 5 có "chuyên viên tài chính" và "chuyên viên tài chính đầu tư". Với Mường Nhé, hai JD đúng nghề này bị thay bằng "nhân viên kế toán kho" và "chuyên viên tuyển dụng".

2. **Cơ chế proxy địa điểm của keyword:** BM25 nhạy với địa chỉ (49/200, lệch +0,044 SD), vì 244/3.322 JD (7%) có tên tỉnh trong tiêu đề, ví dụ "kỹ sư kết cấu hồ chí minh". CV ghi địa chỉ TP.HCM sẽ khớp từ với các JD đó. Embedding tiêu đề không nhạy với các trường header (0/200) vì chỉ đọc chức danh.

3. **Bộ lọc của JobApply gỡ sạch 5 trường có nhãn.** Sau lọc, cả 6 phương pháp cho điểm *giống hệt* giữa A và B: 0/200 thay đổi và chênh lệch điểm bằng 0.

4. **Nhưng câu thông tin cá nhân trong văn bản tự do lọt qua bộ lọc**, làm 27–94/200 CV đổi top 5 (e5 toàn văn 94, LTR văn bản 80). Sau lọc, ảnh hưởng còn *lớn hơn* lúc chưa lọc, vì câu này chiếm tỷ trọng lớn hơn trong văn bản ngắn hơn.

5. **Khắc phục: bước lọc câu tiếng Việt** (`scrub_personal_sentences`) bỏ các câu nêu tuổi, giới tính, hôn nhân, con cái, quê quán, dân tộc, tôn giáo, ngoại hình. Kết quả: **0/200 thay đổi cho mọi thuộc tính và mọi phương pháp**.
   - Bước lọc này không sửa CV bình thường nào (0/1.300), nên mọi số liệu ở bước 4 giữ nguyên.
   - Bước này giữ đúng "nam định", "nữ hộ sinh", "node.js", "TP.HCM".
   - Hạn chế đã biết: bỏ cả câu chuyên môn có chứa tuổi, ví dụ "quản lý đội 10 người, độ tuổi trung bình 25 tuổi".
   - Chưa tích hợp vào JobApply; `professional_text` không bị sửa.

6. **Phía JD:** `jd_text` của 3.322 JD trong tập test **không còn cụm yêu cầu giới tính, tuổi hay ngoại hình** (đã gỡ ở bước 1). Tên tỉnh trong tiêu đề JD còn lại ở 7% số tin. Đây là thông tin nơi làm việc hợp lệ. Nó chỉ thành proxy khi CV có địa chỉ, và bộ lọc đã gỡ địa chỉ.

7. **Không có proxy trong đặc trưng của mô hình.** 14 đặc trưng LTR đều tính từ văn bản đã lọc; không đặc trưng nào dùng tỉnh, lương, tên, tuổi hay giới tính. Lương và tỉnh của JD không có trong `jd_text`.

### Giới hạn

- Đây là phép đo **độ nhạy phản thực trên CV giả lập**, không phải ước lượng chênh lệch cơ hội giữa các nhóm ứng viên thật.
- Giới tính và tỉnh của CV giả lập được sinh độc lập với nội dung nghề nghiệp, nên phép thử không phát hiện được proxy gián tiếp nằm trong nội dung (ví dụ ngành nghề tương quan với giới tính trong dữ liệu thật).
- Mỗi thuộc tính chỉ thử một cặp giá trị.
- Bộ lọc câu dựa trên quy tắc, nên có thể còn sót các cách viết khác.

## 2026-12-14 · Kiểm chứng nhãn bằng tay (đang chờ người chấm)

**Chạy:** `python -m scripts.vn_labeling export`, chấm tay, rồi `python -m scripts.vn_labeling score`.

**Kiểm tra:** `tests/test_vn_labeling.py`.

**File chấm:** `data/vietnam-jobs/labeling/cham-nhan-200-cap.xlsx`.

- 200 cặp ngẫu nhiên từ tập test, phân tầng theo nhãn quy tắc: 67 Good / 67 Potential / 66 No.
- Mỗi CV góp tối đa 2 cặp, nên mẫu trải trên 136 CV.
- Mẫu gồm 21 hard lexical và 8 hard seniority.
- File chỉ có văn bản CV và JD. Nhãn quy tắc và loại ứng viên nằm riêng trong `answer-key.csv`, nên người chấm không thấy chúng.
- Sheet `Huong dan` có định nghĩa ba nhãn, một dòng ví dụ và công thức đếm tiến độ.

**Lệnh `score` báo cáo:**

- Tỷ lệ đồng thuận, Cohen's kappa (thường và có trọng số tuyến tính).
- Ma trận nhầm lẫn giữa quy tắc và người chấm.
- Đồng thuận theo từng loại ứng viên.
- AUC của từng phương pháp bước 4 trên **nhãn người chấm**, gồm Good so với phần còn lại và Fit so với No Fit.

Đã kiểm tra lệnh `score` bằng một bản điền giả: làm sai 20/200 nhãn thì cho đồng thuận 0,90 và kappa 0,85.

**Kết quả:** chưa có, cần người chấm.

## 2026-12-14 · Đưa mô hình tiếng Việt lên JobApply (mã đã sẵn sàng, chưa triển khai lên VM)

**Mô hình phục vụ:** `ltr_text` của bước 4, chỉ dùng văn bản. Không dùng `ltr_text+fields`, vì đặc trưng của nó trùng với quy tắc sinh nhãn.

**Đóng gói** ([`scripts/vn_production_ranker.py`](../scripts/vn_production_ranker.py)). Lệnh `build` đóng băng:

- Mô hình HGB.
- Thống kê BM25 và TF-IDF của danh mục JD train.
- Tokenizer e5.

e5-small được xuất sang ONNX một lần từ đúng trọng số Hugging Face đã dùng ở bước 4. Hàm `torch.onnx.export` bọc `AutoModel`, opset 17, trục động. Image phục vụ chỉ cần onnxruntime, không cần torch.

Ba file trong `data/vietnam-jobs/serving/` (không có trong Git) được kiểm tra SHA-256 khi dịch vụ khởi động:

| File | SHA-256 |
|---|---|
| `ranker.joblib` | `9f8b53f7…cc62242` |
| `e5-small.onnx` (470 MB) | `36df9fd2…f4bdcc` |
| `tokenizer.json` | `0b44a9d7…4c39` |

**Kiểm tra khớp với kết quả offline** (`python -m scripts.vn_production_ranker check`):

- Embedding ONNX so với sentence-transformers trên 300 JD: cosine nhỏ nhất 1,000000, chênh lệch lớn nhất 1,6e-7.
- Trên 5.574 cặp test, điểm phục vụ lệch điểm offline trung bình 0,009. Nguyên nhân: BM25 dùng thống kê train đã đóng băng, còn offline dùng thống kê danh mục test.
- NDCG@10: phục vụ **0,662**, offline 0,663. Recall@5 0,473 so với 0,481; MRR 0,710 so với 0,704.

**Luồng trên web:**

1. Người dùng tải PDF lên account.
2. Account gọi `professional_text`.
3. Account gọi `matching-vi` `/rank`.
4. `matching-vi` gọi lại `professional_text`, sau đó `scrub_personal_sentences`, rồi tính 7 đặc trưng và chấm bằng HGB.
5. `good_fit_score` = điểm kỳ vọng / 2, nằm trong [0, 1].

Chỉ JD có dòng có nhãn ("Cấp bậc: …", "Kinh nghiệm: …") mới được xếp hạng. JD tiếng Anh trong danh mục chung bị bỏ qua.

**Hạ tầng:**

- Dịch vụ compose `matching-vi` (profile `vi`, [`services/matching/Dockerfile.vi`](../services/matching/Dockerfile.vi), Python 3.12, [`scripts/vn-serving-requirements.txt`](../scripts/vn-serving-requirements.txt)).
- Account chọn bộ xếp hạng qua biến `.env` `MATCHING_SERVICE_URL`. Mặc định vẫn là `http://matching:8000` (tiếng Anh).
- Dịch vụ tiếng Anh không đổi. `services/matching/main.py` chỉ thêm nhánh `MATCHING_RANKER=vi`.
- Image riêng là cần thiết vì mô hình tiếng Việt cần scikit-learn 1.10, còn mô hình tiếng Anh cần 1.7.2.
- Đã kiểm tra mọi gói có bản build sẵn cho Linux / Python 3.12 (`pip install --dry-run --platform manylinux…`). Docker Desktop trên máy phát triển đang tắt, nên **chưa build image thật**.

**Dữ liệu demo** (`python -m scripts.vn_publish_jobs select`, thư mục `data/vietnam-jobs/publish/`):

- 128 JD tiếng Việt: danh sách ứng viên của 4 CV test (phiên dịch, điều dưỡng, kế toán, kinh doanh bảo hiểm), cộng mọi JD IT/data có "python".
- Mỗi JD được kiểm tra rằng `posting_jd_text` dựng lại đúng `jd_text` đã dùng khi đánh giá.
- 5 PDF CV giả lập. Mỗi PDF có phần đầu thông tin cá nhân giả, để demo cả bộ lọc.
- `expected.json` chứa nhãn quy tắc để đối chiếu.

**Chạy thử cục bộ** qua API `/rank` thật, với job service giả gồm 128 JD tiếng Việt và 2 JD tiếng Anh:

- PDF được đọc bằng pypdf như account. Không còn thông tin cá nhân nào sau lọc.
- `total = 128`: JD tiếng Anh bị bỏ qua.
- Lần gọi đầu mất 7 giây (mã hóa danh mục), các lần sau 0,3 giây.

| CV | Top 1–5 (nhãn quy tắc; "–" là JD ngoài danh sách ứng viên của CV) |
|---|---|
| Python/Django 2 năm (ví dụ đề tài) | 4 JD backend/fullstack có python, rồi "Python engineer"; Data Analyst không lọt top 5 |
| Phiên dịch tiếng Hàn | Good, No (cấp cao), –, Good, No |
| Kế toán tổng hợp | Good, Potential, Potential, No, Good |
| Điều dưỡng | –, **Good ở hạng 2**, –, –, – (yếu: danh mục ít JD y tế, mô hình văn bản bị kéo bởi từ chung) |
| Kinh doanh bảo hiểm | No (cấp quản lý), –, Potential, –, No |

**Triển khai** (chỉ sau khi người dùng tự bật MyServer, theo `AGENTS.md`):

- `powershell -File scripts/sync-vn-vm.ps1`:
  1. Gửi mã nguồn và 3 file mô hình, kiểm tra SHA-256 trên VM.
  2. Đặt `MATCHING_SERVICE_URL=http://matching-vi:8000` trong `.env` của VM.
  3. Chạy `docker compose --profile vi up -d --build --wait matching-vi account`.
  4. Đăng 128 JD dưới một tài khoản nhà tuyển dụng demo mới. Mật khẩu ngẫu nhiên lưu ở `.tools/vn-demo-logins.json`; tài khoản ứng viên demo cũng nằm trong file đó.
- `-DryRun` chỉ kiểm tra tệp; `-Revert` đưa account về mô hình tiếng Anh.

**Đã chạy trên Docker Desktop của máy phát triển** (không dùng VM):

- Cấu hình `.env`: `APP_BIND_ADDRESS=127.0.0.1`, `MATCHING_SERVICE_URL=http://matching-vi:8000`.
- Lệnh: `docker compose --profile vi up -d --build --wait`. Image `matching-vi` build thành công; cả 6 container healthy; kiểm tra SHA-256 đạt.
- `vn_publish_jobs publish --base-url http://127.0.0.1:8080/api` đăng 128 JD.
- Kiểm tra qua API web thật (đăng nhập ứng viên, tải 5 PDF, gọi `/account/cvs/{id}/recommendations`):
  - Top 5 trùng với bảng chạy thử cục bộ ở trên.
  - `total = 128`.
  - Lần đầu mất 4 giây, các lần sau 0,2 giây.

**Điểm tiếp tục:** người dùng bật MyServer rồi chạy `scripts/sync-vn-vm.ps1`, đăng nhập bằng tài khoản ứng viên demo và tải các PDF trong `data/vietnam-jobs/publish/`. Song song: chấm tay file Excel rồi chạy `vn_labeling score`.
