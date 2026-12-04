"""Luồng dịch: Docs mới (BTV đã duyệt) → tách đoạn giữ link/ảnh → Agent dịch JSON → kiểm máy → Docs dịch. """
import os, re, json, time, base64, html as H
from bs4 import BeautifulSoup, NavigableString
from core import HOME, doc_id, doc_export, claude, fill, gw
from xlate_qa import qa
def clean(soup):
    for a in soup.find_all("a", id=re.compile(r"^cmnt\d")):       # khối nội dung bình luận cuối file
        dv = a.find_parent("div"); (dv or a.find_parent("p") or a).decompose()
    for a in soup.select('a[href^="#cmnt"]'):                       # dấu [a] trong thân bài
        sup = a.find_parent("sup"); (sup or a).decompose()
    for tb in soup.find_all("table"):
        if "URL hiện tại" in tb.get_text(): tb.decompose()
    return soup
def blocks(soup):
    out = []
    for el in soup.body.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "li"]):
        if el.find(["p", "li"]): continue
        if el.get_text(strip=True): out.append(el)
    return out
def marked(el):
    s = ""; n = 0
    for node in el.descendants:
        if isinstance(node, NavigableString):
            if node.find_parent("a") is not None: continue
            s += str(node)
        elif node.name == "a":
            n += 1; s += f"⟦a{n}⟧{node.get_text()}⟦/a{n}⟧"
        elif node.name == "br" and node.find_parent("a") is None: s += "⟦br⟧"
    return re.sub(r"\s+", " ", s).strip()
def apply(soup, bl, tr):
    for i, el in enumerate(bl):
        t = tr.get(str(i + 1))
        if not t: continue
        links = el.find_all("a"); spans = el.find_all("span"); cls = spans[0].get("class") if spans else None
        el.clear()
        for part in re.split(r"(⟦a\d+⟧.*?⟦/a\d+⟧)", t):
            if not part: continue
            if "⟦br⟧" in part and not part.startswith("⟦a"):
                bits = part.split("⟦br⟧")
                for k, bt in enumerate(bits):
                    if k: el.append(soup.new_tag("br"))
                    if bt: sp = soup.new_tag("span"); sp.string = bt; (sp.__setitem__("class", cls) if cls else None); el.append(sp)
                continue
            m = re.match(r"⟦a(\d+)⟧(.*?)⟦/a\d+⟧", part); sp = soup.new_tag("span")
            if cls: sp["class"] = cls
            if m and int(m.group(1)) - 1 < len(links):
                a = soup.new_tag("a", href=links[int(m.group(1)) - 1].get("href", "")); a.string = m.group(2); sp.append(a)
            else: sp.string = re.sub(r"⟦/?a\d+⟧", "", part)
            el.append(sp)
def run(c, tab, row, R, who, target, model, C):
    col = C; g = lambda k: R[col[k] - 1].strip() if k in col else ""
    src = g("link_moi"); did = doc_id(src)
    if not did: raise RuntimeError("Chưa có Link docs mới của bài gốc")
    kw = g("kw"); slug = re.sub(r"\W+", "-", kw).strip("-") + "-" + target; D = os.path.join(HOME, "runs", slug); os.makedirs(D, exist_ok=True)
    html = re.sub(r"background-color:\s*#ffff00;?", "", doc_export(did), flags=re.I)   # gỡ tô vàng Agent
    soup = clean(BeautifulSoup(html, "lxml")); bl = blocks(soup); seg = {str(i + 1): marked(el) for i, el in enumerate(bl)}
    json.dump(seg, open(D + "/seg.json", "w", encoding="utf-8"), ensure_ascii=False)
    lang = c["lang_name"][target]
    r = claude(c, fill("translate.md", LANG=lang, KW=kw), D, tools="Read,Write", model=model, max_turns=c["limits"]["max_turns_dich"])
    res = json.load(open(D + "/tr.json", encoding="utf-8")); tr = res.get("tr", {})
    issues = qa({k: v.replace('⟦br⟧', ' ') for k, v in seg.items()}, {k: v.replace('⟦br⟧', ' ') for k, v in tr.items()}, target)
    apply(soup, bl, tr)
    today = time.strftime(c["today_fmt"])
    rows = "".join(f"<tr><td>{H.escape(x['ma'])}</td><td>{H.escape(x['vi_tri'])}</td><td>{H.escape(x['van_de'])}</td></tr>" for x in issues)
    rows += "".join(f"<tr><td>Ghi chú dịch</td><td></td><td>{H.escape(n)}</td></tr>" for n in res.get("note", []))
    head = (f"<table border='1' style='border-collapse:collapse;font-size:9pt'><tr><td><b>Bản dịch Agent ({today})</b></td><td colspan='2'>{lang} – từ khoá: {H.escape(res.get('kw',''))} – nguồn: {H.escape(src)}</td></tr>"
            + (rows or "<tr><td colspan='3'>Kiểm máy: đủ đoạn, khớp số liệu, đủ link.</td></tr>") + "</table><p></p>")
    soup.body.insert(0, BeautifulSoup(head, "lxml").table)
    out = D + "/dich.html"; open(out, "w", encoding="utf-8").write(str(soup))
    up = gw(c, "upload", title=f"[Agent] {kw} – {lang} – {today}", mime="text/html", b64=base64.b64encode(open(out, "rb").read()).decode())
    if not up.get("ok"): raise RuntimeError("Tải Docs lỗi: " + str(up.get("err")))
    note = f"{len(seg)} đoạn · từ khoá {res.get('kw','')} · {len(issues)} lỗi kiểm máy" + (f" · {len(res.get('note', []))} ghi chú dịch" if res.get("note") else "")
    return {"link": up["url"], "note": note, "usage": {"in": r["in"], "out": r["out"], "sec": r["sec"]}, "title": f"{kw} ({target})"}
