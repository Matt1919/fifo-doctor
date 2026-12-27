"""When the very first output is wrong, test the data path before blaming later pointer updates."""
import re
from agent import order as base_order

def prioritize(src,result,c):
    ranked=base_order(src,result,c)
    if result["signal"]!="data":return ranked
    if result["first"]!=next((v[0] for v in result["samples"] if v[7]!="-"),None):return ranked
    def data_site(s):
        return s["name"]==c["pins"]["dout"] and re.search(r"[A-Za-z_]\w*\s*\[",s["expr"]) is not None
    return sorted(ranked,key=lambda s:not data_site(s))
