"""Run the exported bundle using the local Icarus toolchain."""
import json
import sys
from lab.common import ROOT,WORK,run,compile_sv
def main():
    record=json.loads((ROOT/"run.json").read_text(encoding="utf8"))
    stages=sys.argv[1:] or [name for name in ("before","submitted","independent") if (ROOT/name/"tb.sv").exists()]
    for stage in stages:
        if stage not in ("before","submitted","independent"):raise ValueError(stage)
        path=ROOT/stage
        p=compile_sv(WORK/"replay.vvp",[path/"dut.sv",path/"tb.sv"])
        if p.returncode:raise RuntimeError(p.stdout[:500])
        p=run("vvp",WORK/"replay.vvp",cwd=path,check=False)
        expected=record[{"before":"before","submitted":"after","independent":"independent"}[stage]]
        rows=[s.split() for s in p.stdout.splitlines() if s.startswith("ROW ")]
        matches=len(rows)==expected["cycles"] and all([f,e,y.lower()]==item[4:7] for (_,_,f,e,y),item in zip(rows,expected["samples"]))
        print(stage,"matches archived waveform" if matches else "changed", "PASS" if p.returncode==0 else "FAIL",len(rows))
        if not matches or (p.returncode==0)!=expected["ok"]:sys.exit(2)
    if record["status"] not in ("clean","repaired"):sys.exit(1)
if __name__=="__main__":main()
