"""Luồng bài gốc (Tiếng Anh / Tiếng Việt).
Nguồn: Docs cũ 'Còn' + ảnh 'Đúng' → bản sao Docs cũ; còn lại → dựng lại từ bài web.
Agent sửa thẳng + tô vàng; chỗ cần BTV kiểm → comment ngắn. Token chỉ tốn ở bước kiểm chứng (và chọn ảnh nếu bài cần sửa ảnh)."""
import os, re, io, json, time, base64, shutil
from PIL import Image
from docx import Document
from core import HOME, get, doc_id, doc_export, claude, fill, gw, log
from rich import article, text
from autocheck import check, img_hash, same
import imgfind, qa, build, docxedit, factcheck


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


def run(c, tab, row, R, who, C):
    g = lambda k: R[C[k] - 1].strip() if k in C else ""
    meta = {k: g(k) for k in c["cols"]["goc"]}; meta.update(tab=tab, row=row)
    slug = meta["slug"] or re.sub(r"\W+", "-", meta["kw"]).strip("-"); D = os.path.join(HOME, "runs", slug + c.get("_tag", ""))
    resume = c.get("_resume") and (os.path.exists(D + "/edits.json") or os.path.exists(D + "/edits_1.json"))
    if not resume: shutil.rmtree(D, ignore_errors=True)
    os.makedirs(D + "/old", exist_ok=True); usage = {"in": 0, "out": 0, "sec": 0}
    today = time.strftime(c["today_fmt"]); month = time.strftime("%m/%Y")
    use_docs = meta["docs_status"] == "Còn" and meta["anh"] == "Đúng" and doc_id(meta["docs_cu"])
    need_img = (not use_docs) and "ảnh" in meta["next"].lower()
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
        edits, kiem, aq = [], [], {}
        for ci, part in enumerate(chunks):
            sub = {i: num[i] for i in part}; body = docxedit.agent_text(sub, hdr + (f" | Phần {ci + 1}/{len(chunks)} của bài (chỉ kiểm & sửa các đoạn dưới đây)" if len(chunks) > 1 else ""))
            lowp = body.lower(); ru = [f for f in reuse if f["dt"].lower() in lowp]
            if ru: body += "\n\nĐÃ KIỂM GẦN ĐÂY (dùng lại, không tìm lại):\n" + "\n".join(f"- {f['dt']} | {f['tt']}: {f['gt']} | {f['nguon']} ({f.get('ngay','')})" for f in ru)
            open(D + "/text.txt", "w", encoding="utf-8").write(body)
            fn = D + f"/edits_{ci + 1}.json"
            if not (resume and os.path.exists(fn)):
                if os.path.exists(D + "/edits.json"): os.remove(D + "/edits.json")
                r = claude(c, fill("check_rewrite.md", TODAY=today, MONTH=month, CACHE_DAYS=days, SLOTS=slot_txt if ci == 0 else "(không có)"), D,
                           tools="Read,Write,WebSearch,WebFetch", max_turns=lim.get("max_turns_check", 150))
                for k in ("in", "out", "sec"): usage[k] += r[k]
                log(f"  [{slug}] kiểm chứng+sửa phần {ci + 1}/{len(chunks)} ({nguon}, {len(part)} đoạn): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
                if not os.path.exists(D + "/edits.json"): raise RuntimeError(f"Agent không ghi kết quả phần {ci + 1}: " + str(r.get("result", ""))[:200])
                os.replace(D + "/edits.json", fn)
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
        lead = "Chưa xác minh được, nguồn mâu thuẫn/không có" if all(f["kq"] == "khong_ro" for f in fs) else "Chưa kiểm (Agent hết lượt tìm)"
        edits.append({"id": n, "giu_nguyen": True, "_raw": f"{lead}: {a}" + (f" | Nguồn đã xem: {src}" if src else "")})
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
        def srcline(cd): return cd.get("src", "") + (f", {cd['license']}" if cd.get("license") else "") + (f", {cd['author']}" if cd.get("author") else "") + (f" – {cd['page']}" if cd.get("page") else "")
        def place(k, item):
            n = int(k.split(":")[1]); (build.replace_image(doc, refs[n], item) if k.startswith("img:") else build.add_image(doc, refs.get(n + 1, refs[n])["end"], item))
        # kho ảnh dùng chung: chủ đề đã có ảnh được chọn → dùng lại luôn (0 token), không trùng ảnh trong cùng bài
        try: lib = gw(c, "imgs", days=c.get("kho_anh_days", 365)).get("rows", [])
        except Exception as e: lib = []; log("kho ảnh lỗi", e)
        used = set(); saved = []; task = {}
        for k, v in slots.items():
            q = aq.get(k, {}); en = q.get("en") or [v.get("q") or meta["kw"]]; en = en if isinstance(en, list) else [en]; topic = en[0]
            hit = next((x for x in lib if qa.fold(x["chu_de"]) == qa.fold(topic) and x["src"] not in used), None)
            # kho ảnh VNA luôn ưu tiên: ảnh trong kho đã chọn không phải của VNA mà folder ảnh VNA có ảnh chủ đề này → chọn lại từ folder VNA
            if hit and not hit["kho_id"] and (q.get("kho") or topic):
                try:
                    if imgfind.kho(c, q.get("kho") or topic): hit = None
                except Exception: pass
            if hit:
                try:
                    p = f"{D}/new_{k.replace(':', '_')}.jpg"; imgfind.download(c, {"kho_id": hit["kho_id"], "dl": hit["src"], "full": hit["src"]} if hit["kho_id"] else {"dl": hit["src"], "full": hit["src"]}, p)
                    used.add(hit["src"])
                    cap = hit["caption"] if hit["lang"] == meta["lang"] else None
                    place(k, {"path": p, "caption": cap, "comment": ("Đã thêm ảnh" if k.startswith("add:") else "Đã thay ảnh") + f" | {v['why']} · dùng lại kho ảnh (đã chọn cho bài {hit['bai']}) | Nguồn ảnh: {hit['license']}, {hit['author']} – {hit['page'] or hit['src']}"})
                    nimg += 1; continue
                except Exception as e: log("dùng kho ảnh lỗi", e)
            n = int(k.split(":")[1])
            cands, sp = imgfind.find(c, k.replace(":", "_"), en, q.get("kho") or v.get("q") or topic, False, D)   # luôn tra folder ảnh VNA trước
            cands = [x for x in cands if x.get("full") not in used]
            old = f"{D}/old/{n}.jpg" if k.startswith("img:") and os.path.exists(f"{D}/old/{n}.jpg") else None
            task[k] = {"why": v["why"], "old": old, "context": ctx(k), "sheet": sp, "topic": topic,
                       "cands": [{"#": i + 1, **{kk: x[kk] for kk in ("src", "title", "license", "author", "date", "w", "h")}} for i, x in enumerate(cands)], "_c": cands}
        if task:
            json.dump({k: {kk: vv for kk, vv in v.items() if kk != "_c"} for k, v in task.items()}, open(D + "/img_task.json", "w"), ensure_ascii=False, indent=0)
            r = {"in": 0, "out": 0, "sec": 0} if resume and os.path.exists(D + "/img_choice.json") else claude(c, fill("images.md"), D, tools="Read,Write,WebSearch", max_turns=lim["max_turns_img"])
            for k in ("in", "out", "sec"): usage[k] += r[k]
            log(f"  [{slug}] chọn ảnh ({len(task)} ô, {len(slots) - len(task)} ô dùng kho ảnh): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
            ch = json.load(open(D + "/img_choice.json", encoding="utf-8"))
        else: ch = {}; log(f"  [{slug}] ảnh: {len(slots)} ô dùng lại kho ảnh, 0 token")
        for k, v in task.items():
            x = ch.get(k, {}); pick = x.get("chon"); n = int(k.split(":")[1])
            if pick and 1 <= int(pick) <= len(v["_c"]):
                cd = v["_c"][int(pick) - 1]; p = f"{D}/new_{k.replace(':', '_')}.jpg"; imgfind.download(c, cd, p)
                place(k, {"path": p, "caption": x.get("caption"), "comment": ("Đã thêm ảnh" if k.startswith("add:") else "Đã thay ảnh") + f" | {v['why']} · {x.get('ly_do', '')} | Nguồn ảnh: {srcline(cd)}"}); nimg += 1
                saved.append([v["topic"], meta["lang"], x.get("caption") or "", cd.get("dl") or cd.get("full", ""), cd.get("page", ""), cd.get("license", ""), cd.get("author", ""), cd.get("kho_id", ""), meta["kw"], who])
            else:
                bq = x.get("ban_quyen"); ga = x.get("gen_ai"); msg = f"Cần BTV xử lý ảnh · {v['why']}: không có ảnh tự do đúng nội dung."
                if bq: msg += f" Xin phép: {bq.get('chu_so_huu','')} – {bq.get('link','')} ({bq.get('lien_he','')}). Tin nhắn mẫu: \"{bq.get('tin_nhan','')}\""
                if ga: msg += f" Hoặc gen ảnh AI (ghi rõ ảnh AI), prompt: \"{ga}\""
                target = refs[n].get("img") if k.startswith("img:") else refs[n]["end"]
                if target is not None and target.tag == qn_p(): docxedit.comment(doc, target, [], msg)
        if saved:
            try: gw(c, "imgsAdd", rows=saved)
            except Exception as e: log("lưu kho ảnh lỗi", e)
    # ---- 5. lưu + tải lên
    out = f"{D}/{slug}_agent.docx"; doc.save(out); mb = docxedit.shrink(out)
    log(f"  [{slug}] file Docs: {mb[0]} → {mb[1]} MB")
    up = gw(c, "upload", title=f"[Agent] {meta['kw']} – {today}", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b64=base64.b64encode(open(out, "rb").read()).decode())
    if not up.get("ok"): raise RuntimeError("Tải Docs lỗi: " + str(up.get("err")))
    note = (f"{nguon}: kiểm {st['kiem_tt']} thông tin · {st['sua']} sửa (tô vàng) · {st['them']} đoạn thêm · {nimg} ảnh · {st['kiem']} comment cần BTV kiểm"
            + (f" · dùng lại {st['reuse']} từ kho nguồn" if st.get("reuse") else ""))
    return {"link": up["url"], "note": note, "usage": usage, "title": meta["kw"]}


def qn_p():
    from docx.oxml.ns import qn; return qn("w:p")
