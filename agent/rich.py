"""Tách bài live giữ định dạng: mỗi khối = heading/p/li/table/img; đoạn chữ = danh sách run {t,b,i,href}."""
import re, html as H
from bs4 import BeautifulSoup, NavigableString, Tag
BASE="https://www.vietnamairlines.com"
STOP=re.compile(r"^(Explore more|Find a flight|Khám phá thêm|Tìm chuyến bay)$",re.I)
BLOCK=("h1","h2","h3","h4","p","li","table","img")
def runs_of(el):
    out=[]
    def walk(n,b,i,href):
        if isinstance(n,NavigableString):
            t=re.sub(r"\s+"," ",str(n))
            if t: out.append({"t":t,"b":b,"i":i,"href":href})
            return
        if not isinstance(n,Tag) or n.name in("script","style","img","ul","ol","table"): return
        if n.name=="br": out.append({"t":"\n","b":b,"i":i,"href":href}); return
        b2=b or n.name in("strong","b") or "bold" in (n.get("style") or "")
        i2=i or n.name in("em","i")
        h2=href or (n.get("href") if n.name=="a" else None)
        if h2 and h2.startswith("/"): h2=BASE+h2
        for c in n.children: walk(c,b2,i2,h2)
    for c in el.children: walk(c,False,False,None)
    # gộp run liền kề cùng định dạng, cắt khoảng trắng đầu/cuối
    m=[]
    for r in out:
        if m and all(m[-1][k]==r[k] for k in("b","i","href")): m[-1]["t"]+=r["t"]
        else: m.append(dict(r))
    if m: m[0]["t"]=m[0]["t"].lstrip(); m[-1]["t"]=m[-1]["t"].rstrip()
    return [r for r in m if r["t"]]
def text(runs): return "".join(r["t"] for r in runs)
def article(page):
    soup=BeautifulSoup(page,"lxml"); h1=soup.find("h1"); blocks=[]; toc=False; seen=set()
    blocks.append({"t":"h1","runs":runs_of(h1)})
    for el in h1.find_all_next(BLOCK):
        if any(id(p) in seen for p in el.parents): continue
        if el.name in("p","li","h2","h3","h4") and el.find_parent(["table"]): continue
        if el.name=="li" and el.find(["ul","ol"]) is None and el.find_parent("li"): pass
        if el.name=="img":
            src=el.get("src") or el.get("data-src") or ""
            if not src or re.search(r"(icon|logo|flag|sprite|\.svg|footer)",src,re.I): continue
            blocks.append({"t":"img","src":src if src.startswith("http") else BASE+src,"alt":el.get("alt","")}); continue
        if el.name=="table":
            seen.add(id(el))
            def cell(td):
                out=runs_of(td)
                for k,li in enumerate(td.find_all("li")):
                    rs=runs_of(li)
                    if rs: out+= ([{"t":"\n","b":False,"i":False,"href":None}] if out else [])+rs
                return out
            rows=[[ cell(td) for td in tr.find_all(["td","th"])] for tr in el.find_all("tr")]
            blocks.append({"t":"table","rows":rows}); continue
        rs=runs_of(el); tx=text(rs).strip()
        if not tx: continue
        if el.name=="h4" and re.match(r"^(Table of Contents|Mục lục)$",tx,re.I): toc=True; continue
        if toc:
            if el.name=="h2": toc=False
            else: continue
        if el.name=="h2" and STOP.match(tx): break
        blocks.append({"t":el.name,"runs":rs,"ordered":bool(el.name=="li" and el.find_parent("ol"))})
    og=re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"',page)
    if og: blocks.insert(1,{"t":"p","runs":[{"t":H.unescape(og.group(1)).strip(),"b":False,"i":False,"href":None}],"sapo":True})
    img=re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"',page)
    banner=(img.group(1) if img else ""); banner=banner if banner.startswith("http") or not banner else BASE+banner
    return {"blocks":blocks,"banner":banner}
