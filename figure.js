/* Exercise picture renderer. Draws a side-view figure from POSES (poses.js). */
(function(){
const FL=84;
const r1=n=>Math.round(n*10)/10;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ok=p=>Array.isArray(p)&&p.length===2&&isFinite(p[0])&&isFinite(p[1]);
function ln(a,b,c,w){return '<line x1="'+r1(a[0])+'" y1="'+r1(a[1])+'" x2="'+r1(b[0])+'" y2="'+r1(b[1])+'" stroke="'+c+'" stroke-width="'+w+'" stroke-linecap="round"/>'}
function pl(pts,c,w){return '<polyline points="'+pts.map(p=>r1(p[0])+','+r1(p[1])).join(' ')+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" stroke-linecap="round" stroke-linejoin="round"/>'}
const BEHIND={bench:1,incline:1,stack:1,wall:1,rack:1,box:1,pad:1,mat:1,line:1,slope:1};
function eq(it){
  const t=it[0],v=it.slice(1).map(Number);
  if(v.some(x=>!isFinite(x)))return '';
  switch(t){
    case 'bar':return '<circle cx="'+v[0]+'" cy="'+v[1]+'" r="9" fill="var(--eq)"/><circle cx="'+v[0]+'" cy="'+v[1]+'" r="1.8" fill="var(--bgf)"/>';
    case 'plate':return '<circle cx="'+v[0]+'" cy="'+v[1]+'" r="6" fill="var(--eq)"/><circle cx="'+v[0]+'" cy="'+v[1]+'" r="1.4" fill="var(--bgf)"/>';
    case 'db':return '<g transform="translate('+v[0]+' '+v[1]+')"><rect x="-5" y="-1.2" width="10" height="2.4" fill="var(--eq)"/><rect x="-7" y="-3.6" width="3" height="7.2" rx="1" fill="var(--eq)"/><rect x="4" y="-3.6" width="3" height="7.2" rx="1" fill="var(--eq)"/></g>';
    case 'bench':return '<rect x="'+v[0]+'" y="'+v[1]+'" width="'+v[2]+'" height="4" rx="1.5" fill="var(--eq2)"/>'+ln([v[0]+4,v[1]+4],[v[0]+4,FL],'var(--eq2)',2.5)+ln([v[0]+v[2]-4,v[1]+4],[v[0]+v[2]-4,FL],'var(--eq2)',2.5);
    case 'incline':{const m=[(v[0]+v[2])/2,(v[1]+v[3])/2];return ln([v[0],v[1]],[v[2],v[3]],'var(--eq2)',6)+ln(m,[m[0],FL],'var(--eq2)',2.5)}
    case 'cable':return ln([v[0],v[1]],[v[2],v[3]],'var(--eq)',1.2)+'<circle cx="'+v[0]+'" cy="'+v[1]+'" r="2.4" fill="var(--eq)"/>';
    case 'stack':return '<rect x="'+v[0]+'" y="'+v[1]+'" width="9" height="'+Math.max(0,FL-v[1])+'" rx="1.5" fill="var(--eq2)"/>';
    case 'box':case 'pad':return '<rect x="'+v[0]+'" y="'+v[1]+'" width="'+Math.max(0,v[2])+'" height="'+Math.max(0,v[3])+'" rx="'+(t==='pad'?2.5:1)+'" fill="var(--eq2)"/>';
    case 'wall':return '<rect x="'+v[0]+'" y="4" width="4" height="'+(FL-4)+'" fill="var(--eq2)"/>';
    case 'rack':return ln([v[0],6],[v[0],FL],'var(--eq2)',4);
    case 'mat':return '<rect x="'+v[0]+'" y="'+(FL-2)+'" width="'+Math.max(0,v[1]-v[0])+'" height="2.5" rx="1" fill="var(--mv)" opacity=".35"/>';
    case 'line':return ln([v[0],v[1]],[v[2],v[3]],'var(--eq2)',3);
    case 'bar2':return ln([v[0],v[1]],[v[2],v[3]],'var(--eq)',3);
    case 'slope':return '<polygon points="'+v[0]+','+FL+' '+v[2]+','+v[3]+' '+v[2]+','+FL+'" fill="var(--eq2)" opacity=".55"/>';
  }
  return '';
}
function arrow(a){
  if(!Array.isArray(a)||a.length<4||a.some(x=>!isFinite(x)))return '';
  const [x1,y1,x2,y2]=a, ang=Math.atan2(y2-y1,x2-x1), L=4.5;
  const h1=[x2-L*Math.cos(ang-0.5),y2-L*Math.sin(ang-0.5)], h2=[x2-L*Math.cos(ang+0.5),y2-L*Math.sin(ang+0.5)];
  return ln([x1,y1],[x2,y2],'var(--mv)',2)+'<polygon points="'+r1(x2)+','+r1(y2)+' '+r1(h1[0])+','+r1(h1[1])+' '+r1(h2[0])+','+r1(h2[1])+'" fill="var(--mv)"/>';
}
const NEED=['h','n','p','ka','fa','kb','fb','ea','wa','eb','wb'];
function draw(p){
  const j=p.j, d=p.dir===-1?-1:1;
  if(!j||NEED.some(k=>!ok(j[k])))return null;
  const toe=(f,t)=>ok(t)?t:[f[0]+6*d,f[1]];
  const E=Array.isArray(p.eq)?p.eq.filter(Array.isArray):[];
  let s='<line x1="2" y1="'+(FL+.6)+'" x2="118" y2="'+(FL+.6)+'" stroke="var(--eq2)" stroke-width="1.2"/>';
  s+=E.filter(e=>BEHIND[e[0]]).map(eq).join('');
  s+=pl([j.p,j.kb,j.fb,toe(j.fb,j.tb)],'var(--fig2)',5);
  s+=pl([j.n,j.eb,j.wb],'var(--fig2)',4.5);
  s+=ln(j.n,j.p,'var(--fig)',8);
  s+='<circle cx="'+r1(j.h[0])+'" cy="'+r1(j.h[1])+'" r="6" fill="var(--fig)"/>';
  s+=pl([j.p,j.ka,j.fa,toe(j.fa,j.ta)],'var(--fig)',5);
  s+=pl([j.n,j.ea,j.wa],'var(--fig)',4.5);
  s+=E.filter(e=>!BEHIND[e[0]]).map(eq).join('');
  s+=(Array.isArray(p.mv)?p.mv:[]).slice(0,3).map(arrow).join('');
  return s;
}
function find(name){
  const P=window.POSES||{}, n=String(name||'').toLowerCase().trim();
  if(P[n])return n;
  for(const [re,k] of (window.POSE_KEYS||[])){try{if(new RegExp(re,'i').test(n)&&P[k])return k}catch(e){}}
  return null;
}
const cache={};
window.FIG={
  find,
  svg(name,cls){
    const k=find(name);if(!k)return '';
    if(!(k in cache)){try{cache[k]=draw(window.POSES[k])}catch(e){cache[k]=null}}
    if(!cache[k])return '';
    return '<svg class="'+(cls||'pic')+'" viewBox="0 0 120 90" role="img" aria-label="'+esc(name)+'">'+cache[k]+'</svg>';
  }
};
})();
