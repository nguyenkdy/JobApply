# Matching CV - mô tả việc làm tiếng Việt có kiểm tra fairness
## Chuẩn hóa skills, title, experience từ CV và job post; học rank/match score giữa CV–JD. So sánh keyword/BM25, embedding similarity và learning-to-rank/classifier. Phải tạo negative pairs khó, đánh giá Recall@k/NDCG và kiểm tra model có vô tình dùng giới tính/tuổi/địa chỉ hoặc proxy không phù hợp. Demo chỉ dùng CV giả lập/đã ẩn danh.

## data: Vietnam Jobs dataset: https://www.kaggle.com/datasets/nguyenchitinh/vietnam-jobs-dataset
Ví dụ: CV Python/Django 2 năm được xếp hạng cho Backend Junior cao hơn Data Analyst dù cùng chứa 'Python'