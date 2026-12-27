"""One generated bench per interface. The two scoreboards only share the port contract."""
import collections
import random
import re
from lab.common import compile_sv,run
from rtl import InputError

def suite(c,plan="",hidden=False):
    n=c["depth"]
    rng=random.Random(130873 if hidden else 713)
    def noise(length):
        return "".join(rng.choice("IWWRRBB") for _ in range(length))
    def tempo(a,b):
        return "".join("B" if t%a==t%b==0 else "W" if t%a==0 else "R" if t%b==0 else "I"
                       for t in range(1,24*n+71))
    if hidden:
        groups=[("boundary","R"+"W"*n+"BRRWWB"+"R"*n+"WWZBR"),
                ("exchange","WRBB"*n+"W"*n+"B"*n+"R"*n),
                ("random-2",noise(7*n+311)+"ZR"+noise(153)+"R"*n),
                ("stall","W"*n+"I"*9+"R"*n+"B"*6+"Z"+"WR"*n)]
    else:
        groups=[("reset","RRIIWRWWZIR"),("capacity","W"*(n+2)+"I"+"R"*(n+2)),
                ("wrap","WR"*(n+3)+"WW"+"B"*(n+3)+"R"*n),
                ("parallel","B"+"W"*n+"B"*4+"R"*(n+1)),
                ("producer",tempo(7,10)),("consumer",tempo(10,7)),
                ("random-1",noise(5*n+72)+"R"*n)]
        if plan:groups.append(("agent",plan))
    rows=[]
    mask=(1<<c["width"])-1
    for g,seq in groups:
        if not re.fullmatch("[IWBRZ]+",seq):raise InputError("非法测试操作。")
        for i,ch in enumerate("ZZI"+seq):
            value=rng.getrandbits(c["width"]) if hidden or g.startswith("random") else ((i+1)*29+7)&mask
            rows.append((g,ch,value))
    return rows

def golden(rows,c):
    q=collections.deque()
    n=c["depth"]
    for g,ch,val in rows:
        reset=ch=="Z"
        if reset:q.clear()
        take=ch in "RB" and bool(q)
        put=ch in "WB" and (len(q)<n or (take and c["exchange"]))
        removed=q.popleft() if take else None
        if put:q.append(val)
        out=(q[0] if q else None) if c["mode"]=="head" else removed
        yield len(q),out,put,take

def independent(rows,c):
    slots=[None]*c["depth"]
    read=written=0
    for g,ch,val in rows:
        if ch=="Z":read=written=0
        pop=ch in ("R","B") and written>read
        push=ch in ("W","B") and (written-read!=len(slots) or (pop and c["exchange"]))
        data=None
        if pop:
            data=slots[read%len(slots)]
            read+=1
        if push:
            slots[written%len(slots)]=val
            written+=1
        if c["mode"]=="head":
            data=slots[read%len(slots)] if written!=read else None
        yield written-read,data,push,pop

def bench(c,length):
    pins=", ".join("."+p+"("+r+")" for r,p in c["pins"].items())
    w=c["width"]
    return f"""
module fifo_doctor_tb;
  localparam N={length}, W={w};
  reg clk=0, rst, we, re;
  reg [W-1:0] din, expected;
  wire [W-1:0] dout;
  wire full, empty;
  reg want_full, want_empty, check_data;
  reg [2*W+5:0] vectors [0:N-1];
  integer cycle, errors;
  {c["top"]} dut({pins});
  initial begin
    if ($test$plusargs("wave")) begin
      $dumpfile("trace.vcd");
      $dumpvars(1, fifo_doctor_tb);
    end
    $readmemh("vectors.hex", vectors);
    errors=0;
    for(cycle=0;cycle<N;cycle=cycle+1) begin
      {{rst,we,re,din,want_full,want_empty,check_data,expected}}=vectors[cycle];
      #5 clk=1;
      #2;
      $display("ROW %0d %b %b %h",cycle,full,empty,dout);
      if(full!==want_full || empty!==want_empty || (check_data && dout!==expected)) begin
        if(errors<3) $display("MISMATCH cycle=%0d expected full=%b empty=%b data=%h valid=%b",cycle,want_full,want_empty,expected,check_data);
        errors=errors+1;
      end
      #3 clk=0;
    end
    if(errors!=0) $fatal(1,"FAIL mismatches=%0d",errors);
    $display("PASS %0d cycles",N);
    $finish;
  end
endmodule
"""

def run_test(src,c,d,plan="",hidden=False,wave=False):
    d.mkdir(exist_ok=True,parents=True)
    rows=suite(c,plan,hidden)
    oracle=list((independent if hidden else golden)(rows,c))
    vec=[]
    w=c["width"]
    for (_,op,x),(count,exp,_,_) in zip(rows,oracle):
        ctrl=(int((op=="Z")!=c["low"])<<2)|(int(op in "WB")<<1)|int(op in "RB")
        flags=(int(count==c["depth"])<<2)|(int(count==0)<<1)|int(exp is not None)
        v=((((ctrl<<w)|x)<<3)|flags)<<w | (exp or 0)
        vec.append(f"{v:0{(2*w+9)//4}x}")
    (d/"vectors.hex").write_text("\n".join(vec)+"\n")
    (d/"dut.sv").write_text(src,encoding="utf8")
    (d/"tb.sv").write_text(bench(c,len(rows)))
    p=compile_sv(d/"run.vvp",[d/"dut.sv",d/"tb.sv"])
    if p.returncode:raise InputError("Icarus 编译失败 "+p.stdout.replace(str(d),"work")[:500])
    p=run("vvp","run.vvp",*(["+wave"] if wave else []),cwd=d,check=False,timeout=18)
    (d/"simulation.log").write_text(p.stdout.replace(str(d),"work"),encoding="utf8")
    measured=[line.split() for line in p.stdout.splitlines() if line.startswith("ROW ")]
    if len(measured)!=len(rows):raise InputError("仿真中止，未得到完整输出。"+p.stdout.replace(str(d),"work")[:220])
    bygroup={}
    errors=[]
    samples=[]
    digits=(w+3)//4
    for i,((group,op,din),(count,expect,put,take),(_,j,full,empty,y)) in enumerate(zip(rows,oracle,measured,strict=True)):
        assert int(j)==i
        stat=bygroup.setdefault(group,dict(start=i,cycles=0,errors=0,peak=0,blockedWrites=0,blockedReads=0,pushes=0,pops=0))
        stat["cycles"]+=1
        stat["peak"]=max(count,stat["peak"])
        stat["blockedWrites"]+=op in "WB" and not put
        stat["blockedReads"]+=op in "RB" and not take
        stat["pushes"]+=put
        stat["pops"]+=take
        e=[]
        if full!=str(int(count==c["depth"])):e.append("full")
        if empty!=str(int(count==0)):e.append("empty")
        expected=f"{expect:0{digits}x}" if expect is not None else "-"
        if expect is not None and y.lower()!=expected:e.append("data")
        if e:
            errors.append(i)
            stat["errors"]+=1
        samples.append([i,op,f"{din:0{digits}x}",count,full,empty,y.lower(),expected,",".join(e)])
    if bool(errors)!=(p.returncode!=0) or (not errors and "PASS " not in p.stdout):
        raise InputError("仿真退出状态和独立计分不一致，请检查工具输出。")
    first=errors[0] if errors else None
    return dict(ok=not errors,cycles=len(rows),errors=len(errors),first=first,
                signal=samples[first][-1] if errors else "",groups=bygroup,samples=samples)

def summary(result):
    return {k:v for k,v in result.items() if k!="samples"}
