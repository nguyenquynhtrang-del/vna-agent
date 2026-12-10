"""Hook kiểm cuối (0 token) – chạy SAU khi đã sửa thông tin, ảnh, định dạng và TRƯỚC khi tải Docs lên.
Rà lại file .docx theo checklist; chỗ nào code sửa được thì fmt.py đã sửa, ở đây chỉ đếm lỗi còn sót để ghi vào cột Agent ghi chú.
Trả về (đạt: bool, danh sách lỗi còn lại)."""
import re
from docx.oxml.ns import qn
from docxedit import text_of
import dvhc
W = lambda t: qn("w:" + t)
def run(doc, en, missing=()):
    body = doc.element.body; err = []
    ps = list(body.iter(W("p")))
    def lv(p):
        st = p.find(W("pPr") + "/" + W("pStyle")); v = (st.get(W("val")) if st is not None else "") or ""
        m = re.match(r"(?i)heading\s*(\d)$", v); return int(m.group(1)) if m else 0
    has_cm = lambda p: p.find(".//" + W("commentRangeStart")) is not None
    dbl = sum(1 for p in ps if "  " in text_of(p).strip())
    if dbl: err.append(f"{dbl} đoạn còn 2 dấu cách")
    unnum = [text_of(p)[:30] for p in ps if lv(p) >= 2 and text_of(p).strip() and not re.match(r"^\d+(\.\d+)*\.\s", text_of(p))]
    if unnum: err.append(f"{len(unnum)} heading chưa đánh số")
    cap = 0; prev = None
    for p in ps:
        if prev is not None and prev.findall(".//" + W("drawing")) and not p.findall(".//" + W("drawing")) and text_of(p).strip() and not lv(p):
            jc = p.find(W("pPr") + "/" + W("jc"))
            if jc is not None and jc.get(W("val")) == "center":
                for r in p.iter(W("r")):
                    t = "".join(x.text or "" for x in r.findall(W("t")))
                    rp = r.find(W("rPr")); it = rp is not None and rp.find(W("i")) is not None and rp.find(W("i")).get(W("val")) not in ("0", "false")
                    if t.strip() and not it: cap += 1; break
        prev = p
    if cap: err.append(f"{cap} caption chưa in nghiêng")
    left = sum(1 for p in ps if not has_cm(p) and dvhc.leftovers(text_of(p), en))
    if left: err.append(f"{left} địa chỉ cũ chưa xử lý")
    ow = sum(1 for p in ps if dvhc.old_wards(text_of(p), en))
    if ow: err.append(f"{ow} địa chỉ còn tên phường/xã cũ (đã comment cho BTV)")
    inc = sum(1 for p in ps if not has_cm(p) and dvhc.incomplete(text_of(p), en))
    if inc: err.append(f"{inc} địa chỉ thiếu phường/xã hoặc tỉnh/thành")
    ell = sum(1 for p in ps if re.search(r"…|\.\.\.", text_of(p)) and not has_cm(p))
    if ell: err.append(f"{ell} đoạn còn dấu \"…\"")
    if missing: err.append(f"{len(missing)} đoạn Agent chưa kiểm hết (đã comment cho BTV)")
    return (not err), err
