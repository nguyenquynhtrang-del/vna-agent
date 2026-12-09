# VNA Agent – tự sửa bài & dịch bài Travel Guide (dự án VNA 2026)

BTV **chỉ cần chọn "Chạy" ở cột Agent** trong file VNA 2026. Máy của BTV tự nhận bài, chạy Agent bằng **tài khoản Claude Code của chính BTV**, rồi điền link Docs vào sheet.

## 1. Cài đặt (1 lần, ~5 phút)
Yêu cầu: đã cài và đăng nhập **Claude Code**, có **Python 3**, có **git**.

**Mac** – mở Terminal:
```bash
git clone https://github.com/nguyenquynhtrang-del/vna-agent.git ~/vna-agent-pkg
bash ~/vna-agent-pkg/install.sh
```
**Windows** – mở PowerShell:
```powershell
git clone https://github.com/nguyenquynhtrang-del/vna-agent.git $HOME\vna-agent-pkg
powershell -ExecutionPolicy Bypass -File $HOME\vna-agent-pkg\install.ps1
```
Bộ cài hỏi 2 câu: **tên PIC** (gõ đúng như cột PIC, vd `Châu Anh`) và **mã cổng** (người quản lý dự án gửi riêng, không đăng lên đâu).
Sau đó máy tự kiểm tra sheet mỗi 3 phút khi đang mở (không tốn token khi không có bài). Gói tự cập nhật bản mới.

## 2. Dùng hằng ngày
| Bạn muốn | Làm gì trong sheet |
|---|---|
| Agent sửa bài của mình | Tab **Tiếng Anh / Tiếng Việt** → cột **Agent** chọn **Chạy** |
| Chạy lại bài | Chọn **Chạy lại** |
| Dịch bài | Không cần làm gì: khi bài gốc ở **Tình trạng sửa text = Đã update**, máy của PIC bài dịch tự dịch (hoặc chọn **Chạy** ở tab dịch) |

Trạng thái tự đổi: **Đang chạy** → **Xong** (cột Link docs mới / Link docs dịch có link) hoặc **Lỗi** (xem cột Agent ghi chú).

## 3. Duyệt Docs Agent tạo
- Bài có **Docs cũ còn + ảnh Đúng** → Agent làm trên **bản sao Docs cũ**. Bài còn lại → Agent dựng lại từ bài trên web.
- Chỗ Agent đã sửa/thêm: **tô vàng** ngay trong bài. BTV đọc lại, đúng thì gỡ tô vàng, sai thì sửa lại.
- **Comment** chỉ có ở chỗ **BTV cần kiểm**: ngắn gọn "lỗi gì → vì sao | Nguồn: link". Gồm: số liệu chưa xác minh được, title cần chốt, ảnh cần xin quyền chủ sở hữu (có tin nhắn mẫu) hoặc cần gen ảnh AI. Xử lý xong thì Giải quyết.
- Mốc "2025" mang nghĩa "mới nhất/năm nay" được đổi thành **2027**; mốc lịch sử giữ nguyên.
- Duyệt xong → đổi Tình trạng thay ảnh / sửa text như quy trình cũ. Bản dịch tự bỏ tô vàng.

## 4. Gặp lỗi
- Cột Agent = **Lỗi**: đọc cột Agent ghi chú. "Chưa đăng nhập Claude Code" → mở Claude Code đăng nhập lại, chọn **Chạy lại**.
- Chọn Chạy mà >10 phút chưa chuyển "Đang chạy": máy đang tắt/ngủ hoặc Claude Code chưa đăng nhập → mở máy/đăng nhập lại.
- Nhật ký trên máy: `~/.vna-agent/agent.log`. Gỡ: `bash ~/vna-agent-pkg/uninstall.sh` (Mac) hoặc `schtasks /Delete /TN VNA-Agent` (Windows).

## 5. Cho người quản lý
- `gateway/` – cổng Google (Apps Script) chạy dưới tài khoản người triển khai: nhận bài có khoá chống trùng, tải Docs vào thư mục chung, ghi sheet & tab "Agent - Nhật ký". Cổng **không chứa khoá Claude**.
- `agent/` – trình trực + luồng sửa bài (`pipeline_goc.py`) + luồng dịch (`pipeline_dich.py`) + prompt (`prompts/`). Token chỉ tốn ở bước Agent kiểm chứng/sửa chữ, chọn ảnh, dịch. Agent kiểm **toàn bộ** thông tin kiểm chứng được trong bài; thông tin đã kiểm (có nguồn, số khớp nguồn) lưu vào tab `Agent - Nguồn đã kiểm` để mọi máy dùng lại 30 ngày.
- Đổi model dịch: `agent/project.json` → `dich_model` (`sonnet`/`haiku`).
