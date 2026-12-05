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
| 8. Tích hợp JobApply | Chưa thực hiện | Demo PDF giả lập/ẩn danh → top 5 việc đang mở; kiểm tra một JD mới có thể vào danh sách cho CV đã lưu |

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
