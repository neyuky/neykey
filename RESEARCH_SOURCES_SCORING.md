# NeyKey — Nguồn, thang điểm, dự báo (nghiên cứu của Đệ, 11/12/2026)

## 1. Nguồn — 4 nguồn, thiếu 1 là lệch

| Nguồn | Cho gì | Độ tin cậy | Giới hạn / giá |
|---|---|---|---|
| Google Trends, chế độ YouTube Search (`gprop=youtube`, `geo`, `hl` theo profile) | Interest theo thời gian 5 năm, related queries Top/Rising, Breakout >5000%, interest theo vùng | Cao cho hướng đi, thấp cho số tuyệt đối | Thang 0–100 tương đối, là mẫu không phải toàn bộ. API chính thức alpha giới hạn, phải xin. pytrends archive 17/04/2025, dùng `pytrends==4.9.2` chạy local (đã verify, xem docs/RESEARCH_VERIFY.md), xử lý 429 + backoff. |
| YouTube Data API v3 (key riêng từng user) | search.list top video, videos.list statistics, channels | Cao cho view/độ tuổi/kênh | Free 10.000 quota/ngày, search 100/lần (~100 search/ngày). KHÔNG có search volume. |
| YouTube Autocomplete (`suggestqueries`, `client=youtube`, `ds=yt`) | Từ người thật đang gõ, vị trí gợi ý | Cao cho nhu cầu thật | Free, không quota. Dùng alphabet-soup a–z + từ hỏi. 1 seed nở ~130+ gợi ý. |
| Tiêu đề video outlier | Từ đang được thuật toán đẩy | TB–Cao nếu nhiều kênh cùng lên | Lấy outlier 14 ngày vs 60 ngày trước, tìm từ xuất hiện đột biến. |

## 2. Công thức đo vận tốc YouTube (dùng đúng công thức này)
- VPH = Tổng view / Số giờ từ lúc đăng. VD 6 giờ 12.000 view → VPH 2.000; 6 tháng 100.000 view → VPH ~23.
- Outlier = View video / View trung bình 10–20 video gần nhất của kênh. 2–4x = breakout vừa, 5–9x = outlier mạnh, 10x+ = viral.
- VSR = View / Sub. >3.0 = YouTube đang đẩy cho người lạ.

## 3. Thang điểm NeyKey v1.0
`Điểm = Demand×0.40 + Momentum×0.30 + Dễ chen×0.20 + Độ mới×0.10`
- Demand: Trends TB 7 ngày so với nền 90 ngày.
- Momentum: độ dốc 7 ngày vs 30 ngày + % rising queries.
- Dễ chen: view TB top 10 thấp + ít video mới + kênh top nhỏ + Content Gap cao.
- Độ mới: VPH cao, video top mới đăng.
Hiện từng thành phần, không giấu thành 1 số. Ngưỡng tham khảo ≥60.

## 4. Dự báo — 3 loại, không gộp
- **Spike:** Breakout >5000%, lên 24–48h rồi rớt. Chỉ làm Short/nhanh.
- **Đang leo:** tăng đều 4–12 tuần, 5 kênh khác nhau cùng outlier → ngon nhất.
- **Theo mùa:** lặp hàng năm. So đỉnh năm nay vs cùng kỳ năm ngoái, báo trước 2–3 tuần. Cần 5 năm mới thấy mùa, 1 năm không đủ.
- Mô hình tham khảo: Prophet tách `giá trị = xu hướng + mùa + nhiễu`. V1.0 dùng slope + mùa + backtest là đủ, đừng nhồi Prophet vội. Nghiên cứu Google: hơn nửa từ phổ biến dự đoán được 12 tháng tới, sai số TB ~12% — nên NeyKey chỉ nói hướng + khoảng + độ tin cậy, không hứa view.
- Output dự báo mẫu: “Dự báo 30 ngày: Có khả năng tăng — Độ tin cậy: Trung bình (62%) — Vì: Trends tăng 3 tuần liên tiếp, 4 kênh nhỏ cùng breakout, chưa tới đỉnh mùa năm ngoái.”

## 5. Luật chính xác / backtest
- Trung bình 7 ngày, không lấy 1 ngày. Cùng geo + ngôn ngữ + khung thời gian, có từ tham chiếu chung để chuẩn hóa.
- Backtest: giấu 4 tuần cuối, đoán lại, đo MAPE. 3 nguồn không đồng ý → hạ độ tin cậy.
- Nếu dữ liệu ít → “Không đủ dữ liệu”.

## 6. Theo dõi lâu dài
Snapshot/ngày/từ khóa. Vòng đời: mới → đang lên → đỉnh → bão hòa/xuống → ngủ/theo mùa. Báo đổi trạng thái, từ mới, đối thủ mới, sắp tới mùa. Watchlist hàng ngày, breakout 6–12h, toàn thư viện hàng tuần.
