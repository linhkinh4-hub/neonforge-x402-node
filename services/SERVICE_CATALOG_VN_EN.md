# Bộ Dịch Vụ Khách Thật — NeonForge Studio (Cách Ly 100% Trong `_sandbox/`)

> **Mục tiêu 7 ngày (20/12 → 27/12/2026):** Chốt tối thiểu **\$20.00 USD (~500.000 VNĐ)** từ đơn khách hàng thật đầu tiên.
> **Nguyên tắc:** Bạn đứng tên tài khoản giao dịch/nhận tiền (VNĐ / PayPal / USDC); agent lo khâu tiền xử lý, sản xuất, kiểm âm thanh `-16 LUFS`, dựng phụ đề và đóng gói file giao khách. **Không dùng** bất kỳ dữ liệu hay tài sản nào từ Đọc Dạo.

## 1. Bảng Dịch Vụ & Giá Bán Nhanh (Để Chốt Đơn Đầu Trong 7 Ngày)

| Gói | Khách Việt (Chuyển khoản ngay) | Quốc tế (Fiverr / Upwork / PayPal) | Mẫu thử miễn phí (Chốt sale) | Công cụ sản xuất local |
|---|---|---|---|---|
| **1. Phụ đề song ngữ & Edit Video ngắn** (Shorts / Reels / TikTok <= 3 phút) | **80.000 – 150.000 VNĐ / video** (gói 3 clip: 250k) | **$10 – $20 / video** | Làm thử **15–30s đầu** có file `.srt` + MP4 xem trước | `ffmpeg` + `CapCut` + SRT song ngữ |
| **2. Giọng đọc tiếng Việt / Audiobook & Thuyết minh** (<= 3.000 từ / 15 phút) | **120.000 – 250.000 VNĐ / bài** (theo gói 100k/10 phút) | **$10 – $25 / voiceover** | Đọc thử **1 đoạn 30 giây** chuẩn `-16 LUFS` | `vieneu-tts` (25 giọng Bắc/Trung/Nam) + `ffmpeg` |
| **3. Dịch PDF/Tài liệu giữ nguyên bố cục** (Anh ↔ Việt, bảng biểu & cột) | **25.000 VNĐ / trang** (gói 10 trang: 200k) | **$15 – $30 / tài liệu** | Dịch thử **1 trang đầu** giữ nguyên layout PDF | `PDF Translate` / `vi-translate` + `pdf` skill |

> **Tính toán KPI \$20 / 7 ngày:** Chỉ cần **2 đơn video ngắn (250k + 250k)** hoặc **1 đơn dịch PDF 10 trang (200k) + 1 đơn voiceover (300k)** từ khách Việt trực tiếp là đạt đủ ~\$20 và tiền về tài khoản ngân hàng ngay trong ngày, không bị giữ tiền 14 ngày như sàn quốc tế.

## 2. Quy Trình Sản Xuất & Giao Hàng Chuẩn (0-Token Trước)
1. **Nhận brief từ khách:** Bạn copy đề bài/file đầu vào vào `_sandbox/auto-revenue-lab/services/orders/<order_id>/` (tuyệt đối không dùng thư mục dự án khác).
2. **Làm mẫu thử miễn phí trong 10–15 phút bằng 1 lệnh (`services/order_cli.py`):**
   - **Voiceover (`-16 LUFS` QA tự động):** `python3 services/order_cli.py voice --order <id> --text-file <script.txt> --voice "Hải Đăng"`
   - **Video (tùy chọn cắt khoảng lặng + phụ đề + `-16 LUFS` QA):** `python3 services/order_cli.py video --order <id> --input <clip.mp4> --srt <sub.srt> --cut-silence`
   - **PDF giữ bố cục (`vi-translate`):** `python3 services/order_cli.py pdf --order <id> --input <file.pdf> --pages 1 --target vi --bilingual side-by-side`
3. **Kiểm định chất lượng trước khi giao:**
   - Audio/Video: đo âm lượng `-16 LUFS`, không rè (`peak <= -1 dBTP`), khớp timeline phụ đề.
   - PDF dịch: kiểm tra tràn chữ, bảng biểu, thuật ngữ chuyên ngành, không sót ký tự lỗi.
4. **Ghi sổ phễu & doanh thu:** Chạy `python3 scripts/funnel_tracker.py log --stage paid --channel human_services --id <order_id> --amount <usd>` và cập nhật `state/real_revenue_ledger.json`.
