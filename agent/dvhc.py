"""Tra đơn vị hành chính mới (sau sắp xếp 07/2025) – 0 token.
Nguồn chính thức: sapnhap.bando.com.vn (Bộ Nông nghiệp và Môi trường; NQ 202/2025/QH15 + 34 NQ cấp xã).
Một lần gọi API lấy đủ 34 tỉnh + 3.321 xã/phường kèm danh sách đơn vị cũ; lưu cache 30 ngày, lỗi mạng thì dùng bản chụp trong data/."""
import os, re, json, time, urllib.request, urllib.parse, ssl
from qa import fold
SRC = "https://sapnhap.bando.com.vn/"
VNE = "https://vnexpress.net/tra-cuu-3-321-phuong-xa-tren-ca-nuoc-sau-sap-xep-4903454.html"
SRCS = VNE + " ; " + SRC
_V = None
def vne():
    """Bảng tra của VnExpress (3.321 xã/phường mới + đơn vị cũ) – dùng đối chiếu chéo với sapnhap: (tỉnh, tên cũ) → {tên mới}."""
    global _V
    if _V is not None: return _V
    _V = {}
    try:
        for r in json.load(open(os.path.join(HERE, "data", "vne_phuongxa.json"), encoding="utf-8"))["rows"]:
            tinh, new, olds = (r["columns"] + ["", "", ""])[:3]
            tk = re.sub(r"^(thanh pho|tinh|thu do)\s+", "", fold(tinh))
            for o in re.split(r",", olds):
                o = re.sub(r"^\s*(một phần.*?(các|của)\s+)?(phần còn lại của\s+)?", "", o.strip(), flags=re.I)
                m = re.match(r"(?i)(phường|xã|thị trấn)\s+(.+)", o)
                if m:
                    bare = m.group(2).strip(" ."); _V.setdefault((tk, fold(bare)), set()).add(fold(new))
                    ws_ = bare.split()
                    if len(ws_) == 4 and m.group(1).lower() == "phường":
                        for half in (" ".join(ws_[:2]), " ".join(ws_[2:])): _V.setdefault((tk, fold(half)), set()).add(fold(new))
    except Exception: _V = {}
    return _V
def vne_ok(tinh, bare, new):
    """VnExpress cũng ghi đơn vị cũ này thuộc đơn vị mới đó (hoặc không có dữ liệu để đối chiếu)."""
    V = vne(); tk = re.sub(r"^(thanh pho|tinh|thu do)\s+", "", fold(tinh)); nb = fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", new))
    got = V.get((tk, bare))
    return got is None or nb in got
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
                ws_ = bare.split()
                if len(ws_) == 4 and m.group(1).lower() == "phường":   # phường gộp đợt 2024 "Phương Liên Trung Tự" = Phương Liên + Trung Tự
                    for half in (" ".join(ws_[:2]), " ".join(ws_[2:])):
                        W.append({"new": x["ten"], "tinh": P[x["magoc"]]["ten"], "tinh_ma": x["magoc"], "old": f"Phường {half}", "bare": fold(half), "q": fold(extra), "q_raw": extra, "gop2024": bare})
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
        if fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", w["new"])) == b and not b.isdigit(): continue   # tên giữ nguyên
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


# ---- sửa địa chỉ bằng code (0 token), chạy TRƯỚC Agent; phần còn sót Agent/BTV xử lý
import unicodedata as _u
def plain(s):
    """Bỏ dấu nhưng giữ hoa/thường (bài tiếng Anh viết tên Việt không dấu)."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in _u.normalize("NFD", s) if not _u.combining(ch))
DIST_EN = re.compile(r",\s*(?:District\s+\d{1,2}|(?:[A-Z][\w'’-]*\s+){1,3}(?:District|Dist\.))(?=\s*(?:[,.;)\n]|$))")
DIST_VI = re.compile(r",\s*(?:[Qq]uận|[Hh]uyện|Q\.|H\.)\s*(?:\d{1,2}|[A-ZĐÀ-Ỹ][\wÀ-ỹ]*(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*){0,3})(?=\s*(?:[,.;)\n]|$))")
ADDR = re.compile(r"\d|\b(?:ward|street|road|st\.|phường|xã|đường|số)\b", re.I)
def _unit(new, en):
    typ, name = (new.split(" ", 1) + [""])[:2] if re.match(r"(Phường|Xã|Đặc khu)\s", new) else ("", new)
    if typ == "Đặc khu": typ = "Đặc khu"
    if en: return plain(name) + {"Phường": " Ward", "Xã": " Commune", "Đặc khu": " Special Zone"}.get(typ, "")
    return (typ.lower() + " " if typ else "") + name
def fix(text, en):
    """Trả về (chữ mới, [mô tả đổi]). Chỉ đổi khi chắc chắn: phường/xã cũ có đúng 1 đơn vị mới trong tỉnh của bài; bỏ cấp quận/huyện trong địa chỉ."""
    if not text or not ADDR.search(text): return text, []
    D = load(); S = scope(text); out = text; ch = []
    if S:
        cand = {}
        for w in D["W"]:
            if w["tinh_ma"] not in S: continue
            cand.setdefault((w["tinh_ma"], w["bare"]), []).append(w)
        for (tm, b), ws in cand.items():
            t = fold(out)
            if b.isdigit():
                for w in ws:
                    qq = re.sub(r"^(quan|huyen|thanh pho|thi xa)\s+", "", w["q"])
                    if not qq: continue
                    m = re.search(rf"(?:ward|phuong|p\.)\s*0?{b}\b[^.;\n]{{0,25}}?(?:district|quan|q\.)\s*{re.escape(qq)}\b", t)
                    if m: out = out[:m.start()] + _unit(w["new"], en) + out[m.end():]; ch.append(f"{text[m.start():m.end()]} → {_unit(w['new'], en)}"); t = fold(out)
                continue
            if len(b.split()) < 2: continue
            e = re.escape(b)
            m = re.search(rf"(?P<kw>{KW})\s+{e}(?![a-z0-9])|(?<![a-z0-9]){e}\s+(?P<kw2>ward|commune)\b|(?<![a-z0-9]){e}(?=\s*,\s*(?:(?:quan|huyen|district|thi xa)\b|[a-z ]{{2,25}}\s(?:district|quan|huyen)\b))", t)
            if not m: continue
            kw = (m.group("kw") or m.group("kw2") or "").strip(". ")
            typ = "Phường" if kw in ("phuong", "p", "ward") else "Xã" if kw in ("xa", "commune") else None
            pick = [w for w in ws if not typ or w["old"].startswith(typ)]
            news = {w["new"] for w in pick}
            if len(news) != 1: continue   # bị chia / trùng tên khác loại → Agent xử lý
            new = news.pop()
            if not vne_ok(pick[0]["tinh"], b, new): continue   # 2 nguồn không khớp → Agent xử lý
            if fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", new)) == b: continue
            old = out[m.start():m.end()]
            out = out[:m.start()] + _unit(new, en) + out[m.end():]; ch.append(f"{old} → {_unit(new, en)}")
    R = DIST_EN if en else DIST_VI
    for m in list(R.finditer(out))[::-1]:
        ch.append(f"bỏ \"{m.group(0).strip(', ')}\""); out = out[:m.start()] + out[m.end():]
    return out, ch
def leftovers(text, en):
    """Địa chỉ còn cấp quận/huyện hoặc tên phường/xã cũ có trong bảng (sau khi Agent đã sửa)."""
    if not text or not ADDR.search(text): return ""
    R = DIST_EN if en else DIST_VI
    m = R.search(text); tb = table(text, 5)
    uk = unknown(text)
    return "; ".join(x for x in [f"còn cấp quận/huyện \"{m.group(0).strip(', ')}\"" if m else "", tb.replace("\n", "; ") if tb else "",
                                 ("tên phường/xã không có trong danh mục 07/2025: " + ", ".join(uk)) if uk else ""] if x)
def unknown(text):
    """Tên phường/xã trong địa chỉ không có trong danh mục (cả tên mới lẫn tên trước 07/2025) → thường là phường đã gộp từ đợt 2024."""
    if not text or not ADDR.search(text): return []
    D = load(); S = scope(text)
    if not S: return []
    names = {fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", x["ten"])) for x in D["P"].values() for _ in [0]} | set()
    for w in D["W"]:
        if w["tinh_ma"] in S: names.add(w["bare"]); names.add(fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", w["new"])))
    t = fold(text); out = []
    for m in re.finditer(r"(?:phuong|xa)\s+([a-z0-9][a-z0-9 ]{1,25}?)(?=\s*[,.;\n]|$)|([a-z][a-z0-9 ]{1,25}?)\s+(?:ward|commune)\b", t):
        nm = (m.group(1) or m.group(2)).strip()
        nm = re.sub(r"^.*\b(street|road|duong|pho)\s+", "", nm).strip()
        if nm and nm not in names and not nm.isdigit() and len(nm.split()) <= 4: out.append(text[m.start():m.end()])
    return list(dict.fromkeys(out))


# ---- địa chỉ thiếu phường/xã hoặc tỉnh/thành (quy chuẩn: Số nhà + đường, phường/xã, tỉnh/thành phố)
WARD_KW = re.compile(r"(?i)\b(?:phường|xã|đặc khu|ward|commune|special zone)\s|\s(?:ward|commune)\b|\b[Pp]\.\s?[A-ZĐÀ-Ỹ0-9]")
HOUSE = re.compile(r"(?:^|[,:;]\s*|\s)(?:số\s+|no\.?\s*)?[A-Z]?\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*\s+(?:(?:đường|phố|street|st\.?|road)\s+)?[A-ZĐÀ-Ỹ][\wÀ-ỹ]+")
LABEL = re.compile(r"(?i)^\s*(địa chỉ|address|location|vị trí)\s*:")
def _prov_keys():
    D = load(); K = []
    for ma, p in D["P"].items():
        K.append(re.sub(r"^(thanh pho|tinh|thu do)\s+", "", fold(p["ten"])))
        K += ALIAS.get(ma, [])
    return K + ["tp.hcm", "tp hcm", "tphcm", "hcm city", "viet nam", "vietnam"]
def incomplete(text, en=False):
    """Trả về các phần còn thiếu của 1 dòng địa chỉ ('phường/xã', 'tỉnh/thành') hoặc [] nếu đủ / không phải địa chỉ."""
    if not text or len(text) > 260: return []
    if not (LABEL.search(text) or HOUSE.search(text)): return []
    t = fold(text)
    if LABEL.search(text) and not HOUSE.search(text) and not re.search(r"(?i)phường|xã|ward|commune|street|đường|phố", text): return []   # "Địa chỉ: Hà Nội có 21 cụm rạp…"
    miss = []
    if not WARD_KW.search(text): miss.append("phường/xã")
    tail = fold(text.rstrip(" .;").split(",")[-1])   # tỉnh/thành phải đứng cuối địa chỉ (không tính tên toà nhà như "VinCom Center Hà Nội")
    if not any(_has(tail, k) for k in _prov_keys()): miss.append("tỉnh/thành")
    return miss
def old_wards(text, en=False):
    """Tên phường/xã trong địa chỉ KHÔNG phải tên mới 07/2025 → [(tên trong bài, [đơn vị mới có thể])]."""
    if not text or not ADDR.search(text): return []
    D = load(); S = scope(text) or set(D["P"])
    new = {fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", w["new"])) for w in D["W"] if w["tinh_ma"] in S}
    t = fold(text); out = []
    for m in re.finditer(r"(?:\bphuong\s+|\bxa\s+|\bp\.\s*)([a-z0-9][a-z0-9 -]{1,30}?)(?=\s*[,.;)\n]|$)|([a-z][a-z0-9 -]{1,30}?)\s+(?:ward|commune)\b", t):
        nm = re.sub(r"^.*\b(street|road|st|duong|pho)\s+", "", (m.group(1) or m.group(2)).strip()).strip()
        if not nm or nm in new: continue
        kw = t[m.start():m.start() + 3]
        typ = "Xã" if kw.startswith("xa") or (m.group(2) and "commune" in t[m.start():m.end()]) else "Phường"
        cand = sorted({w["new"] for w in D["W"] if w["tinh_ma"] in S and w["bare"] == nm and w["old"].startswith(typ)}) or sorted({w["new"] for w in D["W"] if w["tinh_ma"] in S and w["bare"] == nm})
        if cand: out.append((text[m.start():m.end()].strip(), cand))
        elif len(nm.split()) >= 2 and nm not in {fold(re.sub(r"^(Phường|Xã|Đặc khu)\s+", "", w["new"])) for w in D["W"]}:
            out.append((text[m.start():m.end()].strip(), []))   # tên đã gộp từ đợt trước 2025 (vd An Hải Tây)
    return out
