"""Tự kiểm bản dịch bằng script (0 token): CT-D2 số liệu, CT-D4 đoạn sót/lẫn ngôn ngữ, đủ id, link marker."""
import re, json
NUM=re.compile(r"\d[\d.,:]*\d|\d")
def norm(n): return re.sub(r"[.,]","",n)
def qa(src, tr, target):
    out=[]
    miss=[k for k in src if k not in tr]
    if miss: out.append({"ma":"CT-D4","vi_tri":f"id {', '.join(miss[:10])}","van_de":f"Thiếu {len(miss)} đoạn chưa dịch","muc":"Bắt buộc"})
    for k,s in src.items():
        t=tr.get(k,"")
        a=sorted(norm(x) for x in NUM.findall(s)); b=sorted(norm(x) for x in NUM.findall(t))
        lost=[x for x in a if x not in b]
        if lost: out.append({"ma":"CT-D2","vi_tri":f"id {k}: {s[:60]}","van_de":f"Số trong bản gốc không thấy ở bản dịch: {', '.join(lost[:5])}","muc":"Bắt buộc"})
        if re.findall(r"⟦/?a\d+⟧",s)!=re.findall(r"⟦/?a\d+⟧",t): out.append({"ma":"CT-D4","vi_tri":f"id {k}","van_de":"Lệch ký hiệu link","muc":"Nên có"})
        if target in("ja","tw","ko") and len(t)>25:
            latin=len(re.findall(r"[A-Za-zÀ-ỹ]",t))/max(1,len(t))
            if latin>0.6: out.append({"ma":"CT-D4","vi_tri":f"id {k}: {t[:50]}","van_de":"Đoạn có vẻ chưa dịch (quá nhiều chữ Latin)","muc":"Bắt buộc"})
    return out
