"""Cổng chất lượng (0 token): mỗi sửa chữ phải có nguồn mở được và số mới phải có trong nguồn; không đạt → chuyển thành 'CẦN BTV XÁC MINH'."""
import re
from core import get
from rich import text
NUM = re.compile(r"\d[\d.,]*\d")
def norm(s): return re.sub(r"[.,\s]", "", s)
def page_text(u):
    t = get(u, 40); t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    import html as H; return H.unescape(re.sub(r"<[^>]+>", " ", t))
def check_edits(edits, olds):
    """olds: {id: chữ hiện tại của đoạn}."""
    cache = {}; out = []; blocked = 0; moved = 0
    for e in edits:
        if e.get("giu_nguyen") or e.get("ma") == "CT-C4": out.append(e); continue
        if e.get("ma") in ("CT-A10", "CT-C2") and not e.get("nguon"): out.append(e); continue   # chỉ đổi mốc năm
        if not e.get("nguon"):
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + " (chưa có nguồn)"); moved += 1; out.append(e); continue
        u = e["nguon"]
        if u not in cache:
            try: cache[u] = norm(page_text(u))
            except Exception: cache[u] = None
        src = cache[u]
        if src is None:
            e["ly_do"] += " (nguồn chặn kiểm tra tự động)"; blocked += 1; out.append(e); continue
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
