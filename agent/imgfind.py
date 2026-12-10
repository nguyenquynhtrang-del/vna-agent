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
    ws = q.split(); tries = [q] + ([" ".join(ws[-2:]), " ".join(ws[:2])] if len(ws) > 2 else [])   # "Cầu Rồng Đà Nẵng" → thử thêm "Đà Nẵng"
    for t in dict.fromkeys(tries):
        j = gw(c, "kho", q=t, n=15)
        if j.get("items"): break
    return [{"src":("Kho ảnh VNA" if x.get("vna", True) else "Kho ảnh CTV") + (f" ({x['kho']})" if x.get("kho") else ""),"title":f"{x['folder']}/{x['name']}","kho_id":x["id"],
             "vna":x.get("vna", True),"kho":x.get("kho",""),"_b":base64.b64decode(x["b64"]),"w":x.get("w") or 0,"h":x.get("h") or 0,
             "license":"Kho ảnh nội bộ VNA" if x.get("vna", True) else "Kho ảnh CTV","author":"","date":"","page":""} for x in (j.get("items") or [])] if j.get("ok") else []
def shape_ok(x, minw=1000):
    """Tiêu chí ảnh: ngang ≥1000px; không có ảnh ngang thì ảnh vuông (ảnh quán/hotel trên FB thường vuông). Loại ảnh dọc, ảnh nhỏ.
    Kích thước chưa biết (0) → giữ lại, Agent xem lưới ảnh."""
    w, h = x.get("w") or 0, x.get("h") or 0
    if not w or not h: return True
    return w >= minw and w >= 0.9 * h
def order(C):   # ảnh ngang trước, vuông sau (giữ thứ tự nguồn trong mỗi nhóm)
    return sorted(C, key=lambda x: 0 if not x.get("h") or x["w"] > 1.1 * x["h"] else 1)
def sheet(cands, path, cols=5, w=260, h=180):
    rows = max(1, (len(cands) + cols - 1) // cols); im = Image.new("RGB", (cols * w, rows * (h + 16)), "white"); d = ImageDraw.Draw(im)
    for k, c in enumerate(cands):
        try:
            b = c.get("_b") or get(c["thumb"], 40, raw=True, bot=True)
            t = Image.open(io.BytesIO(b)).convert("RGB"); t.thumbnail((w - 6, h - 6))
            x, y = (k % cols) * w, (k // cols) * (h + 16); im.paste(t, (x + 3, y + 3)); d.text((x + 4, y + h), f"#{k+1}", fill="red")
        except Exception: c["_bad"] = True
    im.save(path, quality=65)
def find(c, slot, q_en, q_kho, banner, D, extra=()):
    """Thứ tự ứng viên: folder ảnh VNA → kho ảnh CTV (năm trước) → ảnh đã chọn cho bài cùng nhóm → Wikimedia/Openverse."""
    K = kho(c, q_kho)
    C = (order([x for x in K if x.get("vna", True) and shape_ok(x)]) + order([x for x in K if not x.get("vna", True) and shape_ok(x)]))[:6] + list(extra)[:2]   # chừa ≥2 suất cho ảnh tự do
    C = [x for x in C if not banner or (x["w"] or 0) >= (x["h"] or 1)]   # banner: chỉ ảnh ngang
    qs = q_en if isinstance(q_en, list) else [q_en]; w = qs[0].split()
    qs += [" ".join(w[:3]), " ".join(w[:2])] if len(w) > 2 else []
    found = []; seen = set()
    for q in dict.fromkeys(x for x in qs if x):
        for f in (commons, openverse):
            try: r = f(q)
            except Exception: r = []
            for x in r:
                ok = shape_ok(x, 1200 if banner else 1000) and (not banner or x["w"] >= x["h"])
                if ok and x["full"] not in seen: seen.add(x["full"]); found.append(x)
        if len(found) >= 12: break
    C += order(found)
    C = C[:10]; p = f"{D}/cand_{slot}.jpg"; sheet(C, p)   # 10 ứng viên/ô (nguồn ưu tiên đứng trước) – đủ chọn, ảnh lưới nhỏ hơn
    for x in C: x.pop("_b", None)
    return C, p
def download(c, x, path):
    b = base64.b64decode(gw(c, "kho", id=x["kho_id"], w=1600)["b64"]) if x.get("kho_id") else get(x.get("dl") or x["full"], 180, raw=True, bot=True)
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((1600, 1600)); im.save(path, quality=88); return im.size
SOCIAL = re.compile(r"facebook\.com|fb\.com|instagram\.com|tiktok\.com|threads\.net|x\.com|twitter\.com|pinterest|google\.|tripadvisor|booking\.com|agoda|traveloka|foody|vietnamairlines\.com", re.I)
def official(urls, n=2):
    """Ảnh do chính đơn vị đăng trên website chính chủ (og:image) → được dùng, ghi nguồn tên đơn vị (Checklist Ảnh A4.1).
    Mạng xã hội/OTA không tải (cần đăng nhập/không phải chính chủ) – chỉ đưa link vào comment cho BTV."""
    out = []
    for u in (urls or [])[:3]:
        if not u or SOCIAL.search(u): continue
        try:
            h = get(u, 30)
            m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', h) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', h)
            if not m: continue
            src = urllib.parse.urljoin(u, H.unescape(m.group(1)))
            b = get(src, 40, raw=True, bot=True); im = Image.open(io.BytesIO(b))
            site = re.sub(r"^www\.", "", urllib.parse.urlparse(u).netloc)
            t = re.search(r"<title[^>]*>([^<]{2,80})", h); name = (t.group(1).split("|")[0].split(" - ")[0].strip() if t else site)
            x = {"full": src, "dl": src, "thumb": src, "_b": b, "w": im.size[0], "h": im.size[1], "page": u, "src": "Web chính chủ", "title": name,
                 "author": H.unescape(name), "license": "Ảnh đơn vị đăng công khai trên website chính thức", "official": True}
            if shape_ok(x): out.append(x)
        except Exception: pass
        if len(out) >= n: break
    return out
