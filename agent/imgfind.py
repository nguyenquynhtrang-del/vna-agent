"""Tìm ảnh ứng viên (0 token): kho VNA (qua cổng) → Wikimedia Commons → Openverse. Ghép 1 ảnh lưới đánh số cho Agent chọn."""
import json, io, re, base64, urllib.parse, html as H
from PIL import Image, ImageDraw
from core import get, gw
BAD = re.compile(r"(NC|ND|fair use|non-free)", re.I)
def commons(q, n=12):
    j = json.loads(get(bot=True, url="https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action":"query","format":"json","generator":"search","gsrsearch":q,"gsrnamespace":6,"gsrlimit":n,"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":330})))
    out = []
    for p in (j.get("query", {}).get("pages", {}) or {}).values():
        ii = p["imageinfo"][0]; m = ii.get("extmetadata", {}); ii["url"] = ii["url"].split("?")[0]
        g = lambda k: re.sub(r"<[^>]+>", "", H.unescape(m.get(k, {}).get("value", ""))).strip()
        if BAD.search(g("LicenseShortName")) or not re.search(r"\.(jpe?g|png|webp)$", ii["url"], re.I): continue
        out.append({"src":"Wikimedia Commons","title":p["title"].replace("File:",""),"thumb":ii["thumburl"],"full":ii["url"],"dl":(ii["thumburl"].split("?")[0].replace("/330px-","/1280px-") if "/330px-" in ii["thumburl"] and ii["width"] > 1280 else ii["url"]),"w":ii["width"],"h":ii["height"],
                    "license":g("LicenseShortName"),"author":g("Artist")[:60],"date":(re.search(r"\d{4}-\d{2}-\d{2}|\d{4}", g("DateTimeOriginal") or g("DateTime")) or [""])[0],"page":ii.get("descriptionurl","")})
    return out
def openverse(q, n=10):
    try: j = json.loads(get(bot=True, url="https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q":q,"license_type":"commercial","page_size":n})))
    except Exception: return []
    return [{"src":"Openverse/"+(x.get("source") or ""),"title":x.get("title",""),"thumb":x.get("thumbnail") or x["url"],"full":x["url"],"w":x.get("width") or 0,"h":x.get("height") or 0,
             "license":f"{(x.get('license') or '').upper()} {x.get('license_version') or ''}".strip(),"author":(x.get("creator") or "")[:60],"date":"","page":x.get("foreign_landing_url","")} for x in j.get("results",[])]
def kho(c, q):
    if not q: return []
    j = gw(c, "kho", q=q, n=15)
    return [{"src":"Kho ảnh VNA","title":f"{x['folder']}/{x['name']}","kho_id":x["id"],"_b":base64.b64decode(x["b64"]),"w":x.get("w") or 0,"h":x.get("h") or 0,
             "license":"Kho ảnh nội bộ VNA","author":"","date":"","page":""} for x in (j.get("items") or [])] if j.get("ok") else []
def sheet(cands, path, cols=5, w=260, h=180):
    rows = max(1, (len(cands) + cols - 1) // cols); im = Image.new("RGB", (cols * w, rows * (h + 16)), "white"); d = ImageDraw.Draw(im)
    for k, c in enumerate(cands):
        try:
            b = c.get("_b") or get(c["thumb"], 40, raw=True, bot=True)
            t = Image.open(io.BytesIO(b)).convert("RGB"); t.thumbnail((w - 6, h - 6))
            x, y = (k % cols) * w, (k // cols) * (h + 16); im.paste(t, (x + 3, y + 3)); d.text((x + 4, y + h), f"#{k+1}", fill="red")
        except Exception: c["_bad"] = True
    im.save(path, quality=65)
def find(c, slot, q_en, q_kho, banner, D):
    C = kho(c, q_kho)
    C = [x for x in C if not banner or (x["w"] or 0) >= (x["h"] or 1)]   # banner: chỉ ảnh ngang
    qs = q_en if isinstance(q_en, list) else [q_en]; w = qs[0].split()
    qs += [" ".join(w[:3]), " ".join(w[:2])] if len(w) > 2 else []
    found = []; seen = set()
    for q in dict.fromkeys(x for x in qs if x):
        for f in (commons, openverse):
            try: r = f(q)
            except Exception: r = []
            for x in r:
                ok = (x["w"] or 0) >= (1200 if banner else 900) and (not banner or x["w"] >= x["h"])
                if ok and x["full"] not in seen: seen.add(x["full"]); found.append(x)
        if len(found) >= 12: break
    for x in found:
        if (x["w"] or 0) >= (1200 if banner else 900) and (not banner or x["w"] >= x["h"]): C.append(x)
    C = C[:20]; p = f"{D}/cand_{slot}.jpg"; sheet(C, p)
    for x in C: x.pop("_b", None)
    return C, p
def download(c, x, path):
    b = base64.b64decode(gw(c, "kho", id=x["kho_id"], w=1600)["b64"]) if x.get("kho_id") else get(x.get("dl") or x["full"], 180, raw=True, bot=True)
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((1600, 1600)); im.save(path, quality=88); return im.size
