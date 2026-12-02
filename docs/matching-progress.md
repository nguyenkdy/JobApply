# Nhật ký matching CV → việc làm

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
- [ ] **Bước 6:** khóa cấu hình rồi đánh giá test, báo cáo độ phủ cùng Recall@5 và NDCG@5.
- [ ] **Bước 7–8:** kiểm tra fairness, tích hợp PDF và cập nhật gợi ý khi đăng JD mới.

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
