"""Development fixtures. Inputs are never exposed to the agent with their labels."""
from pathlib import Path
import json
import tempfile
import sys
from lab.common import ROOT,WORK,OUT,save
from agent import available,serve
from engine import solve
from rtl import inspect,InputError,screening,contract
from simulation import independent,golden,suite,run_test

def designs():
    q=(ROOT/"cases/queue.v").read_text()
    head=(ROOT/"cases/head.sv").read_text()
    yield "queue",q,False,"clean"
    yield "skip",(ROOT/"cases/skip.v").read_text(),False,"repaired"
    yield "head",head,False,"clean"
    yield "swap",q.replace("wr_en && !full","wr_en && (!full || (rd_en && !empty))"),True,"clean"
    yield "reverse",q.replace("wptr <= wptr + 1","wptr <= wptr - 1"),False,"repaired"
    yield "lost",q.replace("data[wptr] <= din;","data[wptr] <= ~din;"),False,"diagnosis"
    yield "count",q.replace("count + 1","count + 2"),False,"repaired"
    yield "wrong_limit",q.replace("count == DEPTH","count == DEPTH-1"),False,"repaired"
    yield "wide",q.replace("WIDTH=8","WIDTH=32"),False,"clean"

def test():
    for f in ['module a; initial $finish; endmodule','module a; initial begin end endmodule','module a; endmodule module b; endmodule','module a; $display(); endmodule','module a; \x60include "x" endmodule']:
        try:screening(f)
        except InputError:continue
        raise AssertionError("must reject")
    rows=[]
    for key,src,swap,expected in designs():
        info=inspect(src,WORK/"devmeta")
        cfg=info["config"]
        cfg["exchange"]=swap
        c=contract(info,cfg)
        for hid in (False,True):
            tests=suite(c,hidden=hid)
            assert list(golden(tests,c))==list(independent(tests,c))
        with tempfile.TemporaryDirectory(dir=WORK) as temp:
            result=solve(src,cfg,Path(temp),"fast")
            row=dict(name=key,expected=expected,status=result["status"],orig=result["origin"],first=result["before"]["first"],
                     errors=result["before"]["errors"],independent=result.get("independent",{}).get("errors"),public=result["before"]["cycles"])
            print(row,flush=True)
            assert (Path(temp)/"verified.sv").exists()==(result["status"] in ["clean","repaired"])
            rows.append(row)
    save(OUT/"acceptance.json",rows)
    assert all(r["expected"]==r["status"] for r in rows)
if __name__=="__main__":test()
