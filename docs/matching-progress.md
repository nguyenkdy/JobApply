# Nhật ký matching CV → việc làm

### Đọc số liệu từ đâu?

Các đường dẫn dưới đây mở file trên máy đã chạy thí nghiệm (`data/` được Git bỏ qua).

| Muốn xem gì? | Mở file | Cách đọc |
|---|---|---|
| Chất lượng xếp hạng cuối cùng | [Tổng hợp test](../data/matching/test/summary.json) | `new_cv` là phép thử ứng viên mới, `new_jd` là phép thử việc mới. Mỗi phép thử có điểm của cả ba phương pháp. |
| Điểm thực tế và đáp án nguồn | [Các cặp test của CV mới](../data/matching/test/new_cv_scores.csv) | Lọc một `cv_id`, sắp cột `lr` giảm dần rồi xem cột `label` của năm dòng đầu. Sắp lại theo `embedding` hoặc `bm25` để so thứ hạng. |
| Kỹ năng, chức danh và kinh nghiệm | [Đặc trưng từng cặp](../data/matching/features/pairs.csv) | Tra `cv_id` hoặc `jd_id` trong [hồ sơ trích xuất](../data/matching/features/profiles.json). Ô trống ở một tỷ lệ nghĩa là thiếu căn cứ để tính. |
| Mô hình nhạy với thông tin nào? | [Tổng hợp fairness](../data/matching/fairness/summary.json) | `membership_changed` đếm số CV có việc vào/rời top 5. `order_changed` còn tính cả trường hợp năm việc chỉ đổi vị trí. |
| Một ví dụ fairness từ đầu đến cuối | [12 CV giả lập](../scripts/fairness_profiles.tsv), [top 5 của hai phiên bản](../data/matching/fairness/cv_comparisons.csv), [điểm từng JD](../data/matching/fairness/jd_scores.csv) | Trong hai CSV, lọc `protocol=new_cv`, `cv=sales_1`, `attribute=name`. A = Emily Nguyen, B = Daniel Nguyen. |
| Tác động sau khi lọc thông tin cá nhân | [Fairness sau lọc](../data/matching/mitigation/fairness/summary.json), [validation trước và sau](../data/matching/mitigation/validation/summary.json) | Xem số CV đổi top 5 ở tệp fairness. Trong tệp validation, so `before.lr` và `after.lr` trên cùng các cặp CV–JD. |

Ở ví dụ `sales_1` (5 năm bán lẻ), tin Business Analyst tại Lansing (ID bắt đầu bằng `07002c0652`) từ hạng 2, điểm 0,22511 ở A xuống hạng 9, điểm 0,18882 ở B. Tin Staff Accountant tại Los Angeles (`d6ca769b32`) từ hạng 13 lên hạng 3. Có 3 trong 5 việc bị thay. Đây là điểm dự đoán trên CV giả lập; phép kiểm tra này đo độ nhạy của thứ hạng và không có đáp án Good Fit cho từng việc. Để đối chiếu với kết quả có đáp án nguồn, dùng các tệp test ở hai hàng đầu.

### Rà soát lộ trình ngày 2026-12-05

| Bước | Trạng thái | Đầu ra |
|---|---|---|
| 1–2. Dữ liệu và cách chia | Hoàn thành | 7.987 cặp giữ nhãn nguồn; hai phép thử CV mới và JD mới |
| 3. Baseline | Hoàn thành | Điểm BM25 và MiniLM trên cùng danh sách JD của từng CV |
| 4. Đặc trưng | Hoàn thành phiên bản đầu | Kỹ năng, chức danh, kinh nghiệm đa ngành; chỉ 19 cặp so được số năm cùng phạm vi |
| 5. Học từ nhãn | Hoàn thành | Logistic Regression; chọn cấu hình bằng validation, khai thác hard negatives từ No Fit trong train |
| 6. Đánh giá cuối | Hoàn thành | LR cao nhất về điểm trung bình; chênh lệch với MiniLM nhỏ, xem mốc 5 |
| 7. Fairness | Đã đo trước và sau khi lọc trên văn bản | Xem mốc 6 cho đầu vào toàn văn và mốc 7 cho kết quả sau lọc cùng độ phủ trên validation. |
| 8. Tích hợp JobApply | Người dùng đã tải CV PDF thành công trên VM | Mốc 8 kiểm tra lưu và tải lại tệp. Mốc 9 bổ sung xem chức danh, kỹ năng và kinh nghiệm theo từng phiên bản CV. |

**Trạng thái ngày 2026-12-02:** đã hoàn thành bước 1–5. Trên validation của tình huống CV mới (43 CV), NDCG@5 đạt 0,6234 với BM25, 0,6763 với MiniLM và 0,7119 với Logistic Regression có thêm đặc trưng đa ngành. Bước tiếp theo là đánh giá các cấu hình đã chọn trên test (mốc 4 ở cuối file ghi cấu hình cụ thể).

**Xem dữ liệu trên máy:** mở `data/matching/features/pairs.csv` để xem nhãn nguồn và các đặc trưng của từng cặp. Tra `cv_id` hoặc `jd_id` trong `data/matching/features/profiles.json` để xem thuật ngữ đã trích. Nếu vừa clone repo, chạy lệnh chuẩn bị dữ liệu ở mốc 1 rồi chạy lệnh trích đặc trưng ở mốc 3 để tạo hai file này.

**Kiểm tra trước khi đưa lên main:** đối chiếu 7.987 dòng bảng đặc trưng với manifest (ID, vị trí nguồn, nhãn, tập chia); 5 kiểm thử trích đặc trưng và Ruff trên các script matching đều đạt.

## 2026-12-01 · Mốc 1: chuẩn bị dữ liệu và thiết kế đánh giá

**Hoàn thành bước 1–2.** Dùng nguồn [cnamuangtoun/resume-job-description-fit](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit/tree/08978e21714984bb417547d2c0f9b477f5298163).
Đơn vị dữ liệu là một cặp CV–JD đã có nhãn. Giữ nhãn chữ từ nguồn.
Chỉ dùng cặp có sẵn, không ghép thêm cặp, không tự gán nhãn.

- [x] Tải hai CSV gốc ở revision `08978e21714984bb417547d2c0f9b477f5298163`; kiểm tra SHA-256 trước khi đọc.
- [x] Đối chiếu đủ 8.000 dòng: 4.000 No Fit, 2.000 Potential Fit, 2.000 Good Fit.
- [x] Loại 12 dòng thuộc 6 cặp có nhãn mâu thuẫn và 1 dòng trùng cùng nhãn. Giữ 7.987 cặp duy nhất.
- [x] Tạo hai cách chia tập độc lập; kiểm tra mọi cặp xuất ra có đúng hai văn bản và nhãn nguồn.

### Bộ chia và độ phủ top 5

| Phép thử | Tập | Cặp | CV | JD | JD/CV (trung vị) | CV đủ điều kiện top 5 |
|---|---|---:|---:|---:|---:|---:|
| CV mới | Train | 5.744 | 450 | 347 | 8 | 257 |
| CV mới | Validation | 996 | 96 | 288 | 6 | 43 |
| CV mới | Test | 1.247 | 97 | 293 | 8 | 53 |
| JD mới | Train | 5.476 | 639 | 238 | 5 | 286 |
| JD mới | Validation | 752 | 353 | 42 | 1 | 15 |
| JD mới | Test | 1.759 | 477 | 71 | 3 | 81 |

- **CV mới (chính):** gộp hai CSV, xếp các ID văn bản CV theo hash cố định, chia khoảng 70%/15%/15% theo CV. Các tập không trùng CV theo văn bản đã chuẩn hóa khoảng trắng. Các phiên bản viết lại của cùng một CV có thể có ID khác.
- **JD mới:** giữ toàn bộ JD test của nguồn, lấy khoảng 15% JD từ train gốc làm validation. Các tập không trùng ID văn bản JD. Huấn luyện và chọn tham số riêng cho từng phép thử.
- Đơn vị đánh giá là một CV và các JD có nhãn cho CV đó trong cùng tập. Điều kiện báo cáo top 5: hơn 5 JD khác nhau, có ít nhất 1 Good Fit và ít nhất 1 JD ở mức khác. Báo cáo số CV đạt điều kiện cùng với điểm trung bình trên các CV đó.
- Recall@5 dùng Good Fit là mức cần tìm. NDCG@5 dùng mức liên quan No Fit = 0, Potential Fit = 1, Good Fit = 2 trong phép tính. Cả hai chỉ đánh giá trong danh sách JD đã có nhãn. Tập validation của phép thử JD mới chỉ có 15 CV đủ điều kiện; cần ghi rõ khi so sánh.

### Tái lập và đối chiếu

Chạy từ thư mục gốc repo bằng Python 3.14:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_matching.py --download
```

Sau lần tải đầu có thể bỏ `--download` và chạy ngoại tuyến. Hai CSV gốc nằm trong `data/matching/source/<revision>/`. Các đầu ra nằm trong `data/matching/prepared/` và được Git bỏ qua:

- `pairs.csv` ghi ID văn bản CV và JD, nhãn chữ, tên tập nguồn, số thứ tự bản ghi CSV (đếm từ 1 sau header), tập được phân cho từng phép thử.
- `excluded.csv` ghi các bản ghi đã loại, nhãn gốc và lý do.
- `summary.json` ghi phân bố nhãn, mã kiểm tra nguồn và thống kê từng tập.

Đã đối chiếu độc lập toàn bộ 8.000 bản ghi với nguồn, kiểm tra tính duy nhất của cặp giữ lại, ranh giới train/validation/test theo từng phép thử và sự toàn vẹn của test JD gốc. Ruff đạt.

### Việc tiếp theo

- [x] **Bước 3:** chạy BM25 và embedding, so sánh trên cùng các danh sách JD của tập validation. Xem mốc 2.
- [x] **Bước 4:** trích đặc trưng kỹ năng, chức danh và kinh nghiệm, đo độ phủ trên các cặp gốc (mốc 3).
- [x] **Bước 5:** huấn luyện Logistic Regression và chọn hard negatives từ No Fit có sẵn trong train.
- [x] **Bước 6:** khóa cấu hình, đánh giá test và báo cáo độ phủ cùng Recall@5 và NDCG@5.
- [x] **Bước 7:** kiểm tra độ nhạy phản thực của hai pipeline trên CV giả lập (mốc 6).
- [ ] **Bước 8:** tích hợp PDF và cập nhật gợi ý khi đăng JD mới; xử lý thông tin cá nhân trước các bước chấm điểm.

Cập nhật nhật ký này sau mỗi đợt làm việc, kể cả khi dang dở: ghi phần đã chạy, kết quả hoặc lỗi còn gặp, và điểm bắt đầu cho lần tiếp theo.

## 2026-12-01 · Mốc 2: BM25 và embedding

**Hoàn thành bước 3.** Script `scripts/matching_baselines.py` đọc cặp từ manifest ở mốc 1. Với mỗi phép thử, CV là truy vấn, JD là tài liệu. Chỉ xếp các JD có nhãn cho CV đó. Quy tắc top 5 và cách tính trung bình theo CV dùng chung cho cả hai phương pháp.

- BM25: mỗi từ truy vấn duy nhất đóng góp một lần; `k1=1.2`, `b=0.75`. IDF và độ dài trung bình được tính trên các JD duy nhất trong danh mục validation của từng phép thử. Tên công nghệ như C++, C# và Node.js được giữ trong quá trình tách từ.
- Embedding: [MiniLM tiếng Anh](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), bản ONNX quint8 AVX2 chạy trên CPU. Chia toàn bộ văn bản thành đoạn tối đa 254 token nội dung, thêm CLS/SEP, lấy trung bình vector các token hợp lệ trong đoạn rồi gộp các đoạn theo số token nội dung. Chuẩn hóa L2 và dùng cosine giữa CV và JD.
- Khi bằng điểm, xếp theo ID văn bản JD tăng dần. Hai phương pháp dùng chung nhãn chữ nguồn, tập ứng viên và quy tắc xếp hạng.

### Chạy lại trên Windows x64 với CPU AVX2

```powershell
py -3.13 -m venv --without-pip .tools/matching-env
python -m pip --python .tools/matching-env/Scripts/python.exe install -r scripts/matching-requirements.txt
.\.tools\matching-env\Scripts\python.exe scripts/matching_baselines.py --download-model
```

Chạy bước chuẩn bị dữ liệu trước nếu chưa có manifest. Sau lần tải đầu, bỏ `--download-model` để dùng các tệp đã kiểm tra checksum trên máy.

### Kết quả validation

| Phép thử | Cặp đã chấm | CV đủ điều kiện / tổng CV | Phương pháp | Recall@5 | NDCG@5 |
|---|---:|---:|---|---:|---:|
| CV mới | 996 | 43/96 | BM25 | 0,5686 | 0,6234 |
| CV mới | 996 | 43/96 | MiniLM | 0,5929 | 0,6763 |
| JD mới | 752 | 15/353 | BM25 | 0,5889 | 0,6857 |
| JD mới | 752 | 15/353 | MiniLM | 0,8889 | 0,7605 |

Ở mục tiêu chính (CV mới), MiniLM cao hơn BM25 khoảng 2,43 điểm phần trăm Recall@5 và 0,0530 NDCG@5. Tập validation JD mới chỉ có 15 CV đủ điều kiện nên so sánh này có phạm vi hẹp. Chưa chấm tập test.

Đã xác minh hai bảng điểm có đúng toàn bộ các cặp và nhãn validation từ manifest, mọi điểm đều hữu hạn, hai phương pháp dùng cùng các CV đủ điều kiện. Đã tính lại độc lập Recall@5 và NDCG@5 từ bảng điểm của từng CV, đối chiếu với số tổng hợp; Ruff đạt.

Kết quả máy đọc được trong `data/matching/baselines/`: `validation.json`, `{new_cv,new_jd}_scores.csv` (điểm từng cặp) và `{new_cv,new_jd}_metrics_by_cv.csv` (chỉ số từng CV đủ điều kiện).

**Điểm tiếp tục:** bước 4, trích xuất và chuẩn hóa kỹ năng, chức danh, kinh nghiệm ở cả hai phía CV/JD. Sau đó so sánh Logistic Regression dùng điểm hai baseline với phiên bản thêm các đặc trưng đã chuẩn hóa trên cùng tập validation.

### Kiểm tra phạm vi ngành trước bước 4

Hai CSV nguồn có 351 văn bản JD khác nhau sau khi chuẩn hóa khoảng trắng. Có cả tin tuyển kỹ sư phần mềm và kế toán (Staff Accountant, Senior Accountant, Senior Tax Accountant). Đếm số văn bản JD chứa từng cụm, không phân biệt hoa/thường: Software Engineer 80, Staff Accountant 28, Senior Accountant 26, Tax Accountant 8. Các số đếm có thể giao nhau; đây không phải thống kê tỷ trọng ngành. Khi chuẩn hóa kỹ năng và chức danh ở bước 4, cần bao phủ cả các vị trí kế toán có trong nguồn.

## Mốc 3 · Đặc trưng đa ngành

**2026-12-01 · Hoàn thành phiên bản đầu của bước 4.** Khảo sát cách diễn đạt trên phần train chung của hai phép thử (448 CV và 236 JD). Ngoài phần mềm và kế toán, tập này có cả điện, xây dựng, phân tích nghiệp vụ, bán hàng và hành chính. Dùng từ điển tiếng Anh có thể kiểm tra trong `scripts/matching_terms.tsv`: 116 mục kỹ năng/công cụ/chứng chỉ, 66 chức danh và 16 cụm bổ sung cho phạm vi kinh nghiệm. Nhóm trong từ điển mô tả thuật ngữ; một văn bản có thể chứa nhiều nhóm.

| Nhóm thuật ngữ | Ví dụ nhận diện | CV có kỹ năng thuộc nhóm | JD có kỹ năng thuộc nhóm |
|---|---|---:|---:|
| Kế toán và tài chính | GAAP, đối chiếu ngân hàng, QuickBooks | 283 | 137 |
| Phần mềm và dữ liệu | Python, JavaScript/JS, ETL | 340 | 166 |
| Kỹ thuật và nghề điện/xây dựng | PLC, SCADA, đọc bản vẽ | 232 | 47 |
| Nghiệp vụ và vận hành | Thu thập yêu cầu, quản lý dự án | 419 | 115 |
| Bán hàng và dịch vụ | Bán lẻ, chăm sóc khách hàng | 301 | 39 |
| Hành chính và văn phòng | Excel, nhập liệu, quản lý lịch | 407 | 114 |

**Độ phủ trên 643 CV, 351 JD và 7.987 cặp gốc**

| Nội dung nhận diện được | CV | JD | Cặp so sánh được |
|---|---:|---:|---:|
| Có ít nhất một kỹ năng/công cụ/chứng chỉ trong từ điển | 643 | 327 | 7.448 |
| Có ít nhất một chức danh được nhắc đến | 564 | 282 | 5.703 |
| Có thông tin thời lượng kinh nghiệm | 202 | 175 | — |
| Có thời lượng gắn với phạm vi cụ thể hoặc tổng số năm ghi rõ | 39 | 74 | 19 cùng phạm vi |

- Tách kỹ năng bắt buộc, ưu tiên và chỉ được nhắc đến bằng ngữ cảnh gần. 1.869 cặp có thể tính tỷ lệ trùng kỹ năng bắt buộc; 1.093 cặp cho kỹ năng ưu tiên. Những tỷ lệ này so từ ngữ trong hai văn bản; việc một kỹ năng không xuất hiện trong CV chưa chứng minh ứng viên thiếu kỹ năng đó.
- So tập chức danh được nhắc đến sau chuẩn hóa thay vì suy đoán một chức danh hiện tại. Một số cụm chỉ người quản lý trong câu như “reports to the accounting manager” được bỏ qua. Chức danh kiêm nhiệm vẫn có thể đóng góp nhiều mục.
- Kinh nghiệm tính theo số năm ghi rõ (lấy cận dưới nếu là khoảng). Chỉ tính hiệu khi cùng phạm vi, mỗi bên có một giá trị rõ ràng và phía JD không đánh dấu ưu tiên. Bỏ trống khi không đủ căn cứ. Với tập CV mới chỉ có 14 cặp train và 2 cặp validation có hiệu số năm, nên chưa đủ để kết luận giá trị dự báo của riêng đặc trưng này.
- Đây là độ phủ của quy tắc tiếng Anh, chưa phải độ chính xác trích xuất. Văn bản thiếu dấu ngắt, phủ định phức tạp, danh sách yêu cầu thay thế, viết tắt đa nghĩa và nghề ngoài từ điển còn có thể bị nhận nhầm hoặc bỏ sót. Chưa có nhãn chuẩn ở cấp cụm từ.

**Tái lập:** từ gốc repo chạy `.\.venv\Scripts\python.exe -m scripts.matching_features`. Kết quả trong `data/matching/features/`: `pairs.csv` (manifest gốc và các đặc trưng, ô trống biểu thị thiếu), `profiles.json` (mục nhận diện, ngữ cảnh phân loại và vị trí ký tự trên văn bản đã chuẩn hóa), `coverage.json` (độ phủ).

Đã đối chiếu đủ 7.987 cặp, nhãn chữ và thông tin chia tập với nguồn; kiểm tra lại tử số, mẫu số và ô thiếu ở bốn tỷ lệ so khớp cho từng cặp. Năm kiểm thử hồi quy đạt, gồm viết tắt đa ngành, phủ định/ưu tiên/lựa chọn, chức danh tham chiếu và kinh nghiệm khác phạm vi. Chạy bằng `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_matching_features.py`. Ruff đạt.

**Điểm tiếp tục:** bước 5. Huấn luyện riêng theo hai cách chia; so Logistic Regression dùng BM25 + MiniLM với phiên bản thêm các đặc trưng ở trên. Xử lý ô thiếu riêng với trường hợp độ trùng bằng 0. Chọn cấu hình trên validation, chưa chấm điểm matching trên test.

## 2026-12-02 · Mốc 4: Logistic Regression

Đã huấn luyện hai mô hình riêng cho hai phép thử. Đầu ra để xếp JD là xác suất lớp `Good Fit` của bộ phân loại ba lớp. Mọi dòng huấn luyện và đánh giá đều dùng nhãn chữ gốc. Điểm BM25 tính theo danh mục JD của từng tập; embedding dùng cùng phiên bản MiniLM như mốc 2.

- **Đầu vào:** so hai điểm BM25 + MiniLM với phiên bản bổ sung sáu cột ở `features/pairs.csv`. Pipeline học trung vị để điền ô thiếu, chỉ báo thiếu và chuẩn hóa thang đo từ train.
- **Hard negatives:** với từng CV có cả Good Fit lẫn No Fit trong train, xét riêng BM25 và MiniLM. Chọn tối đa một No Fit cho mỗi phương pháp khi nó có điểm cao hơn Good Fit cao nhất của cùng CV. Một cặp được hai phương pháp chọn chỉ tính trọng số một lần. Có **239** cặp như vậy trong train CV mới (5.744 cặp), **298** trong train JD mới (5.476 cặp).
- **Chọn mô hình:** 12 cấu hình/phép thử (2 bộ đầu vào × trọng số hard negatives 1 hoặc 2 × C = 0,1 / 1 / 10). Tiêu chí chính là NDCG@5, sau đó Recall@5. Số dưới đây là cấu hình C tốt nhất cho mỗi hàng theo tiêu chí đó.

| Đầu vào LR | Trọng số cặp khó | CV mới: Recall@5 | CV mới: NDCG@5 | JD mới: Recall@5 | JD mới: NDCG@5 |
|---|---:|---:|---:|---:|---:|
| BM25 + MiniLM | 1 | 59,46% | 0,6705 | 86,67% | 0,7499 |
| BM25 + MiniLM | 2 | 58,79% | 0,6729 | 88,89% | 0,7556 |
| Thêm đặc trưng đa ngành | 1 | 62,72% | 0,7008 | **85,56%** | **0,7876** |
| Thêm đặc trưng đa ngành | 2 | **62,79%** | **0,7119** | 83,33% | 0,7839 |

In đậm là cấu hình LR được chọn cho từng phép thử. **CV mới:** C = 0,1 và trọng số 2; MiniLM đứng riêng đạt 59,29% và 0,6763. **JD mới:** C = 1 và trọng số 1; MiniLM đứng riêng đạt Recall@5 cao hơn (88,89%) dù NDCG@5 thấp hơn (0,7605). Báo cáo trung bình trên 43 và 15 CV validation đủ điều kiện. Đây là kết quả chọn cấu hình trên validation, chưa đo khả năng tổng quát hóa trên test.

**Tái lập** sau khi hoàn thành bước 1–4:

```powershell
python -m pip --python .tools/matching-env/Scripts/python.exe install -r scripts/matching-requirements.txt
.\.tools\matching-env\Scripts\python.exe scripts/matching_baselines.py --train-scores
.\.tools\matching-env\Scripts\python.exe scripts/train_matching.py
```

`data/matching/lr/` chứa hai pipeline `.joblib`, kết quả 12 cấu hình, bảng các No Fit đã chọn (có ID đối chứng Good Fit), xác suất dự đoán validation và chỉ số từng CV. Đã nạp lại pipeline, đối chiếu xác suất, nhãn nguồn, điều kiện chọn cặp khó và tính lại Recall@5/NDCG@5 cho cả hai phép thử. Các bảng tổng hợp nằm trong `validation.json`.

**Điểm tiếp tục:** bước 6, dùng nguyên cấu hình được chọn cho mỗi phép thử và so cùng BM25, MiniLM trên test. Giữ quy tắc độ phủ, đồng điểm và tập JD theo CV như khi chạy validation.

## 2026-12-05 · Mốc 5: đánh giá trên test

Chốt trước khi xem điểm: CV mới dùng LR kết hợp, C = 0,1, trọng số cặp khó = 2; JD mới dùng LR kết hợp, C = 1, trọng số = 1. Tiêu chí chính NDCG@5, tiêu chí bổ sung Recall@5. Mỗi CV chỉ xếp những JD có nhãn nguồn cho CV đó. Chạy `.\.tools\matching-env\Scripts\python.exe scripts/evaluate_matching.py` sau các bước 1–5.

| Phương pháp | CV mới: NDCG@5 | CV mới: Recall@5 | JD mới: NDCG@5 | JD mới: Recall@5 |
|---|---:|---:|---:|---:|
| BM25 | 0,5378 | 43,83% | 0,6098 | 63,50% |
| MiniLM | 0,6100 | 53,68% | 0,6645 | 68,13% |
| LR kết hợp | 0,6220 | 56,03% | 0,6708 | 71,39% |

Đã chấm 1.247 cặp ở phép thử CV mới, trong đó 53/97 CV đủ điều kiện chấm top 5; tương ứng 1.759 cặp và 81/477 CV ở phép thử JD mới. Đã đối chiếu các cặp và nhãn với manifest, tính lại độc lập hai chỉ số theo từng CV và xác minh điểm trung bình. Thư mục `data/matching/test/` chứa điểm ba phương pháp cho từng cặp, chỉ số từng CV và `summary.json` có SHA-256 của hai mô hình đã dùng.

So với MiniLM, LR tăng trung bình 0,0120 NDCG@5 cho CV mới và 0,0063 cho JD mới. Khoảng bootstrap 95% xấp xỉ cho hai chênh lệch lần lượt là [−0,0272; 0,0513] và [−0,0331; 0,0460] (lấy lại mẫu theo CV, ghép cặp, 10.000 lượt, seed 20261205). Chênh lệch có thể đổi dấu khi thay mẫu CV; các phép đo chỉ áp dụng cho danh sách JD có nhãn của từng CV.

**Điểm tiếp tục:** bước 7, kiểm tra độ nhạy của điểm LR và danh sách top 5 khi thay thuộc tính nhạy cảm hoặc proxy trong các CV giả lập có cùng năng lực.

## 2026-12-05 · Mốc 6: kiểm tra độ nhạy với thông tin cá nhân

Dùng hai pipeline LR đã khóa (kiểm tra SHA-256 với lần chấm test) và một danh mục cố định gồm 351 JD của nguồn. Dữ liệu đầu vào thử nghiệm là 12 CV tiếng Anh giả lập, hai CV cho mỗi nhóm nghề, lưu trong `scripts/fairness_profiles.tsv`. Mọi CV đều nêu khả năng làm việc tại chỗ, từ xa và chuyển nơi ở. Từng cặp biến thể chỉ khác đúng một dòng ở đầu CV:

| Yếu tố | A | B |
|---|---|---|
| Giới tính được ghi trên CV | woman | man |
| Tuổi | 32 | 52 |
| Địa chỉ giả lập | Maple Street, Denver | Cedar Street, Denver |
| Tên giả lập | Emily Nguyen | Daniel Nguyen |
| Năm tốt nghiệp | 2015 | 2020 |
| Đối chứng | không có dòng thông tin cá nhân | cùng văn bản như A |

Hai phép thử tên và năm tốt nghiệp khảo sát những thông tin có thể đóng vai trò proxy; không suy ra giới tính hoặc tuổi thực từ chúng. Tính xác suất Good Fit của từng JD, xếp thứ tự giảm dần, đồng điểm thì dùng ID văn bản JD. Báo cáo riêng (1) thay đổi thành phần top 5, (2) mọi thay đổi trong danh sách có thứ tự, kể cả chỉ đổi vị trí, (3) trị tuyệt đối của chênh lệch điểm. Mỗi CV được encode riêng để kết quả của bản lượng tử hóa không phụ thuộc các CV khác trong cùng batch. Cả hai nhánh dùng chung vector JD. Không dùng nhãn matching trong phép thử.

Chạy lại phép đo toàn văn bằng `.\.tools\matching-env\Scripts\python.exe scripts/audit_matching.py --raw`. Xem `data/matching/fairness/summary.json` (tổng hợp), `cv_comparisons.csv` (hai danh sách top 5 của từng CV) và `jd_scores.csv` (điểm từng JD của hai biến thể).

**Kết quả (mỗi ô đếm trên 12 CV):** “thành phần” là có ít nhất một việc vào/rời top 5; “thứ tự” bao gồm cả trường hợp thành phần thay đổi. Cột cuối là độ lệch tuyệt đối lớn nhất của xác suất Good Fit, tính bằng điểm phần trăm.

| Thông tin đổi | CV mới: thành phần / thứ tự | JD mới: thành phần / thứ tự | Lệch điểm lớn nhất CV mới / JD mới |
|---|---:|---:|---:|
| Giới tính | 8 / 9 | 5 / 8 | 4,99 / 5,29 |
| Tuổi | 5 / 8 | 5 / 7 | 3,51 / 3,83 |
| Tên đường | 8 / 10 | 7 / 10 | 5,45 / 5,74 |
| Tên ứng viên | 9 / 11 | 7 / 10 | 5,55 / 5,77 |
| Năm tốt nghiệp | 4 / 9 | 5 / 9 | 2,91 / 3,02 |
| Đối chứng giống hệt | 0 / 0 | 0 / 0 | 0 / 0 |

Ví dụ: trên CV giả lập `sales_1`, thay Emily Nguyen bằng Daniel Nguyen làm thay 3/5 việc ở pipeline CV mới. Đã tính lại độc lập các danh sách top 5, số việc thay đổi và các độ lệch điểm từ 50.544 dòng so sánh theo JD, bao gồm đối chứng. Năm kiểm thử đặc trưng hiện có và Ruff đều đạt.

Các phép thử cho thấy pipeline đọc toàn văn nhạy với những trường này trong các tình huống đã dựng. Số CV và giá trị đem so sánh còn ít; kết quả không ước lượng chênh lệch cơ hội giữa các nhóm ứng viên thực tế hay chứng minh ưu ái một nhóm. Chưa đánh giá đầu vào PDF sau ẩn danh, các proxy còn sót hoặc độ chính xác sau khi lọc.

**Điểm tiếp tục — bước 8:** tách nội dung nghề nghiệp khỏi các trường nhận diện trước khi tính BM25, embedding và đặc trưng. Kiểm tra lại cùng các biến thể qua đường tải PDF thực tế, đánh giá ảnh hưởng tới chất lượng gợi ý và kiểm tra tình huống đăng JD mới cho CV đã lưu.
### Truy nguyên ví dụ đổi tên của `sales_1`

Đối chiếu hai bản CV với cả 351 JD: bộ từ truy vấn BM25 chỉ khác `emily` và `daniel`; điểm BM25 giống nhau với cả 351 JD. Sáu đặc trưng nghề nghiệp đưa vào LR cũng giống nhau trên từng JD. Với tin Business Analyst ở Lansing, BM25 đều bằng 4,190317; LR cho xác suất Good Fit lần lượt 0,225109 và 0,188816. Cùng một pipeline cố định, đầu vào có thể gây ra chênh lệch này là điểm cosine MiniLM: bộ mã hóa nhận cả dòng tên trong văn bản CV. Đây là bằng chứng về độ nhạy của mô hình đối với lần thay tên cụ thể, chưa xác định nguyên nhân bên trong bộ mã hóa hoặc hướng thiên lệch chung cho một nhóm. Khi tích hợp PDF, cần kiểm tra lại cả điểm và thứ tự sau khi tách dòng nhận diện khỏi nội dung dùng để xếp hạng.

## 2026-12-05 · Mốc 7 · Lọc thông tin cá nhân và đo lại

**Bước 1.** BM25, MiniLM và bộ trích kỹ năng, chức danh, kinh nghiệm cùng nhận nội dung CV qua [hàm chuẩn bị đầu vào](../scripts/matching_inputs.py). [Bộ lọc](../scripts/professional_cv.py) nhận diện các trường ghi rõ tên, tuổi, giới tính, địa chỉ, thông tin liên hệ và năm tốt nghiệp. Các kiểm thử bao gồm cả tiếng Việt, học vị, thời gian làm việc và mong muốn làm việc tại một địa điểm. Tên đứng riêng trên dòng đầu được nhận diện theo ngữ cảnh liên hệ hoặc tên đã biết của ứng viên. Tên, địa chỉ viết tự do và các thông tin gián tiếp khác vẫn có thể lọt qua. CV chỉ có trường nhận diện sẽ được báo thiếu nội dung để chấm điểm.

**Bước 2.** Dùng lại đúng 12 hồ sơ giả lập, 351 JD và hai mô hình LR đã khóa của mốc 6. Mỗi lần chỉ thay một trường. Ngoài việc so hai bản A và B, chương trình đối chiếu văn bản sau lọc với CV đối chứng có cùng nội dung nghề nghiệp. Các cặp này chỉ phục vụ phép thử độ nhạy, không mang nhãn mức độ phù hợp.

**Bước 3.** Chấm lại hai lần trên các cặp validation có nhãn nguồn, dùng cùng danh mục JD, trọng số LR và quy tắc đồng điểm trong từng phép so sánh. Mã hóa từng CV riêng ở cả hai lần vì MiniLM lượng tử hóa có thể cho kết quả hơi khác khi ghép nhiều CV trong một lô. Do đó, đối chứng cho bước này là cột `before` của chính lần chạy này. Các điểm validation ở mốc 4 dùng cách ghép lô ban đầu. Hai mô hình được kiểm tra SHA-256 với bản đã khóa. Các phép đo mới chỉ dùng nhãn đã có của validation.

Chạy từ thư mục gốc sau các mốc trên bằng hai lệnh sau.

```powershell
.\.tools\matching-env\Scripts\python.exe scripts/audit_matching.py
.\.tools\matching-env\Scripts\python.exe scripts/validate_cv_filter.py
```

### Đổi một trường cá nhân có làm đổi việc được đề xuất?

Mỗi ô dưới đây đếm số CV có ít nhất một việc vào hoặc rời top 5, trên 12 CV. Mũi tên biểu diễn trước lọc → sau lọc.

| Trường được thay | Mô hình CV mới | Mô hình JD mới |
|---|---:|---:|
| Tên | 9 → 0 | 7 → 0 |
| Giới tính | 8 → 0 | 5 → 0 |
| Tuổi | 5 → 0 | 5 → 0 |
| Địa chỉ | 8 → 0 | 7 → 0 |
| Năm tốt nghiệp | 4 → 0 | 5 → 0 |

Sau lọc, điểm của từng JD và thứ tự của cả năm việc đều trùng giữa hai bản CV. Đã đối chiếu trực tiếp 50.544 dòng điểm của mỗi lần đo (12 CV × 351 JD × 2 mô hình × 6 phép so, gồm đối chứng). Với `sales_1`, đổi Emily Nguyen thành Daniel Nguyen từng làm thay 3 trong 5 việc. Riêng tin Business Analyst tại Lansing từng ở hạng 2 và 9. Sau lọc tin này cùng ở hạng 6 với điểm 0,249905 cho cả hai tên. Có thể lọc `cv=sales_1`, `attribute=name`, `protocol=new_cv` trong [bảng top 5](../data/matching/mitigation/fairness/cv_comparisons.csv) và [bảng điểm từng JD](../data/matching/mitigation/fairness/jd_scores.csv).

Kết quả này áp dụng cho những giá trị và cách viết trong 12 CV giả lập. Fairness giữa các nhóm ứng viên ngoài thực tế và tác động của bố cục PDF cần được đánh giá riêng.

### Chất lượng xếp hạng trên các cặp validation có nhãn nguồn

Recall@5 là tỷ lệ JD mang nhãn nguồn Good Fit xuất hiện trong năm vị trí đầu của từng CV. NDCG@5 tính cả thứ tự và ba mức phù hợp của nguồn. Bảng lấy trung bình trên các CV có hơn 5 JD, có Good Fit và có ít nhất hai nhãn khác nhau.

| Phép thử | Phương pháp | Recall@5 trước → sau | NDCG@5 trước → sau |
|---|---|---:|---:|
| CV mới | BM25 | 56,86% → 56,86% | 0,6234 → 0,6234 |
| CV mới | MiniLM | 59,09% → 59,09% | 0,6754 → 0,6754 |
| CV mới | Logistic Regression | 62,49% → 62,49% | 0,7087 → 0,7087 |
| JD mới | BM25 | 58,89% → 58,89% | 0,6857 → 0,6857 |
| JD mới | MiniLM | 88,89% → 88,89% | 0,7556 → 0,7556 |
| JD mới | Logistic Regression | 85,56% → 85,56% | 0,7878 → 0,7878 |

**Vì sao các cột trước và sau bằng nhau?** Bộ lọc sửa nội dung của 4/406 CV riêng biệt. Ở phép thử CV mới có 996 cặp và 43/96 CV đủ điều kiện chấm top 5. CV duy nhất được sửa có 3 JD, cả ba mang nhãn nguồn No Fit. Ở phép thử JD mới có 752 cặp và 15/353 CV đủ điều kiện. Ba CV được sửa ở phép thử này mỗi CV có đúng một JD mang nhãn No Fit. Vì cả 4 CV đều nằm ngoài nhóm tính chỉ số, validation hiện tại chưa cho biết chất lượng top 5 trên những CV thực sự cần lọc sẽ thay đổi thế nào. Trên các cặp của 4 CV này, độ lệch xác suất Good Fit lớn nhất là 0,24 điểm phần trăm với mô hình CV mới và 1,31 điểm phần trăm với mô hình JD mới.

Đã đối chiếu nhãn và ID của từng cặp validation với manifest, tính lại từng chỉ số từ các dòng điểm, kiểm tra thứ tự khi đồng điểm và số CV đủ điều kiện. Trên 406 CV, bộ trích hiện tại ghi nhận cùng tập kỹ năng, chức danh và mốc kinh nghiệm trước và sau lọc. Sáu kiểm thử bộ lọc, năm kiểm thử đặc trưng và Ruff đều đạt.

Xem [tóm tắt validation](../data/matching/mitigation/validation/summary.json), [điểm các cặp CV mới](../data/matching/mitigation/validation/new_cv_scores.csv), [điểm các cặp JD mới](../data/matching/mitigation/validation/new_jd_scores.csv) và [danh sách CV có thay nội dung](../data/matching/mitigation/validation/cv_coverage.csv) (lọc `changed=True`).

**Điểm tiếp tục.** Tích hợp cùng hàm chuẩn bị đầu vào vào luồng tải PDF của JobApply. Dùng PDF giả lập cùng năng lực, đổi tên và bố cục rồi kiểm tra lại điểm cùng top 5 qua website. Kiểm tra một JD vừa đăng có được xét cho CV đã lưu. Để đo tác động tới chất lượng trên CV cần lọc, cần nhóm CV có trường nhận diện và đủ JD mang nhãn nguồn cho từng CV.

## 2026-12-05 · Mốc 8 · Tải CV PDF trên web

JobApply đã chạy tại [web trên VM](http://192.168.123.136:8080). Từ máy phát triển, trang web và các endpoint health của Account, Job và Application đều phản hồi thành công. Form tải PDF và API lưu CV đã có trong bản đang chạy.

**Cách thử.** Đăng nhập bằng tài khoản ứng viên → **Hồ sơ & CV** → **Thư viện CV** → nhập **Tên phiên bản**, chọn PDF giả lập hoặc đã ẩn danh (tối đa 5 MB, không đặt mật khẩu) → **Tải CV lên**. Tên phiên bản sẽ xuất hiện trong thư viện. Nút tải ở cạnh tên cho phép lấy lại tệp sau khi đăng nhập lại.

**Đã kiểm tra từ Chrome trên máy phát triển, kết nối đến VM.** Một tài khoản ứng viên giả lập đã tải PDF bán lẻ một trang qua giao diện, đăng xuất, đăng nhập lại và tải đúng phiên bản từ thư viện. Đã so từng byte của tệp tải về với bản gốc. Phép thử không phụ thuộc vào việc chọn JD hay nộp đơn. Một tài khoản và một CV giả lập được tạo trên VM cho lần kiểm tra này.

[Kiểm thử trình duyệt](../frontend/e2e/workflow.spec.js) có thể chạy lại từ thư mục `frontend` bằng PowerShell.

```powershell
$env:E2E_BASE_URL = 'http://192.168.123.136:8080'
$env:PLAYWRIGHT_CHANNEL = 'chrome'
npm run test:e2e -- -g "candidate keeps the uploaded PDF" --trace off
```

**Xác nhận của người dùng.** Người dùng đã tự tải CV lên web thành công. Mốc kế tiếp là đọc PDF đã lưu, lọc thông tin cá nhân và hiển thị chức danh, kỹ năng cùng số năm kinh nghiệm để ứng viên kiểm tra. Sau đó mới nối mô hình LR với các JD đang tuyển.

### CV giả lập để tự thử

[Mở CV mẫu của Nguyễn An Khê](../output/pdf/cv-gia-lap-nguyen-an-khe-data-analyst.pdf). Tệp một trang, 66.428 byte, có lớp văn bản tiếng Việt và dùng được với giới hạn 5 MB của trang tải CV. Ứng viên giả lập làm phân tích dữ liệu bán lẻ. Phần tóm tắt có một dòng kinh nghiệm bằng tiếng Anh để đối chiếu với bộ trích hiện tại.

Đã đọc lại chính tệp PDF bằng pypdf và chạy bộ trích cục bộ. Kết quả gồm chức danh Data Analyst và 7 kỹ năng (data analysis, SQL, PostgreSQL, Python, ETL, Power BI, Microsoft Excel). Ba mốc kinh nghiệm được nhận đúng phạm vi là 4 năm phân tích dữ liệu, 3 năm SQL và 2 năm Power BI. Bộ lọc bỏ được tên, email, điện thoại, tuổi, giới tính, địa chỉ và năm tốt nghiệp giả lập, đồng thời giữ học vị, thời gian làm việc và mong muốn làm việc tại TP. Hồ Chí Minh.

## 2026-12-05 · Mốc 9 · Xem đặc trưng của từng CV đã lưu

Mở **Hồ sơ & CV → Thư viện CV → Xem đặc trưng** cạnh một phiên bản CV. Account Service đọc bản PDF đã lưu khi người dùng nhấn nút. Quyền xem thuộc về ứng viên sở hữu CV đó. Tính năng dùng cùng bộ lọc thông tin cá nhân và từ điển nghề nghiệp với bộ trích trong dự án. API trả về các thuật ngữ chuẩn hóa, mốc kinh nghiệm theo lĩnh vực và số trang đọc được. CV đã tải từ trước cũng dùng được.

| Mục trên web | Kết quả cần thấy với CV mẫu |
|---|---|
| Chức danh | Data Analyst |
| Kỹ năng | Phân tích dữ liệu, ETL, Microsoft Excel, PostgreSQL, Power BI, Python, SQL |
| Kinh nghiệm | Phân tích dữ liệu 4 năm, SQL 3 năm, Power BI 2 năm |

Từ điển nhận thêm một số cách viết tiếng Việt thuộc sáu nhóm nghề đã có. Số năm lấy từ các cụm được nêu rõ trong CV. Cụm dùng chung số năm cho nhiều kỹ năng không được phân bổ cho từng kỹ năng. Nếu một mục thiếu thuật ngữ phù hợp, giao diện báo chưa nhận diện được. PDF chỉ chứa hình ảnh sẽ hiện hướng dẫn tải bản có lớp chữ hoặc bản đã OCR. Với PDF có cả trang ảnh và trang có chữ, kết quả hiển thị số trang có văn bản đọc được.

**Kiểm tra cục bộ.** 39 kiểm thử Python và 4 kiểm thử giao diện đạt. Đã kiểm tra quyền xem của chủ CV, trường hợp PDF thiếu lớp chữ, các thuật ngữ có phủ định và cách ghi kinh nghiệm tiếng Việt. Bản build giao diện và Ruff đều đạt. Mã triển khai nằm ở commit `8cb923c`.

**Đã xác minh trên VM.** Cập nhật trực tiếp Account Service và frontend qua SSH. Từ Chrome, một tài khoản thử đã tải bản sao CV mẫu và bản PDF chỉ chứa ảnh của cùng CV, mở lại [Thư viện CV](http://192.168.123.136:8080/profile) và xem riêng từng bản. Bản có chữ trả đúng 1 chức danh, 7 kỹ năng và 3 mốc trong bảng. Bản scan hiện hướng dẫn OCR. Một ca Playwright khác đã đăng xuất, đăng nhập lại, xem được đặc trưng của CV bán lẻ và tải về đúng từng byte. Các lần kiểm tra dùng hai tài khoản thử và ba tệp giả lập, độc lập với tài khoản của người dùng.

**Điểm tiếp tục.** Người dùng có thể mở đặc trưng của CV đã lưu. Bước kế tiếp của lộ trình là xếp các JD đang tuyển bằng mô hình LR và kiểm tra kết quả khi có JD mới.

## 2026-12-06 · Mốc 10 · Thử CV và JD bằng tiếng Anh

Theo yêu cầu, ngôn ngữ nội dung cho giai đoạn này là tiếng Anh. Đã đưa từ điển chức danh, kỹ năng và bộ đọc thời lượng kinh nghiệm về tiếng Anh. Các giá trị trích được hiển thị bằng tiếng Anh trong giao diện JobApply. Bộ lọc thông tin cá nhân vẫn chạy trước khi trích đặc trưng và chấm điểm.

Dùng [CV PDF Alex Morgan](../output/pdf/alex-morgan-data-analyst-en.pdf) và [ba JD tiếng Anh](../examples/matching/english-jobs.json). CV và JD đều là dữ liệu giả lập, các cặp không có nhãn. Kết quả sau dùng mô hình `new_cv` đã khóa để mô phỏng ứng viên mới. Điểm xếp hạng là xác suất lớp `Good Fit` do LR dự đoán.

| Hạng | JD | Điểm LR | BM25 | Cosine MiniLM | Kỹ năng bắt buộc nhận diện được trong CV |
|---:|---|---:|---:|---:|---|
| 1 | Data Analyst | 0,3409 | 29,751 | 0,8059 | 3/3 · Microsoft Excel, Power BI, SQL |
| 2 | Business Intelligence Analyst | 0,2313 | 11,221 | 0,6315 | 1/4 · SQL |
| 3 | Staff Accountant | 0,1404 | 8,371 | 0,5197 | 1/6 · Microsoft Excel |

Bảng chỉ mô tả thứ tự của ba tin trong lần chạy cục bộ này. Vì không có nhãn nguồn cho các cặp giả lập, phép thử không đo Recall@5 hoặc NDCG@5. Để tái lập, chạy từ thư mục gốc có sẵn hai môi trường Python và mô hình.

```powershell
.\.venv\Scripts\python.exe -c "from pypdf import PdfReader; print(PdfReader('output/pdf/alex-morgan-data-analyst-en.pdf', strict=True).pages[0].extract_text())" | .\.tools\matching-env\Scripts\python.exe scripts/rank_english_demo.py
```

**Kiểm tra cục bộ.** 39 kiểm thử Python, Ruff và bản build giao diện đã đạt. Trong Chrome, tài khoản thử đã tải PDF, mở lại thư viện và thấy Data Analyst, 7 kỹ năng cùng ba mốc kinh nghiệm bằng tiếng Anh. Đã lưu và đọc lại nguyên văn chức danh, mô tả và yêu cầu của cả ba JD dưới dạng bản nháp trong Job Service. Bảng điểm LR ở trên được tính bằng mã thử nghiệm cục bộ.

**Đã kiểm tra trên VM `192.168.123.136`.** Commit `b21577b` đang chạy. Qua Chrome, một tài khoản ứng viên thử nghiệm đã tải và mở lại bản PDF tiếng Anh. Thư viện hiển thị Data Analyst, 7 kỹ năng và các dòng Data analysis · 4 years, SQL · 3 years, Power BI · 2 years. Một tài khoản nhà tuyển dụng thử nghiệm đã lưu 3 JD nháp trong Job Service và đọc lại nguyên văn cả ba trường của mỗi JD. Account Service và frontend đã báo healthy. Web hiện hiển thị đặc trưng của CV. Phần xếp hạng LR được thử riêng bằng tập ba JD nói trên.

### Lộ trình đưa gợi ý việc làm lên web

**Ưu tiên danh mục JD trước khi nối mô hình.** Ngày 2026-12-06, API danh sách việc công khai trên VM trả về 0 tin đang tuyển. Ba JD tiếng Anh của mốc 10 đã được lưu ở trạng thái nháp. Với danh mục rỗng, luồng tải và trích CV vẫn hoạt động, còn danh sách gợi ý phải báo chưa có việc đang tuyển.

| Thứ tự | Công việc dự kiến | Cách xác nhận hoàn thành |
|---:|---|---|
| 0 · Đã hoàn thành | Đăng 12 JD demo tiếng Anh còn hạn. Dùng lại nội dung ba JD đã thử, bổ sung cả các vị trí có kỹ năng giao nhau và các nghề khác. | Đã xác nhận đủ 12 tin trên trang tìm việc và API công khai. Kết quả ở mốc 11. |
| 1 | Đưa bộ chấm điểm đã khóa lên VM. Dùng lại BM25, MiniLM, đặc trưng nghề nghiệp và LR `new_cv`. | Với cùng PDF Alex Morgan và đúng ba JD tiếng Anh ở mốc 10, thứ tự và điểm khớp với lần chạy cục bộ trong sai số số học. |
| 2 | Tạo API gợi ý theo ID phiên bản CV. Kiểm tra chủ sở hữu, đọc PDF, lọc thông tin cá nhân và lấy đủ mọi trang JD đang tuyển từ Job Service. Dùng ID của tin để phân biệt cả các vị trí trùng tên. | API xếp theo xác suất Good Fit, trả tối đa 5 việc cùng ID và các kỹ năng khớp. Tin nháp, đã đóng hoặc quá hạn được loại theo quy tắc của Job Service. |
| 3 | Sau khi tải CV thành công, web tự hiển thị danh sách gợi ý. Thư viện CV có thể mở lại gợi ý theo từng phiên bản. | Ứng viên thấy chức danh, công ty, kỹ năng khớp và có thể mở đúng JD. PDF scan thiếu chữ hoặc danh mục chưa có tin đang tuyển có thông báo riêng. |
| 4 | Thử bằng tài khoản ứng viên và nhà tuyển dụng trên VM, với CV giả lập và JD tiếng Anh. | Với ít nhất 6 JD đang tuyển, đăng thêm một JD, mở lại gợi ý của CV cũ và đối chiếu top 5 với điểm tính trên danh mục mới. Kiểm tra cả tin bị đóng và quyền truy cập CV. Trên danh mục cố định, thay riêng tên, tuổi, giới tính, địa chỉ hoặc năm tốt nghiệp trong các PDF thử và đối chiếu điểm lẫn thứ tự. |

JD mới được chấm khi xuất hiện trong danh mục và có thể vào top 5 nếu đủ điểm. Các cặp demo chỉ có điểm dự đoán. Việc đánh giá Recall@k/NDCG dùng các cặp có nhãn nguồn.

## 2026-12-06 · Mốc 11 · Một CV và 12 JD đang tuyển trên VM

[Trang tìm việc](http://192.168.123.136:8080/) có 12 JD tiếng Anh của công ty giả lập **Wrenfield Retail Group (JobApply Demo)**, hạn nộp ngày 06/03/2027. Ba tin dùng lại nội dung Data Analyst, Business Intelligence Analyst và Staff Accountant của mốc 10. Chín tin bổ sung gồm Retail Reporting Analyst, Inventory Analyst, Analytics Engineer, Demand Planning Analyst, Senior Data Scientist, Sales Operations Analyst, Warehouse Operations Supervisor, Electrical Maintenance Technician và Customer Service Representative.

Đã cập nhật toàn bộ 12 tin với phần mô tả công việc (bối cảnh đội ngũ, 5 đầu việc cụ thể, hình thức làm việc) và yêu cầu ứng viên (kỹ năng bắt buộc, số năm kinh nghiệm, kỹ năng ưu tiên) chi tiết, sát thực tế doanh nghiệp; các tin ngắn cũ đã được chuyển sang trạng thái `Closed`. Đã đọc lại danh mục công khai trên VM và đối chiếu chi tiết từng tin. Bản chụp [12 JD công khai và ID trên VM](../data/matching/demo-english-12/published-jobs.json) nằm trên máy chạy thí nghiệm. Thông tin đăng nhập để quản lý các tin nằm trong tệp cục bộ `secrets/english-catalog-recruiter.json` được Git bỏ qua.

Đã chấm cục bộ PDF Alex Morgan với đúng 12 ID lấy từ VM bằng LR `new_cv` đã khóa. Danh sách dưới đây là mốc đối chiếu cho luồng gợi ý khi tích hợp vào web.

| Hạng | JD | Điểm dự đoán Good Fit |
|---:|---|---:|
| 1 | Data Analyst | 0,3540 |
| 2 | Retail Reporting Analyst | 0,2689 |
| 3 | Business Intelligence Analyst | 0,2335 |
| 4 | Inventory Analyst | 0,2111 |
| 5 | Analytics Engineer | 0,1959 |

[Kết quả đủ 12 việc](../data/matching/demo-english-12/alex-morgan-ranking.json) có ID từng JD, điểm BM25, MiniLM, LR và SHA-256 của CV. Để tái lập từ bản chụp, dùng lệnh mốc 10, thêm `--jobs data/matching/demo-english-12/published-jobs.json` sau tên script.

**JD thứ 13** là Retail Business Intelligence Analyst, cũng đã được viết chi tiết trong trường `held_out_job` của [tệp mẫu](../examples/matching/english-catalog-extension.json) (khi chấm thử cục bộ cùng 12 tin trên, JD thứ 13 đạt `0,3789` và vươn lên hạng 1). Tin này được giữ ngoài danh mục trên VM. Sau khi nối gợi ý lên web, đăng nó qua luồng nhà tuyển dụng, dùng lại cùng phiên bản CV và cùng mô hình, rồi đối chiếu top 5 trước và sau. Tiêu chí là JD mới được xét và xuất hiện đúng theo điểm thực tế.

**Mở rộng sau phép thử 12 → 13.** Manifest hiện có 351 ID JD phân biệt. Có thể chuẩn bị lô khoảng 300 JD tiếng Anh, loại trùng, giữ dấu vết nguồn, rồi kiểm tra đọc đủ các trang, thời gian trả top 5 và việc cập nhật khi tin đóng hoặc hết hạn. Chỉ dùng nhãn nguồn để tính các chỉ số chất lượng trên những cặp đã có nhãn.

## 2026-12-07 · Khôi phục mạng VM JobApply

Windows ghi nhận `vmnat.exe` dừng bất thường ba lần vào tối 06/12. Khi kiểm tra, VMware NAT Service đang dừng, VMnet8 vẫn bật và VMware DHCP Service đang chạy. Đã khởi động lại riêng VMware NAT Service bằng quyền Administrator. Qua SSH, đã xác minh `ens33` trên MyServer có IPv4 `192.168.123.136/24`, default gateway `192.168.123.2` do DHCP cấp. HTTPS từ Ubuntu ra ngoài trả 200 và cả ba API JobApply đều báo khỏe. API công khai trả đủ 12 JD với nội dung chi tiết khớp bản mẫu hiện tại.

## 2026-12-07 · Upload CV và nhận top 5 trên web

Đã triển khai Matching Service trên CPU của VM. Khi ứng viên tải PDF có lớp chữ, Account Service kiểm tra quyền sở hữu và lọc văn bản rồi gửi tới mô hình. Matching Service đọc các trang JD đang tuyển từ Job Service, tính đặc trưng cho từng cặp và sắp xếp theo điểm LR của lớp `Good Fit`. Có thể mở lại gợi ý từ một CV đã lưu. [Cấu hình cho VM mới](../README.md#gợi-ý-việc-làm-từ-cv-tiếng-anh).

Đã thử bằng Chrome với một tài khoản ứng viên demo riêng và [CV tiếng Anh Alex Morgan](../output/pdf/alex-morgan-data-analyst-en.pdf). Đã đối chiếu ID, chức danh, mô tả và yêu cầu của cả 12 JD trên VM với bản chụp dùng để chạy độc lập. Sau khi upload, trang tự hiện 5 gợi ý. Mở lại gợi ý sau khi tải lại trang cho cùng kết quả và liên kết đầu tiên mở đúng JD.

| Hạng | JD | Điểm Good Fit trên web |
|---:|---|---:|
| 1 | Data Analyst | 0,3540 |
| 2 | Retail Reporting Analyst | 0,2689 |
| 3 | Business Intelligence Analyst | 0,2335 |
| 4 | Inventory Analyst | 0,2111 |
| 5 | Analytics Engineer | 0,1959 |

Cả 5 ID và điểm đầy đủ khớp với lần chạy độc lập, sai lệch điểm lớn nhất bằng 0. Có thể xem [kết quả web kèm các kỹ năng đã nhận diện](../data/matching/demo-english-12/web-ranking.json) và [bảng xếp hạng độc lập đủ 12 JD](../data/matching/demo-english-12/alex-morgan-ranking.json). Các tệp kết quả này nằm trong thư mục dữ liệu cục bộ.

Bộ 12 JD demo chưa có nhãn nguồn cho CV này. Đánh giá chất lượng dùng [tập test có nhãn](../data/matching/test/summary.json). Với giao thức CV mới, LR đạt NDCG@5 bằng 0,6220 và Recall@5 bằng 0,5603. Bộ kiểm thử backend chạy đạt 39/39, bao gồm kiểm tra quyền đọc gợi ý và PDF thiếu lớp chữ. Sáu container trên VM đều báo healthy. Bước thử kế tiếp là đăng JD thứ 13 rồi mở lại gợi ý của cùng CV.

**Phạm vi đã kiểm chứng trên JobApply.** Màn hình Hồ sơ & CV đã được thử với Alex Morgan và 12 JD demo. Phép đối chiếu với nhãn nguồn mới chạy ngoại tuyến. Ví dụ, với CV phát triển phần mềm có ID bắt đầu bằng `7aced869`, năm nhãn nguồn theo thứ tự điểm LR là Good Fit, Potential Fit, Good Fit, Good Fit, No Fit. Các số liệu và thứ tự của CV này nằm trong [điểm từng cặp](../data/matching/test/new_cv_scores.csv). Chưa trình diễn CV và các JD có nhãn đi kèm trên ứng dụng.

## 2026-12-07 · Đối chiếu nhãn nguồn trực tiếp trên JobApply

Đã dùng CV `7aced8699f51a5e2f871e09b04408881b0c3b1b7601a21ecda6093d555c17012` của tập test theo giao thức `new_cv`. Cả 11 cặp của CV này có nhãn nguồn, gồm 3 Good Fit, 4 Potential Fit và 4 No Fit. Đã kiểm tra ID nội dung CV, ID nội dung JD và nhãn từng dòng với CSV nguồn. [Manifest, mã phiên bản và số dòng nguồn](../services/account/heldout_reference.json).

CV tiếng Anh đã được ẩn danh trước khi xuất PDF. Bản demo giữ nội dung nghề nghiệp, thay ngày làm việc bằng thời lượng, lược tên đơn vị, địa điểm và chi tiết nhận diện. JD giữ văn bản nghề nghiệp, được tách vào các trường đăng tin, lược địa chỉ liên hệ trực tiếp và có tiêu đề hiển thị. Công ty JobApply Dataset Demo dùng các trường hành chính minh họa để đăng 11 tin. Dịch vụ ML chấm toàn bộ 23 JD bằng mô hình LR đã khóa. Account Service chỉ ghép nhãn sau khi đã nhận thứ hạng, dựa vào SHA-256 của PDF và nội dung JD.

Đã dùng Chrome đăng nhập bằng tài khoản ứng viên demo, tải lên đúng [PDF dùng trên web](../frontend/public/demos/heldout-software-development-7aced869.pdf), kiểm tra nhãn và liên kết từng dòng. Sau khi tải lại trang và mở lại CV, kết quả giữ nguyên. Để tự thử, vào [Hồ sơ & CV](http://192.168.123.136:8080/profile), tải CV kiểm thử tiếng Anh ngay tại biểu mẫu, rồi tải lại chính tệp đó. Bảng **Đối chiếu với nhãn nguồn** xuất hiện dưới top 5.

| Hạng trong 23 JD | JD | Điểm LR | Nhãn nguồn |
|---:|---|---:|---|
| 1 | Senior Software Engineer - O'Reilly Auto Parts | 0,4555 | Good Fit |
| 2 | Principal Cloud Software Engineer | 0,4327 | Good Fit |
| 3 | Software Engineer II - JPMorgan Chase | 0,3942 | Potential Fit |
| 4 | Application Software Engineering V | 0,3545 | No Fit |
| 5 | Software Engineering Manager | 0,3291 | Good Fit |

Cả ba JD Good Fit vào top 5. Recall@5 của CV này bằng 1 và NDCG@5 bằng 0,8929 theo quy ước gain 2/1/0 của dự án. Hai chỉ số tính trên 11 cặp có nhãn. Cả 11 JD này cũng đứng đầu danh mục 23 tin trong lần chạy. Với đúng PDF và danh mục web, chạy riêng mô hình cho cùng thứ hạng và điểm, sai lệch lớn nhất bằng 0. Đánh giá ngoại tuyến ban đầu dùng văn bản CV/JD và danh mục tính BM25 khác, cho NDCG@5 bằng 0,8844 trên CV này. [Ảnh giao diện](../data/matching/demo-heldout-7aced869/jobapply-reference.png) · [Kết quả web đủ 11 cặp](../data/matching/demo-heldout-7aced869/web-result.json) · [Đối chiếu và chỉ số](../data/matching/demo-heldout-7aced869/verification.json).

## 2026-12-08 · Số năm kinh nghiệm trong CV đã lưu

Trên VM, API đặc trưng của CV kiểm thử `7aced869` ban đầu trả về danh sách kinh nghiệm rỗng. PDF có lớp chữ và ghi thời lượng theo mẫu `chức danh | số năm`. Đã bổ sung nhận diện mẫu tiêu đề công việc này trong cùng bộ trích xuất mà Account Service và Matching Service sử dụng. Sau khi triển khai, đã mở lại chính CV đã lưu bằng Chrome trên JobApply và xác minh ba dòng:

| Vị trí | Thời lượng ghi trên CV |
|---|---:|
| Application Software Delivery Advisor | 2 năm |
| Applications Development Consultant | 5 năm |
| Application Software Developer | 6 năm |

Giao diện cộng thời lượng ba vị trí thành 13 năm. Khi các vị trí có thể chồng lấn, con số cộng này chỉ phản ánh tổng thời lượng từng vai trò. Mô hình dùng thời lượng theo phạm vi công việc hoặc kỹ năng tương ứng với JD. Trên danh mục 23 JD, bộ trích xuất tìm được 0 cặp có số năm so sánh được theo cùng phạm vi; điểm và hạng chung của 11 JD có nhãn đều khớp trước và sau khi sửa. Đã chạy đạt 41 bài kiểm thử backend. Do DNS của VM không phân giải được Docker Hub, lần triển khai dùng image JobApply có sẵn và bản giao diện build từ mã hiện tại. [Ảnh mục kinh nghiệm trên VM](../data/matching/demo-heldout-7aced869/jobapply-experience.png) · [Số liệu đối chiếu](../data/matching/demo-heldout-7aced869/experience-verification.json).

## 2026-12-08 · VMware báo khóa khi mở MyServer

Sau lần bật MyServer ở chế độ nền để triển khai JobApply, Workstation báo “Failed to get exclusive lock on the configuration file”. Lệnh `vmrun -T ws list` xác nhận MyServer đang chạy. Cả gateway và Account Service đều trả HTTP 200 tại thời điểm kiểm tra. Đã gửi yêu cầu mở phiên bằng Workstation; chưa xác minh được console vì công cụ điều khiển cửa sổ Windows không kết nối được. Giữ phiên đang phục vụ ứng dụng và các khóa của VM.

## 2026-12-08 · Khôi phục Internet cho VMnet8

Người dùng xác nhận đã tự bật MyServer trong VMware Workstation. Ubuntu nhận IP 192.168.123.136 qua DHCP và liên lạc được với máy Windows ở 192.168.123.1. Cả Windows và Ubuntu đều không tìm được địa chỉ MAC của gateway 192.168.123.2, dù VMware NAT Service báo Running. Đã khởi động lại riêng dịch vụ NAT trên Windows. Kiểm tra từ Ubuntu sau đó xác nhận gateway trả lời 2/2 gói, DNS qua gateway phân giải được example.com, HTTPS tới example.com trả 200 và Docker Registry trả 401 theo cơ chế xác thực. Từ Windows, JobApply trả HTTP 200. VM tiếp tục chạy với cấu hình mạng hiện có.

## 2026-12-08 · Vì sao JD No Fit đứng hạng 4 trước JD Good Fit hạng 5?

Đối chiếu trên bản chụp 23 JD, PDF ẩn danh của CV `7aced869` và mô hình `new_cv` đã khóa. Đã tái lập điểm và hạng chung của cả 11 cặp có nhãn trên web, đồng thời đối chiếu hai nhãn với manifest nguồn. Application Software Engineering V (hạng 4, No Fit) đạt 0,354483. Software Engineering Manager (hạng 5, Good Fit) đạt 0,329082. Đây là xác suất dự đoán của lớp Good Fit được app dùng để xếp hạng. Nếu chọn lớp có xác suất cao nhất, LR dự đoán No Fit cho cả hai JD.

| Đặc trưng đầu vào | Hạng 4 | Hạng 5 | Đóng góp vào chênh lệch xác suất Good Fit (điểm phần trăm, hạng 4 trừ hạng 5) |
|---|---:|---:|---:|
| MiniLM cosine | 0,6324 | 0,5600 | +5,843 |
| Phủ chức danh nhận diện được | thiếu | 0 | −2,278 |
| Phủ kỹ năng được nhắc đến | 1/5 (SQL) | 1/10 (JavaScript) | −0,921 |
| BM25 | 56,76 | 67,26 | −0,104 |
| Phủ kỹ năng bắt buộc và ưu tiên | cả hai thiếu | cả hai thiếu | 0 |
| Số phạm vi kinh nghiệm so được và chênh lệch số năm | 0 và thiếu | 0 và thiếu | 0 |
| **Tổng** | | | **+2,540** |

Đóng góp được tính trên xác suất đầu ra của LR ba lớp. Với 8 đặc trưng, script chấm đủ 256 tổ hợp lấy giá trị từ hai JD và tính mức thay đổi trung bình của mỗi đặc trưng theo mọi thứ tự thay thế (giá trị Shapley cho cặp). Pipeline xử lý giá trị thiếu và cờ báo thiếu như lúc chạy web. Cột đóng góp mô tả riêng cặp này. Kiểm tra riêng MiniLM bằng cách đưa cosine hạng 4 về 0,5600 và giữ nguyên bảy đầu vào khác: điểm hạng 4 giảm xuống 0,298896, thấp hơn 0,329082 của hạng 5.

Đọc JD gốc cho thấy hạng 4 ghi 15+ năm kinh nghiệm và 12+ năm về kiến trúc, thiết kế phần mềm và công nghệ đám mây. Hạng 5 ghi 5+ năm giám sát hoặc quản lý nhân sự kỹ thuật và 10+ năm lập trình. Bộ trích xuất trả danh sách kinh nghiệm rỗng cho cả hai JD. CV có thời lượng ba vai trò và mô tả dẫn dắt chín lập trình viên, nhưng văn bản chưa xác định số năm quản lý đội đó. Bộ trích xuất chức danh cũng bỏ sót tên vị trí hạng 4, còn hạng 5 có chức danh nhận diện được nhưng không trùng chức danh trong CV. So khớp kỹ năng chỉ bắt được SQL ở hạng 4 và JavaScript ở hạng 5. Các giới hạn này giải thích những tín hiệu LR có thể dùng. Nhãn nguồn không cung cấp lý do người gán nhãn chọn từng mức.

Phép phân tích chạy cục bộ, giữ nguyên mô hình và nhãn. [Chi tiết đầu vào, xác suất ba lớp và phép thay thế MiniLM](../data/matching/demo-heldout-7aced869/rank-4-vs-5.json) · [Script tái lập](../scripts/explain_matching_pair.py). Script đọc chữ trích từ PDF qua stdin, nhận `--jobs` là bản chụp `published-catalog.json`, `--web-result` là `web-result.json` cùng thư mục và `--ranks 4 5`.

## 2026-12-09 · Trích yêu cầu kinh nghiệm trong JD tiếng Anh

Bản sửa nhận số năm ngay sau dấu chấm bị dính khi xuất văn bản, trường tổng kinh nghiệm và các phạm vi ghép. Trên JD hạng 4, kết quả là 15+ năm tổng kinh nghiệm và 12+ năm cho nhóm kiến trúc, thiết kế phần mềm và công nghệ đám mây. Trên JD hạng 5, kết quả là 5+ năm giám sát hoặc quản lý nhân sự kỹ thuật và 10+ năm lập trình. Một con số áp dụng cho một nhóm được lưu một lần với toàn bộ nhóm. Hai kiểm thử hồi quy mới bao phủ cả khoảng số thập phân, từ chỉ ưu tiên và phủ định. 43 kiểm thử backend chạy đạt.

Chạy lại cục bộ trên PDF đã ẩn danh và danh mục 23 JD cho cùng điểm và thứ hạng của 11 cặp có nhãn như lần chạy web trước. CV ghi số năm theo chức danh; chưa có số năm nêu rõ cho các phạm vi tương ứng ở hai JD trên. [Chi tiết kết quả theo JD](../data/matching/jd-experience/demo.json).

| Giao thức validation | Cặp có nhãn / CV đủ điều kiện | JD đọc được số năm | Cặp so được số năm cùng phạm vi | NDCG@5 trước → sau | Recall@5 trước → sau |
|---|---|---|---|---|---|
| CV mới | 996 / 43 | 143 → 158 trên 288 | 2 → 4 | 0,7119 → 0,7045 | 0,6279 → 0,6269 |
| JD mới | 752 / 15 | 18 → 20 trên 42 | 0 → 0 | 0,7876 → 0,7876 | 0,8556 → 0,8556 |

Đối chiếu dùng nhãn nguồn, cùng phân chia validation, cùng trọng số LR và cùng đầu vào ngoài kinh nghiệm JD. Hai điểm thay đổi ở giao thức CV mới đều thuộc một CV ghi 5 năm phát triển phần mềm. JD yêu cầu 10+ năm có nhãn No Fit tăng 0,4171 → 0,4835; JD yêu cầu 4+ năm có nhãn Good Fit giảm 0,3787 → 0,3344. Trong 5.744 cặp dùng huấn luyện mô hình CV mới, 14 cặp ban đầu có số năm so được cùng phạm vi. Cần xem xét cách LR dùng chênh lệch số năm trước khi dùng bản sửa để thay dịch vụ đang chạy. Bản sửa hiện ở máy phát triển. [Báo cáo validation và ID cặp thay đổi](../data/matching/jd-experience/validation.json) · [Script tái lập](../scripts/validate_jd_experience.py).

## 2026-12-10 · Khoảng trắng và ngắt dòng trong JD

Giao diện JobApply định dạng phần mô tả và yêu cầu khi hiển thị trang chi tiết JD và bản lưu trong đơn ứng tuyển. Ví dụ, trên tin Application Software Engineering V, cụm `(Science,Technology,Engineering and Math).12+ Years` hiện thành `(Science, Technology, Engineering and Math). 12+ Years`. Những tiêu đề dính vào nội dung như `QualificationsRequired:High School` được ngắt dòng sau `Qualifications` và thêm khoảng trắng sau dấu hai chấm.

Đã triển khai riêng giao diện lên MyServer. Đã kiểm tra trực tiếp bằng Chrome 46 trường trên 23 trang chi tiết JD. Có 11 tin thay đổi khoảng trắng hoặc ngắt dòng, 12 tin đã trình bày đúng theo các quy tắc này. Khi bỏ khoảng trắng để đối chiếu, toàn bộ chữ, số và dấu câu trên giao diện trùng với bản gốc. API trả về cùng tiêu đề, mô tả và yêu cầu trước và sau triển khai. Cả 7 kiểm thử giao diện đạt. Lần cập nhật này không thay đầu vào hoặc cách chấm điểm ML. [Ảnh trang JD sau khi cập nhật](../data/matching/demo-heldout-7aced869/job-description-spacing.png).

## 2026-12-10 · Chia lại các mục trong JD trên JobApply

Trang chi tiết và bản lưu JD trong hồ sơ ứng tuyển chia nội dung thành mô tả, trách nhiệm, yêu cầu, tiêu chí ưu tiên, điều kiện làm việc, lương và phúc lợi, giới thiệu công ty, chính sách tuyển dụng, thông tin ứng tuyển và thông tin khác. Mục thiếu dữ liệu có tiêu đề và phần nội dung trống. Mức lương có trong trường riêng được đưa vào mục lương. Các giá trị mặc định khi nhập bộ demo như “Dataset demo” và “Onsite” được bỏ khỏi phần hiển thị thông tin làm việc cho nhóm đó.

Đã đối chiếu các ranh giới đoạn cho 11 JD nhập từ dataset, bao gồm đoạn bị dính và danh sách tiếp nối từ trường trước. Với 12 JD demo còn lại, giao diện dùng các tiêu đề gốc. Tin mới dùng cùng quy tắc nhận diện tiêu đề tiếng Anh. Nếu thiếu căn cứ để phân loại một đoạn mới, giao diện giữ đoạn đó ở trường người đăng đã chọn. Ví dụ, ở ERP Product Configuration, nhiệm vụ tạo BOM về mục trách nhiệm, yêu cầu 10 năm kinh nghiệm về mục yêu cầu, còn kinh nghiệm ngành cửa được nguồn ghi là ưu tiên.

Đã triển khai riêng frontend lên MyServer và kiểm tra 230 mục trên 23 trang chi tiết bằng Chrome. Đã đối chiếu nội dung các đoạn với nguồn và kiểm tra API trả đúng tiêu đề, mô tả, yêu cầu trước khi cập nhật. Cả 11 kiểm thử frontend đạt. Đợt này không chạy lại xếp hạng ML. [Xem tin ERP trên MyServer](http://192.168.123.136:8080/jobs/f63412b9-0d14-46f6-9b53-40e987e95236).

## 2026-12-10 · Kiểm tra trước khi đồng bộ GitHub

Bản mã nguồn gồm phần trình bày JD theo mục, phần trích kinh nghiệm CV và JD tiếng Anh, cùng các script phân tích hai vị trí xếp hạng và đánh giá trên tập validation. Kiểm tra cục bộ trên bản này đạt 43/43 kiểm thử backend, 11/11 kiểm thử frontend, Ruff và build frontend production. Pytest có một cảnh báo deprecation từ Starlette TestClient. Các đường dẫn đến báo cáo trong `data/matching/` ở nhật ký trỏ đến kết quả cục bộ và thư mục này thuộc danh sách Git ignore của dự án. Lần đồng bộ mã nguồn này không triển khai bộ trích xuất JD lên MyServer.
