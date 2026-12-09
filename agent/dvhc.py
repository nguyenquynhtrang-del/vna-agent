"""Tra đơn vị hành chính mới (sau sắp xếp 07/2025) – 0 token.
Nguồn chính thức: sapnhap.bando.com.vn (Bộ Nông nghiệp và Môi trường; NQ 202/2025/QH15 + 34 NQ cấp xã).
Một lần gọi API lấy đủ 34 tỉnh + 3.321 xã/phường kèm danh sách đơn vị cũ; lưu cache 30 ngày, lỗi mạng thì dùng bản chụp trong data/."""
import os, re, json, time, urllib.request, urllib.parse, ssl
from qa import fold
SRC = "https://sapnhap.bando.com.vn/"
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/.vna-agent/cache/dvhc.json")
_D = None
def load():
    global _D
    if _D is not None: return _D
    d = None
    if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 30 * 86400:
        try: d = json.load(open(CACHE, encoding="utf-8"))
        except Exception: d = None
    if not d:
        try:
            req = urllib.request.Request(SRC + "p.co_dvhc", data=urllib.parse.urlencode({"ma": "0"}).encode(), headers={"User-Agent": "Mozilla/5.0"})
            d = json.load(urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()))
            if len(d) > 3000:
                os.makedirs(os.path.dirname(CACHE), exist_ok=True); json.dump(d, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
            else: d = None
        except Exception: d = None
    if not d: d = json.load(open(os.path.join(HERE, "data", "dvhc.json"), encoding="utf-8"))
    import unicodedata
    d = [{k: unicodedata.normalize("NFC", v) if isinstance(v, str) else v for k, v in x.items()} for x in d]   # nguồn trộn NFC/NFD
    P = {x["ma"]: x for x in d if x["magoc"] == "0"}
    W = []
    for x in d:
        if x["magoc"] == "0": continue
        t = x["truocsapnhap"]
        # tách từng đơn vị cũ; "Phường 5, Phường 7 (Quận 5)" → gắn quận cho cả nhóm
        for grp in re.finditer(r"([^()]*?)(?:\(([^)]*)\)|$)", t):
            names, extra = grp.group(1), (grp.group(2) or "")
            for nm in re.split(r",|\bvà\b", names):
                nm = re.sub(r"^\s*(một phần.*?(các|của)\s+)?(phần còn lại của\s+)?", "", nm.strip(), flags=re.I)
                m = re.match(r"(?i)(phường|xã|thị trấn|huyện|quận|thị xã)\s+(.+)", nm)
                if not m: continue
                bare = m.group(2).strip(" .")
                if "sau khi" in bare: bare = bare.split("sau khi")[0].strip()
                W.append({"new": x["ten"], "tinh": P[x["magoc"]]["ten"], "tinh_ma": x["magoc"], "old": f"{m.group(1).title()} {bare}", "bare": fold(bare), "q": fold(extra), "q_raw": extra})
    _D = {"P": P, "W": W}
    return _D
ALIAS = {"79": ["ho chi minh", "hcmc", "saigon", "sai gon"], "48": ["da nang", "danang"], "01": ["ha noi", "hanoi"]}
def _has(t, w): return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t) is not None
KW = r"(?:phuong|p\.|ward|xa|commune|thi tran|town)"
def ward_in(t, b):
    """Tên phường/xã cũ đứng đúng vị trí địa chỉ (tránh trùng tên đường như Trần Hưng Đạo, Bạch Đằng)."""
    e = re.escape(b)
    return re.search(rf"{KW}\s+{e}(?![a-z0-9])|(?<![a-z0-9]){e}\s+(?:ward|commune)\b|(?<![a-z0-9]){e}\s*,\s*(?:(?:quan|huyen|district|thi xa)\b|[a-z ]{{2,25}}\s(?:district|quan|huyen)\b)", t) is not None
def scope(text):
    """Tỉnh mới liên quan tới bài: theo tên mới, tên tỉnh cũ đã sáp nhập, tên gọi quen (Saigon, Danang…)."""
    D = load(); t = fold(text); S = set()
    for ma, p in D["P"].items():
        keys = [re.sub(r"^(thanh pho|tinh|thu do)\s+", "", fold(p["ten"]))] + ALIAS.get(ma, [])
        keys += [re.sub(r"^(thanh pho|tinh)\s+", "", fold(o).strip()) for o in re.split(r",|\bvà\b", p["truocsapnhap"]) if o.strip()]
        if any(len(k) >= 3 and _has(t, k) for k in keys if k not in ("tphcm",)): S.add(ma)
    return S
def table(text, limit=40):
    """Bảng 'phường/xã cũ có trong bài → đơn vị mới' (chỉ các tên tìm thấy trong đoạn)."""
    D = load(); t = fold(text); S = scope(text); out = {}
    for w in D["W"]:
        if w["tinh_ma"] not in S: continue
        b = w["bare"]
        if b.isdigit():   # "Ward 5, District 5" / "Phường 5, Quận 5"
            q = re.sub(r"^(quan|huyen|thanh pho|thi xa)\s+", "", w["q"])
            if not q or not re.search(rf"(ward|phuong|p\.)\s*0?{b}\b[^.;]{{0,25}}(district|quan|q\.)\s*{re.escape(q)}\b", t): continue
        elif len(b.split()) < 2 or not ward_in(t, b): continue
        q = w["q"] if re.match(r"(quan|huyen|thanh pho|thi xa)\b", w["q"]) else ""
        out.setdefault((w["tinh"], w["old"] + (f" ({w['q_raw']})" if q else "")), []).append(w["new"])
    lines = []
    for (tinh, old), news in list(out.items())[:limit]:
        news = list(dict.fromkeys(news))
        lines.append(f"- {old} ({tinh}) → " + (news[0] if len(news) == 1 else "bị chia vào: " + ", ".join(news) + " (xác định theo số nhà/tên đường)"))
    return "\n".join(lines)
def ok(old, new):
    """Sửa địa chỉ có khớp bảng chính thức không: tên đơn vị mới trong chữ mới phải nhận 1 đơn vị cũ có trong chữ cũ."""
    D = load(); fo, fn = fold(old), fold(new)
    for w in D["W"]:
        nb = re.sub(r"^(phuong|xa|dac khu)\s+", "", fold(w["new"]))
        if _has(fn, nb) and (nb == w["bare"] or not ward_in(fn, w["bare"])) and (ward_in(fo, w["bare"]) if not w["bare"].isdigit() else re.search(rf"(ward|phuong|p\.)\s*0?{w['bare']}\b", fo)): return True
    return False
