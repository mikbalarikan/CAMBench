// Read only the selected task, locally. ZIP members are data and are never extracted to disk.
const tr=(new URLSearchParams(location.search).get("lang")||navigator.language).startsWith("tr")
document.documentElement.lang=tr?'tr':'en'
function say(a,b){return tr?a:b}
document.querySelectorAll('[data-tr]').forEach(e=>e.textContent=say(e.dataset.tr,e.dataset.en))
const lang=tr?"tr":"en", task=$('#task'), files={}, reports={}
let current="A"
for(const t of tasks)task.add(new Option(t.id+'  ·  '+say(t.title_tr,t.title),t.id))
task.value=tasks.find(t=>t.id===location.hash.slice(1))?.id||tasks[0].id
$('#language').textContent=tr?'EN':'TR'
$('#back').href=$('#home').href='./?lang='+lang+'#tasks'
$('#runs').href='./?lang='+lang+'#runs'
function requireData(test){if(!test)throw Error(say("Geçerli bir CAMBench hareket ZIP’i ve uyumlu rapor seçin.","Choose a valid CAMBench motion ZIP and matching report."))}
const decoder=new TextDecoder("utf-8",{fatal:true})
async function directory(file){
 requireData(file && file.size<=80*1024*1024 && file.size>=22)
 const tail=new DataView(await file.slice(-22).arrayBuffer())
 requireData(tail.getUint32(0,true)===0x06054b50)
 const length=tail.getUint16(10,true),offset=tail.getUint32(16,true)
 requireData(length<=151 && offset>=0 && file.size-offset<=512*1024)
 const bytes=new DataView(await file.slice(offset).arrayBuffer()),members=new Map()
 for(let i=0,j=0;i<length;i++){
  requireData(bytes.getUint32(j,true)===0x02014b50)
  const size=bytes.getUint32(j+20,true),raw=bytes.getUint32(j+24,true),at=bytes.getUint32(j+42,true)
  const method=bytes.getUint16(j+10,true),n=bytes.getUint16(j+28,true)
  const name=decoder.decode(new Uint8Array(bytes.buffer,j+46,n))
  requireData(!members.has(name) && [0,8].includes(method) && !(bytes.getUint16(j+8,true)&1))
  members.set(name,{size,raw,at,method})
  j+=46+n+bytes.getUint16(j+30,true)+bytes.getUint16(j+32,true)
 }
 async function read(name,max){
  const item=members.get(name)
  requireData(item && item.raw<=max)
  const {at,method,size,raw}=item
  const h=new DataView(await file.slice(at,at+30).arrayBuffer())
  requireData(h.getUint32(0,true)===0x04034b50)
  const start=at+30+h.getUint16(26,true)+h.getUint16(28,true)
  requireData(start+size<=offset)
  let stream=file.slice(start,start+size).stream()
  if(method===8)stream=stream.pipeThrough(new DecompressionStream('deflate-raw'))
  const reader=stream.getReader(),out=new Uint8Array(raw)
  let pos=0
  try{
   while(true){
    const {done,value}=await reader.read()
    if(done)break
    requireData(pos+value.length<=raw);out.set(value,pos);pos+=value.length
   }
  }finally{await reader.cancel()}
  requireData(pos===raw)
  return decoder.decode(out)
 }
 const meta=JSON.parse(await read('meta.json',4096))
 const ids=tasks.filter(t=>members.has(t.id+'/motion.jsonl')).map(t=>t.id)
 requireData(ids.length && typeof meta.human_in_loop==='boolean')
 return {ids,read,label:meta.human_in_loop?say('Destekli','Assisted'):say('Otonom','Autonomous')}
}
async function motionData(file,id){
 const tools=JSON.parse(await file.read(id+'/tools.json',65536))
 requireData(Array.isArray(tools)&&tools.length<=64)
 const text=await file.read(id+'/motion.jsonl',32*1024*1024)
 const ops=[],v=new Float32Array(400000)
 let i=0,start=0
 while(start<text.length){
  let end=text.indexOf('\n',start);if(end<0)end=text.length
  requireData(end-start<=1024 && i<100000)
  const row=JSON.parse(text.slice(start,end));start=end+1
  const vector=a=>Array.isArray(a)&&a.length===3&&a.every(x=>Number.isFinite(x)&&Math.abs(x)<=2500)
  requireData(vector(row.xyz)&&vector(row.axis)&&['start','rapid','cut'].includes(row.mode))
  if(row.mode==='start'){
   const tool=tools.find(t=>t.id===row.tool)
   requireData(Number.isFinite(tool?.diameter_mm)&&ops.length<512)
   ops.push({name:'OP '+(ops.length+1)+' · '+row.tool,axis:row.axis,a:i,diameter:tool.diameter_mm})
  }
  requireData(ops.length)
  ops.at(-1).b=i+1
  v.set(row.xyz,i*4);v[i*4+3]=row.mode==='start'?-1:row.mode==='rapid'?1:0;i++
 }
 requireData(i>1)
 return {v:v.subarray(0,4*i),ops}
}
async function refresh(){
 const id=task.value,k=++token,source=files[current]
 stop()
 $('#err').textContent=$('#info').textContent=$('#position').textContent=$('#counter').textContent=''
 $('#jump').hidden=$('#flag').hidden=true
 $('#language').href='?lang='+say('en','tr')+'#'+id
 for(const key of ['A','B'])$('#'+key).setAttribute('aria-pressed',String(current===key))
 line.disabled=$('#play').disabled=op.disabled=true
 op.replaceChildren(new Option(id))
 try{
  const m=await get(id)
  if(k!==token)return
  const data=source?.ids.includes(id)?await motionData(source,id):null
  if(k!==token)return
  path=data||{v:new Float32Array(0),ops:[]};defect=0;draw=()=>{}
  $('#fallback').src='assets/'+id+'.webp';$('#fallback').hidden=!!gl
  if(!gl)$('#err').textContent=say('3B için WebGL 2 gerekli.','WebGL 2 is required for 3D.')
  if(!data){
   $('#nameplate').textContent=id+' · STEP'
   if(source)$('#info').textContent=say('Bu görev dosyada yok.','Task absent from this file.')
   render(m);return
  }
  const result=reports[current]?.tasks?.[id],n=result?.metrics?.motion_line
  if(result && result.metrics?.moves!==data.v.length/4){
   $('#info').textContent=say('Rapordaki hareket sayısı farklı.','Report record count differs.')
  }else if(result){
   $('#info').textContent=(Number.isFinite(result.score)?fmt(result.score,4)+' / 100  ':'')+String(result.reasons?.[0]||'')
   if(Number.isInteger(n)&&n>0&&n<=data.v.length/4){defect=n;$('#jump').hidden=false}
  }
  op.replaceChildren(new Option(say('Tüm operasyonlar','All operations')+' · '+path.ops.length,-1),...path.ops.map((o,i)=>new Option(o.name,i)))
  line.disabled=$('#play').disabled=op.disabled=false
  select();render(m)
 }catch(e){if(k===token)$('#err').textContent=e.message}
}
for(const key of ['a','b']){
 const label=key.toUpperCase()
 $('#'+key).onchange=async e=>{
  const f=e.target.files[0];if(!f)return
  try{
   const file=await directory(f)
   files[label]=file;current=label;delete reports[label];$('#report').value=''
   $('#'+key+key).textContent=file.label+' · '+file.ids.length+say(' görev',' tasks')
   if(!file.ids.includes(task.value))task.value=file.ids[0]
   await refresh()
  }catch(err){e.target.value='';$('#err').textContent=err.message}
 }
 $('#'+label).onclick=()=>{current=label;$('#report').value='';refresh()}
}
$('#report').onchange=async e=>{
 const file=e.target.files[0];if(!file)return
 const slot=current
 try{
  requireData(files[slot]&&file.size<1000000)
  const report=JSON.parse(await file.text());requireData(report?.tasks)
  reports[slot]=report;refresh()
 }catch(err){$('#err').textContent=err.message}
}
$('#jump').onclick=showFault
task.onchange=()=>{history.replaceState(null,'','#'+task.value);refresh()}
refresh()
