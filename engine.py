"""Run the public debugging loop, then submit at most one design for independent replay."""
import contextlib
import difflib
import json
import re
import subprocess
import time
from pathlib import Path
from collections import Counter
from lab.common import save,WORK
from rtl import inspect,contract,quality,InputError,digest
from simulation import run_test,summary
from agent import Brain,available,order,alternatives,patch,serve

def solve(src,cfg,root,mode="auto",notify=None,server=None,ranker=order):
    if mode not in ("auto","fast","check"):raise InputError("无效运行方式。")
    root.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    steps=[]
    attempts=[]
    warnings=[]
    result=dict(mode=mode,sha=digest(src),events=steps,attempts=attempts,warnings=warnings,status="working")
    def event(kind,text):
        row=dict(kind=kind,text=text,seconds=round(time.monotonic()-start,2))
        steps.append(row)
        if notify:notify(row)
    (root/"original.sv").write_bytes(src.encode())
    event("input","解析端口与参数，检查用户指定的接口约定")
    m=inspect(src,root/"work"/"inspect")
    c=contract(m,cfg)
    result.update(contract=c,config=cfg)
    event("input",f"{c['top']} · {c['depth']} 项 × {c['width']} 位 · "+("读后寄存" if c["mode"]=="registered" else "队首直出"))
    stack=contextlib.ExitStack()
    brain=None
    seq=""
    def disabled(exc):
        nonlocal brain
        brain=None
        msg="本地模型不可用，转为规则检查 · "+type(exc).__name__
        warnings.append(msg)
        event("notice",msg)
    with stack:
        if mode=="auto":
            if server is not None or available():
                event("model","连接本地 Qwen2.5 7B，设计额外的读写压力序列")
                try:
                    if server is None:server=stack.enter_context(serve("C",root/"work"/"engine"))
                    brain=Brain(server,root)
                    seq=brain.sequence(c)
                    event("model","模型生成补充激励 "+seq)
                except Exception as e:disabled(e)
            else:disabled(FileNotFoundError())
        result["plan"]=seq
        event("simulate","生成自检测试平台，执行复位、边界、绕回、并发和两种生产消费节奏")
        before=run_test(src,c,root/"before",seq,wave=True)
        result["before"]=before
        event("simulate",f"{before['cycles']} 拍 · {before['errors']} 拍不匹配"+(f" · 首次在 {before['first']} 拍，{before['signal']}" if not before["ok"] else ""))
        baseq=quality(src,c,root/"before")
        result["qualityBefore"]=baseq
        event("quality",f"原设计综合单元 {baseq['cells']} · 位宽告警 {len(baseq['width'])}")
        candidate=None
        source=""
        extra=""
        prior=[]
        seen=set()
        sites=ranker(src,before,c)
        result["suspects"]=[dict(line=s["line"],name=s["name"],expr=s["expr"]) for s in sites[:6]] if not before["ok"] else []
        def propose(site,expr,origin):
            nonlocal candidate,source
            desc=f"L{site['line']} {site['name']} {site['op']} {expr};"
            rec=dict(line=site["line"],original=site["expr"],lhs=site["name"],expr=expr,origin=origin)
            attempts.append(rec)
            event("model" if origin=="qwen" else "rule",("模型" if origin=="qwen" else "规则")+"提案 "+desc)
            def reject(msg):
                rec.update(accepted=False,reason=msg)
                prior.append(f"{desc} rejected: {msg[:145]}")
                event("reject",msg[:185])
                return False
            try:
                key=site["line"],re.sub(r"\s","",expr)
                if key in seen:return reject("Duplicate proposal. Choose another site or expression.")
                seen.add(key)
                edited=patch(src,site,expr)
                path=root/"work"/("attempt-"+str(len(attempts)))
                test=run_test(edited,c,path,seq)
                rec.update(errors=test["errors"],first=test["first"])
                if not test["ok"]:
                    return reject(f"{test['errors']} mismatched cycles, first {test['first']} ({test['signal']})")
                q=quality(edited,c,path)
                rec["quality"]=q
                if not q["ok"]:return reject("Synthesis or lint failed")
                if Counter(map(tuple,q["width"]))-Counter(map(tuple,baseq["width"])):
                    return reject("New width warning")
                candidate,source=edited,origin
                rec.update(accepted=True,reason="公开仿真与工具检查通过")
                return True
            except (InputError,subprocess.TimeoutExpired,ValueError) as e:return reject(str(e)[:220])
        if not before["ok"] and mode!="check":
            event("locate","按端口错误和赋值关系定位，候选 "+", ".join("L"+str(s["line"]) for s in sites[:5]))
            halt=False
            if brain and sites:
                choices=sites[:3]
                for i in range(4):
                    if len(prior)>=3:break
                    try:
                        action,s,expr=brain.proposal(src,choices,before,c,prior,extra)
                    except Exception as e:
                        disabled(e)
                        break
                    if action=="STOP":
                        event("notice","模型选择交给工程师，停止生成补丁")
                        halt=True
                        break
                    if s is None:
                        if extra or action not in ("WRAP","FULL","LINT"):break
                        if action=="LINT":
                            extra="Verilator width warnings by line: "+str(baseq["width"])[:190]
                        else:
                            n=c["depth"]
                            supplement=("WR"*(n+2) if action=="WRAP" else "W"*n+"BRRWW"+"R"*n)
                            seq+=("Z"+supplement)
                            result["plan"]=seq
                            before=run_test(src,c,root/"before",seq,wave=True)
                            result["before"]=before
                            extra=action+" cumulative failures: "+str(before["errors"])
                        event("model","模型追加诊断 "+extra)
                        continue
                    if propose(s,expr,"qwen"):break
                    choices=[a for a in choices if a!=s]
                    if not choices:break
            if candidate is None and not halt:
                for site,expr in alternatives(sites):
                    if len(attempts)>=9:break
                    if (site["line"],re.sub(r"\s","",expr)) not in seen and propose(site,expr,"rule"):break
        if before["ok"] and baseq["ok"]:candidate,source=src,"input"
        result["origin"]=source
        result["status"]="diagnosis" if not before["ok"] else "inconclusive"
        if candidate is not None:
            event("verify","冻结候选，使用独立环形数组、不同输入和新种子复验")
            replay=run_test(candidate,c,root/"submitted",seq,wave=True)
            check=run_test(candidate,c,root/"independent",hidden=True,wave=True)
            q=quality(candidate,c,root/"submitted")
            result.update(after=replay,independent=check,qualityAfter=q)
            event("verify",f"复验 {check['cycles']} 拍 · {check['errors']} 拍不匹配 · 综合单元 {q['cells']}")
            if check["ok"] and replay["ok"] and q["ok"]:
                result["status"]="clean" if candidate==src else "repaired"
                (root/"verified.sv").write_bytes(candidate.encode())
                if candidate!=src:
                    diff="".join(difflib.unified_diff(src.splitlines(True),candidate.splitlines(True),
                                                          fromfile="a/original.sv",tofile="b/original.sv"))
                    (root/"changes.diff").write_bytes(diff.encode())
                    result["diff"]=diff
            else:result["status"]="inconclusive"
    result["modelCalls"]=len(json.loads((root/"requests.json").read_text(encoding="utf8"))) if (root/"requests.json").exists() else 0
    status=result["status"]
    event("finish",{"clean":"现有设计通过约定测试，保留原文","repaired":"单处补丁通过两组验证","diagnosis":"已复现偏差，未交付修复","inconclusive":"独立验收或工具检查未通过"}[status])
    result["seconds"]=round(time.monotonic()-start,2)
    save(root/"run.json",result)
    return result
