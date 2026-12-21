# Biên bản kiểm tra JobApply

Kiểm tra nền tảng MVP ngày 25–26/09/2026; cập nhật các đợt kiểm tra ML Matching Song ngữ Anh–Việt trên nhãn thật, trình bày JD tinh gọn và quản lý Thư viện CV đến ngày **20/12/2026**. Máy phát triển Windows; Python 3.14.3 (và `.tools/matching-env` Python 3.13 cho ONNX/scikit-learn); Node.js portable 22.16.0 trong `.tools/`; Chrome có sẵn. `.tools/`, `.venv/`, cache huấn luyện nặng, file CV/database smoke và kết quả browser được Git ignore.

## Đã chạy trên máy VS Code

| Kiểm tra | Kết quả và phạm vi |
|---|---|
| `python -m pytest -q` | **26 passed**; 3 database SQLite tạm riêng, Alembic thật, test HTTP qua FastAPI TestClient; bao gồm ACL, unique race, trạng thái, CV bất biến, dependency/DB failure, cấu hình VM và compile DDL PostgreSQL offline |
| `python -m ruff check shared services scripts tests` | **Pass** |
| `python -m compileall -q shared services scripts tests` | **Pass** |
| `npm ci` | **Pass**, lockfile đồng bộ; báo cáo npm lúc cài: 0 vulnerabilities |
| `npm run build` | **Pass**, Vite tạo `frontend/dist` |
| `npm test` | **4 passed**, API client/validation/401/network failure |
| `PLAYWRIGHT_CHANNEL=chrome npm run test:e2e` | **2 passed**, luồng recruiter → company → job → candidate → CV → application → download → review và tìm kiếm/mobile 390px |
| `python scripts/smoke-workflow.py --base-url http://127.0.0.1:5173` | **PASS**, HTTP thật qua Vite proxy, 3 Uvicorn process và SQLite smoke; cả nộp trùng, tải CV, review, lịch sử, rút/đóng job |
| Seed chạy hai lần | Cả hai lần kết thúc thành công, không lỗi trùng email/company/job; seed có nhánh tìm dữ liệu đã có |
| Git Bash `-n` trên 3 script `.sh` | **Pass** cú pháp, không thực thi triển khai; test kiểm tra LF cũng pass |
| Kiểm tra Git ignore | `.env`, virtualenv, node_modules, dist, CV và DB smoke được loại trừ |
| Quan sát ảnh UI | Đã xem ảnh desktop và mobile của Playwright; không tràn chiều ngang ở 390px |

Backend có 1 cảnh báo deprecation từ Starlette về adapter httpx của TestClient; không có test fail. TestClient hiện dùng adapter httpx phù hợp với test transport. Không thay đổi runtime HTTP production vì cảnh báo của test tooling.

Các lệnh Docker trong đợt nghiệm thu bên dưới chỉ chạy trên VM. Máy VS Code chạy Git và các kiểm thử có runtime phù hợp; Chrome trên máy thật truy cập IP VM.

Kết quả local ở bảng trên dùng Vite/SQLite; kết quả VM bên dưới dùng Nginx, các container Python và PostgreSQL thật. Hai phạm vi được ghi riêng.

## Đã chạy trên VM Linux — 26/09/2026

VM Ubuntu 24.04, Docker Engine 29.8.1, Docker Compose 5.5.1. Repository `nguyenkdy/JobApply`, branch `main`; mã ứng dụng triển khai từ commit `587602a` (các commit sau cập nhật test/biên bản không thay đổi mã chạy).

| Kiểm tra | Kết quả |
|---|---|
| Build 4 image ứng dụng Linux, `deploy-vm.sh first` | **Pass**; PostgreSQL được khởi động trước, 3 migration hoàn tất rồi khởi động API/gateway |
| `docker compose config --quiet` với `.env` riêng VM | **Pass**; secrets không được in hoặc commit |
| Sau khi người dùng tắt/bật lại VM | Cả **5 container tự khởi động và healthy**, PostgreSQL/CV vẫn dùng named volumes hiện có |
| `scripts/smoke-vm.sh http://192.168.123.136:8080` | **Pass** toàn bộ endpoint, bao gồm kiểm tra anonymous bị trả 401 |
| HTTP từ máy thật tới IP VM | Trang React, gateway và health của cả ba API đều trả **200** |
| Seed riêng trên VM | **Pass**; 8 tin Published thuộc 3 công ty; hai tài khoản demo Candidate/Recruiter đều đăng nhập 200 |
| `docker compose exec -T account python scripts/smoke-workflow.py --base-url http://frontend` | **PASS**, luồng nghiệp vụ HTTP thật qua Nginx/Docker DNS/PostgreSQL, bao gồm tải CV và nộp trùng |
| `docker compose --profile test run --build --rm tests` | **26 passed**, 1 cảnh báo deprecation TestClient; database test độc lập được teardown, không reset database ứng dụng |
| Chrome từ máy thật, `E2E_BASE_URL=http://192.168.123.136:8080` | **2 passed** sau khi sửa test chờ đúng thông báo/loading và trạng thái radio sau điều hướng bất đồng bộ |

Test browser tạo tài khoản/công ty giả; job của ca thành công được đóng sau kiểm tra để không xuất hiện trong tìm kiếm công khai. Workflow smoke cũng rút application và đóng job test, giữ lịch sử để chẩn đoán. Không xóa CV/database hoặc reset volume trong quá trình kiểm tra.

Chưa kiểm chứng riêng ở đợt tháng 9: hiển thị Swagger UI sau proxy; giữ nguyên nội dung CV/application qua một lần recreate sau khi nộp; giới hạn truy cập từ các máy ngoài mạng tin cậy. (Quy trình update có migration schema mới đã được kiểm chứng ở đợt ngày 12/12/2026 bên dưới với revision `0002` của Account Service.) Kết nối từ máy thật tới VM đã hoạt động, nhưng không suy ra toàn bộ chính sách firewall/NAT đã được kiểm toán.

## Đợt mở rộng ML Matching, chia mục JD & Thư viện CV — 01/12/2026 đến 12/12/2026

Chi tiết số liệu từng mốc được ghi trong [docs/matching-progress.md](docs/matching-progress.md).

### Đã chạy trên máy phát triển (VS Code)

| Kiểm tra | Kết quả và phạm vi |
|---|---|
| `python -m pytest -q` | **44 passed** (1 cảnh báo deprecation Starlette TestClient); bao phủ thêm quyền đọc đặc trưng/gợi ý CV, PDF thiếu lớp chữ, lọc thông tin cá nhân Anh–Việt, trích kỹ năng/chức danh/kinh nghiệm theo vai trò CV & JD tiếng Anh, và xóa CV khỏi thư viện (`DELETE /cvs/{id}`, migration `0002`) vẫn bảo toàn tải PDF cho đơn ứng tuyển đã nộp |
| `python -m ruff check shared services scripts tests` | **Pass** trên toàn bộ backend và các script huấn luyện/đánh giá/suy luận ML |
| `npm test` (Vitest) | **11 passed** (`api.test.js`, `formatJobText.test.js`, `jobSections.test.js`), bao gồm chuẩn hóa khoảng trắng/ngắt dòng và tách 10 mục nội dung JD |
| `npm run build` | **Pass**, Vite xuất bản build production cho giao diện một cột Hồ sơ & CV và trang chi tiết JD chia mục |
| Đánh giá offline mô hình xếp hạng thứ tự đa góc nhìn (`ordinal-multiview.joblib`, `new_cv` test: 1.247 cặp, 53 CV đủ điều kiện) | `ProductionRanker` mới (44 đặc trưng khớp thuần túy + 1.152 tương tác song tuyến tính MiniLM đa góc nhìn đã quy tâm + phân rã thứ tự Frank & Hall `LR + HistGB`, chấm điểm `0,55 * P(GF) + 0,45 * P(>= PF)`, giữ nguyên 100% nhãn nguồn) đạt tỷ lệ xếp đúng cặp khác nhãn cao nhất **`0,7466`** (95% CI `[+0,0393; +0,1168]` so với LR gốc `0,6696`, vượt bản cặp thuật ngữ `0,7344`), **`NDCG@5 = 0,6778`**, **`Recall@5 = 0,6104`**, **`Precision@5 = 0,4302`**; trên validation JD mới (`new_jd`), tỷ lệ xếp đúng cặp tăng từ `0,5420` (bản cặp thuật ngữ) lên **`0,7269`** (`NDCG@5 = 0,8030`); điểm trung bình test tách bậc đúng thứ tự `Good Fit = 0,4572 > Potential Fit = 0,3775 > No Fit = 0,2914` |
| Kiểm tra độ nhạy thông tin cá nhân (12 CV giả lập × 5 thuộc tính) | Đã đo trực tiếp trên cả LR gốc và `ordinal-multiview.joblib` mới: lọc thông tin cá nhân qua `professional_cv.py` giữ số CV bị thay thành phần/thứ tự top 5 ở **`0/12`** (`fairness_pii_text_mismatches = 0`) cho cả 5 trường (tên, giới tính, tuổi, địa chỉ, năm tốt nghiệp) |
| Phát lại danh mục 23 JD thực tế, 3 CV mới đa ngành & kịch bản thêm JD mới | Với bản khóa đơn điệu `ordinal-multiview.joblib` (`SHA-256 = b4331bda...`): trên CV `7aced869` (23 JD), **3/3 tin `Good Fit` chiếm trọn `#1–#3`** (`0,6874`, `0,5244`, `0,4523`), `#4` là `Potential Fit` (`0,4502`), `Fiserv (No Fit)` rơi khỏi Top 5 xuống `#6 (0,3763)`, `Analytics Engineer` ở `#15 (0,0842)`. Trên 3 CV mới hoàn toàn thuộc 3 ngành: *Alex Morgan (Data/BI)* xếp `#1 Retail Reporting Analyst (0,8052)`, `#2 Data Analyst (0,6623)` và khi thêm JD mới *Retail BI Analyst* lập tức lên `#2 (0,7510)`; *Rachel Kim (CPA)* xếp `#1 Staff Accountant (0,6178)`, `#2 Senior Accountant (0,6072)`; *Marcus Vance (Điện công nghiệp)* xếp `#1 Electrical Maintenance Technician (0,6911)`. Khi thêm JD mới rất Fit *Software Engineering Team Lead* cho CV `7aced869`, JD mới vào ngay `#3 (0,5361)` còn JD đối chứng *Store Cashier* tụt xuống `#15 (0,1331)` |

### Đã chạy trên VM Linux (MyServer `192.168.123.136:8080`)

| Kiểm tra | Kết quả |
|---|---|
| Triển khai `Matching Service` (`--profile ml`) & kiểm tra SHA-256 | **Pass**; cả **6 container** (`postgres`, `account`, `job`, `application`, `matching`, `frontend`) healthy; bind-mount chỉ đọc `ordinal-multiview.joblib` (`SHA-256 = 64d92f88...`) và thư mục ONNX MiniLM; `sh scripts/smoke-vm.sh http://127.0.0.1:8080` đạt toàn bộ 10 endpoint |
| Danh mục 23 JD tiếng Anh & trình bày chia mục | **Pass**; gồm 12 JD demo chi tiết (Wrenfield Retail Group) và 11 JD từ tập test có nhãn (JobApply Dataset Demo); kiểm tra Chrome trên 230 mục thuộc 23 trang chi tiết JD khớp toàn bộ nội dung chữ/số với bản gốc |
| Đối chiếu điểm gợi ý trực tiếp trên web với chạy độc lập | **Pass**; trên tài khoản ứng viên thực tế với CV `Test` (`7aced869`), API `/api/account/cvs/{id}/recommendations` trên MyServer trả về **cả 3/3 tin `Good Fit` ở hạng `#1` (`0,6045`), `#2` (`0,5160`), `#3` (`0,4308`)**, hạng `#4` là `Potential Fit` (`0,4269`), `Fiserv (No Fit)` lùi xuống `#5` (`0,3427`), toàn bộ 11 JD dataset nằm ở `#1–#11` và khớp tuyệt đối với `ProductionRanker` trên Windows (sai lệch cực đại `2,78e-17`) |
| Migration `0002` & giao diện Hồ sơ & CV một cột | **Pass**; kiểm tra trên Chrome ở chiều rộng `1280px` và `390px`: tải PDF tự chọn hiển thị gợi ý ngay, hủy xóa, xóa CV đang xem tự chuyển sang CV kế tiếp, xóa CV cuối đóng bảng gợi ý, và đơn ứng tuyển cũ vẫn tải được đúng PDF đã nộp |

## Đợt nâng cấp Mô hình Song ngữ Thống nhất trên Nhãn thật (`translation-data/`) & Tinh gọn Mục JD — 20/12/2026

Chi tiết kiến trúc và 7 bài kiểm thử độc lập được ghi trong [docs/bilingual-matching.md](docs/bilingual-matching.md) và [data/bilingual/evaluation_report.json](data/bilingual/evaluation_report.json).

| Kiểm tra | Kết quả và phạm vi |
|---|---|
| `python -m pytest -q` (`.venv` Python 3.14) | **50 passed, 2 skipped** (`0` lỗi thu thập test ngay cả trong môi trường API không cài ONNX/sklearn) |
| `python -m unittest tests.test_bilingual_ranker` (`.tools/matching-env` Python 3.13) | **8 passed** (chuẩn hóa NFC, tách từ dính, nhận diện ngôn ngữ, bất biến PII/nhân khẩu học tiếng Việt `0,0`, lọc câu cá nhân bảo toàn địa danh/nghề nghiệp, khớp khái niệm song ngữ và suy luận `BilingualProductionRanker` end-to-end) |
| `python -m ruff check shared services scripts tests` | **Pass** (`All checks passed!`) |
| `npm test` (Vitest) & `npm run build` | **13 passed** (`api.test.js`, `formatJobText.test.js`, `jobSections.test.js`); xác nhận gộp `Trách nhiệm chính` vào `Mô tả công việc`, đổi `Địa điểm làm việc` và ẩn các mục không thực tế (`policy`, `application`, `other`); build Vite production thành công |
| Đánh giá offline `BilingualOrdinalRankerBundle` v2 (`SHA-256 = 6508455f...`, `25.344` cặp train nhãn thật, `0%` trùng CV test) | Trên `vi_test_500.csv` (505 cặp tiếng Việt): **`NDCG@10 = 0,7391`**, **`PairAcc = 0,7017`** (BM25 `0,5796`, Raw E5 `0,6297`); trên `en_test_full.csv` (1.404 cặp tiếng Anh): **`NDCG@5 = 0,7071`**, **`NDCG@10 = 0,7753`**, **`PairAcc = 0,7187`**; trên 2 CV demo web `7aced869` & `181dd8f7`: **`NDCG@5 = 0,9107`**; Fairness Audit trên 29 CV tiếng Việt × 6 thuộc tính cá nhân đạt `max_abs_score_diff = 0,0` |
| Nghiệm thu trực tiếp trên `MyServer` (`180` JD đang mở: `100` Anh + `80` Việt từ `translation-data/`) | **Pass**; cả **6 container** healthy, pre-warm tự động & cache từng JD phản hồi `0,55–1,3` giây/CV; kiểm thử trực tiếp 6 CV PDF tiếng Việt đã dàn trang chuẩn và 2 CV tiếng Anh held-out đều trích xuất đúng đặc trưng và xếp hạng chuẩn nhãn gốc `Good Fit > Potential Fit > No Fit` |

## Lệnh nghiệm thu trên VM

Sau khi clone đúng repo/branch và tạo `.env` riêng theo `docs/deploy-vm.md`:

```sh
docker compose config --quiet
sh scripts/deploy-vm.sh first
docker compose --profile tools run --build --rm seed
sh scripts/smoke-vm.sh http://<VM_IP>:8080
docker compose exec -T account python scripts/smoke-workflow.py --base-url http://frontend
docker compose --profile test run --build --rm tests
docker compose ps
```

Kiểm tra persistence: nộp một hồ sơ và ghi nhận CV, `docker compose restart`, đăng nhập lại rồi tải đúng CV cũ, kiểm tra application/lịch sử vẫn còn. Có thể kiểm tra thêm `up -d --force-recreate` trong VM demo; **không dùng `down --volumes`** cho kiểm tra giữ dữ liệu.

Trên máy thật: `Test-NetConnection <VM_IP> -Port 8080`, mở browser và thực hiện kịch bản hai tài khoản trong README. Chỉ đánh dấu nghiệm thu VM thành công sau khi các bước này thực sự chạy qua.
