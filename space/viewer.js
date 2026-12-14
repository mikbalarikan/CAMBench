// Indexed display meshes use a signed 16-bit grid. The STEP files are authoritative.
const meshes = new Map();
let dispose = () => {};
function loadPart(id,positions,indices) {
  const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer;
  const p=new Int16Array(bytes(positions));
  const ix=p.length>3*65535 ? new Uint32Array(bytes(indices)) : new Uint16Array(bytes(indices));
  meshes.set(id,{p,ix});
}
function openViewer(id) {
  dispose();
  const canvas=document.querySelector('#view');
  const area=canvas.parentNode, tools=area.querySelector('.tools');
  tools.style.display='none';
  const gl=canvas.getContext('webgl2',{antialias:true,alpha:true});
  if (!gl) return;
  let dead=false, resize, draw=()=>{}, program;
  const buffers=[];
  dispose=()=>{
    dead=true;
    resize?.disconnect();
    buffers.forEach(b=>gl.deleteBuffer(b));
    if(program)gl.deleteProgram(program);
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    dispose=()=>{};
  };
  function start(){
    if(dead||!meshes.has(id))return;
    const {p,ix}=meshes.get(id);
    const shader=(type,src)=>{
      const sh=gl.createShader(type);
      gl.shaderSource(sh,'#version 300 es\n'+src);
      gl.compileShader(sh);
      if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
      gl.attachShader(program,sh);gl.deleteShader(sh);
    };
    program=gl.createProgram();
    shader(gl.VERTEX_SHADER,`layout(location=0) in vec3 pos;
      uniform vec2 rot,scale;out vec3 v;
      void main(){
        vec2 c=cos(rot),s=sin(rot);
        vec3 q=vec3(c.x*pos.x+s.x*pos.y,-s.x*pos.x+c.x*pos.y,pos.z);
        v=vec3(q.x,c.y*q.y+s.y*q.z,-s.y*q.y+c.y*q.z);
        gl_Position=vec4(v.xy*scale,-v.z*0.45,1.);
      }`);
    shader(gl.FRAGMENT_SHADER,`precision highp float;in vec3 v;out vec4 col;
      void main(){
        vec3 n=normalize(cross(dFdx(v),dFdy(v)));
        float k=.28+.5*max(0.,dot(n,normalize(vec3(.6,.65,.42))))+.18*n.z+.065*v.x;
        vec3 metal=mix(vec3(.025,.10,.18),vec3(.79,.92,1.),k);
        metal+=.2*pow(max(0.,dot(n,normalize(vec3(.15,.53,1.)))),19.);
        col=vec4(metal,1.);
      }`);
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))return;
    gl.useProgram(program);
    function buffer(t,data){
      const b=gl.createBuffer();buffers.push(b);gl.bindBuffer(t,b);gl.bufferData(t,data,gl.STATIC_DRAW);
    }
    buffer(gl.ARRAY_BUFFER,p);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.SHORT,true,0,0);
    buffer(gl.ELEMENT_ARRAY_BUFFER,ix);
    const angle=gl.getUniformLocation(program,'rot'),size=gl.getUniformLocation(program,'scale');
    gl.enable(gl.DEPTH_TEST);
    let yaw=3.652,pitch=.67,zoom=1,drag=null;
    draw=()=>{
      if(dead)return;
      const w=canvas.width,h=canvas.height;
      let bound=0;
      const ca=Math.cos(yaw),sa=Math.sin(yaw),cb=Math.cos(pitch),sb=Math.sin(pitch);
      for(let i=0;i<p.length;i+=3){
        const x=p[i],y=p[i+1],z=p[i+2];
        bound=Math.max(bound,Math.abs(ca*x+sa*y),Math.abs(cb*(-sa*x+ca*y)+sb*z)*w/h*1.15);
      }
      const sx=zoom*.86*32767/Math.max(1,bound);
      gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.uniform2f(angle,yaw,pitch);gl.uniform2f(size,sx,sx*w/h);
      gl.drawElements(gl.TRIANGLES,ix.length,ix.BYTES_PER_ELEMENT===4?gl.UNSIGNED_INT:gl.UNSIGNED_SHORT,0);
    };
    resize=new ResizeObserver(()=>{
      const d=Math.min(devicePixelRatio,2);
      canvas.width=Math.max(1,canvas.clientWidth*d);canvas.height=Math.max(1,canvas.clientHeight*d);draw();
    });
    resize.observe(canvas);
    const scale=f=>{zoom=Math.max(.35,Math.min(5,zoom*f));draw()};
    canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]};
    canvas.onpointermove=e=>{if(drag){yaw+=(e.clientX-drag[0])*.011;pitch+=(e.clientY-drag[1])*.011;drag=[e.clientX,e.clientY];draw()}};
    canvas.onlostpointercapture=()=>drag=null;
    canvas.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.001))};
    canvas.onkeydown=e=>{
      if(!e.key.startsWith('Arrow'))return;
      e.preventDefault();yaw+=e.key==='ArrowRight'?.15:e.key==='ArrowLeft'?-.15:0;
      pitch+=e.key==='ArrowDown'?.15:e.key==='ArrowUp'?-.15:0;draw();
    };
    tools.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
      if(i===2){zoom=1;yaw=3.652;pitch=.67;draw()}else scale(i===0?.82:1.22);
    });
    area.querySelector('img').hidden=true;
    tools.style.display='flex';draw();
  }
  if(meshes.has(id))start();
  else{const script=document.createElement('script');script.src='assets/'+id+'.js';script.onload=start;document.head.append(script)}
}
