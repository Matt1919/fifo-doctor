"""Conservative single-file frontend for trusted local FIFO designs."""
import hashlib
import json
import re
import shutil
from pathlib import Path
from lab.common import ROOT, WORK, run

class InputError(ValueError): pass

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def stripped(src):
    return re.sub(r"//[^\n]*|/\*[\s\S]*?\*/",lambda m:re.sub(r"[^\n]"," ",m[0]),src)

def screening(src):
    if not 10<len(src.encode())<=65000:raise InputError("请选择小于 65 KB 的 UTF-8 RTL 源文件。")
    code=stripped(src)
    code=re.sub(r"(?m)^\s*\x60(?:timescale\s+\d+\s*[a-z]+\s*/\s*\d+\s*[a-z]+|default_nettype\s+(?:none|wire)|resetall|celldefine|endcelldefine)\s*$","",code)
    if re.search(r'[\x60"\\\x00]|\$(?!clog2\b|signed\b|unsigned\b|bits\b)|\b(?:initial|final|forever|while|repeat|force|fork|wait|generate|import|export|bind|specify|program|primitive|class|defparam|extern|task|function|always_latch)\b|#\s*(?!\s*\()\d',code):
        raise InputError("仅接受单模块可综合 RTL。请移除文件引用、宏、系统任务、initial、延时和仿真平台。")
    modules=re.findall(r"\bmodule\s+([a-zA-Z_]\w*)",code)
    if len(modules)!=1 or len(re.findall(r"\bendmodule\b",code))!=1:
        raise InputError("请只上传一个单时钟 FIFO 模块，顶层使用普通标识符。")
    if any(int(v)>65536 for v in re.findall(r"(?<![\w'])\d{5,}\b",code) if len(v)<10) or re.search(r"\d{10,}",code):
        raise InputError("数值超出本地小型模块限制。")
    return modules[0]

roles={"clk":["clk","clock","iclk","clk_i","i_clock","clk_in","sysclk","clkfifo"],
       "rst":["rst_n","reset_n","rst","reset","arst_n","rst_i","reset_i","i_rst_n","rstb","resetb","reset_in","rstactive"],
       "we":["wr_en","wen","we","write_en","wr","push","write","wren_i","i_wr","winc","en_w","w_en_i","we_i","wrreq"],
       "re":["rd_en","ren","re","read_en","rd","pop","read","rden_i","i_rd","rinc","en_r","r_en_i","re_i","rdreq"],
       "din":["din","data_in","wr_data","wdata","i_data","i_wdata","data_i","d","wdata_i","in_data","data"],
       "dout":["dout","data_out","rd_data","rdata","o_data","o_rdata","data_o","q","rdata_o","out_data"],
       "full":["full","fifo_full","wfull","o_full","full_o","full_flag","is_full"],
       "empty":["empty","fifo_empty","rempty","o_empty","empty_o","empty_flag","is_empty"]}
def norm(name):
    return name.lower().replace("_","")

def inspect(src,d):
    top=screening(src)
    d.mkdir(exist_ok=True,parents=True)
    (d/"input.sv").write_text(src,encoding="utf8")
    p=run("yosys","-q","-p",f"read_verilog -sv input.sv; hierarchy -check -top {top}; proc; write_json design.json",cwd=d,check=False)
    if p.returncode:raise InputError("无法解析该设计。"+p.stdout[-480:])
    m=json.loads((d/"design.json").read_text(encoding="utf8"))["modules"][top]
    ports={k:dict(direction=v["direction"],bits=len(v["bits"])) for k,v in m["ports"].items()}
    if any(not re.fullmatch(r"[A-Za-z_]\w*",k) for k in ports):
        raise InputError("端口名需为简单标识符。")
    params={k:int(v,2) for k,v in m.get("parameter_default_values",{}).items() if re.fullmatch("[01]+",v)}
    memories=[v["size"] for v in m.get("memories",{}).values() if v["size"]>=2]
    depth=next((v for k,v in params.items() if norm(k) in ["depth","fifodepth","size","entries","fifosize","numwords"]),0)
    mapping={}
    for role,aliases in roles.items():
        direction="output" if role in ("dout","full","empty") else "input"
        opts=[k for k,p in ports.items() if p["direction"]==direction and (role in ("din","dout") or p["bits"]==1)]
        name=next((k for a in aliases for k in opts if norm(a)==norm(k)),"")
        if not name and role in ("din","dout"):name=next((k for k in opts if ports[k]["bits"]>1),"")
        mapping[role]=name
    low=bool(re.search(r"(n|b|ni|bar)$",norm(mapping["rst"]))) or bool(mapping["rst"] and re.search(r"negedge\s+"+re.escape(mapping["rst"])+r"\b",stripped(src)))
    ahead=bool(mapping["dout"] and re.search(r"assign\s+"+re.escape(mapping["dout"])+r"\s*=",stripped(src)))
    config=dict(pins=mapping,depth=depth or (max(memories) if memories else 0),low=low,mode="head" if ahead else "registered",exchange=False)
    return dict(top=top,ports=ports,memories=memories,params=params,config=config,sha=digest(src))

def contract(meta,config):
    p=config.get("pins",{})
    if set(p)!=set(roles) or len(set(p.values()))!=8 or not all(v in meta["ports"] for v in p.values()):
        raise InputError("请为八个必要信号选择互不重复的端口。")
    for role,n in p.items():
        port=meta["ports"][n]
        out=role in ("dout","empty","full")
        if port["direction"]!=("output" if out else "input") or role not in ("din","dout") and port["bits"]!=1:
            raise InputError("请核对端口方向和宽度 "+n)
    if any(v["direction"]!="output" and k not in p.values() for k,v in meta["ports"].items()):
        raise InputError("存在未映射输入或双向端口。首版只支持时钟、复位、写使能、读使能和写数据五个输入。")
    width=meta["ports"][p["din"]]["bits"]
    if not 1<=width<=64 or width!=meta["ports"][p["dout"]]["bits"]:raise InputError("读写宽度必须相同且为 1–64 位。")
    depth=config.get("depth")
    if type(depth)!=int or not 2<=depth<=256:raise InputError("请确认实际可用容量，范围 2–256。")
    if config.get("mode") not in ("head","registered") or any(type(config.get(k))!=bool for k in ("low","exchange")):raise InputError("读时序或复位约定无效。")
    return dict(pins=p,depth=depth,width=width,top=meta["top"],low=config["low"],mode=config["mode"],exchange=config["exchange"])

def quality(src,c,d):
    d.mkdir(exist_ok=True,parents=True)
    (d/"input.sv").write_text(src,encoding="utf8")
    top=c["top"]
    lint=run(shutil.which("verilator_bin") or "verilator","--lint-only","-Wno-fatal","-Wwarn-WIDTHTRUNC","-Wwarn-WIDTHEXPAND","--top-module",top,"input.sv",cwd=d,check=False)
    (d/"lint.log").write_text(lint.stdout,encoding="utf8")
    warnings=re.findall(r"%Warning-(WIDTHEXPAND|WIDTHTRUNC): input.sv:(\d+):",lint.stdout)
    synth=run("yosys","-p",f"read_verilog -sv input.sv; synth -top {top}; check -assert; stat",cwd=d,check=False,timeout=55)
    (d/"synthesis.log").write_text(synth.stdout,encoding="utf8")
    cells=re.findall(r"(\d+) cells\b",synth.stdout)
    count=int(cells[-1]) if cells else 0
    reasons=[]
    if not count:reasons.append("综合结果没有有效逻辑单元")
    if re.search(r"Warning: (multiple conflicting drivers|Driver-driver conflict)",synth.stdout,re.I):
        reasons.append("检测到同一信号有多个驱动源")
    if re.search(r"Warning: (found logic loop|logic loop)",synth.stdout,re.I):
        reasons.append("检测到组合环")
    if synth.returncode:reasons.append("综合命令失败")
    if lint.returncode:reasons.append("静态检查未通过")
    result=dict(ok=not reasons,lint=lint.returncode,synth=synth.returncode,
                width=[list(x) for x in warnings],cells=count if cells else None)
    if reasons:result["reasons"]=reasons
    return result
