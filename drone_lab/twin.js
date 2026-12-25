const viewport=el('twin'), ctx=viewport.getContext('2d');
const history3d=[];
let az=.54, elevation=.58, zoom=1, frozen=false, drag=null, snapshot=null;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const hasTarget=d=>d.running && (d.px4 ? d.mode==='HOVER' && d.guidance==='FOLLOW' : d.mode==='FOLLOW')
  && Math.abs(d.t-d.estimated_at)<(d.px4?.8:.35);

function drawTwin(){
  if(!snapshot)return;
  const w=viewport.clientWidth, h=viewport.clientHeight, ratio=Math.min(2,window.devicePixelRatio||1);
  viewport.width=w*ratio;viewport.height=h*ratio;
  ctx.scale(ratio,ratio);
  const c=Math.cos(az),s=Math.sin(az),v=Math.sin(elevation),u=Math.cos(elevation);
  const scale=Math.min(w/12,h/8.4)*zoom, d=snapshot;
  function project([x,y,z]){
    x-=2;z-=1.1;
    const depth=s*x+c*y, k=scale*24/(24+depth*u-z*v);
    return [w/2+(c*x-s*y)*k,h/2-(v*depth+z*u)*k];
  }
  function line(points,color,width=1){
    if(!points.length)return;
    ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineJoin='round';
    points.forEach((p,i)=>i?ctx.lineTo(...project(p)):ctx.moveTo(...project(p)));
    ctx.stroke();
  }
  function dot(p,r,color){
    ctx.fillStyle=color;ctx.beginPath();ctx.arc(...project(p),r,0,Math.PI*2);ctx.fill();
  }
  function label(p,text,color){
    const [x,y]=project(p);
    ctx.font='12px monospace';ctx.fillStyle=color;ctx.fillText(text,x+7,y-7);
  }
  for(let i=-2;i<=7;i++)line([[i,-4,0],[i,4,0]],i?'#213c4e':'#547383');
  for(let i=-4;i<=4;i++)line([[-2,i,0],[7,i,0]],i?'#213c4e':'#547383');
  line([[0,0,0],[0,0,4]],'#547383');
  for(const [p,text] of [[[7,0,0],'+X'],[[0,4,0],'+Y'],[[0,0,4],'4 m']])label(p,text,'#92adbb');
  for(const point of d.cloud||[])dot(point,1.8,'#b4c5d584');
  if(['HOVER','RETURN'].includes(d.mode))line(d.route||[],'#79b9ff',3);
  line(history3d.map(s=>s.slice(1,4)),'#4abcae',2);
  const origin=[d.x,d.y,d.z];
  line([[d.x,d.y,0],origin],'#578981');
  dot([d.x,d.y,0],4,'#61cdb5');
  if(hasTarget(d)){
    const actor=[d.tx,d.ty,d.tz??1.16];
    ctx.setLineDash([5,6]);line([origin,actor],'#ff985f');ctx.setLineDash([]);
    line([[d.tx,d.ty,0],actor],'#ff985f',3);dot(actor,5,'#ff985f');
    label(actor,Math.hypot(d.tx-d.x,d.ty-d.y).toFixed(2)+' m','#ffb085');
  }
  const [a,b,g]=[d.roll,d.pitch,d.yaw].map(t=>t*Math.PI/180);
  function body(x,y){
    const rx=x*Math.cos(b)+y*Math.sin(a)*Math.sin(b),ry=y*Math.cos(a);
    return [d.x+rx*Math.cos(g)-ry*Math.sin(g),d.y+rx*Math.sin(g)+ry*Math.cos(g),
            d.z-x*Math.sin(b)+y*Math.sin(a)*Math.cos(b)];
  }
  for(const x of [-.32,.32])for(const y of [-.32,.32]){
    const p=body(x,y);line([origin,p],'#9cddd8',3);
    const rim=Array.from({length:25},(_,i)=>body(x+.19*Math.cos(i*Math.PI/12),y+.19*Math.sin(i*Math.PI/12)));
    line(rim,x>0?'#69ecc7':'#6d9ebe',2);dot(p,2,'white');
  }
  dot(origin,5,'#69ecc7');line([origin,body(.55,0)],'#fff',2);
  label([d.x,d.y,d.z+.48],d.z.toFixed(2)+' m','#a7fce3');
}
function twinUpdate(d){
  if(frozen)return;
  if(history3d.at(-1)?.[0]>d.t)history3d.length=0;
  if(history3d.at(-1)?.[0]!==d.t)history3d.push([d.t,d.x,d.y,d.z,d.roll,d.pitch,d.yaw]);
  while(history3d.length>600 || d.t-history3d[0][0]>60)history3d.shift();
  snapshot=d;drawTwin();
}
viewport.onpointerdown=e=>{drag=[e.clientX,e.clientY];viewport.setPointerCapture(e.pointerId)};
viewport.onlostpointercapture=()=>drag=null;
viewport.onpointermove=e=>{
  if(!drag)return;
  az+=(e.clientX-drag[0])*.009;
  elevation=clamp(elevation+(e.clientY-drag[1])*.009,.08,1.53);
  drag=[e.clientX,e.clientY];drawTwin();
};
viewport.onwheel=e=>{e.preventDefault();zoom=clamp(zoom*Math.exp(-e.deltaY*.001),.5,3);drawTwin()};
viewport.onkeydown=e=>{
  if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-'].includes(e.key))return;
  e.preventDefault();
  az+=({ArrowLeft:-.1,ArrowRight:.1}[e.key]||0);
  elevation=clamp(elevation+({ArrowUp:.1,ArrowDown:-.1}[e.key]||0),.08,1.53);
  zoom=clamp(zoom+({'+':.1,'-':-.1}[e.key]||0),.5,3);drawTwin();
};
el('freeze').onclick=()=>{
  frozen=!frozen;
  el('freeze').textContent=frozen?'Wznów widok':'Zatrzymaj widok';
  el('twinStatus').textContent=frozen?'Widok zatrzymany · symulacja trwa':'Przeciągnij, aby obrócić';
};
el('reset').onclick=()=>{az=.54;elevation=.58;zoom=1;drawTwin()};
el('export').onclick=()=>{
  const text=['t_s,x_m,y_m,z_m,roll_deg,pitch_deg,yaw_deg',...history3d.map(row=>row.join(','))].join('\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type:'text/csv'}));
  a.download='lot.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
window.addEventListener('resize',drawTwin);
