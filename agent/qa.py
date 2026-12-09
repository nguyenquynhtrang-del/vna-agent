"""Cổng chất lượng (0 token): mỗi sửa chữ phải có nguồn mở được và số mới phải có trong nguồn; không đạt → chuyển thành 'CẦN BTV XÁC MINH'."""
import re
from core import get
from rich import text
NUM = re.compile(r"\d[\d.,]*\d")
def norm(s): return re.sub(r"[.,\s]", "", s)
def page_text(u):
    t = get(u, 40); t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    import html as H; return H.unescape(re.sub(r"<[^>]+>", " ", t))
CACHE = {}; RAW = {}
import unicodedata
GEN = {"market", "mall", "center", "centre", "tower", "plaza", "city", "shopping", "street", "museum", "pagoda", "temple", "hotel", "restaurant", "airport", "station",
       "cho", "trung", "tam", "thuong", "mai", "pho", "bao", "tang", "chua", "den", "khach", "san", "nha", "hang", "san", "bay", "the", "and"}
def fold(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("đ", "d").replace("Đ", "D")); return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
def name_in(dt, u):
    """Nguồn có nói về đúng đối tượng không (khớp 1 từ đặc trưng trong tên, bỏ dấu)."""
    if not dt or not u: return True
    src_of(u); t = RAW.get(u)
    if not t: return True   # nguồn chặn → đã có cờ _kiem_nguon
    w = [x for x in re.findall(r"\w+", fold(dt)) if len(x) >= 3]
    key = [x for x in w if x not in GEN] or w
    return not key or any(k in t for k in key)
def src_of(u):
    if u not in CACHE:
        try: t = page_text(u); CACHE[u] = norm(t); RAW[u] = fold(t)
        except Exception: CACHE[u] = None
    return CACHE[u]
VNA_INFO = re.compile(r"vietnamairlines\.com/(.*travel-guide|[a-z]{2}-[a-z]{2}/)", re.I)
def fact_ok(f):
    """Thông tin đã kiểm có được lưu vào kho dùng chung không: có nguồn mở được + mọi số trong giá trị có trong nguồn."""
    if f.get("kq") not in ("dung", "sai") or not f.get("nguon") or not f.get("gt"): return False
    if VNA_INFO.search(f["nguon"]): return False   # bài info VNA không phải nguồn
    s = src_of(f["nguon"])
    return bool(s) and name_in(f.get("dt"), f["nguon"]) and all(norm(m) in s for m in NUM.findall(f["gt"]) if len(norm(m)) >= 3)
def old_of(olds, e): return olds.get(e.get("id"), "")
def check_edits(edits, olds, names=None):
    """olds: {id: chữ hiện tại của đoạn}; names: {id: tên đối tượng} để kiểm nguồn nói đúng đối tượng."""
    names = names or {}
    out = []; blocked = 0; moved = 0
    for e in edits:
        if e.get("ma") == "CT-C4" and not e.get("giu_nguyen"):
            # sửa trình bày/chính tả không cần nguồn, nhưng KHÔNG được đổi con số (2.500 ↔ 2,500 thì được)
            nums = lambda t: sorted(re.sub(r"[.,]", "", x) for x in re.findall(r"\d[\d.,]*", t or ""))
            if nums(e.get("text") or e.get("moi") or "") == nums(olds.get(e.get("id"), "")) or e.get("them_sau"): out.append(e); continue
            e["ma"] = "CT-B1"
        if e.get("giu_nguyen"): out.append(e); continue
        if e.get("ma") in ("CT-A10", "CT-C2") and not e.get("nguon"): out.append(e); continue   # chỉ đổi mốc năm
        if e.get("ma") == "CT-A4" and "sapnhap.bando.com.vn" in (e.get("nguon") or ""):
            try:
                import dvhc
                if dvhc.ok(olds.get(e.get("id"), ""), e.get("text") or ""): out.append(e); continue   # khớp bảng chính thức → không cần BTV kiểm
            except Exception: pass
        if e.get("nguon") and VNA_INFO.search(e["nguon"]): e["nguon"] = ""   # chính bài đang kiểm → không phải nguồn
        if not e.get("nguon"):
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + " (chưa có nguồn)"); moved += 1; out.append(e); continue
        u = e["nguon"]
        src = src_of(u)
        if src is None:
            e["_kiem_nguon"] = True; blocked += 1; out.append(e); continue
        dt = names.get(e.get("id"))
        W = lambda t: set(re.findall(r"\w+", fold(t or "")))
        if e.get("ma") == "CT-A4" and re.search(r"district|huyen|quan|county", fold(e.get("cu") or old_of(olds, e))) \
                and W(e.get("moi") if "cu" in e else e.get("text")) <= W(e.get("cu") if "cu" in e else olds.get(e.get("id"))):
            out.append(e); continue   # chỉ xoá cấp quận/huyện đã bãi bỏ (07/2025), không thêm tên mới → nguồn chung về sáp nhập là đủ
        if dt and e.get("ma") not in ("CT-A10", "CT-C2", "CT-A3") and not name_in(dt, u):
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + f" (nguồn không nói về {dt} → chưa sửa)"); moved += 1; out.append(e); continue
        old = olds.get(e.get("id"), "")
        new = e.get("text") or ""
        oldn = {norm(m) for m in NUM.findall(old)}
        import time as _t; yrs = {str(int(_t.strftime("%Y")) + k) for k in (0, 1)}   # đổi mốc năm 2025→2026/2027 không cần nguồn
        miss = [m for m in NUM.findall(new) if norm(m) not in oldn and len(norm(m)) >= 3 and norm(m) not in src and norm(m) not in yrs]
        if miss:
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + f" (số {', '.join(miss[:3])} không có trong nguồn → chưa sửa)"); moved += 1
        out.append(e)
    note = ", ".join(x for x in [f"{moved} sửa bị chuyển sang cần xác minh" if moved else "", f"{blocked} nguồn chặn kiểm tra" if blocked else ""] if x)
    return out, note
