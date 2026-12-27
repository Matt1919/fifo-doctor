const $=id=>document.getElementById(id)
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const names={clk:'时钟',rst:'复位',we:'写使能',re:'读使能',din:'写数据',dout:'读数据',full:'满标志',empty:'空标志'}
const groups={reset:'复位与空读',capacity:'满写与排空',wrap:'指针绕回',parallel:'同时读写',producer:'生产快 · 7∶10',consumer:'消费快 · 10∶7','random-1':'混合操作',agent:'Agent 补充序列',boundary:'边界交错',exchange:'反复交换','random-2':'独立随机',stall:'停顿与重启'}
const stateName={clean:'原设计通过',repaired:'修复通过',diagnosis:'已定位偏差',inconclusive:'未通过验收'}
const origin={input:'原文',qwen:'7B 生成',rule:'规则生成','':'未提交补丁'}
const eventName={input:'接口',simulate:'仿真',verify:'复验',model:'Agent',quality:'综合',finish:'结束',reject:'退回',locate:'定位',rule:'规则',notice:'提示'}
const command={Z:'复位',R:'读',W:'写',B:'读写',I:'空闲'}
let source='',meta=null,record=null,job='',stage='before',cursor=0,tab=0,hasModel=false
const ok=r=>['clean','repaired'].includes(r.status)
async function api(path,body){
 const rsp=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json','X-FIFO-UI':'local'},body:JSON.stringify(body)}:{})
 const data=await rsp.json()
 if (!rsp.ok)throw Error(data.error||'请求失败')
 return data
}
function busy(b){$('setup').setAttribute('aria-busy',String(b));$('run').disabled=b;$('file').disabled=b}
function plans(){
 $('modeNote').textContent={auto:'模型生成额外激励和单行补丁，最多 3 次提案。失败后允许规则兜底。',check:'仅仿真并检查综合，不生成补丁。',fast:'跳过模型，用规则尝试计数与指针等常见修改。'}[$('mode').value]
 if(!hasModel)$('modeNote').textContent+=' 未找到本地模型，快速规则和仅检查可用。'
}
function intro(){
 $('actions').innerHTML=''
 $('content').innerHTML='<section class="panel dark empty"><div class="eyebrow" style="color:#7bdfc4">01　/　LOCAL WORKBENCH</div><h2>检查每一次写入，追踪每一次读取</h2><p>上传可信的同步 FIFO，确认端口和时序。工具自动生成激励，把实际输出与独立队列的预期结果逐拍比对。</p>'+
 '<svg viewBox="0 0 705 142" aria-label="读写流程示意">'+['WRITE','READ','FILL'].map((t,i)=>'<text x="0" y="'+(30+45*i)+'" fill="#a1bfcc" font-family="Consolas" font-size="13">'+t+'</text>').join('')+
 Array.from({length:26},(_,i)=>'<path stroke="#284858" d="M'+(80+24*i)+' 5v130"/>').join('')+
 ['0111101101110001111000100','0001000110001110111010111'].map((t,i)=>'<path fill="none" stroke="'+['#5ee5b4','#fbc584'][i]+'" stroke-width="2.5" d="'+[...t].map((v,k)=>(k?'V':'M80 ')+(36+45*i-23*Number(v))+'h24').join('')+'"/>').join('')+
 '<path stroke="#79b9ed" stroke-width="2" fill="none" d="M80 134h24v-5h24v-5h48v-5h48v-5h48v5h24v-5h24v-5h24v-5h24v5h24v5h24v5h24v-5h96v5h48v5h48v5h24v5h24"/></svg><div class="muted">工作原理示意 · 上传后显示实际仿真波形</div></section>'+
 '<section class="panel empty"><h2>第一次使用</h2><p>左侧选“指针故障”载入示例。端口会自动匹配，核对后开始调试。</p><div class="introSteps">'+['01　提交代码|原件留存，所有尝试使用副本。','02　核对异常|查看首个错拍、预期数据和修改依据。','03　带回工程|下载差异、测试平台、VCD 与独立复验报告。'].map(s=>'<article><h3>'+s.split('|')[0]+'</h3>'+s.split('|')[1]+'</article>').join('')+'</div></section>'
}
async function loadSource(name,src){
 $('error').textContent='';$('ports').hidden=true;busy(true);meta=null;source=src;record=null
 $('filename').textContent=name
 $('actions').innerHTML=''
 $('content').innerHTML='<section class="panel">正在读取端口和参数…</section>'
 try{
  const info=await api('/inspect',{source})
  meta=info
  const cfg=info.config
  $('pins').innerHTML=Object.entries(names).map(([role,label])=>{
    const dir=['dout','full','empty'].includes(role)?'output':'input'
    const options=Object.entries(info.ports).filter(([n,v])=>v.direction===dir)
    return '<label>'+label+'<select id="p_'+role+'"><option value="">请选择</option>'+options.map(([n,v])=>'<option value="'+esc(n)+'" '+(cfg.pins[role]===n?'selected':'')+'>'+esc(n)+' · '+v.bits+'</option>').join('')+'</select></label>'
  }).join('')
  $('wiring').open=Object.values(cfg.pins).some(s=>!s)
  $('top').textContent=info.top+'  ·  '+Object.keys(info.ports).length+' ports'
  $('depth').value=cfg.depth||''
  $('reset').value=cfg.low?'low':'high';$('timing').value=cfg.mode;$('exchange').value=cfg.exchange?'yes':'no'
  $('ports').hidden=false
  $('content').innerHTML='<section class="panel"><div class="bar"><h2>输入预览</h2><span class="badge quiet">等待确认</span></div><p>模块 '+esc(info.top)+'　'+esc(Object.entries(info.params).map(([k,v])=>k+' = '+v).join(' · '))+'</p><p class="note">请核对左侧推断值，特别是实际可用容量和输出有效时点。不会修改上传的原始文件。</p><pre style="max-height:590px;overflow:auto">'+esc(source.split('\n').map((s,i)=>String(i+1).padStart(3)+'  '+s).join('\n'))+'</pre></section>'
 }catch(e){intro();$('error').textContent=e.message}finally{busy(false)}
}
async function upload(file){
 if(!file)return
 if(!/\.(v|sv)$/i.test(file.name)||file.size>65000){$('error').textContent='请选择不超过 65 KB 的 .v 或 .sv 文件。';return}
 await loadSource(file.name,await file.text())
}
function timeline(es){
 return es.map(x=>'<div class="activity"><span class="muted mono">'+Number(x.seconds).toFixed(1)+' s</span><div class="'+(x.kind==='reject'?'red':'')+'"><b>'+esc(eventName[x.kind]||x.kind)+'</b>　'+esc(x.text)+'</div></div>').join('')
}
async function start(){
 if(!meta)return
 busy(true);$('error').textContent=''
 try{
  const pins=Object.fromEntries(Object.keys(names).map(k=>[k,$('p_'+k).value]))
  const config={pins,depth:Number($('depth').value),low:$('reset').value==='low',mode:$('timing').value,exchange:$('exchange').value==='yes'}
  const j=await api('/jobs',{source,sha:meta.sha,mode:$('mode').value,config})
  job=j.id;localStorage.setItem('fifo_job',job)
  await poll()
 }catch(e){$('error').textContent=e.message;busy(false)}
}
async function poll(){
 busy(true);$('actions').innerHTML=''
 try{
  while(true){
   const data=await api('/jobs/'+job+'/events')
   if(data.state==='done'){record=await api('/jobs/'+job+'/report');tab=0;stage='before';show();break}
   if(data.state==='error')throw Error(data.error)
   $('content').innerHTML='<section class="panel"><div class="bar"><h2>正在调试</h2><span class="badge quiet">运行中</span></div><div class="progress"></div>'+timeline(data.events)+'</section>'
   await new Promise(resolve=>setTimeout(resolve,800))
  }
 }catch(e){$('content').innerHTML='<section class="panel"><h2>未能完成任务</h2><pre>'+esc(e.message)+'</pre>原始源文件保持不变。</section>'}finally{busy(false)}
}
function finding(r){
 const i=r.before.first,c=r.contract
 if(i===null)return ''
 const p=r.before.samples[i],prev=r.before.samples[i-1]
 const details=[]
 if(p[8].includes('empty'))details.push('empty 预期 '+Number(p[3]===0)+'，实际 '+p[5])
 if(p[8].includes('full'))details.push('full 预期 '+Number(p[3]===c.depth)+'，实际 '+p[4])
 if(p[8].includes('data'))details.push('输出预期 0x'+p[7]+'，实际 0x'+p[6])
 const hint=p[8].includes('empty')?'核对空标志是否按本拍读写后的队列长度更新。':p[8].includes('full')?'核对可用容量、满标志更新和同时读写规则。':'先核对读出时点，再检查指针步长与读写地址。'
 return '<div class="finding"><strong>原设计 · 第 '+i+' 拍</strong>　'+esc(command[p[1]])+'后，预期占用 '+(prev?prev[3]+' → ':'')+p[3]+'。'+esc(details.join('，'))+'。'+(r.status==='repaired'?'':hint)+'</div>'
}
function show(){
 const r=record,c=r.contract,b=r.before,q=r.qualityAfter||r.qualityBefore
 if(!REPORT){
  let list=[['zip','下载交付包 ↓']]
  if(ok(r))list.push(['rtl','已验收 RTL'])
  if(r.diff)list.push(['patch','补丁'])
  $('actions').innerHTML=list.map(([path,label],i)=>'<a download class="btn '+(i?'':'primary')+'" href="/jobs/'+job+'/'+path+'">'+label+'</a>').join('')
  document.querySelectorAll('#actions a').forEach(a=>a.onclick=async e=>{
   e.preventDefault()
   try{
    const res=await fetch(a.href,{headers:{'X-FIFO-UI':'local'}})
    if(res.status!==200||Number(res.headers.get('Content-Length'))===0)throw Error('交付文件读取失败，请从本地任务目录打开。')
    const url=URL.createObjectURL(await res.blob()),link=document.createElement('a')
    link.download=job.slice(0,6)+'-'+({zip:'delivery.zip',rtl:'verified.sv',patch:'changes.diff'})[a.href.split('/').pop()]
    link.href=url;document.body.append(link);link.click();link.remove()
    setTimeout(()=>URL.revokeObjectURL(url),60000)
   }catch(err){$('error').textContent=err.message}
  })
 }else $('actions').innerHTML='<button id="print">打印报告</button>'
 if(REPORT)$('print').onclick=()=>window.print()
 const metric=(label,val)=>'<div><div class="muted">'+label+'</div><div class="num">'+esc(val)+'</div></div>'
 let comment=r.status==='diagnosis'?'发现偏差，尚无通过复验的补丁。请检查接口约定和首个错拍。':r.status==='inconclusive'?'未通过独立验收或工具检查，请勿合并提交的候选。':r.status==='clean'?'测试未发现可见偏差，原设计保持不变。':'补丁通过原测试与独立激励。请在目标工程复查时序。'
 $('content').innerHTML='<section class="panel"><div class="bar"><h2>'+esc(c.top)+'　<span class="badge '+(ok(r)?'':'bad')+'">'+stateName[r.status]+'</span></h2><span class="muted">'+esc(origin[r.origin])+' · '+r.modelCalls+' 次模型调用 · '+r.seconds+' s</span></div>'+
 '<div class="metrics">'+metric('原始不匹配 / 总拍数',b.errors+' / '+b.cycles)+metric('首次异常周期',b.first??'—')+metric('独立复验错误 / 拍数',r.independent?r.independent.errors+' / '+r.independent.cycles:'未提交')+metric('综合逻辑单元',q.cells??'—')+'</div><p class="note">'+esc(comment)+'</p>'+
 finding(r)+(q.reasons?'<p class="red">'+esc(q.reasons.join(' · '))+'。请检查 synthesis.log / lint.log。</p>':'')+(REPORT?'':'<div class="muted" style="margin-top:8px;overflow-wrap:anywhere">自动保存在项目目录　<code>sessions/'+esc(job)+'/delivery.zip</code></div>')+r.warnings.map(w=>'<p class="red">'+esc(w)+'</p>').join('')+'</section>'+
 '<section class="panel dark"><div class="bar"><h2>逐拍波形</h2><div class="row">'+[['before','原始'],['after','提交复测'],['independent','独立复验']].filter(([k])=>r[k]).map(([k,l])=>'<button data-stage="'+k+'">'+l+'</button>').join('')+'</div></div>'+
 '<div class="bar"><select id="scenario" aria-label="选择场景"></select><button id="jump">首次异常</button></div><div class="chart" id="scope"></div>'+
 '<input type="range" id="scrub" min="0" aria-label="选择周期"><div id="detail"></div></section>'+
 '<section class="panel"><div class="tabs">'+['测试覆盖','修复记录','Agent 时间线','接口与工具'].map((s,i)=>'<button data-tab="'+i+'">'+s+'</button>').join('')+'</div><div id="view"></div></section>'
 $('scrub').oninput=e=>draw(Number(e.target.value))
 $('scenario').onchange=e=>draw(record[stage].groups[e.target.value].start)
 $('jump').onclick=()=>draw(record[stage].first??0)
 document.querySelectorAll('[data-stage]').forEach(b=>b.onclick=()=>chooseStage(b.dataset.stage))
 document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=Number(b.dataset.tab);showTab()})
 chooseStage('before',b.first??b.groups.producer.start+Math.floor(b.groups.producer.cycles*.7))
}
function chooseStage(s,at){
 stage=s
 const r=record[s]
 document.querySelectorAll('[data-stage]').forEach(x=>x.classList.toggle('sel',x.dataset.stage===stage))
 $('scenario').innerHTML=Object.keys(r.groups).map(k=>'<option value="'+k+'">'+esc(groups[k])+'</option>').join('')
 $('jump').hidden=r.first===null
 $('scrub').max=r.cycles-1
 draw(at??(s==='independent'?r.first??8:cursor))
 showTab()
}
function draw(at){
 const r=record[stage],c=record.contract
 cursor=Math.max(0,Math.min(r.cycles-1,at))
 let start=Math.max(0,Math.min(cursor-7,r.cycles-16))
 const pts=r.samples.slice(start,start+16),x=i=>126+43*i
 const label=(xx,y,s,col='#afc8d4',align='start')=>'<text x="'+xx+'" y="'+y+'" fill="'+col+'" font-size="12" font-family="Consolas, monospace" text-anchor="'+align+'">'+esc(s)+'</text>'
 let g='<svg viewBox="0 0 816 240" role="img" aria-label="周期、操作、满空标志、预期占用量、实际和期望数据">'
 for(let i=0;i<pts.length;i++){
   const row=pts[i],hot=row[0]===cursor
   g+='<rect x="'+x(i)+'" width="43" height="229" rx="3" fill="'+(hot?'#295367':row[8]?'#4b3434':'#102b39')+'"/>'
   g+='<path d="M'+x(i)+' 0v230" stroke="#34505c" stroke-dasharray="2 3"/>'
   for(const [idx,y] of [[0,14],[1,40],[3,171],[6,199],[7,223]]){
    let val=String(row[idx])
    if(val.length>5)val='…'+val.slice(-4)
    g+=label(x(i)+21,y,val,row[8]&&idx===6?'#ff9a7a':hot?'#fff':idx===1?'#71d9bb':'#b6cdd7','middle')
   }
 }
 for(const [name,y] of [['Cycle',14],['操作',40],['Full',68],['Empty',98],['预期占用',143],['队列长度',171],['实际输出 HEX',199],['预期输出 HEX',223]])g+=label(1,y,name)
 for(const [idx,y,h,col] of [[4,75,17,'#ffc67e'],[5,105,17,'#86c7ff'],[3,148,30,'#48e1b2']]){
   let path=pts.map((p,i)=>(i?'V':'M126 ')+(y-h*(idx===3?p[idx]/c.depth:Number(p[idx])||0))+'h43').join('')
   g+='<path d="'+path+'" stroke="'+col+'" stroke-width="2.3" fill="none"/>'
 }
 const p=r.samples[cursor]
 $('scope').innerHTML=g+'</svg>'
 $('scope').firstElementChild.onclick=e=>{const b=e.currentTarget.getBoundingClientRect(),i=Math.floor(((e.clientX-b.left)*816/b.width-126)/43);if(i>=0&&i<16)draw(start+i)}
 $('scrub').value=cursor
 $('scenario').value=Object.keys(r.groups).find(k=>cursor>=r.groups[k].start&&cursor<r.groups[k].start+r.groups[k].cycles)
 $('detail').textContent='#'+cursor+' · '+command[p[1]]+' · 写入端 '+p[2]+' · 实际 '+p[6]+' · 预期 '+p[7]+(p[8]?' · 异常 '+p[8]:' · 无偏差')
}
function showTab(){
 const r=record,s=r[stage],c=r.contract
 document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('sel',Number(x.dataset.tab)===tab))
 let out=''
 if(tab===0){
  out='<div class="scroll"><table><thead><tr><th>场景</th><th>拍数</th><th>峰值</th><th>应挡写</th><th>应挡读</th><th>异常拍</th></tr></thead><tbody>'+Object.entries(s.groups).map(([k,g])=>'<tr><td><button data-to="'+g.start+'">'+esc(groups[k])+' ↗</button></td>'+[g.cycles,g.peak,g.blockedWrites,g.blockedReads].map(v=>'<td>'+v+'</td>').join('')+'<td class="'+(g.errors?'red':'good')+'">'+g.errors+'</td></tr>').join('')+'</tbody></table></div><p class="note">应挡写 / 读是按约定应阻止的请求数，不计为错误。Z 复位、W 写、R 读、B 同时、I 空闲。未要求输出有效时以 “-” 标记。点击场景可跳转波形。</p>'
 }else if(tab===1){
  out=(r.diff?'<h3>已通过复验的差异</h3><pre>'+esc(r.diff)+'</pre>':'<p>本次没有签出的修改。</p>')+
      (r.suspects.length?'<p class="note">候选位置　'+r.suspects.map(v=>'L'+v.line+' '+esc(v.name)).join(' · ')+'</p>':'')+
      r.attempts.map((a,i)=>'<div class="activity"><span class="mono">'+(i+1)+' · '+esc(a.origin)+'</span><div><code>L'+a.line+'　'+esc(a.lhs)+'　'+esc(a.original)+' → '+esc(a.expr)+'</code><div class="'+(a.accepted?'good':'red')+'">'+esc(a.reason)+'</div></div></div>').join('')
 }else if(tab===2)out=timeline(r.events)
 else{
  out='<p>'+c.width+' 位 · '+c.depth+' 项 · '+(c.low?'低':'高')+'有效复位 · '+(c.mode==='head'?'队首直出':'读后寄存')+' · 满时'+(c.exchange?'可同步交换':'只读不写')+'</p><pre>'+esc(Object.entries(c.pins).map(([k,v])=>names[k]+'   '+v).join('\n'))+'</pre>'+
   [['原设计',r.qualityBefore],['提交设计',r.qualityAfter]].filter(([n,q])=>q).map(([n,q])=>'<p>'+n+'　Verilator '+(q.lint?'失败':'通过')+' · 位宽告警 '+q.width.length+' · Yosys '+(q.ok?q.cells+' cells':'请查日志')+'</p>').join('')+
   '<p class="note">单元数是逻辑综合统计，无法直接代表芯片面积、频率或功耗。</p><pre>SHA-256　'+esc(r.sha)+'</pre>'
 }
 $('view').innerHTML=out
 document.querySelectorAll('[data-to]').forEach(x=>x.onclick=()=>draw(Number(x.dataset.to)))
}
async function boot(){
 if(REPORT){
  $('state').textContent='离线报告';$('setup').hidden=true;$('shell').classList.add('offline')
  $('eyebrow').textContent='VERIFICATION REPORT'
  record=REPORT;show();return
 }
 intro()
 const st=await api('/status')
 hasModel=st.model
 $('state').textContent=hasModel?'本地 7B 就绪':'本地规则模式'
 if(!hasModel)$('mode').value='fast'
 $('mode').onchange=plans;plans()
 $('file').onchange=e=>{upload(e.target.files[0]);e.target.value=''}
 $('drop').onkeydown=e=>{if(e.key==='Enter')$('file').click()}
 $('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('hover')}
 $('drop').ondragleave=()=>$('drop').classList.remove('hover')
 $('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('hover');if(!$('file').disabled)upload(e.dataTransfer.files[0])}
 document.querySelectorAll('[data-sample]').forEach(b=>b.onclick=async()=>{busy(true);$('ports').hidden=true;try{const f=await api('/sample/'+b.dataset.sample);await loadSource(f.name,f.src)}catch(e){busy(false);$('error').textContent=e.message}})
 $('run').onclick=start
 const id=localStorage.getItem('fifo_job')
 if(id&&/^[a-f0-9]{20}$/.test(id)){
   try{await api('/jobs/'+id+'/events');job=id;await poll()}catch{localStorage.removeItem('fifo_job')}
 }
}
boot().catch(e=>{$('error').textContent=e.message})
