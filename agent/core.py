"""Lõi VNA Agent: cấu hình, đọc sheet (CSV công khai, 0 token), gọi cổng Google, chạy Claude headless có đo token."""
import os, sys, json, csv, io, re, ssl, time, base64, shutil, subprocess, urllib.request, urllib.error
import certifi
HOME = os.path.join(os.path.expanduser("~"), ".vna-agent")
PKG = os.path.dirname(os.path.abspath(__file__))
CTX = ssl.create_default_context(cafile=certifi.where())
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/130 Safari/537.36", "Accept-Language": "vi,en;q=0.8"}
def cfg():
    c = json.load(open(os.path.join(PKG, "project.json"), encoding="utf-8"))
    c.update(json.load(open(os.path.join(HOME, "config.json"), encoding="utf-8")))   # cấu hình máy (có khoá cổng) ưu tiên
    return c
def log(*a):
    os.makedirs(HOME, exist_ok=True)
    line = time.strftime("%d/%m %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line); open(os.path.join(HOME, "agent.log"), "a", encoding="utf-8").write(line + "\n")
BOT = {"User-Agent": "VNA-content-check/1.0 (internal editorial tool)"}
def get(url, timeout=60, raw=False, bot=False):
    for k in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url.replace(" ", "%20"), headers=BOT if bot else UA), context=CTX, timeout=timeout).read(); break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < 3: time.sleep(5 * (k + 1) ** 2); continue
            raise
    return r if raw else r.decode("utf-8", "replace")
def sheet(c, tab):
    if c.get("gateway_url", "").startswith("https://"):
        j = gw(c, "read", tab=tab)
        if j.get("ok"): return [(list(x) + [""] * 30)[:30] for x in j["values"]]
    if not c.get("sheet_id"): raise RuntimeError("Không đọc được sheet qua cổng: " + str(j.get("err") if c.get("gateway_url", "").startswith("https://") else "chưa cấu hình cổng"))
    t = get(f"https://docs.google.com/spreadsheets/d/{c['sheet_id']}/export?format=csv&gid={c['gid'][tab]}", 120)
    return [(x + [""] * 30)[:30] for x in csv.reader(io.StringIO(t))]
def doc_id(url):
    m = re.search(r"/d/([\w-]+)", url or ""); return m.group(1) if m else None
def doc_export(did, fmt="html"): return get(f"https://docs.google.com/document/d/{did}/export?format={fmt}", 180)
def gw(c, action, **kw):
    body = json.dumps({"key": c["gateway_key"], "action": action, **kw}).encode()
    req = urllib.request.Request(c["gateway_url"], data=body, headers={"Content-Type": "application/json"})
    for k in range(3):
        try:
            j = json.load(urllib.request.urlopen(req, context=CTX, timeout=900 if action == "upload" else 120))
            return j
        except Exception as e:
            if k == 2: return {"ok": False, "err": str(e)}
            time.sleep(5)
def claude(c, prompt, workdir, tools="Read,Write", model="sonnet", max_turns=30, system=None, stop_hook=None):
    """Chạy 1 bước Agent bằng tài khoản Claude Code của chính máy này. System prompt tối giản, tắt MCP -> overhead ~5k token."""
    exe = c.get("claude_path") or shutil.which("claude") or "claude"
    t = time.time()
    p = subprocess.run([exe, "-p", "--model", model, "--output-format", "json", "--no-session-persistence",
                        "--strict-mcp-config", "--tools", tools] + (["--allowedTools", tools.replace(",", " ")] if tools else []) + [
                        "--permission-mode", "acceptEdits", "--max-turns", str(max_turns)] + (
                        ["--settings", json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": f'"{sys.executable}" "{os.path.join(PKG, "hooks", stop_hook)}"'}]}]}})] if stop_hook else []) + [
                        "--system-prompt", system or "Bạn là Agent nội dung dự án VNA Travel Guide. Làm đúng việc được giao, tiết kiệm token, không hỏi lại."],
                       input=prompt, capture_output=True, text=True, cwd=workdir, encoding="utf-8")   # prompt qua stdin (Windows giới hạn độ dài dòng lệnh)
    try: j = json.loads(p.stdout)
    except Exception: raise RuntimeError("Claude không chạy được: " + (p.stderr or p.stdout)[-400:])
    u = j.get("usage", {})
    return {"in": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
            "out": u.get("output_tokens", 0), "sec": round(time.time() - t), "result": j.get("result", ""), "is_error": j.get("is_error")}
def fill(tpl, **kw):
    s = open(os.path.join(PKG, "prompts", tpl), encoding="utf-8").read()
    for k, v in kw.items(): s = s.replace("{" + k + "}", str(v))
    return s

def colmap(hdr, spec):
    """Tìm cột theo tên tiêu đề (khớp đầu chuỗi, không phân biệt hoa thường) → số cột (1-based). Đổi vị trí cột không ảnh hưởng."""
    H = [h.strip().lower() for h in hdr]; out = {}
    for k, names in spec.items():
        for nm in names:
            i = next((i for i, h in enumerate(H) if h == nm.lower()), None)
            if i is None: i = next((i for i, h in enumerate(H) if h.startswith(nm.lower())), None)
            if i is not None: out[k] = i + 1; break
    return out


def ask(c, prompt, workdir, model="haiku", tools="", max_turns=1, system=None):
    """Gọi Claude, lấy JSON trong câu trả lời cuối (không cần ghi file → ít lượt, ít token)."""
    r = claude(c, prompt, workdir, tools=tools, model=model, max_turns=max_turns, system=system or "Chỉ trả về JSON hợp lệ, không giải thích.")
    t = r.get("result") or ""; m = re.search(r"\{.*\}", t, re.S); r["json"] = None
    if m:
        try: r["json"] = json.loads(m.group(0))
        except Exception:
            try: r["json"] = json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))
            except Exception: pass
    return r
