"""Dựng .docx: định dạng chuẩn VNA + mọi chỗ Agent sửa là tracked change (Google Docs -> Đề xuất) kèm comment (lý do + nguồn)."""
import re, io, copy, datetime, difflib
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.text.run import Run
AUTH="VNA Agent"; NOW=datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"); _id=[1000]
def nid(): _id[0]+=1; return str(_id[0])
WEB = {"teal": RGBColor(0x00, 0x5A, 0x78), "text": RGBColor(0x29, 0x29, 0x29), "link": "D4AF37"}   # màu bài Travel Guide trên web (đo computed style 10/12/2026)
def setup(doc):
    """Định dạng theo bài trên web: chữ thường 11pt màu #292929, căn đều, giãn dòng 1.5, cách sau đoạn 10pt;
    H1 đen đậm, H2/H3 xanh VNA #005A78 đậm (tỉ lệ cỡ chữ như web)."""
    st=doc.styles["Normal"]; st.font.name="Arial"; st.font.size=Pt(11); st.font.color.rgb=WEB["text"]
    pf=st.paragraph_format; pf.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY; pf.line_spacing=1.5; pf.space_before=Pt(0); pf.space_after=Pt(10)
    for h,size,col in (("Heading 1",20,WEB["text"]),("Heading 2",16,WEB["teal"]),("Heading 3",13,WEB["teal"]),("Heading 4",12,WEB["teal"])):
        s=doc.styles[h]; s.font.name="Arial"; s.font.size=Pt(size); s.font.bold=True; s.font.italic=False; s.font.color.rgb=col
        s.paragraph_format.space_before=Pt(14); s.paragraph_format.space_after=Pt(6); s.paragraph_format.line_spacing=1.25; s.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT
    for s in ("List Bullet","List Number"):
        f=doc.styles[s].paragraph_format; f.alignment=WD_ALIGN_PARAGRAPH.LEFT; f.line_spacing=1.5; f.space_before=Pt(0); f.space_after=Pt(4)
def r_el(text, b=False, i=False, deleted=False):
    r=OxmlElement("w:r"); rp=OxmlElement("w:rPr")
    if b: rp.append(OxmlElement("w:b"))
    if i: rp.append(OxmlElement("w:i"))
    r.append(rp)
    for k,part in enumerate(str(text).split("\n")):
        if k: r.append(OxmlElement("w:br"))
        if part: t=OxmlElement("w:delText" if deleted else "w:t"); t.set(qn("xml:space"),"preserve"); t.text=part; r.append(t)
    return r
def link_el(par, url, r):
    rid=par.part.relate_to(url, RT.HYPERLINK, is_external=True)
    h=OxmlElement("w:hyperlink"); h.set(qn("r:id"),rid)
    rp=r.find(qn("w:rPr")); st=OxmlElement("w:rStyle"); st.set(qn("w:val"),"Hyperlink"); rp.insert(0,st)
    u=OxmlElement("w:u"); u.set(qn("w:val"),"single"); rp.append(u); c=OxmlElement("w:color"); c.set(qn("w:val"),WEB["link"]); rp.append(c)
    h.append(r); return h
def wrap(kind, els):
    w=OxmlElement("w:"+kind); w.set(qn("w:id"),nid()); w.set(qn("w:author"),AUTH); w.set(qn("w:date"),NOW)
    for e in els: w.append(e)
    return w
def add_runs(par, runs, deleted=False):
    out=[]
    for x in runs:
        r=r_el(x["t"], x.get("b"), x.get("i"), deleted)
        el=link_el(par,x["href"],r) if x.get("href") and not deleted else r
        out.append(el)
    return out
def comment(doc, par, els, text):
    """Gắn comment bao quanh các phần tử (ins/del/run) đã nằm trong đoạn."""
    runs=[Run(e if e.tag==qn("w:r") else e.find(".//"+qn("w:r")), par) for e in (els[0], els[-1])]
    doc.add_comment(runs if runs[0]._r is not runs[1]._r else runs[0], text=text, author=AUTH, initials="AG")
def chars(runs):
    out=[]
    for x in runs:
        for ch in x["t"]: out.append((ch, x.get("b",False), x.get("i",False), x.get("href")))
    return out
def group(cs):
    out=[]
    for ch,b,i,h in cs:
        if out and (out[-1]["b"],out[-1]["i"],out[-1]["href"])==(b,i,h): out[-1]["t"]+=ch
        else: out.append({"t":ch,"b":b,"i":i,"href":h})
    return out
TOK=re.compile(r"\s+|[\w.,/:%-]+|.", re.U)
def diff_par(doc, par, old_runs, new_text, note, whole=False):
    cs=chars(old_runs); old="".join(c[0] for c in cs)
    a=TOK.findall(old); bt=TOK.findall(new_text)
    if whole or difflib.SequenceMatcher(None,a,bt,autojunk=False).ratio()<0.6:
        if old==new_text:
            for e in add_runs(par, old_runs): par._p.append(e)
            return False
        d=wrap("del", add_runs(par, group(cs), deleted=True)); par._p.append(d)
        f=cs[0] if cs else ("",False,False,None)
        ins=wrap("ins", [r_el(new_text, f[1], f[2])]); par._p.append(ins)
        if note: comment(doc, par, [d, ins], note)
        return True
    pos=[0]; [pos.append(pos[-1]+len(t)) for t in a]
    changed=[]
    for op,i1,i2,j1,j2 in difflib.SequenceMatcher(None,a,bt,autojunk=False).get_opcodes():
        seg=cs[pos[i1]:pos[i2]]
        if op=="equal":
            for e in add_runs(par, group(seg)): par._p.append(e)
            continue
        if op in("replace","delete") and seg:
            d=wrap("del", add_runs(par, group(seg), deleted=True)); par._p.append(d); changed.append(d)
        if op in("replace","insert"):
            fmt=seg[0] if seg else (cs[pos[i1]-1] if pos[i1]>0 and cs else ("",False,False,None))
            ins=wrap("ins", [r_el("".join(bt[j1:j2]), fmt[1], fmt[2])]); par._p.append(ins); changed.append(ins)
    if changed and note: comment(doc, par, [changed[0], changed[-1]], note)
    return bool(changed)
def plain_par(par, runs):
    for e in add_runs(par, runs): par._p.append(e)
def picture_run(par, path, width_cm=15):
    r=par.add_run(); r.add_picture(path, width=Cm(width_cm)); return r._r
