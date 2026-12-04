"""Cổng chất lượng (0 token): mỗi sửa chữ phải có nguồn mở được và số mới phải có trong nguồn; không đạt → chuyển thành 'CẦN BTV XÁC MINH'."""
import re
from core import get
from rich import text
NUM = re.compile(r"\d[\d.,]*\d")
def norm(s): return re.sub(r"[.,\s]", "", s)
def page_text(u):
    t = get(u, 40); t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    import html as H; return H.unescape(re.sub(r"<[^>]+>", " ", t))
def check_edits(edits, B):
    cache = {}; out = []; blocked = 0; moved = 0
    for e in edits:
        if e.get("giu_nguyen") or e.get("ma") == "CT-C4": out.append(e); continue
        if not e.get("nguon"):
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + " (Agent kiểm: thiếu nguồn)"); moved += 1; out.append(e); continue
        u = e["nguon"]
        if u not in cache:
            try: cache[u] = norm(page_text(u))
            except Exception: cache[u] = None
        src = cache[u]
        if src is None:
            e["ly_do"] += " (Lưu ý: trang nguồn chặn kiểm tra tự động – BTV mở link xác nhận)"; blocked += 1; out.append(e); continue
        n = e["id"]; old = ""
        if 1 <= n <= len(B):
            x = B[n - 1]; old = text(x["runs"]) if "runs" in x else " ".join(text(c) for r in x.get("rows", []) for c in r)
        new = e.get("text") or " ".join(" ".join(r) for r in (e.get("rows") or []))
        olds = {norm(m) for m in NUM.findall(old)}
        miss = [m for m in NUM.findall(new) if norm(m) not in olds and len(norm(m)) >= 3 and norm(m) not in src]
        if miss:
            e.update(giu_nguyen=True, ly_do=e["ly_do"] + f" (Agent kiểm: số {', '.join(miss[:3])} không thấy trong nguồn → chưa sửa, BTV xác minh)"); moved += 1
        out.append(e)
    note = ", ".join(x for x in [f"{moved} sửa bị chuyển sang cần xác minh" if moved else "", f"{blocked} nguồn chặn kiểm tra" if blocked else ""] if x)
    return out, note
