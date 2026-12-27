import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
WORK = ROOT / "build"
for path in (OUT, WORK):
    path.mkdir(exist_ok=True)
TOOLS = Path(os.getenv("PHASE_TOOLS", ROOT.parent / "tmp/phase-tools")).resolve()
os.environ["TMP"] = os.environ["TEMP"] = str(WORK)
extra = ["iv/mingw64/bin", "oss-cad-suite/bin", "oss-cad-suite/lib"]
os.environ["PATH"] = os.pathsep.join([*[str(TOOLS / p) for p in extra], os.environ["PATH"]])
if (TOOLS/"oss-cad-suite/share/verilator").exists():
    os.environ["VERILATOR_ROOT"]=str(TOOLS/"oss-cad-suite/share/verilator")

def run(*args, cwd=ROOT, check=True, timeout=25):
    cmd = list(map(str, args))
    p = subprocess.run(cmd, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0), cwd=cwd, text=True, errors="replace", timeout=timeout,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and p.returncode:
        raise RuntimeError(f"{cmd}\n{p.stdout[-2600:]}")
    return p

def compile_sv(target, sources):
    # Direct ivl invocation avoids the Windows driver's pipe teardown crash.
    lib = TOOLS / "iv/mingw64/lib/ivl"
    if not lib.exists():
        return run("iverilog", "-g2012", "-o", target, *sources, check=False)
    pre = str(target)+".sv"
    p = run("iverilog", "-g2012", "-E", "-o", pre, *sources, check=False)
    if p.returncode:
        return p
    cfg = Path(str(target)+".conf")
    modules = ["system", "v2005_math", "v2009"]
    cfg.write_text("\n".join([f"basedir:{lib}", *[f"module:{lib}/{m}.vpi" for m in modules],
                    "generation:2012", "generation:assertions", "generation:xtypes",
                    "iwidth:32", "widthcap:65536", "warnings:n", f"out:{target}", ""]))
    return run(lib/"ivl.exe", "-C"+str(cfg), "-C"+str(lib/"vvp.conf"), "--", pre, check=False)

def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n",encoding="utf8")
