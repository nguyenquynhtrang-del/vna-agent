"""Luồng bài gốc (Tiếng Anh / Tiếng Việt).
Nguồn: Docs cũ 'Còn' + ảnh 'Đúng' → bản sao Docs cũ; còn lại → dựng lại từ bài web.
Agent sửa thẳng + tô vàng; chỗ cần BTV kiểm → comment ngắn. Token chỉ tốn ở bước kiểm chứng (và chọn ảnh nếu bài cần sửa ảnh)."""
import os, re, io, json, time, base64, shutil
from PIL import Image
from docx import Document
from core import HOME, get, doc_id, doc_export, claude, fill, gw, log
from rich import article, text
from autocheck import check, img_hash, same
import imgfind, qa, build, docxedit


def _save(b, p, size=1600, q=85):
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((size, size)); im.save(p, quality=q, optimize=True); return im


def docs_images(html):
    h2 = html.find("<h2"); out = []
    for m in re.finditer(r'src="data:image/(\w+);base64,([^"]+)"', html):
        out.append((m.start() < h2 if h2 > 0 else False, base64.b64decode(m.group(2))))
    return out


def run(c, tab, row, R, who, C):
    g = lambda k: R[C[k] - 1].strip() if k in C else ""
    meta = {k: g(k) for k in c["cols"]["goc"]}; meta.update(tab=tab, row=row)
    slug = meta["slug"] or re.sub(r"\W+", "-", meta["kw"]).strip("-"); D = os.path.join(HOME, "runs", slug)
    resume = c.get("_resume") and os.path.exists(D + "/edits.json")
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
                    plan["img"][cand[0]] = {"path": p, "comment": f"IMG-A · {why} → lấy ảnh BTV đã chọn ở Docs cũ (cùng vị trí). BTV kiểm ảnh khớp caption."}; last = cand[0]
                else:
                    plan["add"][last or min(refs)] = {"path": p, "caption": "", "comment": "IMG-C · Ảnh BTV đã thêm ở Docs cũ nhưng web chưa có → bổ sung. BTV viết caption."}
            for n in broken:
                if n not in plan["img"]: slots[f"img:{n}"] = {"why": "Ảnh web bị vỡ", "banner": False}
            for x in check(d, int(time.strftime("%Y"))):
                if x["ma"] == "IMG-C1": slots[f"add:{x['id']}"] = {"why": "Mục H2 chưa có ảnh", "banner": False}
    num = docxedit.number(doc)
    hdr = f"URL: {meta['url']} | Ngôn ngữ: {meta['lang']} | Từ khoá: {meta['kw']} | Nguồn file: {nguon}"
    body = docxedit.agent_text(num, hdr)
    # kho "đã kiểm gần đây" dùng chung cho mọi BTV (0 token): chỉ đưa các đối tượng có tên xuất hiện trong bài
    days = c.get("kiem_cache_days", 30); reuse = []
    try:
        low = body.lower()
        reuse = [f for f in gw(c, "facts", days=days).get("rows", []) if len(f.get("dt", "")) >= 3 and f["dt"].lower() in low][:80]
    except Exception as e: log("kho nguồn lỗi", e)
    if reuse:
        body += "\n\nĐÃ KIỂM GẦN ĐÂY (dùng lại, không tìm lại):\n" + "\n".join(f"- {f['dt']} | {f['tt']}: {f['gt']} | {f['nguon']} ({f.get('ngay','')})" for f in reuse)
    open(D + "/text.txt", "w", encoding="utf-8").write(body)
    ctx = lambda k: (text(B[int(k.split(':')[1]) - 1]["runs"]) if B and "runs" in B[int(k.split(':')[1]) - 1] else meta["kw"])[:120]
    slot_txt = "; ".join(f"{k} ({v['why']}; nội dung: {ctx(k)})" for k, v in slots.items()) or "(không có)"
    # ---- 2. Agent kiểm chứng + sửa chữ
    lim = c["limits"]
    # hạn mức tìm kiếm co giãn theo số mục (H2/H3 ≈ số đối tượng cần kiểm), có trần để giữ token
    nh = sum(1 for v in num.values() if v[1] in ("H2", "H3"))
    ws = min(lim.get("web_search_max", 25), max(lim["web_search"], nh + 4))
    wf = min(lim.get("web_fetch_max", 10), max(lim["web_fetch"], nh // 2))
    turns = max(lim["max_turns_check"], ws + 15)
    r = {"in": 0, "out": 0, "sec": 0} if resume else claude(c, fill("check_rewrite.md", TODAY=today, MONTH=month, WS=ws, WF=wf, CACHE_DAYS=days, SLOTS=slot_txt), D,
                                                         tools="Read,Write,WebSearch,WebFetch", max_turns=turns)
    for k in ("in", "out", "sec"): usage[k] += r[k]
    log(f"  [{slug}] kiểm chứng+sửa ({nguon}, {len(num)} đoạn): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
    j = json.load(open(D + "/edits.json", encoding="utf-8")); edits = j.get("edits", []) if isinstance(j, dict) else j; aq = j.get("anh", {}) if isinstance(j, dict) else {}
    # ---- 3. cổng chất lượng + sửa thẳng vào bài (0 token)
    kiem = [f for f in (j.get("kiem", []) if isinstance(j, dict) else []) if isinstance(f, dict)]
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
    st = docxedit.apply(doc, num, edits, c.get("comment_nguon_khi_sua", False))
    cnt = {k: sum(1 for f in kiem if f.get("kq") == k) for k in ("dung", "sai", "khong_ro", "chua_kiem")}
    st["kiem_tt"] = len(kiem); st["reuse"] = len(reuse)
    if kiem and num:
        h1 = next((v[0] for v in num.values() if v[1] == "H1"), next(iter(num.values()))[0])
        docxedit.comment(doc, h1, [], f"Agent đã kiểm {len(kiem)} thông tin: {cnt['dung']} đúng · {cnt['sai']} sai (đã sửa/tô vàng) · "
                         f"{cnt['khong_ro']} chưa xác minh · {cnt['chua_kiem']} chưa kiểm" + (f" · dùng lại {len(reuse)} thông tin BTV khác đã kiểm" if reuse else "") + ". Chi tiết ở các comment trong bài.")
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
    nimg = len(plan["img"]) + len(plan["add"])
    if slots:
        task = {}
        for k, v in slots.items():
            q = aq.get(k, {}); n = int(k.split(":")[1])
            cands, sp = imgfind.find(c, k.replace(":", "_"), q.get("en") or meta["kw"], q.get("kho", ""), False, D)
            old = f"{D}/old/{n}.jpg" if k.startswith("img:") and os.path.exists(f"{D}/old/{n}.jpg") else None
            task[k] = {"why": v["why"], "old": old, "context": ctx(k), "sheet": sp,
                       "cands": [{"#": i + 1, **{kk: x[kk] for kk in ("src", "title", "license", "author", "date", "w", "h")}} for i, x in enumerate(cands)], "_c": cands}
        json.dump({k: {kk: vv for kk, vv in v.items() if kk != "_c"} for k, v in task.items()}, open(D + "/img_task.json", "w"), ensure_ascii=False, indent=0)
        r = {"in": 0, "out": 0, "sec": 0} if resume and os.path.exists(D + "/img_choice.json") else claude(c, fill("images.md"), D, tools="Read,Write,WebSearch", max_turns=lim["max_turns_img"])
        for k in ("in", "out", "sec"): usage[k] += r[k]
        log(f"  [{slug}] chọn ảnh ({len(task)} ô): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
        ch = json.load(open(D + "/img_choice.json", encoding="utf-8"))
        for k, v in task.items():
            x = ch.get(k, {}); pick = x.get("chon"); n = int(k.split(":")[1])
            if pick and 1 <= int(pick) <= len(v["_c"]):
                cd = v["_c"][int(pick) - 1]; p = f"{D}/new_{k.replace(':', '_')}.jpg"; imgfind.download(c, cd, p)
                src = cd["src"] + (f", {cd['license']}" if cd.get("license") else "") + (f", {cd['author']}" if cd.get("author") else "") + (f" – {cd['page']}" if cd.get("page") else "")
                item = {"path": p, "caption": x.get("caption"), "comment": f"{v['why']} → ảnh mới: {x.get('ly_do', '')} Nguồn ảnh: {src}"}
                (build.replace_image(doc, refs[n], item) if k.startswith("img:") else build.add_image(doc, refs.get(n + 1, refs[n])["end"], item)); nimg += 1
            else:
                bq = x.get("ban_quyen"); ga = x.get("gen_ai"); msg = f"Cần BTV xử lý ảnh · {v['why']}, chưa có ảnh tự do đúng nội dung."
                if bq: msg += f" Xin phép: {bq.get('chu_so_huu','')} – {bq.get('link','')} ({bq.get('lien_he','')}). Tin nhắn mẫu: \"{bq.get('tin_nhan','')}\""
                if ga: msg += f" Hoặc gen ảnh AI (ghi rõ ảnh AI), prompt: \"{ga}\""
                target = refs[n].get("img") if k.startswith("img:") else refs[n]["end"]
                if target is not None and target.tag == qn_p(): docxedit.comment(doc, target, [], msg)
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
