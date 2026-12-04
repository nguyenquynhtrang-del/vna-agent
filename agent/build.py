"""Dựng .docx (tracked changes = Đề xuất, comment = Bình luận) từ bài live + edits + kế hoạch ảnh. 0 token.
plan = {"banner": {...}|None, "img": {n: {...}}, "add": {n: {...}}, "notes": {n: "..."}, "keep": {n: "..."}}
mỗi ảnh mới: {"path","caption","comment"}"""
import os, io, urllib.request
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docxbuild import *
from rich import text
def note_of(e): return f"{e['ma']}: {e['ly_do']}" + (f" Nguồn: {e['nguon']} ({e.get('ngay_nguon','')})" if e.get("nguon") else "")
def build(D, meta, d, edits, plan, old_img, out, today):
    B = d["blocks"]; E = {}; ADD = {}; TABLE = {}; KEEP = {int(k): v for k, v in plan.get("keep", {}).items()}
    for e in edits:
        if e.get("giu_nguyen"): KEEP[e["id"]] = f"CẦN BTV XÁC MINH ({e['ma']}): {e['ly_do']}" + (f" Nguồn tham khảo: {e['nguon']}" if e.get("nguon") else "") + (f" | Đề xuất của Agent: {e['text']}" if e.get("text") else "")
        elif e.get("them_sau"): ADD.setdefault(e["id"], []).append((e["text"], "Thêm mới – " + note_of(e)))
        elif e.get("rows"): TABLE[e["id"]] = (e["rows"], note_of(e))
        elif e.get("text"): E[e["id"]] = (e["text"], note_of(e))
    NOTES = {int(k): v for k, v in plan.get("notes", {}).items()}
    IMG = {int(k): v for k, v in plan.get("img", {}).items()}; ADDIMG = {int(k): v for k, v in plan.get("add", {}).items()}
    nimg = len(IMG) + len(ADDIMG) + (1 if plan.get("banner") and plan["banner"].get("path") else 0)
    doc = Document(); setup(doc); s = doc.sections[0]; s.left_margin = s.right_margin = Cm(2.2)
    hdr = doc.add_table(rows=0, cols=2); hdr.style = "Table Grid"
    for k, v in [("URL hiện tại", meta["url"]), ("Từ khoá chính", meta["kw"]), ("PIC", meta["pic"]),
                 (f"Agent đã làm ({today})", f"Sửa {len(E)+len(TABLE)} chỗ chữ, thêm {sum(len(v) for v in ADD.values())} đoạn, thay/thêm {nimg} ảnh – dạng ĐỀ XUẤT, mỗi chỗ có BÌNH LUẬN lý do + nguồn. {len(KEEP)+len(NOTES)} bình luận 'CẦN BTV…' là chỗ BTV quyết. Đúng thì Chấp nhận, sai thì Từ chối."),
                 ("Link docs cũ", meta["docs_cu"] if meta["docs_status"] == "Còn" else "Đã xoá – dựng lại từ bài live")]:
        c = hdr.add_row().cells; c[0].text = k; c[1].text = v
        for p in c[0].paragraphs + c[1].paragraphs:
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT; p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(2)
            for r in p.runs: r.font.size = Pt(9)
    def center(p): p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    def img_par(old=None, new=None, note=None):
        p = doc.add_paragraph(); center(p); els = []
        if old:
            r = picture_run(p, old); p._p.remove(r)
            if new: el = wrap("del", [r]); p._p.append(el)
            else: p._p.append(r); el = r
            els.append(el)
        if new:
            r = picture_run(p, new["path"]); p._p.remove(r); el = wrap("ins", [r]); p._p.append(el); comment(doc, p, [el], new["comment"])
        elif note and els: comment(doc, p, [els[0]], note)
        elif note or not old:
            r = r_el("[Ảnh trên web bị vỡ – chưa có ảnh thay]", True, True); p._p.append(r)
            if note: comment(doc, p, [r], note)
        return p
    def keep_comment(p, n):
        rs = p._p.findall(".//" + qn("w:r"))
        if rs: comment(doc, p, [rs[0], rs[-1]], KEEP[n])
    def add_after(n):
        for t, note in ADD.get(n, []):
            p = doc.add_paragraph(); el = wrap("ins", [r_el(t, False, False)]); p._p.append(el); comment(doc, p, [el], note)
        if n in ADDIMG:
            a = ADDIMG[n]; img_par(None, a)
            cp = doc.add_paragraph(); center(cp); el = wrap("ins", [r_el(a.get("caption", ""), False, True)]); cp._p.append(el)
    i = 0
    while i < len(B):
        n = i + 1; x = B[i]; t = x["t"]
        if t in ("h1", "h2", "h3", "h4"):
            p = doc.add_paragraph(style="Heading " + t[1])
            diff_par(doc, p, x["runs"], *E[n]) if n in E else plain_par(p, x["runs"])
            if n in KEEP: keep_comment(p, n)
            add_after(n)
        elif t == "img":
            new = IMG.get(n); img_par(old_img(n), new, NOTES.get(n))
            cap = B[i + 1] if i + 1 < len(B) and B[i + 1]["t"] == "p" else None
            if cap:
                cp = doc.add_paragraph(); center(cp)
                for r in cap["runs"]: r["i"] = True
                if new and new.get("caption"): diff_par(doc, cp, cap["runs"], new["caption"], None, whole=True)
                elif n + 1 in E: diff_par(doc, cp, cap["runs"], E[n + 1][0], E[n + 1][1], whole=True)
                else: plain_par(cp, cap["runs"])
                i += 1; add_after(n + 1)
            else: add_after(n)
        elif t == "table":
            rows = x["rows"]; nr = TABLE.get(n, (None, None))[0]; nrows = max(len(rows), len(nr or [])); ncols = max(len(r) for r in (nr or rows))
            tb = doc.add_table(rows=nrows, cols=ncols); tb.style = "Table Grid"; first = None
            for ri in range(nrows):
                for ci in range(ncols):
                    p = tb.cell(ri, ci).paragraphs[0]; p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    cell = rows[ri][ci] if ri < len(rows) and ci < len(rows[ri]) else []
                    if ri == 0:
                        for r in cell: r["b"] = True
                    newv = nr[ri][ci] if nr and ri < len(nr) and ci < len(nr[ri]) else (None if not nr else "")
                    if nr and newv != text(cell):
                        ch = diff_par(doc, p, cell, newv, None if first else TABLE[n][1]); first = first or ch
                    else: plain_par(p, cell)
            if n in KEEP: keep_comment(tb.cell(0, 0).paragraphs[0], n)
            add_after(n)
        else:
            st = "List Number" if (t == "li" and x.get("ordered")) else ("List Bullet" if t == "li" else None)
            p = doc.add_paragraph(style=st) if st else doc.add_paragraph()
            diff_par(doc, p, x["runs"], *E[n]) if n in E else plain_par(p, x["runs"])
            if n in KEEP: keep_comment(p, n)
            if x.get("sapo") and plan.get("banner"):
                bn = plan["banner"]; img_par(old_img("banner"), bn if bn.get("path") else None, None if bn.get("path") else bn.get("comment"))
            add_after(n)
        i += 1
    doc.save(out); return {"E": len(E) + len(TABLE), "ADD": sum(len(v) for v in ADD.values()), "KEEP": len(KEEP), "NOTES": len(NOTES), "IMG": nimg}
