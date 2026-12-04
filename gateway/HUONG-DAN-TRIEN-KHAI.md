# Triển khai cổng Google (người quản lý, 1 lần)
1. Bật Apps Script API: https://script.google.com/home/usersettings
2. `clasp login` (đăng nhập tài khoản sở hữu thư mục Docs Agent).
3. Trong thư mục `gateway/`: `clasp create --type sheets --title "VNA Agent Gateway" --parentId <ID_FILE_SHEET>` (hoặc `--type standalone`), rồi `clasp push -f`.
4. Mở script (clasp open) → Cài đặt dự án → Script Properties: `KEY` (chuỗi ngẫu nhiên), `SHEET_ID`, `FOLDER_ID`, `KHO_ID`.
5. Chạy hàm `setupCheck` 1 lần để cấp quyền.
6. Triển khai → Ứng dụng web: Thực thi với tư cách **Tôi**, Ai có quyền truy cập **Bất kỳ ai** → copy URL vào `agent/project.json` (`gateway_url`). KEY gửi riêng cho BTV để nhập khi cài – KHÔNG đưa KEY lên GitHub.
Cập nhật code cổng: `clasp push -f` rồi Triển khai → Quản lý → sửa phiên bản (giữ nguyên URL).
