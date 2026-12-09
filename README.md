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
Đối chiếu theo tab **Checklist Tiếng Việt / Checklist Tiếng Anh / Checklist Ảnh** trong file làm việc.
- Bài có **Docs cũ còn + ảnh Đúng** → Agent làm trên **bản sao Docs cũ**. Bài còn lại → Agent dựng lại từ bài trên web.
- **Chữ tô vàng** = Agent đã tra cứu và sửa thẳng (kèm comment "Đã update thông tin mới | Nguồn: link"). Lỗi chính tả/trình bày, đổi mốc "2025" → 2027: chỉ tô vàng. BTV **giữ nguyên tô vàng và comment** (để đối chiếu, lưu vết).
- BTV **chỉ xử lý comment "Cần BTV …"**: chi tiết chưa tìm được nguồn (Agent giữ nguyên chữ), ảnh cần xin quyền/mua, ảnh giữ nguyên đang ghi "Nguồn: Internet".
- **Ảnh** (khi Next steps có "ảnh"): ảnh sai/vỡ/thiếu → Agent tự thay. Thứ tự: các folder ảnh VNA → kho CTV (link điền ở tab Checklist Ảnh) → ảnh đã chọn cho bài cùng nhóm (tab `Agent - Kho ảnh`, 0 token) → ảnh giấy phép tự do. Ảnh ngang ≥1000px, không có thì vuông. Caption ghi "(Nguồn: …)"/"(Source: …)" theo hướng dẫn Thay ảnh VNA, không ghi "Internet"; comment ảnh ghi URL file ảnh và "Lấy từ bài: …" nếu dùng lại.
- **Phường/xã mới**: code tra bảng chính thức sapnhap.bando.com.vn (đợt 07/2025, 0 token) → Agent sửa thẳng. Còn comment khi phường gộp từ đợt 2024, phường cũ bị chia cho nhiều phường mới, hoặc địa chỉ chỉ ghi quận.
- Duyệt xong → đổi Tình trạng thay ảnh / sửa text như quy trình cũ. Bản dịch tự bỏ tô vàng.

## 4. Gặp lỗi
- Cột Agent = **Lỗi**: đọc cột Agent ghi chú. "Chưa đăng nhập Claude Code" → mở Claude Code đăng nhập lại, chọn **Chạy lại**.
- Chọn Chạy mà >10 phút chưa chuyển "Đang chạy": máy đang tắt/ngủ hoặc Claude Code chưa đăng nhập → mở máy/đăng nhập lại.
- Nhật ký trên máy: `~/.vna-agent/agent.log`. Gỡ: `bash ~/vna-agent-pkg/uninstall.sh` (Mac) hoặc `schtasks /Delete /TN VNA-Agent` (Windows).

## 5. Cho người quản lý
- `gateway/` – cổng Google (Apps Script) chạy dưới tài khoản người triển khai: nhận bài có khoá chống trùng, tải Docs vào thư mục chung, ghi sheet & tab "Agent - Nhật ký". Cổng **không chứa khoá Claude**.
- `agent/` – trình trực + luồng sửa bài (`pipeline_goc.py`) + luồng dịch (`pipeline_dich.py`) + prompt (`prompts/`). Token chỉ tốn ở bước Agent kiểm chứng/sửa chữ, chọn ảnh, dịch. Agent kiểm **toàn bộ** thông tin kiểm chứng được trong bài; thông tin đã kiểm (có nguồn, số khớp nguồn) lưu vào tab `Agent - Nguồn đã kiểm` để mọi máy dùng lại 30 ngày.
- Nguồn chuẩn & quy chuẩn trình bày: `agent/prompts/nguon_chuan.md`, `trinh_bay_vi.md`, `trinh_bay_en.md`. Cổng chất lượng (code, 0 token): `agent/qa.py` – chặn sửa không nguồn, số không có trong nguồn, nguồn là bài info của VNA.
- Phường/xã mới: `agent/dvhc.py` tải danh mục chính thức (cache 30 ngày, bản dự phòng `agent/data/dvhc.json`).
- Ảnh: cổng tra mọi folder ở tab `Checklist Ảnh` (cột B link folder, cột C = VNA/CTV). Chọn ảnh bằng Haiku, 1 lượt đọc ảnh gộp.
- Đổi model dịch: `agent/project.json` → `dich_model` (`sonnet`/`haiku`); model chọn ảnh: `model_img`.
