"""The model chooses stimuli and an edit target. Only pure expressions reach the toolchain."""
import contextlib
import json
import re
import time
from pathlib import Path
from lab.common import WORK,save
from rtl import stripped,screening,InputError
from llama import chat,serve,RUNTIME,GROUPS,LOCKS,read

def available():
    return (RUNTIME/"cpu/llama-server.exe").is_file() and all((RUNTIME/x["name"]).is_file() for x in read(LOCKS/(GROUPS["C"]+".json")))

def site_list(src):
    pattern=r"(?<![\w.])([A-Za-z_]\w*)\s*(<=|(?<![!<>=])=(?!=))\s*([^;\n]{1,155});"
    sites=[]
    for i,line in enumerate(stripped(src).splitlines(),1):
        for m in re.finditer(pattern,line):
            if re.search(r"\b(?:parameter|localparam|for|while)\b",line[:m.start()]):continue
            if m[1] in ("if","assign","output","return") or m[3].count("(")!=m[3].count(")"):continue
            if m[2]=="<=" or re.search(r"\bassign\b",line[:m.start()]) or re.search(r"\b(?:wire|logic)\b",line[:m.start()]) or line[:m.start()].strip()=="":
                sites.append(dict(line=i,start=m.start(3),end=m.end(3),name=m[1],op=m[2],expr=m[3].strip()))
    return sites

def patch(src,site,expr):
    if "%" in expr:
        def divisor(text):
            m=re.fullmatch(r"[^%]+%\s*([a-zA-Z_]\w*|[1-9]\d*)\s*",text)
            return m[1] if m else None
        if not divisor(expr) or divisor(expr)!=divisor(site["expr"]):
            raise InputError("取模只允许沿用原设计的同一分母。")
    if not re.fullmatch(r"[%a-zA-Z0-9_\s'\[\]{}&|~^?:+!()<>=,-]{1,150}",expr) or "\n" in expr:
        raise InputError("表达式含非许可字符。")
    if re.search(r"\+\+|--|[<>]{2}|\b(?:if|begin|end|assign|always|initial)\b|(?<![<>=!])=(?!=)|\d\s*\{|\}\s*\{|\d{7,}",expr):
        raise InputError("只允许有限长度的组合表达式。")
    identifiers=lambda s:set(re.findall(r"\b[A-Za-z_]\w*",re.sub(r"\d*'[hdbHoOBD][a-fA-F0-9_xXzZ]+","0",s)))
    if identifiers(expr)-identifiers(stripped(src)):raise InputError("使用了未声明信号。")
    if re.sub(r"\s","",expr)==re.sub(r"\s","",site["expr"]):raise InputError("与原表达式相同。")
    lines=src.splitlines(keepends=True)
    i=site["line"]-1
    lines[i]=lines[i][:site["start"]]+expr+lines[i][site["end"]:]
    out="".join(lines)
    if screening(out)!=screening(src):raise InputError("不允许修改模块接口。")
    return out

def order(src,result,c):
    def score(s):
        lhs=s["name"].lower()
        expr=s["expr"].lower().replace(" ","")
        v=0
        if expr in ("0","1","'0",lhs) or re.fullmatch(r"\d+'[bdh]0+",expr):v-=24
        if lhs==c["pins"]["clk"] or lhs==c["pins"]["rst"]:v-=80
        if re.search(r"(?:\+|-)(?:\d+'[hd])?[2-9]\b",expr):v+=38
        if re.search(r"(?:ptr|pointer|addr|cnt|count|index)",lhs):v+=6
        if "+" in expr or "-" in expr:v+=5
        if result["signal"]=="data":
            if "rd" in lhs or "read" in lhs or lhs.startswith("r") or "wr" in lhs:v+=6
            if lhs==c["pins"]["dout"].lower():v+=6
        for flag in ("full","empty"):
            if flag in result["signal"] and flag in lhs:v+=10
        if "==" in expr or ">=" in expr or "<=" in expr:v+=4
        return -v
    return sorted(site_list(src),key=score)

def alternatives(sites):
    for s in sites:
        expr=s["expr"]
        one=r"(?P<pre>\+\s*|-\s*)(?P<size>\d+'[dh])?[2-9]\b"
        new=re.sub(one,lambda m:m["pre"]+(m["size"] or "")+"1",expr)
        if new!=expr:yield s,new
    for s in sites:
        name,expr=s["name"],s["expr"]
        if re.search(r"(ptr|addr|idx|index|pointer)",name,re.I):
            if "-" in expr:yield s,expr.replace("-","+",1)
            if expr==name:yield s,name+" + 1"
        if re.search(r"(full|empty)",name,re.I):
            if "!=" in expr:yield s,expr.replace("!=","==",1)
            if "==" in expr:
                if re.search(r"\b\w*DEPTH\w*\b\s*[-+]\s*1\b",expr,re.I):
                    yield s,re.sub(r"\s*[-+]\s*1\b","",expr,count=1)
                if "empty" in name.lower():yield s,re.sub(r"==\s*1\b","== 0",expr)
        if re.search(r"(count|cnt|level|used)",name,re.I):
            for op,other in [("+","-"),("-","+")]:
                if op in expr:yield s,expr.replace(op,other,1)

def trace_text(result):
    i=result["first"]
    if i is None:return "passed public simulation"
    rows=result["samples"][max(0,i-4):i+2]
    return ("cycle,op,inputHex,expectedCount,full,empty,outputHex,expectedHex,error\n"+
            "\n".join(",".join(map(str,r)) for r in rows))

class Brain:
    def __init__(self,server,folder):
        self.server=server
        self.folder=folder
        self.calls=[]

    def complete(self,purpose,prompt,grammar=None,prefix="",limit=20):
        ids=self.server.encode(chat(prompt,prefix))
        if len(ids)+limit>=3072:raise InputError("上下文超过本地模型预算。")
        opts=dict(prompt=ids,n_predict=limit,temperature=0.0 if grammar else .25,
            top_k=0,top_p=.9,min_p=0.,repeat_penalty=1.,seed=17+len(self.calls),
            cache_prompt=True,stream=False,return_tokens=True,id_slot=0)
        if grammar:opts["grammar"]=grammar
        else:opts["stop"]=[";","\n"]
        start=time.monotonic()
        out=self.server.post("/completion",opts)
        raw=out["content"].strip()
        self.calls.append(dict(purpose=purpose,input=prompt,prefix=prefix,grammar=grammar,
                       output=raw,seed=opts["seed"],tokens=[len(ids),out["tokens_predicted"]],
                       ms=round((time.monotonic()-start)*1000)))
        save(self.folder/"requests.json",self.calls)
        return raw

    def sequence(self,c):
        prompt=(f"Create a stress sequence for a synchronous FIFO of depth {c['depth']} with {c['mode']} read. "
                "After reset try to break ordering with writes, stalls and concurrent reads. "
                "Return 16 operations. W write, R read, I idle, B both. No spaces.")
        gram='root ::= '+' '.join(["[WRIB]"]*16)
        seq=self.complete("test",prompt,gram,limit=26)
        if not re.fullmatch("[WRIB]{16}",seq):raise InputError("补充序列长度无效。")
        return seq

    def proposal(self,src,sites,result,c,previous,extra):
        sites=sites[:3]
        choices={f"L{i}":s for i,s in enumerate(sites,1)}
        actions=list(choices)
        if not extra:actions+=["WRAP","FULL","LINT"]
        actions+=["STOP"]
        table="\n".join(f"{k} {s['name']} {s['op']} {s['expr']};" for k,s in choices.items())
        history="\n".join(previous[-3:])
        facts=(f"Debug a depth {c['depth']} width {c['width']} synchronous FIFO. "
               "Pointers advance by one per accepted transfer. Full when occupancy equals capacity, empty at zero. "
               f"Output mode {c['mode']}. B both, W write, R read, I idle, Z reset.\n"+
               trace_text(result)+"\nSites:\n"+table+"\nPrior rejections:\n"+history+"\n"+extra)
        prompt=facts+("\nSelect a faulty site ID to edit. Prefer direct repair. "
                "WRAP or FULL requests an extra stress test. LINT requests width diagnostics. "
                "STOP hands over. Allowed IDs: "+", ".join(actions))
        action=self.complete("route",prompt,"root ::= "+" | ".join(json.dumps(a) for a in actions))
        if action not in choices:return action,None,None
        site=choices[action]
        n=site["line"]
        lines=stripped(src).splitlines()
        context="\n".join(lines[max(0,n-4):n+3])[:540]
        prefix=site["name"]+" "+site["op"]
        expr=self.complete("write",facts+"\nRelevant code:\n"+context+
            "\nReplace "+action+". Output the corrected assignment only. Never repeat a rejected edit. End with a semicolon.",prefix=prefix,limit=44)
        return action,site,expr
