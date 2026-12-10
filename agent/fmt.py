"""Bước cuối (0 token): chuẩn hoá định dạng .docx theo checklist sau khi đã sửa thông tin và ảnh.
- khoảng trắng: không 2 dấu cách, không cách trước . , ; : ? !, có cách sau , ; (và : trước chữ)
- caption ảnh (đoạn ngay dưới ảnh): in nghiêng toàn bộ, căn giữa – kể cả ảnh mới thêm
- heading đánh số: H2 "1.", H3 "1.1.", H4 "1.1.1." (H1 không đánh số)
- bullet "Nhãn: nội dung" → nhãn in đậm, nội dung không đậm
- đoạn "Lưu ý:/Note:" → in nghiêng cả đoạn, nhãn in đậm, phần sau không đậm
- đoạn bị ngắt giữa câu (dòng trước không có dấu kết câu, dòng sau viết thường) → nối lại
- bảng: giãn dòng gọn, độ rộng cột theo lượng chữ, dòng tiêu đề căn giữa
Chỉ đổi định dạng/khoảng trắng/số heading – không đổi chữ nội dung, nên không tô vàng, không comment."""
import re, copy
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm
from docxedit import text_of

W = lambda tag: qn("w:" + tag)
NUM = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s*(?=\S)")
NOTE = re.compile(r"^\s*\*?\s*(Lưu ý|Ghi chú|Note|Notes|Please note|Tips?|Mẹo)\s*:", re.I)
LABEL = re.compile(r"^\s*((?:[^\s:]+\s+){0,5}[^\s:\d][^\s:]*):\s+\S")
END = re.compile(r"[.!?:;…)\]\"”’»]\s*$")


def _style(p):
    st = p.find(W("pPr") + "/" + W("pStyle")); return (st.get(W("val")) if st is not None else "") or ""
def _hlevel(p):
    s = _style(p)
    m = re.match(r"(?i)(?:heading|tiêu ?đề)\s*(\d)$", s)
    return int(m.group(1)) if m else (1 if s.lower() == "title" else 0)
def _is_li(p): return p.find(W("pPr") + "/" + W("numPr")) is not None or "list" in _style(p).lower()
def _has_img(p): return bool(p.findall(".//" + W("drawing")))
def _in_table(p): return any(a.tag == W("tbl") for a in p.iterancestors())
def _runs(p): return [r for r in p.iter(W("r")) if r.find(W("t")) is not None or r.find(W("br")) is not None]
def _ts(p): return [t for t in p.iter(W("t"))]


def _rpr(r):
    rp = r.find(W("rPr"))
    if rp is None: rp = OxmlElement("w:rPr"); r.insert(0, rp)
    return rp
def _set(r, tag, on):
    rp = _rpr(r)
    for x in rp.findall(W(tag)): rp.remove(x)
    if on: rp.append(OxmlElement("w:" + tag))
    else:
        x = OxmlElement("w:" + tag); x.set(W("val"), "0"); rp.append(x)


def _split(p, idx):
    """Tách run để có ranh giới đúng tại ký tự idx (tính trên các w:t). Trả về (runs trước, runs sau)."""
    pos = 0; before, after = [], []
    for r in _runs(p):
        t = "".join(x.text or "" for x in r.findall(W("t"))); n = len(t)
        if pos + n <= idx: before.append(r)
        elif pos >= idx: after.append(r)
        else:
            k = idx - pos; r2 = copy.deepcopy(r)
            for x in list(r):
                if x.tag != W("rPr"): r.remove(x)
            for x in list(r2):
                if x.tag != W("rPr"): r2.remove(x)
            for rr, s in ((r, t[:k]), (r2, t[k:])):
                e = OxmlElement("w:t"); e.set(qn("xml:space"), "preserve"); e.text = s; rr.append(e)
            r.addnext(r2); before.append(r); after.append(r2)
        pos += n
    return before, after


def _ws(p):
    """Sửa khoảng trắng trên từng w:t, xử lý cả chỗ nối giữa 2 run. Không đụng link/URL."""
    ts = _ts(p); prev = ""; n = 0
    for t in ts:
        s = t.text or ""; o = s
        if any(a.tag == W("hyperlink") for a in t.iterancestors()) and re.search(r"https?://|www\.", s): prev = s or prev; continue
        s = re.sub(r"[  ]{2,}", " ", s)
        s = re.sub(r"\s+([,;.!?])(?=\s|$)", r"\1", s)
        s = re.sub(r"(?<=\w)\s+:(?=\s)", ":", s)
        s = re.sub(r"([,;])(?=[^\W\d_])", r"\1 ", s)
        s = re.sub(r"(?<=[^\W\d_]{2}):(?=[^\W\d_/])", ": ", s)
        s = re.sub(r"\(\s+", "(", s); s = re.sub(r"\s+\)", ")", s)
        if prev.endswith((" ", " ")) and s.startswith(" "): s = s.lstrip(" ")
        if prev and not prev.endswith(" ") and re.match(r" +[,;.!?](\s|$)", s): s = s.lstrip(" ")
        if s != o: t.text = s; t.set(qn("xml:space"), "preserve"); n += 1
        prev = s or prev
    if ts:   # đầu/cuối đoạn không có dấu cách
        if ts[0].text and ts[0].text != ts[0].text.lstrip(): ts[0].text = ts[0].text.lstrip(); n += 1
        if ts[-1].text and ts[-1].text != ts[-1].text.rstrip(): ts[-1].text = ts[-1].text.rstrip(); n += 1
    return n


def _set_text_prefix(p, old_len, new_prefix):
    """Thay old_len ký tự đầu đoạn bằng new_prefix (dùng cho số heading)."""
    left = old_len; first = None
    for t in _ts(p):
        s = t.text or ""
        if first is None: first = t
        if left <= 0: break
        k = min(left, len(s)); t.text = s[k:]; left -= k
    if first is not None: first.text = new_prefix + (first.text or ""); first.set(qn("xml:space"), "preserve")


def _centered(p):
    jc = p.find(W("pPr") + "/" + W("jc")); return jc is not None and jc.get(W("val")) == "center"
def _caption(p):
    ppr = p.find(W("pPr"))
    if ppr is None: ppr = OxmlElement("w:pPr"); p.insert(0, ppr)
    jc = ppr.find(W("jc"))
    if jc is None: jc = OxmlElement("w:jc"); ppr.append(jc)
    jc.set(W("val"), "center")
    for r in _runs(p): _set(r, "i", True)


def _label(p, whole_italic=False):
    """Nhãn đầu đoạn ("Pros:", "Lưu ý:") in đậm, phần sau không đậm."""
    tx = text_of(p); m = NOTE.match(tx) if whole_italic else LABEL.match(tx)
    if not m: return False
    a, b = _split(p, m.end() if whole_italic else len(m.group(1)) + 1 + (len(tx) - len(tx.lstrip())))
    for r in a: _set(r, "b", True)
    for r in b: _set(r, "b", False)
    if whole_italic:
        for r in a + b: _set(r, "i", True)
    return True


def _merge_broken(body):
    """Đoạn văn bị ngắt giữa câu → nối vào đoạn trước. Chỉ xét đoạn thường liền nhau ngoài bảng."""
    n = 0; prev = None
    for p in list(body.iterchildren(W("p"))):
        plain = not _hlevel(p) and not _is_li(p) and not _has_img(p) and text_of(p).strip()
        if plain and prev is not None:
            a, b = text_of(prev), text_of(p).lstrip()
            if a.strip() and not END.search(a) and b[:1].islower() and len(a) > 20:
                ts = _ts(prev)
                if ts and not (ts[-1].text or "").endswith(" "): ts[-1].text = (ts[-1].text or "") + " "; ts[-1].set(qn("xml:space"), "preserve")
                for ch in list(p):
                    if ch.tag != W("pPr"): prev.append(ch)
                body.remove(p); n += 1; continue
        prev = p if plain else None
    # xuống dòng (w:br) giữa câu trong 1 đoạn: trước không có dấu kết câu, sau viết thường → đổi thành dấu cách
    for p in body.iter(W("p")):
        for br in list(p.iter(W("br"))):
            r = br.getparent(); full = text_of(p)
            # vị trí br: đếm ký tự trước nó
            cnt = 0; found = False
            for e in p.iter():
                if e is br: found = True; break
                if e.tag == W("t"): cnt += len(e.text or "")
                elif e.tag in (W("br"), W("tab")): cnt += 1
            if not found: continue
            before, after = full[:cnt], full[cnt + 1:]
            if before.strip() and not END.search(before) and after[:1].islower():
                t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = " "; br.addprevious(t); r.remove(br); n += 1
    return n


def _tables(doc, width_cm=16.6):
    for tb in doc.tables:
        rows = tb.rows; ncol = max(len(r.cells) for r in rows) if rows else 0
        if not ncol: continue
        L = [0] * ncol
        for r in rows:
            for ci, c in enumerate(r.cells[:ncol]):
                words = max((len(w) for w in c.text.split()), default=0)
                L[ci] = max(L[ci], min(len(c.text), 120) * 0.6 + words)
        tot = sum(L) or 1; ws = [max(2.6, width_cm * x / tot) for x in L]; k = width_cm / sum(ws); ws = [w * k for w in ws]
        tb.autofit = False
        tbl = tb._tbl; tp = tbl.tblPr
        lay = tp.find(W("tblLayout"))
        if lay is None: lay = OxmlElement("w:tblLayout"); tp.append(lay)
        lay.set(W("type"), "fixed")
        grid = tbl.find(W("tblGrid"))
        if grid is not None:
            for gc, w in zip(grid.findall(W("gridCol")), ws): gc.set(W("w"), str(int(w * 567)))
        for ri, r in enumerate(rows):
            for ci, c in enumerate(r.cells[:ncol]):
                c.width = Cm(ws[ci])
                for p in c.paragraphs:
                    f = p.paragraph_format; f.space_before = Pt(3); f.space_after = Pt(3); f.line_spacing = 1.15
                    if ri == 0 and len(rows) > 1: f.alignment = 1
                    elif f.alignment is None or f.alignment == 3: f.alignment = 0


def _after_tables(body):
    """Đoạn/ảnh ngay sau bảng: cách bảng 10pt như trên web (không dính sát viền bảng)."""
    for tb in body.iterchildren(W("tbl")):
        nx = tb.getnext()
        if nx is not None and nx.tag == W("p"):
            ppr = nx.find(W("pPr"))
            if ppr is None: ppr = OxmlElement("w:pPr"); nx.insert(0, ppr)
            sp = ppr.find(W("spacing"))
            if sp is None: sp = OxmlElement("w:spacing"); ppr.append(sp)
            sp.set(W("before"), "200")


def run(doc, en=False):
    body = doc.element.body; st = {"khoang_trang": 0, "caption": 0, "heading": 0, "nhan_dam": 0, "luu_y": 0, "noi_doan": 0}
    st["noi_doan"] = _merge_broken(body)
    ps = list(body.iter(W("p")))
    h = [0, 0, 0, 0, 0]; prev = None
    for p in ps:
        st["khoang_trang"] += _ws(p)
        lv = _hlevel(p); tx = text_of(p)
        if lv >= 2 and tx.strip():
            h[lv] += 1
            for k in range(lv + 1, 5): h[k] = 0
            for k in range(2, lv):
                if h[k] == 0: h[k] = 1
            want = ".".join(str(h[k]) for k in range(2, lv + 1)) + ". "
            m = NUM.match(tx); cur = m.group(0) if m else ""
            if cur.strip() + " " != want or (m and not cur.endswith(" ")):
                _set_text_prefix(p, len(cur) + (len(tx) - len(tx.lstrip()) if not m else 0), want); st["heading"] += 1
        elif prev is not None and _has_img(prev) and not _has_img(p) and tx.strip() and not lv and len(tx) < 400 and not _in_table(p) \
                and (_centered(p) or re.search(r"\((?:Nguồn|Source)\s*:", tx)):
            _caption(p); st["caption"] += 1
        elif tx.strip() and not lv and not _has_img(p):
            if NOTE.match(tx):
                st["luu_y"] += _label(p, True)
                jc = p.find(W("pPr") + "/" + W("jc"))
                if jc is not None: jc.set(W("val"), "both")   # đoạn lưu ý thêm sau caption không bị căn giữa theo caption
            elif _is_li(p): st["nhan_dam"] += _label(p)
        prev = p
    _tables(doc); _after_tables(body)
    return st
