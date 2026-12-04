"""Luồng bài gốc (Tiếng Anh / Tiếng Việt). Token chỉ tốn ở 2 bước Agent: check_rewrite + chọn ảnh."""
import os, re, io, json, time, base64, shutil
from PIL import Image
from core import HOME, get, doc_id, doc_export, claude, fill, gw, log
from rich import article, text
from autocheck import check, img_hash, same
import imgfind, qa, build
def _save(b, p, size=1600, q=85):
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((size, size)); im.save(p, quality=q, optimize=True); return im
def docs_images(html):
    """Ảnh trong Docs cũ theo thứ tự: (vị trí trước/sau H2 đầu, bytes)."""
    h2 = html.find("<h2"); out = []
    for m in re.finditer(r'src="data:image/(\w+);base64,([^"]+)"', html):
        out.append((m.start() < h2 if h2 > 0 else False, base64.b64decode(m.group(2))))
    return out
def run(c, tab, row, R, who, C):
    col = C; g = lambda k: R[col[k] - 1].strip() if k in col else ""
    meta = {k: g(k) for k in c["cols"]["goc"]}; meta.update(tab=tab, row=row)
    slug = meta["slug"] or re.sub(r"\W+", "-", meta["kw"]).strip("-"); D = os.path.join(HOME, "runs", slug)
    resume = c.get("_resume") and os.path.exists(D + "/edits.json")
    if not resume: shutil.rmtree(D, ignore_errors=True)
    os.makedirs(D + "/old", exist_ok=True); usage = {"in": 0, "out": 0, "sec": 0}
    today = time.strftime(c["today_fmt"]); month = time.strftime("%m/%Y")
    # ---- 1. lấy bài live + ảnh cũ (0 token)
    page = get(meta["url"]); d = article(page); B = d["blocks"]; json.dump(d, open(D + "/rich.json", "w"), ensure_ascii=False)
    H = {}; broken = []
    for n, x in [("banner", {"src": d["banner"]})] + [(i, b) for i, b in enumerate(B, 1) if b["t"] == "img"]:
        try: b = get(x["src"], 60, raw=True); _save(b, f"{D}/old/{n}.jpg", 1000, 72); H[n] = img_hash(b)
        except Exception: broken.append(n)
    body = [n for n in H if n != "banner"]
    # Docs cũ: ảnh BTV đã chọn ở lần thay ảnh trước
    dimg = []
    if meta["docs_status"] == "Còn" and doc_id(meta["docs_cu"]):
        try: dimg = [(pre, b, img_hash(b)) for pre, b in docs_images(doc_export(doc_id(meta["docs_cu"])))]
        except Exception as e: log("docs cũ lỗi", e)
    plan = {"banner": None, "img": {}, "add": {}, "notes": {}, "keep": {}}; slots = {}
    # ---- 2. xác định ô ảnh cần xử lý (0 token)
    dup = "banner" in H and any(same(H["banner"], H[n]) for n in body)
    need_banner = "banner" in broken or dup or "banner chưa thay" in meta["anh"].lower()
    if need_banner:
        thumb = next((b for pre, b, h in dimg if pre), None)
        if thumb is not None and not any(same(img_hash(thumb), H[n]) for n in body):
            _save(thumb, D + "/banner_new.jpg")
            plan["banner"] = {"path": D + "/banner_new.jpg", "comment": "IMG-02 Banner: banner web chưa thay" + (" và đang trùng ảnh thân bài" if dup else "") + ". Dùng ảnh thumb BTV đã chọn trong Docs cũ (trước H2 đầu)."}
        else: slots["banner"] = {"why": "Banner chưa thay" + (" / trùng ảnh thân bài" if dup else "") + (" (ảnh thumb Docs cũ cũng trùng ảnh thân bài)" if thumb is not None else ""), "banner": True}
    # so khớp thứ tự ảnh thân bài Docs cũ (BTV đã thay) ↔ web: ảnh web lệch → thay; ảnh Docs không có trên web → bổ sung
    body_docs = [(b, h) for pre, b, h in dimg if not pre]
    webs = sorted(i for i, b in enumerate(B, 1) if b["t"] == "img")          # gồm cả ảnh vỡ
    hs = lambda n: H.get(n)
    def cap_id(n): return n + 1 if n < len(B) and B[n]["t"] == "p" else n
    last = None; gap_web = []; k_new = 0
    for b_, h_ in body_docs:
        m = next((n for n in webs if hs(n) and same(hs(n), h_)), None)
        if m is not None:
            last = m; gap_web = [n for n in webs if n > m]; continue
        cand = [n for n in webs if (last is None or n > last) and n not in plan["img"] and not (hs(n) and any(same(hs(n), hh) for _, hh in body_docs))]
        k_new += 1; p = f"{D}/docs_{k_new}.jpg"; _save(b_, p)
        if cand and cand[0] not in plan["img"]:
            why = "ảnh trên web bị vỡ (không hiển thị)" if cand[0] in broken else "ảnh trên web khác ảnh BTV đã thay trong Docs cũ ở cùng vị trí"
            plan["img"][cand[0]] = {"path": p, "caption": None, "comment": f"IMG-A: {why} → dùng ảnh BTV đã chọn trong Docs cũ (cùng thứ tự). BTV kiểm lại ảnh khớp caption."}
            last = cand[0]
        else:
            at = cap_id(last) if last else 2
            plan["add"][at] = {"path": p, "caption": "", "comment": "IMG-C (thiếu ảnh thân bài): ảnh BTV đã thêm trong Docs cũ nhưng chưa có trên web → bổ sung. BTV viết caption."}
    for n in broken:
        if n != "banner" and n not in plan["img"]: slots[f"img:{n}"] = {"why": "Ảnh trên web bị lỗi/không tải được", "banner": False}
    issues = check(d, int(time.strftime("%Y")))
    for x in issues:
        if x["ma"] == "IMG-C1": slots[f"add:{x['id']}"] = {"why": "Mục H2 chưa có ảnh minh hoạ", "banner": False}
    # ---- 3. file rút gọn cho Agent
    L = [f"URL: {meta['url']} | Ngôn ngữ: {meta['lang']} | Từ khoá: {meta['kw']}"]
    for i, x in enumerate(B, 1):
        if x["t"] == "img": L.append(f"[{i}] IMG | caption-sau: {text(B[i]['runs'])[:150] if i < len(B) and B[i]['t'] == 'p' else ''}")
        elif x["t"] == "table": L.append(f"[{i}] TABLE " + " || ".join(" | ".join(text(c) for c in r) for r in x["rows"]))
        else: L.append(f"[{i}] {x['t'].upper()}{' SAPO' if x.get('sapo') else ''} {text(x['runs'])}")
    if issues: L.append("KIỂM TRA MÁY: " + "; ".join(f"[{x['id']}] {x['ma']} {x['van_de']}" for x in issues if x["ma"] != "IMG-C1"))
    open(D + "/text.txt", "w", encoding="utf-8").write("\n".join(L))
    slot_txt = "; ".join(f"{k} ({v['why']}; gần đoạn [{k.split(':')[-1] if ':' in k else 2}])" for k, v in slots.items()) or "(không có)"
    # ---- 4. Agent kiểm chứng + sửa chữ
    lim = c["limits"]
    r = {"in": 0, "out": 0, "sec": 0} if resume else claude(c, fill("check_rewrite.md", TODAY=today, MONTH=month, WS=lim["web_search"], WF=lim["web_fetch"], SLOTS=slot_txt), D,
               tools="Read,Write,WebSearch,WebFetch", max_turns=lim["max_turns_check"])
    for k in ("in", "out", "sec"): usage[k] += r[k]
    log(f"  [{slug}] kiểm chứng+sửa chữ: vào {r['in']} / ra {r['out']} token, {r['sec']}s")
    j = json.load(open(D + "/edits.json", encoding="utf-8")); edits = j.get("edits", j if isinstance(j, list) else []); aq = j.get("anh", {}) if isinstance(j, dict) else {}
    # ---- 5. cổng chất lượng chữ (0 token)
    edits, qnote = qa.check_edits(edits, B)
    # ---- 6. ảnh: tìm ứng viên (0 token) + Agent chọn
    if slots:
        task = {}
        for k, v in slots.items():
            q = aq.get(k, {}); n = k.split(":")[-1]
            cands, sp = imgfind.find(c, k.replace(":", "_"), q.get("en") or meta["kw"], q.get("kho", ""), v["banner"], D)
            ctx = text(B[int(n) - 2]["runs"]) if n.isdigit() and int(n) >= 2 and "runs" in B[int(n) - 2] else meta["kw"]
            task[k] = {"why": v["why"], "old": f"{D}/old/{'banner' if k == 'banner' else n}.jpg" if (k == "banner" or k.startswith("img:")) and os.path.exists(f"{D}/old/{'banner' if k == 'banner' else n}.jpg") else None,
                       "context": ctx[:300], "sheet": sp, "cands": [{"#": i + 1, **{kk: x[kk] for kk in ("src", "title", "license", "author", "date", "w", "h")}} for i, x in enumerate(cands)], "_c": cands}
        json.dump({k: {kk: vv for kk, vv in v.items() if kk != "_c"} for k, v in task.items()}, open(D + "/img_task.json", "w"), ensure_ascii=False, indent=0)
        r = {"in": 0, "out": 0, "sec": 0} if resume and os.path.exists(D + "/img_choice.json") else claude(c, fill("images.md"), D, tools="Read,Write,WebSearch", max_turns=lim["max_turns_img"])
        for k in ("in", "out", "sec"): usage[k] += r[k]
        log(f"  [{slug}] chọn ảnh ({len(task)} ô): vào {r['in']} / ra {r['out']} token, {r['sec']}s")
        ch = json.load(open(D + "/img_choice.json", encoding="utf-8"))
        for k, v in task.items():
            x = ch.get(k, {}); pick = x.get("chon"); target = "banner" if k == "banner" else k.split(":")[0]
            if pick and 1 <= int(pick) <= len(v["_c"]):
                cd = v["_c"][int(pick) - 1]; p = f"{D}/new_{k.replace(':', '_')}.jpg"; w, h = imgfind.download(c, cd, p)
                src = f"{cd['src']}" + (f", {cd['license']}, tác giả {cd['author']}" if cd.get("author") else f", {cd['license']}") + (f", chụp {cd['date']}" if cd.get("date") else "") + (f" – {cd['page']}" if cd.get("page") else "")
                item = {"path": p, "caption": x.get("caption"), "comment": f"{'IMG-02 Banner' if k == 'banner' else 'IMG'}: {v['why']}. {x.get('ly_do', '')} Nguồn ảnh: {src}."}
            else:
                bq = x.get("ban_quyen"); ga = x.get("gen_ai")
                msg = f"CẦN BTV XỬ LÝ ẢNH: {v['why']}. Không tìm được ảnh giấy phép tự do đúng nội dung. "
                if bq: msg += f"Ảnh có bản quyền phù hợp: {bq.get('link','')} – chủ sở hữu {bq.get('chu_so_huu','')} ({bq.get('lien_he','')}). Tin nhắn mẫu: \"{bq.get('tin_nhan','')}\". "
                if ga: msg += f"Nếu không xin được: gen ảnh AI theo prompt \"{ga}\" và ghi chú thích là ảnh minh hoạ AI."
                item = None
            if k == "banner": plan["banner"] = item or {"comment": msg}
            elif target == "img": (plan["img"].__setitem__(int(k.split(':')[1]), item) if item else plan["notes"].__setitem__(int(k.split(':')[1]), msg))
            else: (plan["add"].__setitem__(int(k.split(':')[1]), item) if item else plan["keep"].__setitem__(int(k.split(':')[1]), msg))
    # ---- 7. dựng Docs
    out = f"{D}/{slug}_agent.docx"
    oi = lambda n: f"{D}/old/{n}.jpg" if os.path.exists(f"{D}/old/{n}.jpg") else None
    st = build.build(D, meta, d, edits, plan, oi, out, today)
    up = gw(c, "upload", title=f"[Agent] {meta['kw']} – {today}", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b64=base64.b64encode(open(out, "rb").read()).decode())
    if not up.get("ok"): raise RuntimeError("Tải Docs lỗi: " + str(up.get("err")))
    note = f"{st['E']} sửa chữ · {st['ADD']} đoạn thêm · {st['IMG']} ảnh · {st['KEEP']+st['NOTES']} cần BTV" + (f" · {qnote}" if qnote else "")
    return {"link": up["url"], "note": note, "usage": usage, "title": meta["kw"]}
