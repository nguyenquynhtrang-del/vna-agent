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
Bộ cài hỏi 3 câu: **tên PIC** (gõ đúng như cột PIC, vd `Châu Anh`), có nhận **Chạy hộ** không, và **mã cổng** (người quản lý dự án gửi riêng, không đăng lên đâu).
Sau đó máy tự kiểm tra sheet mỗi 3 phút khi đang mở (không tốn token khi không có bài). Gói tự cập nhật bản mới.

## 2. Dùng hằng ngày
| Bạn muốn | Làm gì trong sheet |
|---|---|
| Agent sửa bài của mình | Tab **Tiếng Anh / Tiếng Việt** → cột **Agent** chọn **Chạy** |
| Nhờ máy khác chạy hộ (máy mình tắt/bận) | Chọn **Chạy hộ** – máy bất kỳ có bật "Chạy hộ" sẽ nhận |
| Chạy lại bài | Chọn **Chạy lại** |
| Dịch bài | Không cần làm gì: khi bài gốc ở **Tình trạng sửa text = Đã update**, máy của PIC bài dịch tự dịch (hoặc chọn **Chạy** ở tab dịch) |

Trạng thái tự đổi: **Đang chạy** → **Xong** (cột Link docs mới / Link docs dịch có link) hoặc **Lỗi** (xem cột Agent ghi chú).

## 3. Duyệt Docs Agent tạo
- Mọi chỗ Agent sửa hiện dạng **Đề xuất** (chữ gạch/chữ màu, ảnh mới khung màu) kèm **Bình luận** ghi mã checklist, lý do, nguồn.
- Đúng → **Chấp nhận** (✓). Sai → **Từ chối** (✗).
- Bình luận **"CẦN BTV …"**: Agent chưa đủ căn cứ (số liệu chưa xác minh, title cần chốt, ảnh cần xin quyền chủ sở hữu – có tin nhắn mẫu, hoặc ảnh cần gen AI). Xử lý xong thì Giải quyết.
- Duyệt xong → đổi Tình trạng thay ảnh / sửa text như quy trình cũ.

## 4. Gặp lỗi
- Cột Agent = **Lỗi**: đọc cột Agent ghi chú. "Chưa đăng nhập Claude Code" → mở Claude Code đăng nhập lại, chọn **Chạy lại**.
- Chọn Chạy mà >10 phút chưa chuyển "Đang chạy": máy đang tắt/ngủ → chọn **Chạy hộ**.
- Nhật ký trên máy: `~/.vna-agent/agent.log`. Gỡ: `bash ~/vna-agent-pkg/uninstall.sh` (Mac) hoặc `schtasks /Delete /TN VNA-Agent` (Windows).

## 5. Cho người quản lý
- `gateway/` – cổng Google (Apps Script) chạy dưới tài khoản người triển khai: nhận bài có khoá chống trùng, tải Docs vào thư mục chung, ghi sheet & tab "Agent - Nhật ký". Cổng **không chứa khoá Claude**.
- `agent/` – trình trực + luồng sửa bài (`pipeline_goc.py`) + luồng dịch (`pipeline_dich.py`) + prompt (`prompts/`). Token chỉ tốn ở bước Agent kiểm chứng/sửa chữ, chọn ảnh, dịch.
- Đổi model dịch: `agent/project.json` → `dich_model` (`sonnet`/`haiku`).
