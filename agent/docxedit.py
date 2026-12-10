"""Sửa thẳng vào .docx (0 token): chữ mới tô vàng, giữ nguyên định dạng/link phần không đổi; chỗ cần BTV kiểm → comment ngắn.
Dùng chung cho 2 nguồn: bản sao Docs cũ (export .docx) và bản dựng từ bài web."""
import re, copy, difflib
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

TOK = re.compile(r"\w+|\s+|[^\w\s]", re.U)
SPECIAL = ""
AUTH = "VNA Agent"


def _ptext(p):
    """(chars, specials): chars = [(ch, rPr_el|None, hyperlink_el|None)], specials = run có ảnh/đối tượng."""
    chars, specials = [], []
    def run_chars(r, hl):
        rp = r.find(qn("w:rPr"))
        for c in r:
            t = c.tag
            if t == qn("w:t"): chars.extend((ch, rp, hl) for ch in (c.text or ""))
            elif t == qn("w:tab"): chars.append(("\t", rp, hl))
            elif t in (qn("w:br"), qn("w:cr")): chars.append(("\n", rp, hl))
            elif t in (qn("w:drawing"), qn("w:pict"), qn("w:object")): specials.append(r); return
    for ch in p:
        if ch.tag == qn("w:r"): run_chars(ch, None)
        elif ch.tag == qn("w:hyperlink"):
            for r in ch.findall(qn("w:r")): run_chars(r, ch)
        elif ch.tag in (qn("w:ins"), qn("w:smartTag"), qn("w:fldSimple")):
            for r in ch.iter(qn("w:r")): run_chars(r, None)
    return chars, specials


def text_of(p): return "".join(c[0] for c in _ptext(p)[0])


def number(doc):
    """Đánh số các đoạn có chữ theo thứ tự (kể cả trong bảng). Trả về {id: (p_el, loại, text)}."""
    out = {}; n = 0
    for p in doc.element.body.iter(qn("w:p")):
        tx = text_of(p).strip()
        has_img = bool(p.findall(".//" + qn("w:drawing")))
        if not tx and not has_img: continue
        n += 1
        st = p.find(qn("w:pPr") + "/" + qn("w:pStyle"))
        sv = (st.get(qn("w:val")) if st is not None else "") or ""
        m = re.search(r"(\d)$", sv) if re.match(r"(?i)heading|tiêu ?đề|title", sv) else None
        kind = ("H" + m.group(1)) if m else ("H1" if sv.lower() == "title" else "")
        if not kind:
            if has_img and not tx: kind = "IMG"
            elif any(a.tag == qn("w:tbl") for a in p.iterancestors()): kind = "Ô-BẢNG"
            elif p.find(qn("w:pPr") + "/" + qn("w:numPr")) is not None: kind = "LI"
            else: kind = "P"
        out[n] = (p, kind, tx)
    return out


def agent_text(num, header=""):
    L = [header] if header else []
    for i, (p, k, tx) in num.items():
        L.append(f"[{i}] IMG" if k == "IMG" else f"[{i}] {k} {tx}")
    return "\n".join(L)


def _hl_rpr(rp):
    rp = copy.deepcopy(rp) if rp is not None else OxmlElement("w:rPr")
    for h in rp.findall(qn("w:highlight")): rp.remove(h)
    for h in rp.findall(qn("w:shd")): rp.remove(h)
    hl = OxmlElement("w:highlight"); hl.set(qn("w:val"), "yellow"); rp.append(hl); return rp


def _run(text, rp, highlight):
    r = OxmlElement("w:r")
    r.append(_hl_rpr(rp) if highlight else (copy.deepcopy(rp) if rp is not None else OxmlElement("w:rPr")))
    buf = ""
    def flush():
        nonlocal buf
        if buf: t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = buf; r.append(t); buf = ""
    for ch in text:
        if ch == "\n": flush(); r.append(OxmlElement("w:br"))
        elif ch == "\t": flush(); r.append(OxmlElement("w:tab"))
        else: buf += ch
    flush(); return r


def _clear(p, keep):
    for ch in list(p):
        if ch.tag == qn("w:pPr") or ch in keep or ch.tag in (qn("w:bookmarkStart"), qn("w:bookmarkEnd")): continue
        p.remove(ch)


def _emit(p, segs):
    """segs: [(text, rPr, hyperlink_el, highlight)] → ghép run, gom các đoạn chung hyperlink vào 1 thẻ hyperlink."""
    cur_hl_src, cur_hl = None, None; new_runs = []
    for text, rp, hl, h in segs:
        if not text: continue
        r = _run(text, rp, h)
        if hl is not None:
            if hl is not cur_hl_src:
                cur_hl = copy.deepcopy(hl)
                for c in list(cur_hl): cur_hl.remove(c)
                p.append(cur_hl); cur_hl_src = hl
            cur_hl.append(r)
        else:
            cur_hl_src = cur_hl = None; p.append(r)
        if h: new_runs.append(r)
    return new_runs


def replace_text(p, new):
    """Sửa đoạn p thành new: giữ định dạng phần không đổi, phần mới tô vàng. Trả về các run mới (để gắn comment)."""
    chars, specials = _ptext(p)
    old = "".join(c[0] for c in chars)
    if old == new: return []
    a, b = TOK.findall(old), TOK.findall(new)
    pos = [0]
    for t in a: pos.append(pos[-1] + len(t))
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    segs = []
    def base(i):  # định dạng tham chiếu cho chữ chèn tại vị trí ký tự i
        if not chars: return None, None
        c = chars[min(max(i - 1, 0), len(chars) - 1)]
        nxt = chars[i] if i < len(chars) else None
        hl = c[2] if (nxt is not None and nxt[2] is c[2]) else None
        return c[1], hl
    if sm.ratio() < 0.5:
        segs.append((new, _dominant(chars), None, True))
    else:
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            c1, c2 = pos[i1], pos[i2]
            if op == "equal":
                k = c1
                while k < c2:
                    rp, hl = chars[k][1], chars[k][2]; s = k
                    while k < c2 and chars[k][1] is rp and chars[k][2] is hl: k += 1
                    segs.append(("".join(c[0] for c in chars[s:k]), rp, hl, False))
            elif op in ("replace", "insert"):
                rp, hl = (chars[c1][1], chars[c1][2]) if op == "replace" and c1 < len(chars) else base(c1)
                segs.append(("".join(b[j1:j2]), rp, hl, True))
    _clear(p, set(specials))
    return _emit(p, segs)


def _dominant(chars):
    """rPr chiếm nhiều ký tự nhất trong đoạn (bỏ đậm) → đoạn viết lại/thêm mới giữ đúng kiểu chữ của đoạn (vd cả đoạn nghiêng)."""
    cnt = {}
    for ch, rp, hl in chars:
        if ch.strip() and hl is None: cnt[id(rp)] = (cnt.get(id(rp), (0, rp))[0] + 1, rp)
    if not cnt: return None
    rp = max(cnt.values(), key=lambda x: x[0])[1]
    if rp is None: return None
    rp = copy.deepcopy(rp)
    for x in rp.findall(qn("w:b")) + rp.findall(qn("w:highlight")) + rp.findall(qn("w:rStyle")) + rp.findall(qn("w:u")) + rp.findall(qn("w:color")): rp.remove(x)
    return rp


def add_after(p, text, plain=False):
    """Chèn đoạn mới (tô vàng) ngay sau p, cùng kiểu đoạn trừ heading."""
    np_ = OxmlElement("w:p"); ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        ppr = copy.deepcopy(ppr); st = ppr.find(qn("w:pStyle"))
        if st is not None and re.match(r"(?i)heading|title", st.get(qn("w:val")) or ""): ppr.remove(st)
        for x in ppr.findall(qn("w:numPr")): ppr.remove(x)
        np_.append(ppr)
    p.addnext(np_)
    r = _run(text, _dominant(_ptext(p)[0]), not plain); np_.append(r); return np_, [r]


def comment(doc, p, runs, text):
    runs = [r for r in runs if r is not None]
    if not runs:
        runs = p.findall(".//" + qn("w:r"))
        if not runs: r = _run(" ", None, False); p.append(r); runs = [r]
    par = Paragraph(p, doc._body)
    objs = [Run(runs[0], par), Run(runs[-1], par)]
    doc.add_comment(objs if runs[0] is not runs[-1] else objs[0], text=text, author=AUTH, initials="AG")


def need_check(e):
    """Comment cho chỗ Agent chưa đủ căn cứ để sửa thẳng – 4 dòng, không mã lỗi."""
    src = e.get("nguon_ds") or e.get("nguon") or ""
    if isinstance(src, list): src = "\n".join(src)
    pb = (e.get("pho_bien") or "").strip()
    if not pb and (e.get("moi") or e.get("text")): pb = "Nguồn ghi: " + (e.get("moi") or e.get("text"))
    if e.get("_why"): pb = (pb + f" ({e['_why']})").strip()
    dx = (e.get("de_xuat") or "").strip()
    if not dx and e.get("cu") and e.get("moi"): dx = (f"Sửa thành: {e['moi']}" if e["cu"].strip() == "*" else f"Sửa \"{e['cu']}\" thành \"{e['moi']}\"")
    ids = lambda t: re.sub(r"\s*(?:ở|tại|tai|at|in)?\s*\[\d+\](?:\s*(?:,|và|and)\s*\[\d+\])*", "", t or "")   # BTV không thấy số đoạn [n]
    pb, dx = ids(pb), ids(dx)
    return ("Cần BTV check lại thông tin\n"
            f"Thông tin phổ biến tìm được: {pb or 'chưa tìm được nguồn nào nhắc tới ' + (e.get('ly_do') or 'chi tiết này')}\n"
            f"Nguồn: {src or 'không có'}\n"
            f"Đề xuất chỉnh sửa: {dx or 'giữ nguyên nếu BTV xác nhận được, không thì bỏ chi tiết này'}")


def updated(e):
    """Comment cho chỗ đã tra cứu & sửa: chỉ 'Đã update thông tin mới' + nguồn."""
    if not e.get("nguon"): return None
    return "Đã update thông tin mới\nNguồn: " + e["nguon"] + (f" ({e['ngay_nguon']})" if e.get("ngay_nguon") else "")


def apply(doc, num, edits):
    """Áp edits: sửa thẳng + tô vàng + comment 'Đã update thông tin mới | Nguồn'. Lỗi câu chữ/đổi năm: chỉ tô vàng.
    Chỉ chỗ KHÔNG được phép sửa (thiếu nguồn, số không có trong nguồn, nguồn nói về đối tượng khác) mới để comment 'Cần BTV kiểm'."""
    st = {"sua": 0, "them": 0, "kiem": 0, "bo_qua": 0}
    for e in sorted(edits, key=lambda x: (x.get("id", 0), bool(x.get("them_sau")))):
        n = e.get("id")
        if n not in num: st["bo_qua"] += 1; continue
        p = num[n][0]
        if e.get("_raw"):
            comment(doc, p, [], need_check({"pho_bien": e["_raw"]})); st["kiem"] += 1
        elif e.get("giu_nguyen"):
            comment(doc, p, [], need_check(e)); st["kiem"] += 1
        elif e.get("them_sau") and e.get("text"):
            np_, rs = add_after(p, e["text"]); st["them"] += 1
            if updated(e): comment(doc, np_, rs, updated(e))
        elif e.get("text"):
            rs = replace_text(p, e["text"]); st["sua"] += 1
            if updated(e) and rs: comment(doc, p, rs, updated(e))
    return st


def shrink(path, max_px=1600, q=85, min_kb=200):
    """Nén ảnh trong .docx để tải lên nhanh: ảnh chụp PNG (không trong suốt) → JPEG, cạnh dài ≤ max_px. Trả về (MB trước, MB sau)."""
    import zipfile, io, os, re as _re
    from PIL import Image
    before = os.path.getsize(path); tmp = path + ".tmp"; ren = {}; files = {}
    with zipfile.ZipFile(path) as zi:
        for it in zi.infolist(): files[it.filename] = zi.read(it.filename)
    for f in list(files):
        if not f.startswith("word/media/") or len(files[f]) < min_kb * 1024: continue
        try:
            im = Image.open(io.BytesIO(files[f])); fmt = im.format; im.thumbnail((max_px, max_px)); b = io.BytesIO()
            opaque = im.mode in ("RGB", "L") or (im.mode == "P" and "transparency" not in im.info) or \
                     (im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] >= 250)
            if fmt == "PNG" and opaque:
                im.convert("RGB").save(b, "JPEG", quality=q, optimize=True); nf = f.rsplit(".", 1)[0] + ".jpeg"
            elif fmt == "JPEG":
                im.convert("RGB").save(b, "JPEG", quality=q, optimize=True); nf = f
            elif fmt == "PNG":
                im.save(b, "PNG", optimize=True); nf = f
            else: continue
            if b.tell() < len(files[f]):
                del files[f]; files[nf] = b.getvalue()
                if nf != f: ren[f.split("/", 1)[1]] = nf.split("/", 1)[1]
        except Exception: pass
    if ren:
        for f in list(files):
            if f.endswith(".rels"):
                t = files[f].decode("utf-8")
                for o, n in ren.items(): t = t.replace(o, n)
                files[f] = t.encode("utf-8")
        ct = files["[Content_Types].xml"].decode("utf-8")
        if 'Extension="jpeg"' not in ct: ct = ct.replace("<Types ", "<Types ", 1).replace(">", '><Default Extension="jpeg" ContentType="image/jpeg"/>', 1) if False else ct.replace("</Types>", '<Default Extension="jpeg" ContentType="image/jpeg"/></Types>')
        files["[Content_Types].xml"] = ct.encode("utf-8")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for f, d in files.items(): zo.writestr(f, d)
    os.replace(tmp, path); return round(before / 1e6, 1), round(os.path.getsize(path) / 1e6, 1)
