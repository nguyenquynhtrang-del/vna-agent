"""Trình trực nền: chạy mỗi vài phút (LaunchAgent / Task Scheduler). Đọc sheet (0 token) → nhận bài → chạy Agent → ghi kết quả.
Thủ công: python3 watch.py [--once] [--dry]"""
import os, sys, time, json, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import HOME, cfg, sheet, gw, log, colmap
START = ["Chạy", "Chạy lại"]
def lock():
    p = os.path.join(HOME, "running.lock")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 3 * 3600: return None
    open(p, "w").write(str(os.getpid())); return p
def jobs(c):
    me = c["pic"].strip().lower(); ho = c.get("chay_ho", True); J = []
    allv = gw(c, "readAll", tabs=["TA", "TV", "JA", "TW", "KO", "X"])
    if not allv.get("ok"): log("đọc sheet lỗi", allv.get("err")); return J
    for tab in ("TA", "TV", "JA", "TW", "KO", "X"):
        R = [(list(x) + [""] * 30)[:30] for x in allv["tabs"].get(tab, [])]
        if not R: continue
        hdr = R[0]
        if "Agent" not in hdr: continue
        ac = hdr.index("Agent"); goc = tab in ("TA", "TV")
        col = colmap(hdr, c["cols"]["goc" if goc else "dich"])
        need = ["url", "pic"] + (["link_moi"] if goc else ["link_moi", "tt_text", "link_dich"])
        if any(k not in col for k in need): log("thiếu cột", tab, [k for k in need if k not in col]); continue
        for i, r in enumerate(R[1:], 2):
            st = r[ac].strip(); pic = r[col["pic"] - 1].strip().lower(); url = r[col["url"] - 1].strip()
            if not url: continue
            mine = (st in START and pic == me) or (st == "Chạy hộ" and ho)
            if not goc and not mine and st == "" and pic == me and r[col["tt_text"] - 1].strip() in c["done_text"] \
                    and not r[col["link_dich"] - 1].strip() and r[col["link_moi"] - 1].strip():
                mine = True   # bài gốc đã xong → tự dịch
            if mine: J.append((tab, i, r, st, ac + 1, col))
    return J
def main(dry=False):
    c = cfg(); who = c["pic"] + ("@" + c.get("may", "") if c.get("may") else "")
    J = jobs(c); log(f"{who}: {len(J)} bài chờ")
    if dry:
        for t, i, r, st, *_ in J: print(t, i, st, r[1])
        return
    n = 0
    for tab, row, R, st, acol, col in J:
        if n >= c.get("max_per_tick", 3): break
        expect = ["Chạy hộ"] if st == "Chạy hộ" else (START if st else [""])
        cl = gw(c, "claim", tab=tab, row=row, who=who, expect=expect, check={"col": col["url"], "val": R[col["url"] - 1]})
        if not cl.get("ok"): log("bỏ qua", tab, row, cl.get("err")); continue
        n += 1; t0 = time.time()
        try:
            if tab in ("TA", "TV"):
                import pipeline_goc; res = pipeline_goc.run(c, tab, row, R, who, col); link_col = "Link docs mới"
            else:
                import pipeline_dich
                target = c["lang_code"].get(tab) or ("en" if "Anh" in R[col["lang_dich"] - 1] else "vi")
                res = pipeline_dich.run(c, tab, row, R, who, target, c.get("dich_model", "sonnet"), col); link_col = "Link docs dịch"
            u = res["usage"]
            gw(c, "finish", tab=tab, row=row, status="Xong", note=res["note"], token=u["in"] + u["out"], who=who, link=res["link"], linkName=link_col, title=res["title"], usage=u)
            log("XONG", tab, row, res["link"], u)
        except Exception as e:
            msg = str(e)[:300]; log("LỖI", tab, row, traceback.format_exc()[-1500:])
            if "login" in msg.lower() or "auth" in msg.lower(): msg = "Máy chưa đăng nhập Claude Code – mở Claude Code đăng nhập lại. " + msg
            gw(c, "finish", tab=tab, row=row, status="Lỗi", note=msg, who=who, title=R[1], usage={"sec": round(time.time() - t0)})
if __name__ == "__main__":
    p = lock()
    if not p: print("đang có lượt chạy khác"); sys.exit(0)
    try: main(dry="--dry" in sys.argv)
    finally: os.remove(p)
