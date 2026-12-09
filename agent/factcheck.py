"""Ver B – kiểm chứng theo tầng (CHỈ để thử/đo, bật bằng "qc_mode": "tang"; mặc định dùng ver A trong pipeline_goc).
 1. Haiku (không công cụ): tách thông tin đáng kiểm + truy vấn.
 2. Kho nguồn đã kiểm (dùng chung) – 0 token.
 3. Haiku + WebSearch: chỉ đọc snippet, chọn URL (lô ~8 đối tượng, chạy song song).
 4. Code: tải trang, làm sạch (trafilatura), chia đoạn, xếp hạng BM25 → giữ 3 đoạn/thông tin – 0 token.
 5. Sonnet (không công cụ, 1 lượt): kết luận + sửa. Bước 3–5 lặp tối đa 2 vòng cho phần còn thiếu.
 6. Sonnet + WebSearch/WebFetch: chỉ thông tin dễ sai còn thiếu bằng chứng / cơ sở đóng cần thay."""
import os, re, json, math, time, hashlib
from concurrent.futures import ThreadPoolExecutor
from core import HOME, get, ask, fill, log
import qa

BAD = re.compile(r"vietnamairlines\.com/(.*travel-guide|[a-z]{2}-[a-z]{2}/)|pinterest\.|quora\.|reddit\.|tiktok\.|youtube\.|facebook\.com/groups", re.I)
GOOD = re.compile(r"\.gov\.vn|\.gov/|acv\.vn|vnexpress|tuoitre|thanhnien|vietnamplus|nhandan|baochinhphu|vov\.vn|unesco|michelin|wikipedia", re.I)
RISK = re.compile(r"giờ|giá|vé|phí|địa chỉ|tình trạng|hoạt động|đóng|mở|liên hệ|sđt|điện thoại|website|visa|giấy tờ|đường bay|chuyến|giải|chứng nhận|xếp hạng|sự kiện|lễ hội|hour|price|address|open|award", re.I)
KQ = {"d": "dung", "s": "sai", "x": "khong_ro"}
UC = os.path.join(HOME, "cache", "url"); os.makedirs(UC, exist_ok=True)
LINES = "Chỉ trả về đúng định dạng dòng được yêu cầu."


def page(u, ttl_days=7):
    f = os.path.join(UC, hashlib.sha1(u.encode()).hexdigest() + ".txt")
    if os.path.exists(f) and time.time() - os.path.getmtime(f) < ttl_days * 86400: return open(f, encoding="utf-8").read()
    try:
        h = get(u, 25)
        try:
            import trafilatura
            t = trafilatura.extract(h, include_comments=False, include_tables=True, favor_precision=True) or ""
        except Exception: t = ""
        if len(t) < 200:
            import html as H
            t = H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)))
        t = re.sub(r"[ \t]+", " ", t).strip()
    except Exception: t = ""
    open(f, "w", encoding="utf-8").write(t); return t


def _tok(s): return [w for w in re.findall(r"\w+", qa.fold(s)) if len(w) > 1]


def top_passages(text, query, k=3, size=450):
    paras, cur = [], ""
    for line in re.split(r"\n+", text):
        line = line.strip()
        if not line: continue
        if len(cur) + len(line) > size and cur: paras.append(cur); cur = ""
        cur = (cur + " " + line).strip()
    if cur: paras.append(cur)
    if not paras: return []
    docs = [_tok(p) for p in paras]; q = set(_tok(query)); N = len(docs); avg = sum(map(len, docs)) / N or 1
    df = {w: sum(1 for d in docs if w in d) for w in q}
    def score(d):
        s = 0
        for w in q:
            tf = d.count(w)
            if tf: s += math.log(1 + (N - df[w] + .5) / (df[w] + .5)) * tf * 2.2 / (tf + 1.2 * (.25 + .75 * len(d) / avg))
        return s
    sc = [score(d) for d in docs]
    best = sorted(range(N), key=lambda i: -sc[i])[:k]
    return [paras[i][:size + 100] for i in sorted(best) if sc[i] > 0]


def _usage(U, name, r):
    U.setdefault(name, {"in": 0, "out": 0, "sec": 0, "lan": 0})
    for k in ("in", "out", "sec"): U[name][k] += r.get(k, 0)
    U[name]["lan"] += 1


def apply_sua(edits, texts, sua, miss):
    for s in sua or []:
        if not isinstance(s, dict) or s.get("id") not in texts or s.get("moi") is None: continue
        i = s["id"]; cur = edits[i]["text"] if i in edits else texts[i]; cu = s.get("cu") or ""
        if cu == "*": new = s["moi"]
        elif cu and cu in cur: new = cur.replace(cu, s["moi"], 1)
        else:
            m = re.search(r"\s*".join(re.escape(ch) for ch in cu if not ch.isspace()), cur) if cu.strip() else None
            if not m: miss.append(s); continue
            new = cur[:m.start()] + s["moi"] + cur[m.end():]
        e = edits.get(i, {"id": i, "ma": s.get("ma", ""), "nguon": "", "ngay_nguon": ""}); e["text"] = new
        if s.get("u") and not e.get("nguon"): e["nguon"] = s["u"]; e["ngay_nguon"] = s.get("d", "")
        edits[i] = e


def run(c, D, num, hdr, reuse, today, month, slot_txt="", need_anh=False):
    U = {}; texts = {i: v[2] for i, v in num.items() if v[1] != "IMG"}; ev = {}; kiem = {}
    art = hdr + "\n" + "\n".join(f"[{i}] {num[i][1]} {t}" for i, t in texts.items())
    # 1. tách thông tin
    r = ask(c, fill("fc_extract.md", TODAY=today, TEXT=art,
                    SLOTS_RULE=(f"Ô ẢNH cần tìm: {slot_txt}. Mỗi ô 1 dòng A: 2-3 từ khoá tiếng Anh NGẮN + địa danh tiếng Việt có dấu cho kho ảnh." if need_anh else ""),
                    ANH_FIELD=("A|<ô ảnh>|<từ khoá 1>;<từ khoá 2>;<từ khoá 3>|<địa danh kho>" if need_anh else "")), D, model="haiku", system=LINES)
    _usage(U, "1_tach_haiku", r); rows = [l.split("|") for l in (r.get("result") or "").splitlines() if l.count("|") >= 2]
    L = [{"id": int(x[1]), "dt": x[2].strip(), "tt": x[3].strip(), "v": "|".join(x[4:]).strip()}
         for x in rows if x[0].strip() == "T" and len(x) >= 5 and x[1].strip().isdigit() and int(x[1]) in texts]
    cl = {k: x for k, x in enumerate(L, 1)}
    qs = {x[1].strip(): x[2].strip() for x in rows if x[0].strip() == "Q"}
    anh = {x[1].strip(): {"en": [w.strip() for w in x[2].split(";") if w.strip()], "kho": (x[3].strip() if len(x) > 3 else "")} for x in rows if x[0].strip() == "A"}
    json.dump({"cl": L, "q": qs, "anh": anh}, open(D + "/fc_1_claims.json", "w"), ensure_ascii=False, indent=0)
    # 2. kho nguồn
    rk = {(qa.fold(f["dt"]), qa.fold(f["tt"])): f for f in reuse}
    for n, x in cl.items():
        f = rk.get((qa.fold(x["dt"]), qa.fold(x["tt"])))
        if f: ev[n] = [{"u": f["nguon"], "t": f"(kho nguồn đã kiểm {f.get('ngay','')}) {x['tt']}: {f['gt']}"}]
    ids = list(texts); edits = {}; tim = {}; miss = []
    cur = lambda i: edits[i]["text"] if i in edits else texts[i]
    def search(lot, groups, lan):
        Lq = []
        for e in lot:
            Lq.append(f"# {e} | truy vấn: {qs.get(e) or e}")
            Lq += [f"  {n}: {cl[n]['tt']} – bài ghi: {cl[n]['v']}" for n in groups[e]]
        extra = "" if lan == 1 else "LẦN 2: lần trước chưa đủ bằng chứng → ĐỔI truy vấn (ngôn ngữ còn lại Việt/Anh, tên chính thức, trang chính chủ hoặc báo, năm 2026)."
        return ask(c, fill("fc_search.md", TODAY=today, CLAIMS="\n".join(Lq), LAN=extra), D, model="haiku", tools="WebSearch", max_turns=6, system=LINES)
    def gather(n, sres):
        x = cl[n]; s = sres.get(n, {}); out = []
        urls = sorted([u for u in s.get("u", []) if u.startswith("http") and not BAD.search(u)], key=lambda u: 0 if GOOD.search(u) else 1)
        if s.get("s") and urls: out.append({"u": urls[0], "t": "(đoạn trích tìm kiếm) " + s["s"]})
        if not s.get("du") or len(urls) > 1:
            for u in urls[:3 if not s.get("du") else 2]:
                ps = top_passages(page(u), f"{x['dt']} {x['tt']} {x['v']}")
                if ps and qa.name_in(x["dt"], u): out.append({"u": u, "t": " … ".join(ps)})
        return n, out
    def evid(ns):
        Le = []
        for n in ns:
            x = cl[n]; Le.append(f"#{n} [{x['id']}] {x['dt']} | {x['tt']} | bài ghi: {x['v']}")
            Le += [f"  - {e['u']}: {e['t'][:1400]}" for e in ev.get(n, [])] or ["  - (chưa có bằng chứng)"]
        return "\n".join(Le)
    todo = [n for n in cl if n not in ev]
    for lan in (1, 2):
        groups = {}
        for n in todo: groups.setdefault(cl[n]["dt"], []).append(n)
        ents = list(groups); lots = [ents[i:i + 8] for i in range(0, len(ents), 8)]; sres = {}
        with ThreadPoolExecutor(3) as ex:
            for r in ex.map(lambda lot: search(lot, groups, lan), lots):
                _usage(U, f"3_tim_haiku_lan{lan}", r)
                for l in (r.get("result") or "").splitlines():
                    p = [y.strip() for y in l.split("|")]
                    if len(p) >= 2 and p[0].isdigit() and int(p[0]) in cl:
                        sres[int(p[0])] = {"u": p[1].split(), "s": p[2] if len(p) > 2 else "", "du": len(p) > 3 and p[3] == "1"}
        with ThreadPoolExecutor(6) as ex:
            for n, out in ex.map(lambda n: gather(n, sres), todo):
                if out: ev[n] = ev.get(n, []) + out
        base = list(cl) if lan == 1 else todo
        scope = ids if lan == 1 else sorted({cl[n]["id"] for n in todo}); nxt = []
        for k in range(0, len(scope), 150):
            part = scope[k:k + 150]; ns = [n for n in base if cl[n]["id"] in part]
            if lan == 2 and not ns: continue
            body = hdr + "\n" + "\n".join(f"[{i}] {num[i][1]} {cur(i)}" for i in part)
            r = ask(c, fill("fc_verdict.md", TODAY=today, MONTH=month, TEXT=body, EVID=evid(ns) or "(không có)"), D, model="sonnet",
                    system="Bạn là BTV kiểm chứng. Chỉ trả về JSON hợp lệ.")
            _usage(U, f"5_ket_luan_sonnet_lan{lan}", r); j = r["json"] or {}
            apply_sua(edits, texts, j.get("sua"), miss)
            for m, v in (j.get("kq") or {}).items():
                if str(m).isdigit() and int(m) in cl and isinstance(v, dict): kiem[int(m)] = v
            for t in j.get("tim", []) or []:
                m = t.get("c") if isinstance(t, dict) else t
                if str(m).isdigit() and int(m) in cl: tim[int(m)] = bool(isinstance(t, dict) and t.get("thay")); nxt.append(int(m))
        for n in base:
            if n not in kiem and n not in nxt: nxt.append(n)
        todo = [n for n in dict.fromkeys(nxt) if n not in kiem or KQ.get(kiem[n].get("k")) not in ("dung", "sai")]
        if not todo: break
    tim = {n: tim.get(n, False) for n in todo if tim.get(n) or RISK.search(cl[n]["tt"])}
    # 6. tìm sâu
    if tim:
        ns = list(tim); pids = {cl[n]["id"] for n in ns}
        for n in [n for n in ns if tim[n]]:
            i0 = cl[n]["id"]; h = max([i for i in ids if i <= i0 and num[i][1] in ("H2", "H3")] or [i0])
            nx = [i for i in ids if i > h and num[i][1] in ("H1", "H2", "H3")]; end = nx[0] if nx else ids[-1] + 1
            pids |= {i for i in ids if h <= i < end}
        for k in range(0, len(ns), 12):
            lot = ns[k:k + 12]
            Lc = [f"#{n} [{cl[n]['id']}] {cl[n]['dt']} | {cl[n]['tt']} | bài ghi: {cl[n]['v']}" + (" | thay: true" if tim[n] else "") for n in lot]
            r = ask(c, fill("fc_deep.md", TODAY=today, MONTH=month, TEXT="\n".join(f"[{i}] {num[i][1]} {cur(i)}" for i in sorted(pids)), CLAIMS="\n".join(Lc)),
                    D, model="sonnet", tools="WebSearch,WebFetch", max_turns=40, system="Bạn là BTV kiểm chứng. Kết thúc bằng JSON hợp lệ.")
            _usage(U, "6_tim_sau_sonnet", r); j = r["json"] or {}
            apply_sua(edits, texts, j.get("sua"), miss)
            for m, v in (j.get("kq") or {}).items():
                if str(m).isdigit() and int(m) in cl and isinstance(v, dict): kiem[int(m)] = v
    K = []
    for n, x in cl.items():
        v = kiem.get(n, {"k": "x"}); k = KQ.get(v.get("k"), "khong_ro")
        K.append({"id": x["id"], "dt": x["dt"], "tt": x["tt"], "gt": v.get("g") or (x["v"] if k == "dung" else ""), "kq": k, "nguon": v.get("u", ""), "ngay": today})
    E = [dict(e, giu_nguyen=False, them_sau=False, ly_do="") for e in edits.values() if e["text"] != texts.get(e["id"])]
    if miss: log(f"    {len(miss)} chỗ sửa không khớp chữ → bỏ qua"); json.dump(miss, open(D + "/fc_miss.json", "w"), ensure_ascii=False)
    for s, u in U.items(): log(f"    {s}: {u['lan']} lần · vào {u['in']} / ra {u['out']} token · {u['sec']}s")
    return E, K, anh, U
