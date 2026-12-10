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
Đối chiếu theo tab **Checklist Tiếng Việt / Checklist Tiếng Anh / Checklist Ảnh** (mỗi dòng = 1 quy chuẩn). Agent đọc thẳng các tab này khi chạy.
- Docs luôn **dựng lại 100% từ bài đang đăng trên web**, giữ định dạng web. Docs cũ chỉ dùng để lấy lại ảnh BTV đã thay.
- Thứ tự QC: **thông tin → ảnh → trình bày/quy chuẩn viết**. Bước cuối do code tự chuẩn hoá (0 token): đánh số mọi heading (1., 1.1.), caption nghiêng + căn giữa (kể cả ảnh mới), nhãn bullet in đậm, đoạn "Note:/Lưu ý:" in nghiêng + nhãn đậm, bỏ dấu cách thừa/thiếu, nối đoạn bị ngắt giữa câu, mỗi mục 1 dòng trong ô bảng, cột bảng theo lượng chữ.
- **Chữ tô vàng** = Agent đã tra cứu và sửa thẳng (comment "Đã update thông tin mới / Nguồn: link"). Lỗi chính tả/quy chuẩn, đổi mốc "2025" → 2027: chỉ tô vàng. BTV **giữ nguyên tô vàng và comment**.
- Nguồn mâu thuẫn → Agent tự tìm thêm (Google Maps, báo, OTA, fanpage/mạng xã hội qua kết quả tìm kiếm); ≥2 nguồn độc lập hoặc 1 nguồn chính chủ thì tự sửa. Chưa đủ căn cứ → giữ nguyên chữ + comment 4 dòng: *Cần BTV check lại thông tin / Thông tin phổ biến tìm được / Nguồn / Đề xuất chỉnh sửa*. BTV chỉ duyệt đề xuất.
- **Ảnh** (khi Next steps có "ảnh"): ảnh sai/vỡ/thiếu → Agent tự thay. Thứ tự: folder ảnh VNA → kho CTV → ảnh bài cùng nhóm (tab `Agent - Kho ảnh`, 0 token) → ảnh website chính chủ của địa điểm (ghi nguồn tên đơn vị) → ảnh giấy phép tự do. Ảnh fanpage/mạng xã hội: Agent đưa link trong comment để BTV xin phép.
- **Địa chỉ mới**: code tra sapnhap.bando.com.vn và tự đổi phường/xã + bỏ cấp quận/huyện (0 token). Phường bị chia hoặc phường đã gộp từ đợt 2024 → Agent tự tìm; chưa chắc thì comment đề xuất.
- Duyệt xong → đổi Tình trạng thay ảnh / sửa text như quy trình cũ. Bản dịch tự bỏ tô vàng.

## 4. Gặp lỗi
- Cột Agent = **Lỗi**: đọc cột Agent ghi chú. "Chưa đăng nhập Claude Code" → mở Claude Code đăng nhập lại, chọn **Chạy lại**.
- Chọn Chạy mà >10 phút chưa chuyển "Đang chạy": máy đang tắt/ngủ hoặc Claude Code chưa đăng nhập → mở máy/đăng nhập lại.
- Nhật ký trên máy: `~/.vna-agent/agent.log`. Gỡ: `bash ~/vna-agent-pkg/uninstall.sh` (Mac) hoặc `schtasks /Delete /TN VNA-Agent` (Windows).

## 5. Cho người quản lý
- `gateway/` – cổng Google (Apps Script) chạy dưới tài khoản người triển khai: nhận bài có khoá chống trùng, tải Docs vào thư mục chung, ghi sheet & tab "Agent - Nhật ký". Cổng **không chứa khoá Claude**.
- `agent/` – trình trực + luồng sửa bài (`pipeline_goc.py`) + luồng dịch (`pipeline_dich.py`) + prompt (`prompts/`). Token chỉ tốn ở bước Agent kiểm chứng/sửa chữ, chọn ảnh, dịch. Agent kiểm **toàn bộ** thông tin kiểm chứng được trong bài; thông tin đã kiểm (có nguồn, số khớp nguồn) lưu vào tab `Agent - Nguồn đã kiểm` để mọi máy dùng lại 30 ngày.
- Nguồn chuẩn: `agent/prompts/nguon_chuan.md`. Quy chuẩn viết đọc từ tab Checklist (dự phòng: `trinh_bay_vi.md`, `trinh_bay_en.md`). Chuẩn hoá định dạng: `agent/fmt.py`. Cổng chất lượng (code, 0 token): `agent/qa.py` – chặn sửa không nguồn, số không có trong nguồn, nguồn là bài info của VNA.
- Phường/xã mới: `agent/dvhc.py` tự sửa địa chỉ chắc chắn + phát hiện phường chưa có trong danh mục; tải danh mục chính thức (cache 30 ngày, bản dự phòng `agent/data/dvhc.json`).
- Ảnh: cổng tra mọi folder ở tab `Checklist Ảnh` (cột B link folder, cột C = VNA/CTV). Chọn ảnh bằng Haiku, 1 lượt đọc ảnh gộp.
- Đổi model dịch: `agent/project.json` → `dich_model` (`sonnet`/`haiku`); model chọn ảnh: `model_img`.
