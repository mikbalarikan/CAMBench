const $=q=>document.querySelector(q),fmt=(v,n=0)=>Number(v).toLocaleString(document.documentElement.lang,{minimumFractionDigits:n,maximumFractionDigits:n})
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer
const store=new Map(),pending=new Map()
function loadPart(id,vertices,faces){
 const task=tasks.find(t=>t.id===id)
 const [basis,center,size]=task.render,raw=new Int16Array(bytes(vertices))
 const idx=new (raw.length>3*65535?Uint32Array:Uint16Array)(bytes(faces))
 const v=new Float32Array(raw.length)
 for(let k=0;k<v.length;k+=3){
  for(let a=0;a<3;a++)for(let b=0;b<3;b++)v[k+a]+=basis[b][a]*(raw[k+b]*size/32765+center[b])
 }
 store.set(id,{v,i:idx,stock:[task.stock.slice(0,3),task.stock.slice(3)]})
}
function get(id){
 if(store.has(id))return Promise.resolve(store.get(id))
 if(!pending.has(id))pending.set(id,new Promise((ok,no)=>{const e=document.createElement("script");e.src="assets/"+id+".js";e.onload=()=>ok(store.get(id));e.onerror=no;document.head.appendChild(e)}))
 return pending.get(id)
}
const view=$("#view"),gl=view.getContext("webgl2",{alpha:true,antialias:true})
let draw=()=>{},reset=()=>{},path,defect,span,zoom=1,drag,turn=0,tilt=0,token=0,playId
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>a.map((x,i)=>a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3]),unit=a=>a.map(x=>x/Math.hypot(...a))
function initScene(){
 if(!gl)return ()=>{}
 const program=gl.createProgram()
 for(const [type,src] of [[gl.VERTEX_SHADER,`layout(location=0) in vec3 pt;
 layout(location=1) in float mode;
 uniform vec3 center,right,up,front;
 uniform vec2 scale;
 uniform float maxd;
 out vec3 q;flat out float k;
 void main(){vec3 p=(pt-center)/maxd;q=vec3(dot(p,right),dot(p,up),dot(p,front));k=mode;
 gl_Position=vec4(q.xy*scale,-q.z*.18,1.);gl_PointSize=15.;}`],
 [gl.FRAGMENT_SHADER,`precision highp float;in vec3 q;flat in float k;
 uniform int kind;out vec4 col;
 void main(){if(kind==0){vec3 n=normalize(cross(dFdx(q),dFdy(q)));
 float f=.22+.45*max(dot(n,normalize(vec3(.4,.7,.5))),0.)+.25*n.z;
 col=vec4(mix(vec3(.06,.12,.19),vec3(.65,.79,.91),f),1.);}
 else if(kind==1){col=k>.5?vec4(1.,.68,.2,.48):vec4(.10,.96,.94,.27);}
 else {float r=length(gl_PointCoord-.5); if(r>.5)discard;
 col=r>.38?vec4(1.):(kind==2?vec4(.15,.94,1.,1.):vec4(1.,.12,.26,1.));}}`]]){
  const sh=gl.createShader(type);gl.shaderSource(sh,'#version 300 es\n'+src);gl.compileShader(sh)
  if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh))
  gl.attachShader(program,sh);gl.deleteShader(sh)
 }
 gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const u=Object.fromEntries('kind center right up front scale maxd'.split(' ').map(s=>[s,gl.getUniformLocation(program,s)]))
 let buffers=[]
 function bind(data,type){const b=gl.createBuffer();buffers.push(b);gl.bindBuffer(type,b);gl.bufferData(type,data,gl.STATIC_DRAW);return b}
 gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.enableVertexAttribArray(0)
 return mesh=>{
  buffers.forEach(b=>gl.deleteBuffer(b));buffers=[]
  const vb=bind(mesh.v,gl.ARRAY_BUFFER),ix=bind(mesh.i,gl.ELEMENT_ARRAY_BUFFER),mb=bind(path.v,gl.ARRAY_BUFFER)
  const [lo,hi]=mesh.stock.map(v=>v.slice()),dims=lo.map((x,i)=>hi[i]-x),maxd=Math.hypot(...dims)
  const low=lo.slice(),high=hi.slice()
  for(let i=0;i<path.v.length;i+=4)for(let j=0;j<3;j++){low[j]=Math.min(low[j],path.v[i+j]);high[j]=Math.max(high[j],path.v[i+j])}
  const bounds=low.map((x,i)=>high[i]-x)
  gl.uniform3fv(u.center,low.map((x,i)=>(x+high[i])/2));gl.uniform1f(u.maxd,maxd)
  const axes=[0,1,2].sort((a,b)=>dims[b]-dims[a]),basis=axes.map(i=>[0,1,2].map(j=>+(i===j)))
  basis[2]=cross(basis[0],basis[1])
  const vector=(x,y,z)=>[0,1,2].map(i=>x*basis[0][i]+y*basis[1][i]+z*basis[2][i])
  draw=()=>{
   let ca=Math.cos(turn),sa=Math.sin(turn),cb=Math.cos(tilt),sb=Math.sin(tilt)
   let right=vector(ca,sa,0),up=vector(-sa*cb,ca*cb,sb),front=cross(right,up)
   const w=view.width,h=view.height,aspect=w/h
   let limit=0
   for(let i=0;i<3;i++)limit+=bounds[i]*Math.abs(right[i])
   limit=Math.max(limit,aspect*bounds.reduce((s,x,i)=>s+x*Math.abs(up[i]),0))
   const scale=zoom*1.76*maxd/Math.max(limit,.001)
   gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   gl.uniform3fv(u.right,right);gl.uniform3fv(u.up,up);gl.uniform3fv(u.front,front);gl.uniform2f(u.scale,scale,scale*aspect)
   gl.enable(gl.DEPTH_TEST);gl.uniform1i(u.kind,0);gl.bindBuffer(gl.ARRAY_BUFFER,vb);gl.disableVertexAttribArray(1);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);gl.drawElements(gl.TRIANGLES,mesh.i.length,mesh.i.BYTES_PER_ELEMENT===2?gl.UNSIGNED_SHORT:gl.UNSIGNED_INT,0)
   if($("#hide").getAttribute("aria-pressed")==="false")return;if(!path.ops.length)return;gl.disable(gl.DEPTH_TEST);gl.bindBuffer(gl.ARRAY_BUFFER,mb);gl.vertexAttribPointer(0,3,gl.FLOAT,false,16,0);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,1,gl.FLOAT,false,16,12)
   gl.uniform1i(u.kind,1)
   const n=+line.value
   for(const op of path.ops){const a=Math.max(op.a,span.a),b=Math.min(op.b,n);if(b>a+1)gl.drawArrays(gl.LINE_STRIP,a,b-a)}
   gl.uniform1i(u.kind,2);gl.drawArrays(gl.POINTS,n-1,1)
   if(defect>span.a&&defect<=span.b){gl.uniform1i(u.kind,3);gl.drawArrays(gl.POINTS,defect-1,1)}
  }
  reset=()=>{turn=.13;tilt=dot(basis[2],path.ops[0]?.axis||[0,0,1])>=0?.55:Math.PI-.55;zoom=1;draw()}
  reset()
 }
}
const render=initScene(),line=$('#line'),op=$('#op')
function size(){const k=Math.min(devicePixelRatio,2);view.width=Math.max(1,Math.round(view.clientWidth*k));view.height=Math.max(1,Math.round(view.clientHeight*k));draw()}
new ResizeObserver(size).observe(view)
function scale(f){zoom=Math.max(.2,Math.min(14,zoom*f));draw()}
view.onpointerdown=e=>{view.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]}
view.onlostpointercapture=()=>drag=null
view.onpointermove=e=>{if(!drag)return;turn-=(e.clientX-drag[0])*.009;tilt+=(e.clientY-drag[1])*.009;drag=[e.clientX,e.clientY];draw()}
view.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.001))}
view.onkeydown=e=>{if(e.key.startsWith("Arrow")){e.preventDefault();turn+=(e.key==="ArrowLeft"?1:e.key==="ArrowRight"?-1:0)*.1;tilt+=(e.key==="ArrowUp"?-1:e.key==="ArrowDown"?1:0)*.1;draw()}}
$("#minus").onclick=()=>scale(.8);$("#plus").onclick=()=>scale(1.25);$("#reset").onclick=()=>reset()
function point(){
 const n=+line.value,x=(n-1)*4,v=path.v,o=path.ops.find(o=>o.a<n&&n<=o.b)
 $('#counter').textContent=fmt(n)+' / '+fmt(v.length/4)
 $('#position').textContent=['X','Y','Z'].map((k,i)=>k+' '+fmt(v[x+i],3)).join('  ·  ')+' mm   /   '+(v[x+3]<0?say('Başlangıç','Start'):v[x+3]?say('Hızlı hareket','Rapid'):say('İlerleme','Feed'))
 $('#nameplate').textContent=o.name+'  ·  Ø'+fmt(o.diameter,2)
 $('#flag').hidden=!(defect>span.a&&defect<=span.b)
 draw()
}
function stop(){cancelAnimationFrame(playId);playId=0;$('#play').textContent='▶';$('#play').setAttribute('aria-label',say('Oynat','Play'))}
function select(at){stop();span=path.ops[+op.value]||{a:0,b:path.v.length/4};line.min=span.a+1;line.max=span.b;line.value=at||span.b;point()}
function showFault(){if(defect){op.value=path.ops.findIndex(o=>o.a<defect&&o.b>=defect);select(defect)}}
op.onchange=()=>select();line.oninput=()=>{stop();point()}
$('#play').onclick=()=>{
 if(!path?.ops.length)return;if(playId){stop();return}
 if(+line.value===span.b)line.value=+line.min
 const start=performance.now(),a=+line.value,duration=Math.min(30000,Math.max(3500,(span.b-span.a)*1.3))
 $('#play').textContent='Ⅱ';$('#play').setAttribute('aria-label',say('Duraklat','Pause'))
 function frame(time){line.value=Math.max(a,Math.round(a+(time-start)/duration*(span.b-span.a)));point();if(+line.value>=span.b)stop();else playId=requestAnimationFrame(frame)}
 playId=requestAnimationFrame(frame)
}
$("#hide").onclick=e=>{const b=e.target;b.setAttribute("aria-pressed",String(b.getAttribute("aria-pressed")!=="true"));draw()}
