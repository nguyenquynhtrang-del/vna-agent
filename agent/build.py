"""Dựng .docx TRƠN từ bài web (chưa sửa gì) + các thao tác ảnh trực tiếp (thay/thêm ảnh, kèm comment ngắn). 0 token.
Sửa chữ do docxedit làm sau, trên chính file này."""
import re
from docx import Document
from rich import text
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn
from docxbuild import setup, plain_par, r_el, picture_run
import docxedit


NUM = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+")


def level(t, s):
    """Web VNA đánh mọi tiêu đề con là h2 → suy cấp theo số thứ tự: "1." H2 · "1.1." H3 · "1.1.1." H4."""
    if t == "h1": return "1"
    m = re.match(r"\s*(\d+(?:\.\d+)*)\.?\s", s or "")
    if m: return str(min(4, 1 + m.group(1).count(".") + 1))
    return t[1]


def build_plain(d, old_img, strip_num=False):
    """Trả về (doc, refs): refs[n] = {"img": p ảnh, "cap": p caption, "end": phần tử cuối của khối n}."""
    B = d["blocks"]; doc = Document(); setup(doc)
    s = doc.sections[0]; s.left_margin = s.right_margin = Cm(2.2)
    body = doc.element.body
    for p in list(body.iterchildren(qn("w:p"))): body.remove(p)   # bỏ đoạn trống mặc định
    refs = {}; i = 0
    def center(p): p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    while i < len(B):
        n = i + 1; x = B[i]; t = x["t"]
        if t in ("h1", "h2", "h3", "h4"):
            ht = text(x["runs"]); p = doc.add_paragraph(style="Heading " + level(t, ht)); plain_par(p, x["runs"]); refs[n] = {"end": p._p}
            if strip_num and t != "h1" and NUM.match(ht): docxedit.replace_text(p._p, NUM.sub("", ht, 1))   # quy chuẩn TA: heading không đánh số
        elif t == "img":
            p = doc.add_paragraph(); center(p); path = old_img(n)
            if path: picture_run(p, path)
            else: p._p.append(r_el("[Ảnh trên web bị vỡ]", True, True))
            refs[n] = {"img": p._p, "end": p._p}
            if i + 1 < len(B) and B[i + 1]["t"] == "p" and not B[i + 1].get("sapo"):
                cp = doc.add_paragraph(); center(cp)
                for r in B[i + 1]["runs"]: r["i"] = True
                plain_par(cp, B[i + 1]["runs"]); refs[n]["cap"] = cp._p; refs[n]["end"] = cp._p
                i += 1; refs[n + 1] = {"end": cp._p}
        elif t == "table":
            rows = x["rows"]; tb = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows)); tb.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci, cell in enumerate(row):
                    p = tb.cell(ri, ci).paragraphs[0]; p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    if ri == 0 and len(rows) > 1:   # khung 1 dòng (box ghi chú) giữ nguyên định dạng web
                        for r in cell: r["b"] = True
                    plain_par(p, cell)
            refs[n] = {"end": tb._tbl}
        else:
            st = "List Number" if (t == "li" and x.get("ordered")) else ("List Bullet" if t == "li" else None)
            p = doc.add_paragraph(style=st) if st else doc.add_paragraph(); plain_par(p, x["runs"]); refs[n] = {"end": p._p}
        i += 1
    return doc, refs


def _img_para(doc, after_el, path):
    from docx.oxml import OxmlElement
    p = OxmlElement("w:p"); after_el.addnext(p); par = Paragraph(p, doc._body); par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    picture_run(par, path); return p


def replace_image(doc, ref, item):
    """Thay ảnh trong đoạn ảnh (bỏ ảnh cũ), caption mới tô vàng, comment ngắn trên ảnh."""
    p = ref["img"]
    for r in list(p):
        if r.tag != qn("w:pPr"): p.remove(r)
    par = Paragraph(p, doc._body); r = picture_run(par, item["path"])
    if item.get("comment"): docxedit.comment(doc, p, [r], item["comment"])
    if item.get("caption") and ref.get("cap") is not None: docxedit.replace_text(ref["cap"], item["caption"])
    elif item.get("caption"):
        cp, _ = docxedit.add_after(p, item["caption"]); Paragraph(cp, doc._body).alignment = WD_ALIGN_PARAGRAPH.CENTER


def add_image(doc, after_el, item):
    p = _img_para(doc, after_el, item["path"])
    if item.get("comment"): docxedit.comment(doc, p, p.findall(".//" + qn("w:r")), item["comment"])
    if item.get("caption"):
        cp, _ = docxedit.add_after(p, item["caption"])
        Paragraph(cp, doc._body).alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def note_image(doc, ref, text):
    docxedit.comment(doc, ref["img"], [], text)
