const $=id=>document.getElementById(id)
const query=new URLSearchParams(location.search)
let zh=query.get("lang")==="zh"
let key=Object.hasOwn(traces,query.get("case"))?query.get("case"):"repair"
let stage="before",cycle=0,geometry
const t=(en,cn)=>zh?cn:en
const labels=()=>({
 repair:[t("Skipped word","跳读一个数据"),t("The read pointer skips a word","读指针跳过了一个数据"),
 t("Cycle 29 returns 0xB5 instead of 0x98. Switch to Patched to inspect the same read after a one-line change.","第 29 拍期望读到 0x98，实际输出 0xB5。切换到「修复后」，查看同一拍的变化。"),
 t("The pointer moved two slots per read. Qwen proposed the accepted edit on its third attempt. The first two repeated existing expressions.","每次读完向前跳了两格。模型前两次重复原表达式，第三次才把步长改回一格。")],
 readback:[t("Inverted output","读出取反"),t("The first word is inverted","第一笔读出的数据被取反"),
 t("A controlled fault in an external FIFO flips every output bit. The first read returns 0x10 for an input of 0xEF.","在外部设计的副本中人为加入取反。写入 0xEF，首次读出 0x10。"),
 t("The full and empty flags are correct. Removing the inversion fixes the data path. This case was used during development.","满空标志正确，删除取反后读出数据恢复正常。这是已用于开发的样例。")],
 periodic:[t("Uneven traffic","不同读写速率"),t("A ten-slot queue under uneven traffic","不同读写节奏下的十项队列"),
 t("A producer writes every seven cycles while the consumer reads every ten. Later, the two rates swap.","每 7 拍写入一次，每 10 拍读取一次。第二段测试交换读写节奏。"),
 t("The first segment blocked four writes at capacity. The second blocked fourteen reads on empty. Both behaviors follow the interface contract.","第一段因队列满挡住 4 次写入，第二段因队列空挡住 14 次读取，均符合约定。")],
 diagnosis:[t("Stale empty flag","空标志滞后"),t("The first write leaves empty asserted","首次写入后空标志仍然有效"),
 t("At cycle 7 the FIFO should contain one word. Its empty output is still high. Inspect the next read.","第 7 拍队列应有一项，但 empty 仍为高电平。可以继续查看下一次读取。"),
 t("The flag update reads the previous pointers. None of the proposed edits passed the tests. The download includes the original RTL and logs.","标志更新读取的是旧指针。所有候选都没通过测试，下载包中保留了原始设计与日志。")],
 priority:[t("Write priority","写入优先"),t("One request, two possible contracts","同时读写应当怎样处理"),
 t("When both enables are high, this design prioritizes an eligible write. The test expects both transfers when there is room.","两个使能同时有效时，这份设计优先写入。当前测试要求队列未满且非空时同时完成两项操作。"),
 t("The mismatch alone cannot establish a bug. Confirm arbitration with the designer before editing the RTL.","这处偏差不足以判定缺陷。修改代码之前应与设计者确认并发优先级。")],
 wrap:[t("Address wrap","地址绕回"),t("An unknown word after eight transfers","八次传输后出现未知数据"),
 t("An eight-entry memory has four-bit pointers. At cycle 58 the output is unknown where the checker expects 0x4B.","8 项存储器配有 4 位指针。第 58 拍期望 0x4B，输出却是未知值。"),
 t("The address range and width warnings point to a missing wrap. No accepted single-expression change resolved it.","地址范围和位宽告警指向绕回问题。没有单处修改通过验收。")],
 blocked:[t("Synthesis rejected","综合拒签"),t("The simulation passes, synthesis does not","功能仿真通过，综合未通过"),
 t("All 719 cycles match. Yosys reports conflicting drivers and the optimized design has zero cells.","全部 719 拍都吻合，但 Yosys 检出多驱动，优化后有效逻辑单元为零。"),
 t("Functional traces alone are insufficient. The quality gate withheld the design. Inspect the synthesis log in the replay bundle.","仅凭功能仿真无法交付。这份设计被质量检查拦下，下载包中有完整的综合日志。")]
})
const stages=()=>({before:t("Original","原始"),after:t("Patched","修复后"),independent:t("Independent","独立复验")})
const ops=()=>({W:t("Write","写入"),R:t("Read","读取"),B:t("Both","同读写"),Z:t("Reset","复位"),I:t("Idle","空闲")})
const fmt=v=>v==="-"?"—":v.toLowerCase().includes("x")?v:"0x"+v.toUpperCase()
function mark(r){
 if(r.before.first!=null)return r.before.first
 return key==="periodic"?r.before.samples.find(x=>x[3]===10)[0]:20
}
function show(){
 const r=traces[key],c=r.contract,info=labels()[key],ok=!!r.after,q=r.qualityAfter||r.qualityBefore
 document.documentElement.lang=zh?"zh-CN":"en"
 $("lang").textContent=t("中文","English")
 $("selLabel").textContent=t("Recorded example","选择样例")
 $("kicker").textContent=t("SYNCHRONOUS FIFO    /    RECORDED TRACE","同步 FIFO　/　实测波形")
 $("case").replaceChildren(...Object.entries(labels()).map(([k,i],n)=>new Option("0"+(n+1)+"   "+i[0],k,false,k===key)))
 $("name").textContent=info[1];$("explain").textContent=info[2]
 $("stats").innerHTML=[
  [t("Original mismatches","原始异常拍数"),r.before.errors,r.before.cycles],
  [t("First mismatch","首次异常周期"),r.before.first==null?"—":"#"+r.before.first],
  [t("Retest mismatches","同输入复测异常"),r.after?.errors??"—",r.after?.cycles],
  [t("Independent mismatches","独立复验异常"),r.independent?.errors??"—",r.independent?.cycles]
 ].map(([name,num,all])=>'<div class="stat"><span>'+name+'</span><strong class="'+(num===0?'pass':num>0?'fail':'')+'">'+num+'</strong>'+(all?' <i>/ '+all+'</i>':'')+'</div>').join('')
 $("module").innerHTML='<strong>'+c.top+'</strong>　'+c.depth+' × '+c.width+' bit'
 $("stages").replaceChildren()
 for(const [k,name] of Object.entries(stages())){
  if(!r[k])continue
  const b=document.createElement("button")
  b.textContent=k==="after"&&key==="periodic"?t("Retest","复测"):name
  b.className=k===stage?"active":""
  b.setAttribute("aria-pressed",k===stage);b.dataset.key=k
  b.onclick=()=>{if((stage==="independent")!==(k==="independent"))cycle=k==="independent"?0:mark(r);stage=k;show()}
  $("stages").append(b)
 }
 $("resultHead").textContent=r.diff?t("Accepted patch","验收补丁"):t("What happened","结果说明")
 $("status").textContent=({repaired:t("Repaired","修复通过"),clean:t("Unchanged","原件通过"),diagnosis:t("Diagnosis only","仅诊断"),inconclusive:t("Blocked","拒签")})[r.status]
 $("status").className=ok?"":"negative"
 const detail=$("detail");detail.replaceChildren()
 if(r.diff){
  const box=document.createElement("div");box.className="code"
  for(const line of r.diff.split("\n").filter(l=>/^[-+][^+-]/.test(l))){
   const a=document.createElement("div");a.className=line[0]==="+"?"add":"del";a.textContent=line[0]+" "+line.slice(1).trim();box.append(a)
  }
  detail.append(box)
 }
 const p=document.createElement("p");p.textContent=info[3];detail.append(p)
 $("checkHead").textContent=t("Verification record","验收记录")
 const checks=[
  [t("Input","输入"),["repair","readback"].includes(key)?t("Injected fault","人工故障"):key==="periodic"?t("Local example","自编样例"):t("External RTL","外部原件")],
  [t("Model proposals","模型补丁提案"),r.attempts.filter(x=>x.origin==="qwen").length],
  [t("Verilator width warnings","位宽告警"),q.width.length],
  [t("Yosys cells","综合单元数"),q.cells],
  [t("Verified RTL","已验收代码"),ok?t("Included","已打包"):t("Withheld","未签出")]]
 $("checks").innerHTML=checks.map(([k,v])=>'<div class="flex check"><span>'+k+'</span><span class="counts">'+v+'</span></div>').join('')
 $("info").textContent=t("This viewer uses saved runs. Download the local app to check your own RTL. Replaying a bundle only needs Python and Icarus Verilog.","本页使用已保存的运行记录。测试自己的 RTL 请下载本地工具。重放示例只需要 Python 和 Icarus Verilog。")
 $("download").textContent=t("Replay bundle ↓","下载重放包 ↓");$("download").href="runs/"+key+".zip"
 $("local").textContent=t("Get the local app ↗","获取本地工具 ↗")
 $("credit").textContent=t("V1 · Icarus Verilog · Verilator · Yosys","V1 · Icarus Verilog · Verilator · Yosys")
 $("methods").textContent=t("Method & sources ↗","方法与来源 ↗")
 $("reset").textContent=stage==="independent"||r.before.first==null?t("Start","起点"):t("First error","首次异常")
 $("seek").max=r[stage].cycles-1
 draw()
}
function draw(){
 const s=traces[key][stage].samples
 cycle=Math.min(s.length-1,Math.max(0,cycle))
 $("seek").value=cycle
 const width=$("chart").clientWidth,left=width<510?76:120
 const n=Math.max(4,Math.min(20,Math.floor((width-left)/(width<480?42:51))))
 const start=Math.min(s.length-n,Math.max(0,cycle-Math.floor(n*.39))),step=(width-left)/n
 geometry={left,start,step,n}
 const rows=s.slice(start,start+n)
 let svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+width+' 221" role="img" aria-label="FIFO trace" font-family="Consolas, monospace" font-size="'+(width<520?11:13)+'">'
 const label=(x,y,v,c="#d8ebf1",anchor="middle")=>{svg+='<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="'+c+'">'+v+'</text>'}
 const headers=zh?["周期","操作","满","空","预期占用","实际数据","预期数据"]:["Cycle","Operation","Full","Empty","Exp. fill","Actual hex","Expect hex"]
 headers.forEach((v,i)=>label(2,20+i*31,v,"#b2cfdb","start"))
 rows.forEach((x,i)=>{
  const a=left+i*step,b=a+step/2
  if(x[8])svg+='<rect x="'+a+'" y="0" width="'+step+'" height="218" fill="#713b2b" opacity=".6"/>'
  if(x[0]===cycle)svg+='<rect x="'+a+'" y="1" width="'+(step-1)+'" height="216" rx="5" fill="#165c6b" stroke="#61efc7"/>'
  svg+='<path d="M'+a+' 2v214" stroke="#8cb3c4" opacity=".16"/>'
  label(b,20,x[0],x[0]===cycle?"white":"#adcad7")
  label(b,51,step<49&&!zh?x[1]:ops()[x[1]],"#f3dbac")
  label(b,144,x[3],"#80f4cc")
  label(b,175,x[6].toUpperCase(),x[8].includes('data')?"#ffc293":"#e1f1f5")
  label(b,206,x[7].toUpperCase(),x[7]==="-"?"#74919e":"white")
 })
 for(const [col,y,color] of [[4,85,"#ffcd83"],[5,116,"#82bffc"]]){
  let d=""
  rows.forEach((x,i)=>{const h=y-(x[col]==="1"?16:0);d+=(i?"V"+h:"M"+left+" "+h)+"H"+(left+step*(i+1))})
  svg+='<path d="'+d+'" stroke="'+color+'" stroke-width="2.25" fill="none" />'
 }
 $("chart").innerHTML=svg+'</svg>'
 const x=s[cycle]
 $("readout").textContent="#"+cycle+" · "+ops()[x[1]]+" · "+t("out ","实际 ")+fmt(x[6])+" · "+t("expected ","预期 ")+fmt(x[7])
 $("mismatch").textContent=x[8]?x[8]+t(" mismatch"," 异常"):t("Cycle matches","该拍一致")
 $("mismatch").className=x[8]?"warn":""
 $("prev").disabled=cycle===0;$("next").disabled=cycle===s.length-1
}
function sync(){
 if(location.protocol!=="file:")history.replaceState(null,"","?case="+key+"&lang="+(zh?"zh":"en"))
 show()
}
$("case").onchange=e=>{key=e.target.value;stage="before";cycle=mark(traces[key]);sync()}
$("lang").onclick=()=>{zh=!zh;sync()}
$("seek").oninput=e=>{cycle=Number(e.target.value);draw()}
$("prev").onclick=()=>{cycle--;draw()}
$("next").onclick=()=>{cycle++;draw()}
$("reset").onclick=()=>{cycle=stage==="independent"||traces[key].before.first==null?0:mark(traces[key]);draw()}
$("chart").onclick=e=>{
 const g=geometry,i=Math.floor((e.clientX-$("chart").getBoundingClientRect().left-g.left)/g.step)
 if(i>=0&&i<g.n){cycle=g.start+i;draw()}
}
window.addEventListener("resize",draw)
cycle=mark(traces[key]);show()
