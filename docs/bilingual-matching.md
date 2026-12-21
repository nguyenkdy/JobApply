# Mô hình Xếp hạng CV – JD Song ngữ Thống nhất trên Nhãn Thật (`translation-data/`)

Tài liệu này mô tả pipeline huấn luyện, kiểm định, kiểm toán công bằng (Fairness Audit) và triển khai mô hình xếp hạng thứ bậc đa góc nhìn song ngữ (**Bilingual Ordinal Multi-View v2**) trên bộ dữ liệu có nhãn gốc trong thư mục `translation-data/`.

---

## 1. Dữ liệu huấn luyện & Kiểm soát chống rò rỉ (Zero Leakage)

- **Nguồn dữ liệu:** `translation-data/` (`en_train_full.csv`, `en_test_full.csv`, `unique_cvs_translated_vi.csv`, `unique_jds_translated_vi.csv`, `vi_test_500.csv`) — toàn bộ các tệp nguồn được giữ **chỉ đọc 100%**, không sửa đổi bất kỳ nhãn nào.
- **Tách biệt tuyệt đối theo `cv_id`:**
  - `0%` trùng lặp CV giữa tập huấn luyện và các tập kiểm thử (`vi_test_500.csv` gồm `29` CV tiếng Việt độc lập / `505` cặp; `en_test_full.csv` gồm `129` CV tiếng Anh độc lập / `1.404` cặp).
  - Loại trừ thêm 2 CV kiểm thử demo trên web (`cv_id = 9` tức `7aced869` và `cv_id = 453` tức `181dd8f7`) khỏi toàn bộ 4 tổ hợp ngôn ngữ khi train để cả hai vẫn là CV held-out 100%.
- **Tổng số cặp nhãn thật dùng huấn luyện:** **`25.344` cặp** trên 4 chế độ ngôn ngữ từ cùng nhãn gốc:
  - `en_en`: `6.569` cặp
  - `vi_vi`: `6.109` cặp
  - `vi_en` (CV Việt ↔ JD Anh): `6.216` cặp
  - `en_vi` (CV Anh ↔ JD Việt): `6.450` cặp

---

## 2. Kiến trúc mô hình (`BilingualOrdinalRankerBundle` v2)

1. **Chuẩn hóa văn bản & Khử PII / Nhân khẩu học 2 tầng (`scripts/bilingual_text.py`):**
   - Chuẩn hóa Unicode `NFC`, tách các tiêu đề mục bị dính chữ khi trích xuất PDF/dịch máy (`Tóm tắtTôi` → `Tóm tắt\nTôi`), bảo toàn tên công nghệ (`JavaScript`, `PostgreSQL`, `AutoCAD`, `QuickBooks`...).
   - Lọc PII hai tầng trên CV: `professional_text()` + `scrub_personal_sentences()` (`scripts/bilingual_text.py`) + lọc dòng thông tin cá nhân tiếng Việt (`Họ và tên`, `Giới tính`, `Ngày sinh`, `Tuổi`, `Địa chỉ` có viết tắt `TP.`, `Tình trạng hôn nhân`, `SĐT`, `Email`).
2. **Biểu diễn ngữ nghĩa đa góc nhìn (`scripts/e5_onnx.py`):**
   - Dùng `intfloat/multilingual-e5-small` chạy trực tiếp trên `onnxruntime` (không cần PyTorch).
   - Tách đa góc nhìn cho CV (`full`, `head`, `<= 8 chunks`) với tiền tố `"query: "` và cho JD (`full`, `head`, `reqs` đã lọc boilerplate, `<= 8 chunks`) với tiền tố `"passage: "`.
   - Khử độ lệch nón ngôn ngữ (anisotropy) bằng vector trung bình riêng theo từng ngôn ngữ (`mean_cv[lang]`, `mean_jd[lang]` chỉ học trên tập train) và chuẩn hóa z-score theo từng chế độ ngôn ngữ (`en_en`, `vi_vi`, `vi_en`, `en_vi`).
3. **Từ điển khái niệm song ngữ chuẩn hóa (`scripts/bilingual_terms.tsv`):**
   - Ánh xạ đồng nhất các chức danh, kỹ năng và phạm vi số năm kinh nghiệm tiếng Việt & tiếng Anh về cùng khái niệm chuẩn (`tax accountant` ↔ `kế toán thuế`, `financial reporting` ↔ `báo cáo tài chính`, `electrical engineer` ↔ `kỹ sư điện`...).
   - Kết hợp `52` đặc trưng dày (semantic multi-view, lexical BM25/TF-IDF/SVD theo ngôn ngữ, concept TF-IDF bất biến ngôn ngữ, độ phủ kỹ năng bắt buộc, độ lệch số năm kinh nghiệm, lệch cấp quản lý), `1.152` chiều tích Hadamard đa góc nhìn đã tâm hóa và `2.400` đặc trưng tương tác cặp khái niệm `CV × JD`.
4. **Phân rã xác suất thứ bậc có điều kiện (Conditional Ordinal Decomposition):**
   - Giai đoạn 1 ước lượng $P(\text{Fit}) = P(y \ge \text{Potential Fit})$.
   - Giai đoạn 2 ước lượng $P(\text{Good Fit} \mid \text{Fit})$ tập trung phân tách sắc nét `Good Fit` khỏi `Potential Fit` và các `No Fit` khó.
   - Xác suất đầu ra luôn thỏa mãn tiên đề xác suất:
     - `p_good_fit` $= P(\text{Fit}) \cdot P(\text{Good Fit} \mid \text{Fit})$
     - `p_potential_fit` $= P(\text{Fit}) - \text{p\_good\_fit}$
     - `p_no_fit` $= 1 - P(\text{Fit})$
     - `good_fit_score` $= 0.70 \cdot \text{p\_good\_fit} + 0.30 \cdot P(\text{Fit}) \in [0, 1]$.

---

## 3. Kết quả kiểm định độc lập & Kiểm toán Fairness

Chi tiết đầy đủ lưu tại `data/bilingual/evaluation_report.json`:

| Tập kiểm thử Held-out | Số cặp | BM25 `NDCG@10` | Raw E5 `NDCG@10` | **Bilingual v2 `NDCG@5`** | **Bilingual v2 `NDCG@10`** | **Bilingual v2 `PairAcc`** |
| --- | ---: | :---: | :---: | :---: | :---: | :---: |
| **`vi_vi` (`vi_test_500.csv`)** | 505 | 0,6482 | 0,6875 | **0,6374** | **0,7391** | **0,7017** |
| **`en_en` (`en_test_full.csv`)** | 1.404 | 0,6951 | 0,7077 | **0,7071** | **0,7753** | **0,7187** |
| **`vi_en` (CV Việt ↔ JD Anh)** | 505 | 0,6151 | 0,6886 | **0,6441** | **0,7379** | **0,6749** |
| **`en_vi` (CV Anh ↔ JD Việt)** | 505 | 0,6151 | 0,6226 | **0,6776** | **0,7726** | **0,7292** |
| **Danh mục hỗn hợp (CV Việt)** | 1.010 | 0,5339 | 0,5701 | **0,6209** | **0,6438** | **0,6893** |
| **Danh mục hỗn hợp (CV Anh)** | 1.010 | 0,5490 | 0,5648 | **0,6618** | **0,6858** | **0,7257** |
| **2 CV Demo Web (`7aced869`, `181dd8f7`)** | 20 | 0,8847 | 0,7648 | **0,9107** | **0,9453** | **0,8625** |

- **Fairness Audit (29 CV tiếng Việt × 6 thuộc tính đối chứng):** `0/29` sai khác văn bản sau lọc, `max_abs_score_diff = 0.0`, `0` thay đổi thứ hạng top-5.

---

## 4. Artifact Serving & Lệnh vận hành

- Artifact mô hình: `data/bilingual/bilingual-ordinal-multiview.joblib`
  - `SHA-256`: `6508455f0ac8b139179dd665948246fe15a55897b6f9be36d6e6d227e1982ef0`
- Encoder ONNX: `data/bilingual/e5-small/e5-small.onnx` (`SHA-256`: `36df9fd20807acd49e676009a17691cdde3a04581be2fdd63a506a5e19f4bdcc`) và `data/bilingual/e5-small/tokenizer.json` (`SHA-256`: `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`)
- Cache thông minh khi serving (`BilingualProductionRanker`):
  - Tự động làm nóng (pre-warm) danh mục JD ở luồng nền ngay khi `matching` khởi động.
  - Cache vector & profile theo mã băm từng JD riêng lẻ: khi thêm mới 1 JD trên web, hệ thống chỉ mã hóa đúng 1 JD mới (`< 0,5 giây`).
- Lệnh đồng bộ và đăng 80 JD tiếng Việt lên `MyServer` (chỉ chạy sau khi người dùng đã mở `MyServer` trong VMware Workstation):
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/sync-bilingual-vm.ps1
  ```
