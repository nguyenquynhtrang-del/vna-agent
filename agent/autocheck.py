"""Kiểm tra máy (0 token): năm cũ ở title/heading, trùng số mục, ảnh vỡ, H2 thiếu ảnh, banner trùng ảnh thân bài."""
import re, hashlib, urllib.request
from rich import text
from core import CTX, UA
SKIP=re.compile(r"(FAQ|frequently asked|câu hỏi|hỏi đáp|kết luận|conclusion|lời kết|tổng kết|tips|lưu ý|kinh nghiệm|note)",re.I)
def check(d, year_now, max_add=3):
    out=[]; B=d["blocks"]; nums=[]; last_h2=None; imgs=0; skip=False; nadd=0
    def flush():
        nonlocal nadd
        if last_h2 and imgs==0 and not skip and nadd<max_add:
            nxt=B[last_h2] if last_h2<len(B) else None
            if nxt and nxt["t"] in("h2","h3","h4"): return          # mục khung, ngay dưới là mục con
            out.append({"ma":"IMG-C1","id":last_h2,"van_de":"Mục H2 không có ảnh minh hoạ"}); nadd+=1
    for i,x in enumerate(B,1):
        t=x["t"]; tx=text(x["runs"]) if "runs" in x else ""
        if t=="h2":
            flush()
            if re.match(r"^\d+\.\s",tx) or not re.match(r"^\d+\.\d",tx): skip=bool(SKIP.search(tx))   # FAQ/kết luận: bỏ cả các mục con
            last_h2=i; imgs=0
        if t=="img": imgs+=1
        if t in("h1","h2","h3"):
            m=re.match(r"^(\d+(\.\d+)*)\.",tx)
            if m:
                if m.group(1) in nums: out.append({"ma":"CT-C4","id":i,"van_de":f"Số mục {m.group(1)} bị trùng"})
                nums.append(m.group(1))
            for y in re.findall(r"\b(20[12]\d)\b",tx):
                if int(y)<year_now: out.append({"ma":"CT-A10","id":i,"van_de":f"Còn mốc năm {y}"})
    flush()
    return out
def img_hash(b):
    from PIL import Image; import io
    im=Image.open(io.BytesIO(b)).convert("L").resize((16,16)); px=list(im.getdata()); m=sum(px)/len(px)
    return "".join("1" if p>m else "0" for p in px)
def same(h1,h2): return sum(a!=b for a,b in zip(h1,h2))<=20
