/* What the Season and History pages share: helpers, colours, and the lap comparison's charts, map and playback. */
export const $=i=>document.getElementById(i);
/* Text comes from downloaded datasets and goes into the page as HTML, so markup characters are dropped on the way in. */
export async function load(url){
 const r=await fetch(url),text=await r.text(),clean=t=>JSON.parse(t,(k,v)=>typeof v=='string'?v.replace(/[<>"]/g,''):v);
 if(!r.ok){let why='The server had a problem. Its terminal window shows why.';try{why=clean(text).detail||why}catch{}throw Error(why)}
 return clean(text)}
const TEAM={mercedes:'#00a892','red-bull':'#1f4fc4',ferrari:'#e0142d',mclaren:'#f07800','racing-bulls':'#6c8ff0',alpine:'#0098dc',haas:'#8e9195',audi:'#8a0a1c',williams:'#0b3a9e','aston-martin':'#1b7a5a',cadillac:'#3b3f42',
 rb:'#6c8ff0',alphatauri:'#3d5a80','toro-rosso':'#6c8ff0','racing-point':'#e070a8','force-india':'#e070a8','kick-sauber':'#2fa84f',sauber:'#8a0a1c','alfa-romeo':'#8a0a1c',renault:'#e3b800',
 lotus:'#b8962e',brabham:'#0e7c52',cooper:'#1d5c3a',tyrrell:'#3569e0',benetton:'#3fae6a',maserati:'#a3243b',brm:'#5a6b3c',matra:'#2f86e6',brawn:'#a5bf00',vanwall:'#2e6b4f',ligier:'#3a8bd5',
 jordan:'#d9b400',march:'#d0452b',wolf:'#a8873a',honda:'#c2334d','lotus-f1':'#b8962e','bmw-sauber':'#3f6fb5',stewart:'#5f8f6e',hesketh:'#7d93b8',shadow:'#6b6f75',porsche:'#9aa0a6',eagle:'#3a63ad',penske:'#c23b3b','kurtis-kraft':'#b06a3b',watson:'#8c6bb1',epperly:'#4f9a94',kuzma:'#a39161'};
const BRIGHT={mercedes:'#00d7b6','red-bull':'#5b8cff',ferrari:'#ff4b55',mclaren:'#ff9a2e',williams:'#3c78ff'};
export const colour=t=>TEAM[t]||'#8e9195',SLOT=['#3d7dff','#e07a00','#ff4d8d','#00a5b5'];
const SECTIONS=25;
export const time=ms=>{if(ms==null)return'–';const s=(ms%60000/1000).toFixed(3);return ms<60000?s:Math.floor(ms/60000)+':'+s.padStart(6,'0')};
export const sign=(v,d,u='')=>(v<0?'−':'+')+Math.abs(v).toFixed(d)+u;
export const ord=n=>n+(n%100>10&&n%100<14?'th':['th','st','nd','rd'][n%10]||'th');
export const path=p=>p.map((q,i)=>(i?'L':'M')+q[0].toFixed(1)+' '+q[1].toFixed(1)).join('');
export const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
export const press=(box,v)=>{for(const b of box.children)b.setAttribute('aria-pressed',b.dataset.v==v)};
export const day=d=>new Date(d+'T12:00').toLocaleDateString('en-GB',{day:'numeric',month:'long'});
export const glide=e=>e.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
/* A season's circuits as {path, team}, each in the colour of the team that won there, lightened for the black background. */
const light=t=>BRIGHT[t]||(TEAM[t]?`color-mix(in oklab,${TEAM[t]} 80%,#fff)`:'#f5f5f7');
export function banner(races){
 $('tracks').innerHTML=races.filter(r=>r.path).map(r=>`<svg viewBox="20 20 460 460" style="--c:${light(r.team)}"><path d="${r.path}"/></svg>`).join('')}

/* Pointer and arrow-key scrubbing shared by the lap and speed charts. */
export function scrub(el,get,set){
 el.addEventListener('pointermove',e=>set(e.clientX-el.getBoundingClientRect().left));el.addEventListener('pointerdown',e=>set(e.clientX-el.getBoundingClientRect().left));
 return e=>{const k={ArrowLeft:-1,ArrowDown:-1,ArrowRight:1,ArrowUp:1}[e.key];if(k){e.preventDefault();get(k)}}}

/* Laps from the server are [lap, ms, tyre, trace index, 1 if deleted]; speeds and time steps for all of them share one block. */
export function decode(d){const b=atob(d.trace),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);d.raw=new Uint16Array(u.buffer);delete d.trace;return d}
export function trace(raw,n,l){const o=l[3]*n*2;let t=0;return{v:raw.subarray(o,o+n),t:Array.from(raw.subarray(o+n,o+2*n),k=>t+=k),ms:l[1]}}
/* A driver's quickest lap that counted, or the quickest of all if none did. */
export function fastest(laps){const kept=laps.filter(l=>!l[4]);return(kept.length?kept:laps).reduce((a,b)=>b[1]<a[1]?b:a)}
/* `best` is the driver's official best, which may be a lap left out for bad telemetry. */
export const lapNote=(l,laps,best)=>l[4]?' · Deleted':l==fastest(laps)?l[1]<=(best??Infinity)?' · Fastest':' · Fastest available':'';
export const cap=t=>t?` · ${t[0]+t.slice(1).toLowerCase()}`:'';
/* Share of the lap covered after ms, read from a trace's running clock. */
export function reach(c,ms){if(ms<=0)return 0;const n=c.length-1;if(ms>=c[n])return 1;let a=0,b=n;while(b-a>1){const m=a+b>>1;c[m]<=ms?a=m:b=m}return(a+(ms-c[a])/(c[b]-c[a]||1))/n}

/* Speed, gap and track map for up to four laps at one track. show() takes the track {n, xy, rot, length} and laps {v, t, ms, c: colour slot, who, label, tag}.
   Track views: quickest by section, the laps started together, and the whole race where the page passes `race` {note, end, cars, moment}. */
export function comparison(race){
 let D=null,T=[],pos=[],at=60,view='best',playing=0,near=[];
 const now={laps:0,race:0},rate={laps:5,race:20};
 const NOTE={best:`The track is coloured by the quickest lap in each of ${SECTIONS} sections.`,laps:'The chosen laps start at the same moment, so you can see who pulls ahead and where.',race:race?.note};
 const end=()=>view=='race'?race.end():Math.max(...T.map(t=>t.ms)),sx=()=>{const W=$('speed').clientWidth;return i=>30+i/(D.n-1)*(W-30)};
 function redraw(){speed();map();view!='laps'&&cursor(at)}
 function spot(f){const x=(f<0?f+1:Math.min(f,1))*(D.n-1),i=Math.min(Math.floor(x),D.n-2),k=x-i,[a,b]=[pos[i],pos[i+1]];return[a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k]}
 function place(id,f){const g=$('car-'+id);if(f==null)return g.setAttribute('visibility','hidden');
  const[x,y]=spot(f),W=$('map').clientWidth/2,H=$('map').clientHeight/2,l=Math.hypot(x-W,y-H)||1,t=g.lastChild;g.setAttribute('visibility','visible');g.setAttribute('transform',`translate(${x} ${y})`);
  /* labels step away from the track when cars run together */
  if(view=='race'){const k=Math.min(3,near.filter(p=>Math.hypot(p[0]-x,p[1]-y)<26).length);t.setAttribute('x',clamp((x-W)/l*(27+k*26),12-x,W*2-12-x));t.setAttribute('y',(y-H)/l*(18+k*15)+4);near.push([x,y])}
  else{const left=clamp(x,30,W*2-30);let up=y<H?y-14:y+24;while(near.some(p=>Math.abs(p[0]-left)<70&&Math.abs(p[1]-up)<15))up+=y<H?-1:1;near.push([left,up]);t.setAttribute('x',left-x);t.setAttribute('y',up-y)}}
 function moment(){
  near=[];const t=now[view];$('clock').value=t;
  if(view=='race')race.moment(t,place);
  else{const f=T.map(c=>reach(c.t,t));f.forEach((v,i)=>place(i,v));cursor(Math.round(f[0]*(D.n-1)),true);
   $('now').textContent=(t/1000).toFixed(1)+' s';
   $('live').innerHTML=`<div class="sub"><span></span><span>After ${(t/1000).toFixed(1)} s</span><span>Speed</span><span>Distance</span></div>`+T.map((c,j)=>`<div style="--c:${SLOT[c.c]}"><i></i><span>${c.label}</span><span>${f[j]>=1?'Finished':c.v[Math.round(f[j]*(D.n-1))]+' km/h'}</span><span>${j?sign(Math.round((f[j]-f[0])*D.length),0,' m'):'–'}</span></div>`).join('')}
  $('clock').setAttribute('aria-valuetext',$('now').textContent)}
 function stop(){cancelAnimationFrame(playing);playing=0;$('go').innerHTML='<svg viewBox="0 0 16 16"><path d="M3 1l12 7-12 7z"/></svg>';$('go').setAttribute('aria-label','Play')}
 function start(){
  const last=end();if(now[view]>=last)now[view]=0;let was=performance.now();
  $('go').innerHTML='<svg viewBox="0 0 16 16"><path d="M2 1h4v14H2zM10 1h4v14h-4z"/></svg>';$('go').setAttribute('aria-label','Pause');
  const step=t=>{now[view]=Math.min(last,now[view]+Math.max(0,t-was)*rate[view]);was=t;moment();now[view]<last?playing=requestAnimationFrame(step):stop()};playing=requestAnimationFrame(step)}
 $('go').onclick=()=>playing?stop():start();$('rate').onchange=e=>rate[view]=+e.target.value;
 $('clock').oninput=e=>{now[view]=+e.target.value;moment()};
 $('views').onclick=e=>{const v=e.target.dataset.v;if(!v||v==view)return;stop();view=v;map();v!='laps'&&cursor(at)};
 function speed(){
  const s=$('speed'),W=s.clientWidth,H=300,x=sx(),hi=Math.max(...T.flatMap(t=>[...t.v])),lo=Math.min(...T.flatMap(t=>[...t.v])),y=v=>H-26-(v-lo)/(hi-lo)*(H-44);let o='';
  for(let v=Math.ceil(lo/50)*50;v<=hi;v+=50)o+=`<line x1="30" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="#2c2c2e"/><text x="24" y="${y(v)+4}" text-anchor="end" fill="#a1a1a6">${v}</text>`;
  o+=`<text x="30" y="${H-4}" fill="#a1a1a6">Start line, speed in km/h</text><text x="${W}" y="${H-4}" text-anchor="end" fill="#a1a1a6">${(D.length/1000).toFixed(1)} km</text>`;
  for(const t of [...T].reverse())o+=`<path d="${path([...t.v].map((v,k)=>[x(k),y(v)]))}" fill="none" stroke="${SLOT[t.c]}" stroke-width="2" stroke-linejoin="round"/>`;
  s.innerHTML=o+`<line class="cur" y1="4" y2="${H-22}" stroke="#f5f5f7"/>`;
  const h=150,g=T.map(t=>t.t.map((v,k)=>v-T[0].t[k])),a=Math.min(0,...g.flat()),b=Math.max(0,...g.flat()),pad=Math.max(60,(b-a)*.08),z=v=>12+(v-a+pad)/(b-a+2*pad)*(h-24);
  const st=[.1,.2,.5,1,2,5,10,20,50,100].find(q=>(b-a)/1000/q<=4)||200;let p='';
  for(let v=Math.ceil((a-pad)/1000/st);v*st*1000<=b+pad;v++)p+=`<line x1="30" x2="${W}" y1="${z(v*st*1000)}" y2="${z(v*st*1000)}" stroke="${v?'#2c2c2e':'#636366'}"/><text x="24" y="${z(v*st*1000)+4}" text-anchor="end" fill="#a1a1a6">${v>0?'+':v<0?'−':''}${+Math.abs(v*st).toFixed(1)}</text>`;
  g.forEach((q,i)=>p+=`<path d="${path(q.map((v,k)=>[x(k),z(v)]))}" fill="none" stroke="${SLOT[T[i].c]}" stroke-width="2" stroke-linejoin="round"/>`);
  $('delta').innerHTML=p+`<line class="cur" y1="4" y2="${h-4}" stroke="#f5f5f7"/>`;
  $('dh').innerHTML=`Gap to ${T[0].who} <span class="sub" style="font-size:14px;font-weight:400">seconds, lower is slower</span>`}
 function map(){
  press($('views'),view);$('vn').textContent=NOTE[view];$('play').hidden=view=='best';if(race)$('field').hidden=view!='race';$('live').hidden=view=='race';$('rate').value=rate[view]??5;
  const s=$('map'),W=s.clientWidth,H=s.clientHeight,a=D.rot*Math.PI/180,q=D.xy.map(([x,y])=>[x*Math.cos(a)-y*Math.sin(a),-(x*Math.sin(a)+y*Math.cos(a))]);
  const X=q.map(p=>p[0]),Y=q.map(p=>p[1]),x0=Math.min(...X),y0=Math.min(...Y),w=Math.max(...X)-x0,h=Math.max(...Y)-y0,k=Math.min((W-30)/w,(H-30)/h);
  pos=q.map(([x,y])=>[(W-w*k)/2+(x-x0)*k,(H-h*k)/2+(y-y0)*k]);const n=D.n-1;T.forEach(t=>t.won=0);let o=`<path d="${path(pos)}Z" fill="none" stroke="#3a3a3c" stroke-width="12" stroke-linejoin="round"/>`;
  s.setAttribute('aria-label',view=='best'?`Track map, coloured by the quickest lap in each of ${SECTIONS} sections`:'Track map with the position of each car');
  for(let j=0;j<SECTIONS;j++){const f=Math.round(j*n/SECTIONS),l=Math.round((j+1)*n/SECTIONS),d=T.map(t=>t.t[l]-t.t[f]),i=d.indexOf(Math.min(...d));T[i].won++;
   if(view=='best')o+=`<path d="${path(pos.slice(f,l+1))}" fill="none" stroke="${SLOT[T[i].c]}" stroke-width="7" stroke-linejoin="round"/>`}
  if(view=='best'){s.innerHTML=o+`<circle id="car" r="8" fill="#fff" stroke="#000" stroke-width="3"/>`;return}
  o+=`<circle cx="${pos[0][0]}" cy="${pos[0][1]}" r="4" fill="#000" stroke="#a1a1a6" stroke-width="2"/>`;
  /* compared cars are drawn last, on top */
  const cars=view=='race'?race.cars():T.map((t,i)=>({id:i,tag:t.tag,c:SLOT[t.c]}));
  s.innerHTML=o+cars.sort((a,b)=>!!a.c-!!b.c).map(c=>`<g id="car-${c.id}" class="${c.c?'mine':''}"><circle r="${c.c?8:5}" fill="${c.c||'#d1d1d6'}" stroke="#000" stroke-width="2"/><text class="tag">${c.tag}</text></g>`).join('');
  $('clock').max=end();now[view]=Math.min(now[view],end());$('clock').setAttribute('aria-label',view=='race'?'Race time':'Lap time');moment()}
 function cursor(i,moving){
  at=clamp(i,0,D.n-1);const X=sx()(at);document.querySelectorAll('.cur').forEach(c=>{c.setAttribute('x1',X);c.setAttribute('x2',X)});
  const km=(at/(D.n-1)*D.length/1000).toFixed(2);
  if(view=='best'){$('car').setAttribute('cx',pos[at][0]);$('car').setAttribute('cy',pos[at][1])}
  else if(view=='laps'&&!moving){now.laps=T[0].t[at];return moment()}
  if(!moving)$('live').innerHTML=`<div class="sub"><span></span><span>At ${km} km</span><span>Speed</span><span>Gap</span></div>`+T.map((t,j)=>`<div style="--c:${SLOT[t.c]}"><i></i><span>${t.label}<br><span class="note">quickest in ${t.won} of ${SECTIONS}</span></span><span>${t.v[at]} km/h</span><span>${j?sign((t.t[at]-T[0].t[at])/1000,2,' s'):'–'}</span></div>`).join('');
  const s=$('speed');s.setAttribute('aria-valuemin',0);s.setAttribute('aria-valuemax',D.n-1);s.setAttribute('aria-valuenow',at);s.setAttribute('aria-valuetext',`${km} km: ${T.map(t=>`${t.who} ${t.v[at]} km/h`).join(', ')}`)}
 const toPoint=X=>{const W=$('speed').clientWidth;D&&cursor(Math.round((X-30)/(W-30)*(D.n-1)))};
 $('speed').onkeydown=scrub($('speed'),k=>D&&cursor(at+k*3),toPoint);scrub($('delta'),()=>{},toPoint);
 return{stop,redraw(){D&&redraw()},reset(){now.laps=now.race=0;stop();D=null},show(track,laps){D=track;T=laps;stop();redraw()}}}
