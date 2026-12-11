"""Luồng bài gốc (Tiếng Anh / Tiếng Việt).
Nguồn: Docs cũ 'Còn' + ảnh 'Đúng' → bản sao Docs cũ; còn lại → dựng lại từ bài web.
Agent sửa thẳng + tô vàng; chỗ cần BTV kiểm → comment ngắn. Token chỉ tốn ở bước kiểm chứng (và chọn ảnh nếu bài cần sửa ảnh)."""
import os, re, io, json, time, base64, shutil
from PIL import Image
from docx import Document
from core import HOME, get, doc_id, doc_export, claude, fill, gw, log
from rich import article, text
from autocheck import check, img_hash, same
import imgfind, qa, build, docxedit, factcheck, dvhc, fmt


def _save(b, p, size=1600, q=85):
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((size, size)); im.save(p, quality=q, optimize=True); return im


def docs_images(html):
    h2 = html.find("<h2"); out = []
    for m in re.finditer(r'src="data:image/(\w+);base64,([^"]+)"', html):
        out.append((m.start() < h2 if h2 > 0 else False, base64.b64decode(m.group(2))))
    return out


def to_full(edits, texts, D):
    """Agent chỉ ghi cặp 'cu' → 'moi' (tiết kiệm token ra); code ghép thành đoạn hoàn chỉnh cho docxedit. Không khớp 'cu' → bỏ, ghi log."""
    out, cur, miss = [], {}, []
    for e in edits:
        i = e.get("id")
        if "text" in e or e.get("giu_nguyen"): out.append(e); continue
        if e.get("them_sau"): out.append(dict(e, text=e.get("moi", ""))); continue
        base = cur.get(i, texts.get(i, "")); cu = e.get("cu") or ""
        if cu == "*": new = e.get("moi", "")
        elif cu and cu in base: new = base.replace(cu, e.get("moi", ""), 1)
        else:   # khớp bỏ qua khoảng trắng (vd "6: 00" ↔ "6:00")
            m = re.search(r"\s*".join(re.escape(ch) for ch in cu if not ch.isspace()), base) if cu.strip() else None
            if not m: miss.append(e); continue
            new = base[:m.start()] + e.get("moi", "") + base[m.end():]
        cur[i] = new
        prev = next((x for x in out if x.get("id") == i and not x.get("them_sau") and not x.get("giu_nguyen")), None)
        if prev:
            prev["text"] = new
            if not prev.get("nguon") and e.get("nguon"): prev["nguon"], prev["ngay_nguon"] = e["nguon"], e.get("ngay_nguon", "")
            continue
        out.append(dict(e, text=new))
    if miss:
        log(f"    {len(miss)} chỗ sửa không khớp chữ trong đoạn → chuyển thành comment cho BTV")
        for e in miss: out.append(dict(e, giu_nguyen=True, text=e.get("moi", ""), ly_do=(e.get("ly_do") or "") + f" (thay '{e.get('cu','')}')"))
        json.dump(miss, open(D + "/miss.json", "w"), ensure_ascii=False)
    return out


# ---- ghi nguồn ảnh theo hướng dẫn "Thay ảnh | VNA": "Nguồn: <tác giả/đơn vị>", ảnh kho miễn phí ghi tên kho, KHÔNG ghi "Internet"
def orig_url(u):
    """URL ảnh thumbnail Wikimedia → URL file gốc (để truy dấu)."""
    m = re.match(r"https://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/thumb/(.+)/[^/]+$", u or "")
    return f"https://upload.wikimedia.org/wikipedia/commons/{m.group(1)}" if m else (u or "")
def img_url(cd): return f"https://drive.google.com/file/d/{cd['kho_id']}/view" if cd.get("kho_id") else orig_url(cd.get("full") or cd.get("dl") or cd.get("src_url") or "")
def credit(cd):
    if cd.get("official"): return cd.get("author") or "website chính thức"
    if cd.get("kho_id"): return "Vietnam Airlines" if cd.get("vna", True) else (cd.get("kho") or "Kho ảnh CTV")
    a = re.sub(r"\s*\(more photos\)", "", cd.get("author") or "").strip()
    pg = (cd.get("page") or "") + " " + (cd.get("src") or "")
    site = "Wikimedia Commons" if "wikimedia" in pg.lower() else "Flickr" if "flickr" in pg.lower() else (cd.get("src") or "").replace("Openverse/", "").strip().title() or "Wikimedia Commons"
    return f"{a}/{site}" if a else site
def with_src(cap, cd, en):
    cap = re.sub(r"\s*\((?:Nguồn|Source|Photo|Ảnh)\s*:[^)]*\)\.?\s*$", "", cap or "").rstrip(" .")
    tag = f"({'Source' if en else 'Nguồn'}: {credit(cd)})"
    return f"{cap} {tag}" if cap else tag
GEN2 = set("du lich travel guide nha hang quan an mon ngon khach san cho choi khu vui tre em dia diem kinh nghiem top best things food restaurant restaurants hotel hotels the and for with from city thanh pho tai gan nhung cac".split())
def words(*ts): return {w for t in ts for w in re.split(r"[^a-z0-9]+", qa.fold(t or "")) if len(w) >= 3 and w not in GEN2}


def img_pages(task, D, per=3):
    """Ghép (ảnh cũ + lưới ứng viên) của tối đa `per` ô vào 1 ảnh rộng ≤1560px (không bị thu nhỏ khi đọc)."""
    from PIL import ImageDraw
    ks = list(task); out = []
    for i in range(0, len(ks), per):
        rows = []
        for k in ks[i:i + per]:
            v = task[k]; key = tuple(x.get("title") for x in v["cands"])
            same_as = next((k2 for k2 in ks[:ks.index(k)] if tuple(x.get("title") for x in task[k2]["cands"]) == key), None)
            g = Image.open(v["sheet"]).convert("RGB") if not same_as else Image.new("RGB", (300, 196), "white")
            if same_as: ImageDraw.Draw(g).text((8, 90), f"ung vien giong O {same_as}", fill="black"); v["same_as"] = same_as
            o = Image.new("RGB", (260, max(196, g.height)), "white")
            if v.get("old") and os.path.exists(v["old"]):
                t = Image.open(v["old"]).convert("RGB"); t.thumbnail((254, 190)); o.paste(t, (3, 3)); ImageDraw.Draw(o).text((4, 182), "ANH CU", fill="red")
            row = Image.new("RGB", (260 + g.width, 26 + o.height), (230, 238, 255)); ImageDraw.Draw(row).text((6, 6), f"O {k}", fill="black")
            row.paste(o, (0, 26)); row.paste(g, (260, 26)); rows.append(row)
        W = max(r.width for r in rows); H = sum(r.height for r in rows); im = Image.new("RGB", (W, H), "white"); y = 0
        for r in rows: im.paste(r, (0, y)); y += r.height
        im.thumbnail((1560, 1560)); fn = f"chon_{i // per + 1}.jpg"; im.save(f"{D}/{fn}", quality=70); out.append(fn)
    return out
def dvhc_block(body, en):
    """Bảng phường/xã cũ → mới cho đúng các địa chỉ trong phần bài (0 token, nguồn chính thức sapnhap.bando.com.vn).
    Code đã tự sửa các trường hợp chắc chắn trước khi Agent đọc; bảng này chỉ còn phường bị chia + phường không có trong danh mục."""
    try: t = dvhc.table(body); unk = []
    except Exception as e: log("tra DVHC lỗi", e); t = ""; unk = []
    try:
        for l in body.splitlines(): unk += dvhc.unknown(l)
        unk = list(dict.fromkeys(unk))[:20]
    except Exception: unk = []
    inc = []
    for l in body.splitlines():
        m = re.match(r"\[(\d+)\]\s+(P|LI|Ô-BẢNG)\s+(.*)", l)
        if not m: continue
        for seg in (m.group(3).split(" | ") if m.group(2) == "Ô-BẢNG" else [m.group(3)]):
            ms = dvhc.incomplete(seg, en)
            if ms: inc.append((int(m.group(1)), seg[:110], ms))
    dvhc_block.inc = inc
    if not t and not unk and not inc: return ""
    s = "ĐỊA CHỈ HÀNH CHÍNH (code đã tra " + dvhc.SRCS + " và tự sửa phần chắc chắn; còn lại BẠN PHẢI XỬ LÝ HẾT):\n"
    if t: s += t + "\nDòng \"bị chia vào\": tìm theo số nhà/tên đường để chọn đúng phường mới (ma CT-A4).\n"
    if unk: s += ("Phường/xã KHÔNG có trong danh mục 07/2025 (đã gộp từ đợt trước) → tìm phường hiện tại của đúng địa chỉ đó (Google Maps/website cơ sở/báo về sáp nhập) rồi sửa: "
                  + "; ".join(unk) + "\n")
    if inc:
        s += ("ĐỊA CHỈ CHƯA ĐỦ \"Số nhà + đường, phường/xã, tỉnh/thành phố\" – BẮT BUỘC bổ sung từng dòng (hook sẽ chặn nếu bỏ sót): "
              "tìm địa chỉ hiện tại của đúng cơ sở (website chính chủ, Google Maps, báo/OTA uy tín) → ghi đủ số nhà + đường, phường/xã MỚI, tỉnh/thành mới "
              + ("(vd \"191 Ba Trieu Street, Hai Ba Trung Ward, Hanoi\"). " if en else "(vd \"191 Bà Triệu, phường Hai Bà Trưng, Hà Nội\"). ")
              + "Chỉ tìm được phường CŨ thì cứ ghi phường cũ, code tự đổi sang phường mới theo bảng VnExpress + sapnhap. Mã CT-A4, nguon = URL nơi thấy địa chỉ.\n"
              + "\n".join(f"- [{i}] {tx} → thiếu {', '.join(ms)}" for i, tx, ms in inc[:60]) + "\n")
    s += ("Bài tiếng Anh viết không dấu + \"Ward\"/\"Commune\" (vd Hai Chau Ward, Da Nang City). " if en else "") + "Không chắc → giu_nguyen kèm pho_bien/nguon_ds/de_xuat.\n"
    return s
def img_rules(c):
    """Dòng tiêu chí ảnh (mục B tab Checklist Ảnh) để duyệt ảnh đang có."""
    try:
        v = gw(c, "read", tab="Checklist Ảnh")["values"]
        L = [f"- {r[0]} {r[1]}: {r[2]}" for r in v if r and re.match(r"^A(1\.[1-4]|2\.1|3\.[1-4]|5\.\d)$", r[0]) and len(r) > 2]
        if L: return "\n".join(L)
    except Exception as e: log("đọc Checklist Ảnh lỗi", e)
    return "- Đúng nội dung đoạn văn, địa điểm, hiện trạng; sắc nét; không chữ/infographic, ảnh ghép, khung, watermark bên khác, người nổi tiếng"
def img_review(c, D, B, refs, doc, meta, usage, slug):
    """Bài 'Sửa text': ảnh giữ như web → sau khi QC thông tin, soi lại từng ảnh theo Checklist Ảnh + tiêu chí ảnh AI; lỗi → comment cho BTV."""
    ns = [n for n in sorted(refs) if refs[n].get("img") is not None and os.path.exists(f"{D}/old/{n}.jpg")]
    if not ns: return 0
    def ctx(n):
        h = next((text(B[i]["runs"]) for i in range(n - 2, -1, -1) if B[i]["t"] in ("h1", "h2", "h3", "h4")), meta["kw"])
        prev = next((text(B[i]["runs"]) for i in range(n - 2, -1, -1) if B[i]["t"] in ("p", "li")), "")
        cap = text(B[n]["runs"]) if n < len(B) and B[n]["t"] == "p" and not B[n].get("sapo") else ""
        return f"mục: {h[:70]} | đoạn trên: {prev[:120]} | caption: {cap[:110]}"
    for k, n in enumerate(ns, 1): shutil.copy(f"{D}/old/{n}.jpg", f"{D}/anh_{k}.jpg")
    lst = "\n".join(f"#{k} ({'ảnh đầu bài' if k == 1 and n <= 3 else 'ảnh trong bài'}) {ctx(n)}" for k, n in enumerate(ns, 1))
    r = claude(c, fill("img_review.md", N=len(ns), LIST=lst, RULES=img_rules(c)), D, tools="Read", model=c.get("model_img_review", "sonnet"), max_turns=len(ns) + 4)
    for k in ("in", "out", "sec"): usage[k] += r[k]
    open(D + "/img_review.txt", "w", encoding="utf-8").write(r.get("result") or "")
    nerr = 0; nai = 0
    for l in (r.get("result") or "").splitlines():
        x = [y.strip() for y in l.strip().lstrip("#").split("|")]
        if len(x) < 3 or not x[0].isdigit() or not 1 <= int(x[0]) <= len(ns): continue
        if x[2].lower().startswith("ai"): nai += 1
        if x[1].lower() == "loi" and len(x) >= 4:
            n = ns[int(x[0]) - 1]
            docxedit.comment(doc, refs[n]["img"], [], "Cần BTV check lại ảnh" + (" (ảnh có dấu hiệu AI)" if x[2].lower().startswith("ai") else "")
                             + "\nLỗi: " + x[3] + ("\nĐề xuất: " + x[4] if len(x) > 4 and x[4] else ""))
            nerr += 1
    log(f"  [{slug}] QC ảnh bài sửa text ({len(ns)} ảnh, {nai} ảnh AI, {nerr} lỗi): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
    return nerr


def rules(c, en):
    """Quy chuẩn viết đọc thẳng từ tab Checklist (sửa sheet là Agent áp dụng luôn); lỗi thì dùng file prompt dự phòng.
    Chỉ lấy dòng Agent tự sửa bằng chữ (N0, T2.4, P, V, F4.1); bỏ dòng code tự làm (✔ Code) và dòng BTV/người duyệt (✘)."""
    try:
        v = gw(c, "read", tab="Checklist Tiếng Anh" if en else "Checklist Tiếng Việt")["values"]
        L = []
        for r in v:
            r = (list(r) + [""] * 6)[:6]
            if not re.match(r"^(N0\.|T2\.4|P\d|V\d|F4\.1)", r[0]) or r[4].startswith(("✘", "✔ Code")): continue
            L.append(f"- {r[0]} {r[1]}: {r[2]}" + (f" (vd: {r[3]})" if r[3] and len(r[3]) < 80 else ""))
        if len(L) > 15:
            head = ("QUY CHUẨN VIẾT TIẾNG ANH" if en else "QUY CHUẨN VIẾT TIẾNG VIỆT") + " (tab Checklist – làm SAU khi đã kiểm xong thông tin; sửa chỗ sai rõ, mã CT-C4, không cần nguồn, không đổi con số):"
            return head + "\n" + "\n".join(L)
    except Exception as e: log("đọc checklist lỗi, dùng prompt dự phòng", e)
    return fill("trinh_bay_en.md" if en else "trinh_bay_vi.md")
def run(c, tab, row, R, who, C):
    g = lambda k: R[C[k] - 1].strip() if k in C else ""
    meta = {k: g(k) for k in c["cols"]["goc"]}; meta.update(tab=tab, row=row)
    slug = meta["slug"] or re.sub(r"\W+", "-", meta["kw"]).strip("-"); D = os.path.join(HOME, "runs", slug + c.get("_tag", ""))
    resume = c.get("_resume") and (os.path.exists(D + "/edits.json") or os.path.exists(D + "/edits_1.json"))
    if not resume: shutil.rmtree(D, ignore_errors=True)
    os.makedirs(D + "/old", exist_ok=True); usage = {"in": 0, "out": 0, "sec": 0}
    today = time.strftime(c["today_fmt"]); month = time.strftime("%m/%Y")
    use_docs = False   # 100% dựng lại từ bài đang đăng trên web, giữ định dạng web (Docs cũ chỉ dùng để lấy ảnh BTV đã thay)
    need_img = "ảnh" in meta["next"].lower()
    EN = "anh" in qa.fold(meta["lang"])   # bài tiếng Anh: quy chuẩn trình bày + "Source:"
    plan = {"img": {}, "add": {}, "notes": {}}; slots = {}; refs = {}; B = []
    # ---- 1. nguồn bài (0 token)
    if use_docs:
        doc = Document(io.BytesIO(get(f"https://docs.google.com/document/d/{doc_id(meta['docs_cu'])}/export?format=docx", 180, raw=True)))
        nguon = "bản sao Docs cũ"
    else:
        page = get(meta["url"]); d = article(page); B = d["blocks"]; json.dump(d, open(D + "/rich.json", "w"), ensure_ascii=False)
        H = {}; broken = []
        for n, x in [(i, b) for i, b in enumerate(B, 1) if b["t"] == "img"]:
            try: b = get(x["src"], 60, raw=True); _save(b, f"{D}/old/{n}.jpg", 1000, 72); H[n] = img_hash(b)
            except Exception: broken.append(n)
        doc, refs = build.build_plain(d, lambda n: f"{D}/old/{n}.jpg" if os.path.exists(f"{D}/old/{n}.jpg") else None)
        nguon = "dựng lại từ bài web" + (" (Docs cũ đã xoá)" if meta["docs_status"] != "Còn" else "")
        if need_img:   # ảnh BTV đã thay ở Docs cũ → khớp thứ tự với web; ảnh vỡ/thiếu → tìm ảnh mới
            dimg = []
            if meta["docs_status"] == "Còn" and doc_id(meta["docs_cu"]):
                try: dimg = [(pre, b, img_hash(b)) for pre, b in docs_images(doc_export(doc_id(meta["docs_cu"])))]
                except Exception as e: log("docs cũ lỗi", e)
            body_docs = [(b, h) for pre, b, h in dimg if not pre]
            webs = sorted(i for i, b in enumerate(B, 1) if b["t"] == "img"); hs = H.get; last = None; k_new = 0
            for b_, h_ in body_docs:
                m = next((n for n in webs if hs(n) and same(hs(n), h_)), None)
                if m is not None: last = m; continue
                cand = [n for n in webs if (last is None or n > last) and n not in plan["img"] and not (hs(n) and any(same(hs(n), hh) for _, hh in body_docs))]
                k_new += 1; p = f"{D}/docs_{k_new}.jpg"; _save(b_, p)
                if cand:
                    why = "ảnh web bị vỡ" if cand[0] in broken else "ảnh web khác ảnh BTV đã thay"
                    # ảnh web vỡ nhưng BTV đã chọn đúng ảnh ở Docs cũ → chỉ đặt lại ảnh đó, không tính là thay, không comment
                    plan["img"][cand[0]] = {"path": p, "comment": None if cand[0] in broken else "Đã thay ảnh | ảnh web khác ảnh BTV đã chọn ở Docs cũ → dùng ảnh Docs cũ"}; last = cand[0]
                else:
                    plan["add"][last or min(refs)] = {"path": p, "caption": "", "comment": "Đã thêm ảnh | ảnh BTV đã thêm ở Docs cũ, web chưa có | BTV viết caption"}
            for n in broken:
                if n not in plan["img"]: slots[f"img:{n}"] = {"why": "Ảnh web bị vỡ", "banner": False}
            # QC ảnh đang có (đúng nội dung chưa): 1 ảnh lưới + Haiku xem 1 lần → ảnh sai mới đi tìm ảnh thay
            ok_imgs = [n for n in webs if n not in broken and n not in plan["img"] and os.path.exists(f"{D}/old/{n}.jpg")]
            if ok_imgs and c.get("qc_anh", True):
                def sec(n):
                    h = next((text(B[i]["runs"]) for i in range(n - 2, -1, -1) if B[i]["t"] in ("h1", "h2", "h3", "h4")), meta["kw"])
                    cap = text(B[n]["runs"]) if n < len(B) and B[n]["t"] == "p" and not B[n].get("sapo") else ""
                    return h[:80], cap[:100]
                imgfind.sheet([{"_b": open(f"{D}/old/{n}.jpg", "rb").read()} for n in ok_imgs], D + "/qa_anh.jpg", cols=4, w=320, h=220)
                lst = "\n".join(f"#{k} | {sec(n)[0]} | {sec(n)[1]}" for k, n in enumerate(ok_imgs, 1))
                r = claude(c, fill("img_qc.md", N=len(ok_imgs), LIST=lst), D, tools="Read", model="haiku", max_turns=3)
                for k in ("in", "out", "sec"): usage[k] += r[k]
                bad = {}
                for l in (r.get("result") or "").splitlines():
                    x = [y.strip() for y in l.split("|")]
                    if len(x) >= 3 and x[0].lstrip("#").isdigit() and x[1].lower() == "sai" and 1 <= int(x[0].lstrip("#")) <= len(ok_imgs): bad[ok_imgs[int(x[0].lstrip("#")) - 1]] = x[2]
                log(f"  [{slug}] QC ảnh ({len(ok_imgs)} ảnh, {len(bad)} sai): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
                for n, why in bad.items(): slots[f"img:{n}"] = {"why": "Ảnh sai: " + why, "banner": False, "q": re.sub(r"^[\d.\s]+", "", sec(n)[0])}
            for x in check(d, int(time.strftime("%Y"))):
                if x["ma"] == "IMG-C1": slots[f"add:{x['id']}"] = {"why": "Mục H2 chưa có ảnh", "banner": False}
    # ---- 1b. địa chỉ hành chính mới bằng code (0 token): phường/xã cũ có đúng 1 đơn vị mới + bỏ cấp quận/huyện → sửa thẳng, Agent khỏi tốn lượt
    n_addr = 0
    if c.get("dvhc_code", True):
        from docx.oxml.ns import qn as _qn
        for p_ in list(doc.element.body.iter(_qn("w:p"))):
            tx_ = docxedit.text_of(p_)
            try: new_, ch_ = dvhc.fix(tx_, EN)
            except Exception as e: log("dvhc lỗi", e); break
            if ch_:
                rs_ = docxedit.replace_text(p_, new_)
                if rs_: docxedit.comment(doc, p_, rs_, "Đã update thông tin mới\nNguồn: " + dvhc.SRCS); n_addr += 1
        if n_addr: log(f"  [{slug}] địa chỉ hành chính mới (code): {n_addr} đoạn")
    num = docxedit.number(doc)
    hdr = f"URL: {meta['url']} | Ngôn ngữ: {meta['lang']} | Từ khoá: {meta['kw']} | Nguồn file: {nguon}"
    full = docxedit.agent_text(num, hdr)
    # kho "đã kiểm gần đây" dùng chung cho mọi BTV (0 token): chỉ đưa các đối tượng có tên xuất hiện trong bài
    days = c.get("kiem_cache_days", 30); reuse = []
    try:
        low = full.lower()
        reuse = [f for f in gw(c, "facts", days=days).get("rows", []) if len(f.get("dt", "")) >= 3 and f["dt"].lower() in low][:150]
    except Exception as e: log("kho nguồn lỗi", e)
    if c.get("_no_reuse"): reuse = []   # chỉ dùng khi đo token
    ctx = lambda k: (text(B[int(k.split(':')[1]) - 1]["runs"]) if B and "runs" in B[int(k.split(':')[1]) - 1] else meta["kw"])[:120]
    slot_txt = "; ".join(f"{k} ({v['why']}; nội dung: {ctx(k)})" for k, v in slots.items()) or "(không có)"
    # ---- 2. Agent kiểm chứng + sửa chữ: KHÔNG giới hạn số lần tìm. Bài dài chia thành các cụm mục H2 (mỗi cụm 1 lượt Agent)
    #      để ngữ cảnh mỗi lượt nhỏ → tổng token thấp hơn 1 lượt dài; đầu bài (title/sapo) đi kèm cụm đầu.
    if c.get("qc_mode") == "tang":   # ver B (chỉ để thử/đo) – xem factcheck.py
        lim = c["limits"]
        edits, kiem, aq, U = factcheck.run(c, D, num, hdr, reuse, today, month, slot_txt, bool(slots))
        for u in U.values():
            for k in ("in", "out", "sec"): usage[k] += u[k]
        usage["buoc"] = U; chunks = [0]
    else:
        lim = c["limits"]; ids = list(num); per = lim.get("muc_moi_cum", 6)
        cuts = [0]; nh = 0
        for k, i in enumerate(ids):
            if num[i][1] in ("H2", "H3"):   # 1 mục = 1 heading H2/H3
                nh += 1
                if nh > 1 and (nh - 1) % per == 0: cuts.append(k)
        cuts.append(len(ids)); chunks = [ids[cuts[x]:cuts[x + 1]] for x in range(len(cuts) - 1) if cuts[x] < cuts[x + 1]]
        if len(chunks) > 1 and len(chunks[-1]) < 25: chunks[-2] += chunks.pop()   # phần cuối ngắn (FAQ/kết luận) gộp vào phần trước, đỡ 1 lượt Agent
        edits, kiem, aq = [], [], {}; TB = rules(c, EN)
        for ci, part in enumerate(chunks):
            sub = {i: num[i] for i in part}; body = docxedit.agent_text(sub, hdr + (f" | Phần {ci + 1}/{len(chunks)} của bài (chỉ kiểm & sửa các đoạn dưới đây)" if len(chunks) > 1 else ""))
            lowp = body.lower(); ru = [f for f in reuse if f["dt"].lower() in lowp]
            if ru: body += "\n\nĐÃ KIỂM GẦN ĐÂY (dùng lại, không tìm lại):\n" + "\n".join(f"- {f['dt']} | {f['tt']}: {f['gt']} | {f['nguon']} ({f.get('ngay','')})" for f in ru)
            open(D + "/text.txt", "w", encoding="utf-8").write(body)
            DV = dvhc_block(body, EN)
            if EN: open(D + "/.en", "w").close()
            elif os.path.exists(D + "/.en"): os.remove(D + "/.en")
            fn = D + f"/edits_{ci + 1}.json"
            if not (resume and os.path.exists(fn)):
                for f_ in ("edits.json", ".hook_n", "hook_log.json"):   # addr_todo.json giữ lại cho hook
                    if os.path.exists(D + "/" + f_): os.remove(D + "/" + f_)
                r = claude(c, fill("check_rewrite.md", TODAY=today, MONTH=month, CACHE_DAYS=days, SLOTS=slot_txt if ci == 0 else "(không có)",
                                             NGUON_CHUAN=fill("nguon_chuan.md"), DVHC=DV, TRINH_BAY=TB), D,
                           tools="Read,Write,WebSearch,WebFetch", max_turns=lim.get("max_turns_check", 150), stop_hook="qc_stop.py")
                for k in ("in", "out", "sec"): usage[k] += r[k]
                log(f"  [{slug}] kiểm chứng+sửa phần {ci + 1}/{len(chunks)} ({nguon}, {len(part)} đoạn): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
                if not os.path.exists(D + "/edits.json"): raise RuntimeError(f"Agent không ghi kết quả phần {ci + 1}: " + str(r.get("result", ""))[:200])
                os.replace(D + "/edits.json", fn)
                if os.path.exists(D + "/hook_log.json"):
                    hl = json.load(open(D + "/hook_log.json")); os.replace(D + "/hook_log.json", D + f"/hook_log_{ci + 1}.json")
                    log(f"  [{slug}] hook QC phần {ci + 1}: chặn {hl.get('lan_chan', 0)} lần, còn {len(hl.get('thieu_kiem', []))} đoạn chưa kiểm")
            j = json.load(open(fn, encoding="utf-8"))
            if isinstance(j, list): j = {"edits": j}
            edits += [e for e in j.get("edits", []) if isinstance(e, dict) and e.get("id") in sub]
            kiem += [f for f in j.get("kiem", []) if isinstance(f, dict)]; aq.update(j.get("anh", {}) or {})
    usage["phan"] = len(chunks)
    edits = to_full(edits, {i: v[2] for i, v in num.items()}, D)
    for f in kiem:   # "gt" bỏ trống khi đúng như bài → lấy giá trị bài (để lưu kho nguồn)
        if f.get("kq") == "dung" and not f.get("gt"): f["gt"] = f.get("v") or ""
    # ---- 3. cổng chất lượng + sửa thẳng vào bài (0 token)
    edits, qnote = qa.check_edits(edits, {i: v[2] for i, v in num.items()}, {f.get("id"): f.get("dt") for f in kiem if f.get("dt")})
    # thông tin chưa xác minh/chưa kiểm mà Agent không ghi edit → gộp 1 comment/đoạn cho BTV
    have = {e.get("id") for e in edits}; pend = {}
    for f in kiem:
        if f.get("kq") in ("khong_ro", "chua_kiem") and f.get("id") not in have and f.get("id") in num: pend.setdefault(f["id"], []).append(f)
    for n, fs in pend.items():
        a = "; ".join(f"{f.get('tt','')} – {f.get('dt','')}" + (f" ({f['gt']})" if f.get("gt") else "") for f in fs[:4])
        src = next((f["nguon"] for f in fs if f.get("nguon")), "")
        srcs = list(dict.fromkeys(f["nguon"] for f in fs if f.get("nguon")))
        edits.append({"id": n, "giu_nguyen": True, "pho_bien": "các nguồn đã xem chưa thống nhất/chưa nhắc tới: " + a, "nguon_ds": srcs,
                      "de_xuat": "giữ nguyên nếu BTV xác nhận được trên Google Maps/fanpage, không thì bỏ chi tiết này"})
    hook_miss = []
    for ci in range(len(chunks)):
        fp = D + f"/hook_log_{ci + 1}.json"
        if os.path.exists(fp): hook_miss += json.load(open(fp)).get("thieu_kiem", [])
    have2 = {e.get("id") for e in edits} | {f.get("id") for f in kiem}
    hook_miss = [i for i in hook_miss if i in num and i not in have2]
    for i in hook_miss:
        edits.append({"id": i, "giu_nguyen": True, "pho_bien": "Agent chưa kiểm được thông tin trong đoạn này (đã hết lượt bổ sung)", "nguon_ds": [],
                      "de_xuat": "BTV kiểm các số liệu, giá, giờ, địa chỉ trong đoạn"})
    st = docxedit.apply(doc, num, edits)
    cnt = {k: sum(1 for f in kiem if f.get("kq") == k) for k in ("dung", "sai", "khong_ro", "chua_kiem")}
    st["kiem_tt"] = len(kiem); st["reuse"] = len(reuse)
    json.dump(kiem, open(D + "/kiem.json", "w"), ensure_ascii=False, indent=0)
    # lưu thông tin đã kiểm (có nguồn mở được, số khớp nguồn) vào kho dùng chung
    try:
        rows = [[f.get("dt", ""), f.get("tt", ""), f.get("gt", ""), f["nguon"], f.get("ngay", ""), meta["kw"], who] for f in kiem if qa.fact_ok(f)]
        if rows: gw(c, "factsAdd", rows=rows)
        st["luu"] = len(rows)
    except Exception as e: log("lưu kho nguồn lỗi", e)
    # ---- 4. ảnh (chỉ bài cần sửa ảnh)
    for n, it in plan["img"].items(): build.replace_image(doc, refs[n], it)
    for n, it in plan["add"].items(): build.add_image(doc, refs[n]["end"], it)
    nimg = sum(1 for it in plan["img"].values() if it.get("comment")) + len(plan["add"])
    if slots:
        def place(k, item):
            n = int(k.split(":")[1])
            if k.startswith("img:"): build.replace_image(doc, refs[n], item); return
            # ảnh thêm mới đặt ở CUỐI mục (sau khối cuối cùng trước heading kế tiếp), không đặt ngay dưới heading
            m = n
            while m < len(B) and B[m]["t"] not in ("h1", "h2", "h3", "h4"): m += 1
            end = next((refs[j]["end"] for j in range(m, n, -1) if j in refs), refs.get(n + 1, refs[n])["end"])
            build.add_image(doc, end, item)
        def note(k, why, ly_do, cd, bai=""):
            return (("Đã thêm ảnh" if k.startswith("add:") else "Đã thay ảnh") + f" | {why}" + (f" · {ly_do}" if ly_do else "")
                    + f" | Ảnh: {img_url(cd)}" + (f" | Giấy phép: {cd['license']}" if cd.get("license") else "")
                    + (f" | Lấy từ bài: {bai}" if bai and bai != meta["url"] else "") + (" | Cần BTV ghi đúng tên tác giả vào dòng Nguồn" if cd.get("kho_id") and not cd.get("vna", True) else ""))
        kept = [H[n] for n in (webs if need_img else []) if H.get(n) and f"img:{n}" not in slots and n not in plan["img"]]
        def dup(p):   # trong 1 bài không có 2 ảnh giống y hệt nhau
            h = img_hash(open(p, "rb").read()); d_ = any(same(h, x) for x in kept)
            if not d_: kept.append(h)
            return d_
        # kho ảnh dùng chung: chủ đề đã có ảnh được chọn → dùng lại luôn (0 token), không trùng ảnh trong cùng bài
        try: lib = gw(c, "imgs", days=c.get("kho_anh_days", 365)).get("rows", [])
        except Exception as e: lib = []; log("kho ảnh lỗi", e)
        used = set(); saved = []; task = {}
        for k, v in slots.items():
            q = aq.get(k, {}); en = q.get("en") or [v.get("q") or meta["kw"]]; en = en if isinstance(en, list) else [en]; topic = en[0]
            qk = q.get("kho") or v.get("q") or topic
            hit = next((x for x in lib if qa.fold(x["chu_de"]) == qa.fold(topic) and x["src"] not in used and x["lang"] == meta["lang"]), None)   # khác ngôn ngữ → đưa vào ứng viên để viết caption mới
            # folder ảnh VNA luôn ưu tiên: ảnh kho đã chọn không phải của VNA mà folder VNA có ảnh chủ đề này → chọn lại từ folder VNA
            if hit and not hit["kho_id"]:
                try:
                    if imgfind.kho(c, qk): hit = None
                except Exception: pass
            if hit:
                try:
                    cd = {"kho_id": hit["kho_id"], "dl": hit["src"], "full": hit["src"], "license": hit["license"], "author": hit["author"], "page": hit["page"]}
                    p = f"{D}/new_{k.replace(':', '_')}.jpg"; imgfind.download(c, cd, p)
                    if not dup(p):
                        used.add(hit["src"])
                        place(k, {"path": p, "caption": with_src(hit["caption"] or ctx(k)[:90], cd, EN), "comment": note(k, v["why"], "dùng lại Kho ảnh", cd, hit["bai"])})
                        nimg += 1; continue
                except Exception as e: log("dùng kho ảnh lỗi", e)
            n = int(k.split(":")[1])
            # lấy chéo: ảnh đã chọn cho các bài cùng nhóm (cùng địa danh/chủ đề) → đưa vào ứng viên
            kw_ = words(topic, qk, meta["kw"])
            rel = [{"src": "Kho ảnh đã chọn", "title": x["chu_de"], "thumb": x["src"], "full": x["src"], "dl": x["src"], "license": x["license"],
                    "author": x["author"], "page": x["page"], "date": "", "w": 0, "h": 0, "bai": x["bai"]}
                   for x in lib if not x["kho_id"] and x["src"] not in used and kw_ & words(x["chu_de"], x["bai"])][:6]
            off = imgfind.official(q.get("trang") or [])   # ảnh website chính chủ của địa điểm (ghi nguồn tên đơn vị)
            cands, sp = imgfind.find(c, k.replace(":", "_"), en, qk, False, D, extra=off + rel)   # folder ảnh VNA/CTV trước
            cands = [x for x in cands if x.get("full") not in used]
            old = f"{D}/old/{n}.jpg" if k.startswith("img:") and os.path.exists(f"{D}/old/{n}.jpg") else None
            task[k] = {"why": v["why"], "old": old, "context": ctx(k), "sheet": sp, "topic": topic,
                       "cands": [{"#": i + 1, **{kk: x.get(kk) for kk in ("src", "title", "license", "author", "date", "w", "h")}} for i, x in enumerate(cands)], "_c": cands}
        if task:
            json.dump({k: {kk: vv for kk, vv in v.items() if kk != "_c"} for k, v in task.items()}, open(D + "/img_task.json", "w"), ensure_ascii=False, indent=0)
            pages = img_pages(task, D)   # gộp lưới ứng viên + ảnh cũ của tối đa 3 ô vào 1 ảnh → Agent đọc hết trong 1 lượt
            sq = lambda t: " ".join(str(t).split())[:260]
            tx = "\n".join(f"- Ô {k} | {v['why']} | chủ đề: {v['topic']} | đoạn: {sq(v['context'])}\n  ứng viên: " +
                           (f"giống ô {v['same_as']}" if v.get("same_as") else "; ".join(f"#{x['#']} {x['src'][:22]} {x.get('w') or '?'}x{x.get('h') or '?'}" for x in v["cands"])) for k, v in task.items())
            r = {"in": 0, "out": 0, "sec": 0} if resume and os.path.exists(D + "/img_choice.json") else claude(
                c, fill("images.md", LANG="TIẾNG ANH (bài tiếng Anh)" if EN else "TIẾNG VIỆT", PAGES=", ".join(pages), TASK=tx), D,
                tools="Read,Write", model=lim.get("model_img", "haiku"), max_turns=lim.get("max_turns_img", 8))
            for k in ("in", "out", "sec"): usage[k] += r[k]
            log(f"  [{slug}] chọn ảnh ({len(task)} ô, {len(slots) - len(task)} ô dùng kho ảnh): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
            ch = json.load(open(D + "/img_choice.json", encoding="utf-8"))
        else: ch = {}; log(f"  [{slug}] ảnh: {len(slots)} ô dùng lại kho ảnh, 0 token")
        for k, v in task.items():
            x = ch.get(k, {}); pick = x.get("chon"); n = int(k.split(":")[1]); placed = False
            if pick and 1 <= int(pick) <= len(v["_c"]):
                cd = v["_c"][int(pick) - 1]; p = f"{D}/new_{k.replace(':', '_')}.jpg"; imgfind.download(c, cd, p)
                if dup(p): log(f"  [{slug}] {k}: ảnh chọn trùng y hệt ảnh khác trong bài → bỏ")
                else:
                    place(k, {"path": p, "caption": with_src(x.get("caption"), cd, EN), "comment": note(k, v["why"], x.get("ly_do", ""), cd, cd.get("bai", ""))}); nimg += 1; placed = True
                    used.add(cd.get("full"))
                    if not cd.get("bai"):
                        saved.append([v["topic"], meta["lang"], re.sub(r"\s*\((?:Nguồn|Source)[^)]*\)\s*$", "", x.get("caption") or ""), cd.get("dl") or cd.get("full", ""), cd.get("page", ""),
                                      cd.get("license", ""), cd.get("author", "") or (credit(cd) if cd.get("kho_id") else ""), cd.get("kho_id", ""), meta["url"], who])
            if not placed:
                bq = x.get("ban_quyen"); ga = x.get("gen_ai"); msg = f"Cần BTV xử lý ảnh · {v['why']}: không có ảnh đạt chuẩn (đúng nội dung, ngang/vuông ≥1000px, không trùng) trong kho VNA/CTV/kho đã chọn/ảnh tự do. Tìm ảnh xin phép tác giả hoặc mua theo tab Checklist Ảnh."
                if bq: msg += f" Xin phép: {bq.get('chu_so_huu','')} – {bq.get('link','')} ({bq.get('lien_he','')}). Tin nhắn mẫu: \"{bq.get('tin_nhan','')}\""
                if ga: msg += f" Hoặc gen ảnh AI (không ghi nguồn), prompt: \"{ga}\""
                tr = [u for u in (aq.get(k, {}).get("trang") or []) if u]
                if tr: msg += " Ảnh trên website/fanpage chính chủ (ảnh đơn vị đăng được dùng, ghi nguồn tên đơn vị): " + " ; ".join(tr[:2])
                target = refs[n].get("img") if k.startswith("img:") else refs[n]["end"]
                if target is not None and target.tag == qn_p(): docxedit.comment(doc, target, [], msg)
        if saved:
            try: gw(c, "imgsAdd", rows=saved)
            except Exception as e: log("lưu kho ảnh lỗi", e)
    # ---- 4. (bài chỉ sửa text) QC lại ảnh đang có SAU khi QC thông tin: chỉ ghi lỗi cho BTV, không thay ảnh
    n_imgrev = 0
    if not need_img and c.get("qc_anh_text", True):
        try: n_imgrev = img_review(c, D, B, refs, doc, meta, usage, slug)
        except Exception as e: log("QC ảnh (bài sửa text) lỗi", e)
    if need_img:
        inet = [n for n in webs if f"img:{n}" not in slots and n not in plan["img"] and n < len(B) and B[n]["t"] == "p"
                and re.search(r"\((?:Nguồn|Source)\s*:\s*Internet", text(B[n]["runs"]), re.I)]
        if inet and refs[inet[0]].get("img") is not None:
            docxedit.comment(doc, refs[inet[0]]["img"], [], f"Cần BTV kiểm nguồn ảnh: {len(inet)} ảnh giữ nguyên đang ghi 'Nguồn: Internet' (ảnh số "
                             + ", ".join(str(webs.index(n) + 1) for n in inet) + "). Theo hướng dẫn Thay ảnh VNA không ghi Internet → ghi đúng tên đơn vị/tác giả, hoặc thay ảnh.")
    # ---- 4a. đổi phường cũ Agent vừa ghi sang phường mới (0 token, 2 nguồn VnExpress + sapnhap)
    from docx.oxml.ns import qn as _qn
    for p_ in list(doc.element.body.iter(_qn("w:p"))):
        tx_ = docxedit.text_of(p_)
        try: new_, ch_ = dvhc.fix(tx_, EN)
        except Exception: break
        if ch_:
            rs_ = docxedit.replace_text(p_, new_)
            if rs_ and p_.find(".//" + _qn("w:commentRangeStart")) is None: docxedit.comment(doc, p_, rs_, "Đã update thông tin mới\nNguồn: " + dvhc.SRCS)
            n_addr += 1
    # ---- 4b. rà địa chỉ còn sót (0 token): còn cấp quận/huyện, phường/xã cũ, hoặc thiếu phường/tỉnh mà chưa có comment → comment BTV
    n_left = 0
    for p_ in doc.element.body.iter(_qn("w:p")):
        ow_ = dvhc.old_wards(docxedit.text_of(p_), EN)
        if ow_:
            docxedit.comment(doc, p_, [], docxedit.need_check({"pho_bien": "; ".join(f"{o} là tên cũ" + (f", nay thuộc 1 trong: {', '.join(c)}" if c else " (đã gộp trước 2025)") for o, c in ow_), "nguon": dvhc.SRCS,
                             "de_xuat": "chọn phường/xã mới theo số nhà + đường"})); n_left += 1; continue
        if p_.find(".//" + _qn("w:commentRangeStart")) is not None: continue
        ms_ = dvhc.incomplete(docxedit.text_of(p_), EN)
        if ms_:
            docxedit.comment(doc, p_, [], docxedit.need_check({"pho_bien": "Địa chỉ còn thiếu " + ", ".join(ms_) + " (Agent chưa tìm được địa chỉ đầy đủ)", "nguon": dvhc.SRCS,
                             "de_xuat": "ghi đủ: Số nhà + đường, phường/xã mới, tỉnh/thành phố"})); n_left += 1; continue
        if p_.find(".//" + _qn("w:commentRangeStart")) is not None: continue
        lo = dvhc.leftovers(docxedit.text_of(p_), EN)
        if lo:
            docxedit.comment(doc, p_, [], docxedit.need_check({"pho_bien": lo, "nguon": dvhc.SRCS,
                             "de_xuat": "bỏ cấp quận/huyện; phường bị chia thì chọn phường mới theo số nhà/tên đường"})); n_left += 1
    # ---- 4c. chuẩn hoá định dạng theo checklist – bước cuối (0 token)
    fs = fmt.run(doc, EN); log(f"  [{slug}] định dạng: {fs}")
    # ---- 4d. hook kiểm cuối theo checklist (0 token)
    import audit
    ok_, errs = audit.run(doc, EN, hook_miss)
    log(f"  [{slug}] hook kiểm cuối: " + ("ĐẠT" if ok_ else "; ".join(errs)))
    # ---- 5. lưu + tải lên
    out = f"{D}/{slug}_agent.docx"; doc.save(out); mb = docxedit.shrink(out)
    log(f"  [{slug}] file Docs: {mb[0]} → {mb[1]} MB")
    up = gw(c, "upload", title=f"[Agent] {meta['kw']} – {today}", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b64=base64.b64encode(open(out, "rb").read()).decode())
    if not up.get("ok"): raise RuntimeError("Tải Docs lỗi: " + str(up.get("err")))
    note = (f"{nguon}: kiểm {st['kiem_tt']} thông tin · {st['sua']} sửa (tô vàng) · {st['them']} đoạn thêm · {nimg} ảnh · {st['kiem']} comment cần BTV kiểm"
            + (f" · dùng lại {st['reuse']} từ kho nguồn" if st.get("reuse") else "")
            + (f" · {n_addr} địa chỉ đổi theo sapnhap" if n_addr else "") + (f" · {n_imgrev} ảnh lỗi cần BTV xem" if n_imgrev else "") + (" · Hook QC: đạt" if ok_ else " · Hook QC chưa đạt: " + "; ".join(errs)) + (f" · {n_left} địa chỉ cần BTV chọn phường" if n_left else ""))
    return {"link": up["url"], "note": note, "usage": usage, "title": meta["kw"]}


def qn_p():
    from docx.oxml.ns import qn; return qn("w:p")
