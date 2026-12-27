import csv
import json
import zipfile
from pathlib import Path
from lab.common import ROOT,TOOLS

def html(record=None):
    shell=(ROOT/"web/index.html").read_text(encoding="utf8")
    data=json.dumps(record,separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")
    return (shell.replace("/*STYLE*/",(ROOT/"web/style.css").read_text(encoding="utf8"))
            .replace("/*APP*/",(ROOT/"web/app.js").read_text(encoding="utf8"))
            .replace("/*REPORT*/",data))

def export(d,r):
    for logfile in d.glob("*/*.log"):
        text=logfile.read_text(encoding="utf8")
        for folder,tag in [(d,"JOB"),(TOOLS,"EDA"),(ROOT,"APP")]:
            for value in [str(folder),folder.as_posix()]:
                text=text.replace(value,tag)
        logfile.write_text(text,encoding="utf8")
    (d/"report.html").write_text(html(r),encoding="utf8")
    for key,folder in [("before","before"),("after","submitted"),("independent","independent")]:
        if key not in r:continue
        with (d/folder/"cycles.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["cycle","operation","in_hex","expected_fill","actual_full","actual_empty","out_hex","expected_hex","mismatch"])
            w.writerows(r[key]["samples"])
    (d/"README.txt").write_text("""FIFO Doctor | 本地调试任务
双击 report.html 浏览离线记录。original.sv 保留上传原文。run.json 为完整计分。
只有 clean 或 repaired 才签出 verified.sv。若有独立验证失败，submitted 仅用于排查。
before 为原始测试，submitted 为提交复测，independent 为独立复验。
在解压目录用 python -B replay.py 原样复查全部波形，需 Icarus 13 与 vvp。
Windows 原机可指定 PHASE_TOOLS 指向 iv 与 oss-cad-suite 的上级目录。
也可进入任一子目录后自行运行 iverilog -g2012 -o sim dut.sv tb.sv 以及 vvp sim +wave。
重放脚本核对保存的仿真结果。无补丁的失败任务返回 1，波形不一致返回 2。
测试和验收基于任务所填契约。请在自己的集成工程审查差异并验证时序。""",encoding="utf8")
    with zipfile.ZipFile(d/"delivery.zip","w",zipfile.ZIP_DEFLATED) as z:
        for file in sorted(d.rglob("*")):
            rel=file.relative_to(d)
            if not file.is_file() or rel.parts[0]=="work" or file.suffix in (".vvp",".conf",".zip") or ".vvp." in file.name:continue
            z.write(file,rel.as_posix())
        for name in ["replay.py","lab/common.py","lab/__init__.py"]:z.write(ROOT/name,name)
