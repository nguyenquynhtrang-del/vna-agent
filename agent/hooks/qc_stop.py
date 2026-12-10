"""Hook Stop của Claude Code cho bước kiểm chứng + sửa bài (0 token khi đạt).
Khi Agent định dừng, đối chiếu edits.json với text.txt:
  1. edits.json có và đọc được;
  2. MỌI đoạn chứa thông tin kiểm chứng được (số, giá, giờ, địa chỉ, năm, giải thưởng, liên hệ…) phải có trong "kiem" hoặc "edits";
  3. mục giu_nguyen phải đủ pho_bien + nguồn + de_xuat (để comment 4 dòng cho BTV);
  4. sửa thông tin (trừ lỗi chữ/mốc năm/title) phải có nguon.
Chưa đạt → chặn dừng, trả danh sách việc còn thiếu để Agent làm tiếp (tối đa MAX lần, sau đó code ghi comment cho BTV).
Kết quả ghi hook_log.json trong thư mục chạy để pipeline đọc."""
import sys, os, re, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAX = 3
FACT = re.compile(r"\d|đường|phường|xã |quận|huyện|street|ward|road|district|commune|giờ|mở cửa|opening|hours|giá|vé|price|fee|ticket|vnd|usd|\$|€|"
                  r"unesco|michelin|giải|award|xếp hạng|ranking|hotline|điện thoại|phone|website|địa chỉ|address|location|đóng cửa|closed|visa|chuyến bay|flight", re.I)
NUMH = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+")
def facts(path):
    out = {}
    for l in open(path, encoding="utf-8"):
        m = re.match(r"\[(\d+)\]\s+(H\d|P|LI|Ô-BẢNG)\s+(.*)", l.rstrip("\n"))
        if not m: continue
        t = m.group(3); t2 = NUMH.sub("", t) if m.group(2).startswith("H") else t
        if FACT.search(t2): out[int(m.group(1))] = t[:70]
    return out
def main():
    d = json.load(sys.stdin); cwd = d.get("cwd") or os.getcwd()
    cnt_f = os.path.join(cwd, ".hook_n"); n = int(open(cnt_f).read()) if os.path.exists(cnt_f) else 0
    todo = []; miss = {}; bad_g = []; bad_src = []; addr_miss = []; addr_txt = []
    ep = os.path.join(cwd, "edits.json")
    try: j = json.load(open(ep, encoding="utf-8"))
    except Exception as e: j = None; todo.append(f"Chưa có edits.json hợp lệ ({str(e)[:80]}). Ghi edits.json đúng định dạng.")
    if j is not None:
        if isinstance(j, list): j = {"edits": j}
        E = [e for e in j.get("edits", []) if isinstance(e, dict)]; K = [f for f in j.get("kiem", []) if isinstance(f, dict)]
        cov = {e.get("id") for e in E} | {f.get("id") for f in K}
        tp = os.path.join(cwd, "text.txt")
        F = facts(tp) if os.path.exists(tp) else {}
        miss = {i: t for i, t in F.items() if i not in cov}
        if miss:
            todo.append(f"{len(miss)} đoạn có thông tin kiểm chứng được nhưng CHƯA có trong kiem/edits: " +
                        "; ".join(f"[{i}] {t}" for i, t in list(miss.items())[:40]) +
                        ". Kiểm tiếp các đoạn này. Đoạn chỉ có thông tin không cần kiểm (khoảng cách, thời gian di chuyển, số thứ tự, cảm nhận) → thêm vào kiem với \"kq\": \"bo_qua\".")
        # địa chỉ: mô phỏng bài sau khi sửa (edit cu→moi + code đổi phường chắc chắn) rồi kiểm đủ 3 phần + tên phường MỚI
        try:
            import dvhc
            en = os.path.exists(os.path.join(cwd, ".en"))
            orig = {}
            for l in open(os.path.join(cwd, "text.txt"), encoding="utf-8"):
                m = re.match(r"\[(\d+)\]\s+(P|LI|Ô-BẢNG)\s+(.*)", l.rstrip("\n"))
                if m: orig[int(m.group(1))] = m.group(3)
            gn = {e.get("id") for e in E if e.get("giu_nguyen") and e.get("de_xuat")}
            for i, t in orig.items():
                if i in gn: continue
                for e in E:
                    if e.get("id") == i and not e.get("giu_nguyen") and e.get("cu") and e.get("moi") is not None:
                        t = t.replace(e["cu"], e["moi"]) if e["cu"] != "*" else e["moi"]
                for seg in (t.split(" | ") if " | " in t else [t]):
                    seg = dvhc.fix(seg, en)[0]
                    ms = dvhc.incomplete(seg, en); ow = dvhc.old_wards(seg, en)
                    if ms or ow:
                        addr_miss.append(i)
                        why = (("thiếu " + ", ".join(ms)) if ms else "") + ("; " if ms and ow else "") + "; ".join(
                            f"\"{o}\" là tên CŨ" + (f" → phường mới là 1 trong: {', '.join(c)} (chọn theo số nhà/đường)" if c else " (đã gộp trước 2025) → tìm phường hiện tại") for o, c in ow)
                        addr_txt.append(f"[{i}] {seg[:90]} → {why}")
                        break
        except Exception as ex: addr_txt.append(f"(lỗi kiểm địa chỉ: {str(ex)[:60]})") if False else None
        if addr_miss:
            todo.append(f"{len(addr_miss)} địa chỉ chưa đạt quy chuẩn \"Số nhà + đường, phường/xã MỚI, tỉnh/thành\":\n  " + "\n  ".join(addr_txt[:40]) +
                        "\n  → Tìm phường MỚI của đúng số nhà + đường (website cơ sở ghi địa chỉ mới, Google Maps, báo; tra '<số nhà> <đường> phường' + tên phường mới ứng viên) và ghi edit CT-A4 có nguon. "
                        "Thật sự không xác định được thì giu_nguyen kèm pho_bien/nguon_ds/de_xuat.")
        bad_g = [e.get("id") for e in E if e.get("giu_nguyen") and not (e.get("pho_bien") and e.get("de_xuat") and ("nguon_ds" in e or e.get("nguon")))]
        if bad_g: todo.append(f"Mục giu_nguyen thiếu pho_bien/nguon_ds/de_xuat: id {bad_g[:20]}. Bổ sung đủ 3 trường (không tìm được nguồn thì nguon_ds: [] nhưng vẫn ghi pho_bien + de_xuat).")
        bad_src = [e.get("id") for e in E if not e.get("giu_nguyen") and not e.get("nguon") and e.get("ma") not in ("CT-C4", "CT-A10", "CT-C2")]
        if bad_src: todo.append(f"Mục sửa thông tin thiếu \"nguon\": id {bad_src[:20]}. Thêm URL nguồn đã đọc, hoặc chuyển thành giu_nguyen kèm đề xuất.")
    log = {"lan_chan": n, "thieu_kiem": list(miss)[:200], "dia_chi_thieu": addr_miss if j is not None else [], "giu_nguyen_thieu": bad_g, "thieu_nguon": bad_src, "dat": not todo}
    json.dump(log, open(os.path.join(cwd, "hook_log.json"), "w"), ensure_ascii=False)
    if todo and n < MAX:
        open(cnt_f, "w").write(str(n + 1))
        print(json.dumps({"decision": "block", "reason": f"HOOK QC (lần {n + 1}/{MAX}) – chưa được dừng:\n- " + "\n- ".join(todo) +
                          "\nSau khi làm xong: GHI ĐÈ edits.json (giữ toàn bộ mục cũ + thêm mục mới), rồi mới trả lời."}, ensure_ascii=False))
if __name__ == "__main__":
    try: main()
    except Exception: pass   # hook lỗi thì không chặn Agent
