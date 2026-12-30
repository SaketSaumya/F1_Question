import{$,load,colour,SLOT,time,sign,path,clamp,press,day,glide,banner,scrub,decode,trace,fastest,lapNote,cap,comparison}from'./shared.js';
const[H,LAYOUTS]=await Promise.all([load('/api/history'),load('/api/tracks')]).catch(e=>{$('title').textContent='No data to show';$('text').textContent=e.message;for(const x of document.querySelectorAll('main section:not(:first-child)'))x.hidden=true;throw e});
const plural=(n,w)=>`${n} ${w}${n==1?'':'s'}`;

/* Every season */
const champs=H.champions.map(([y,id,name,last,code,team,car])=>({y,id,name,last,code,team,car})),FIRST=champs[0].y,LAST=champs.at(-1).y;
const people=new Set(champs.map(c=>c.id)),shared=c=>champs.some(d=>d.last==c.last&&d.id!=c.id);
const label=c=>shared(c)?c.name[0]+'. '+c.last:c.last;
$('title').textContent=`${champs.length} seasons, ${people.size} champions`;
$('wall').innerHTML=champs.map(c=>`${c.y%10==0?`<span>${c.y}s</span>`:''}<button data-y="${c.y}" style="--c:${colour(c.team)}" title="${c.y}: ${c.name}, ${c.car}" aria-label="${c.y}, ${c.name}, ${c.car}"><small>${c.y}</small><b class="long">${label(c)}</b><b class="short">${c.code}</b></button>`).join('');
$('year').innerHTML=champs.map(c=>`<option value="${c.y}">${c.y}: ${c.last}</option>`).reverse().join('');
$('wall').onclick=e=>{const b=e.target.closest('button');if(b){go(+b.dataset.y);glide($('season'))}};
$('year').onchange=e=>go(+e.target.value);$('prev').onclick=()=>go(year-1);$('next').onclick=()=>go(year+1);

/* One season */
const YEARS=new Map();let year,Y=null,rnd=0,all=false;
function go(y){
 year=y;$('year').value=y;$('prev').disabled=y==FIRST;$('next').disabled=y==LAST;
 for(const b of $('wall').querySelectorAll('button'))b.setAttribute('aria-pressed',b.dataset.y==y);
 $('season').classList.add('busy');
 if(!YEARS.has(y))YEARS.set(y,load('/api/history/'+y));
 YEARS.get(y).then(d=>{if(year==y){Y=d;rnd=Y.races.length;season()}},e=>{YEARS.delete(y);if(year==y){$('st').textContent=`${y} couldn’t be loaded`;$('ss').textContent=e.message}})
  .finally(()=>{if(year==y)$('season').classList.remove('busy')})}
const full=id=>Y.names[id][0],last=id=>Y.names[id][1],car=t=>Y.teams[t],winners=r=>r.results.filter(d=>d[0]=='1');
function season(){
 banner(Y.races.map(r=>({path:r.path,team:winners(r)[0]?.[2]})));
 const [a,...rest]=Y.drivers,b=rest.find(d=>d.pos=='2'),n=Y.races.length,wins=Y.races.flatMap(r=>winners(r).filter(w=>w[1]==a.id)),won=wins.length,cars=[...new Set(wins.map(w=>car(w[2])))].join(' and ');
 const i=Y.races.findIndex(r=>r.decider),left=n-1-i,by=a.pts.at(-1)-b.pts.at(-1),maker=Y.makers[0]?.[0];
 $('st').textContent=by?`${last(a.id)} won the ${Y.year} title by ${plural(by,'point')}`:`${last(a.id)} won the ${Y.year} title`;
 $('ss').textContent=`${full(a.id)} won ${won} of the ${n} races for ${cars}, with ${full(b.id)} second. The title was settled in ${Y.races[i].gp}, ${left?`with ${plural(left,'race')} to go`:'the last race'}.${maker?` ${car(maker)} ${maker==a.team?'also won':'won'} the constructors’ title.`:''}`;
 const out=Y.drivers.find(d=>d.pos=='DSQ');
 $('gn').textContent=`Select a race to see the standings after it.${year<=1990?' Until 1990, only each driver’s best results counted.':''}${out?` ${full(out.id)} was excluded from the final standings.`:''}`;
 $('mtile').hidden=!maker;const top=Y.makers[0]?.[1];
 $('makers').innerHTML=Y.makers.filter(m=>m[1]>0).map(([t,p])=>`<div class="team"><span>${car(t)}</span><i style="--c:${colour(t)};--w:${p/top*100}%"></i><b>${p}</b></div>`).join('');
 race(rnd)}
function race(r){rnd=r;gap();stand();
 $('races').innerHTML=Y.races.map(r=>`<tr data-r="${r.r}" aria-selected="${r.r==rnd}"><td>${r.r}</td><td><button title="${r.gp}" ${r.r==rnd?'aria-current="true"':''}>${r.gp}</button></td><td>${winners(r).map(w=>`<i class="dot" style="--c:${colour(w[2])}" title="${car(w[2])}"></i>${last(w[1])}`).join(' / ')}</td></tr>`).join('');
 const R=Y.races[rnd-1],off=['DNS','DNQ','DNPQ','DNP','EX'],pole=R.results.find(d=>d[7]),quick=[...new Set(R.results.filter(d=>d[8]).map(d=>last(d[1])))];
 $('rt').textContent=`${R.gp} ${Y.year}`;
 $('rs').textContent=`${day(R.date)}, ${R.circuit}, ${plural(R.laps,'lap')}.${pole?` Pole: ${last(pole[1])}.`:''}${quick.length?` Fastest lap: ${quick.join(', ')}.`:''}`;
 $('result').innerHTML=R.results.filter(d=>!off.includes(d[0])).map(([p,d,t,g,time,why,share])=>`<tr><td>${p}</td><td title="${full(d)}"><i class="dot" style="--c:${colour(t)}"></i>${full(d)}</td><td title="${car(t)}">${car(t)}</td><td class="num">${g??'–'}</td><td class="num">${share?'Shared car':time||why||(/^\d/.test(p)?'–':p)}</td></tr>`).join('');
 const no=[...new Set(R.results.filter(d=>off.includes(d[0])).map(d=>last(d[1])))];
 $('here').hidden=!trackOf(Y.year,rnd);$('charts').hidden=Y.year<2018;$('charts').href=`/?year=${Y.year}&race=${rnd}`;
 $('rn').textContent=no.length?`Did not qualify or start: ${no.join(', ')}.`:''}
function order(){return rnd==Y.races.length?Y.drivers:[...Y.drivers].sort((a,b)=>b.pts[rnd-1]-a.pts[rnd-1])}
function stand(){$('sh').textContent=rnd==Y.races.length?'Final standings':`After ${Y.races[rnd-1].gp}`;
 $('more').hidden=Y.drivers.length<=10;$('more').textContent=all?'Show top ten':'Show all drivers';$('more').setAttribute('aria-expanded',all);
 $('stand').innerHTML=order().slice(0,all?99:10).map((d,i)=>`<li><span class="sub">${rnd==Y.races.length?d.pos.replace('DSQ','–'):i+1}</span><i class="dot" style="--c:${colour(d.team)}"></i><span>${full(d.id)}</span><b>${d.pts[rnd-1]}</b></li>`).join('')}
$('more').onclick=()=>{all=!all;stand()};
$('races').onclick=e=>{const r=e.target.closest('tr'),key=e.detail==0;if(!r)return;race(+r.dataset.r);if(key)$('races').children[rnd-1].querySelector('button').focus();
 if(innerWidth<=1000)$('rtile').scrollIntoView({block:'start'})};
$('gap').onclick=e=>{const b=$('gap').getBoundingClientRect(),n=Y.races.length;race(clamp(Math.floor((e.clientX-b.left)/(b.width-90)*n)+1,1,n))};
/* The champion and runner-up carry the story; the next four stay grey. */
function gap(){
 const s=$('gap'),W=s.clientWidth,H=s.clientHeight,w=W-90,n=Y.races.length,step=w/n,x=i=>step*(i+.5),lead=Y.races.map((_,i)=>Math.max(...Y.drivers.map(d=>d.pts[i])));
 const champ=Y.drivers[0],six=[...Y.drivers].sort((a,b)=>b.pts.at(-1)-a.pts.at(-1)).slice(0,6),top=Math.max(1,...six.flatMap(d=>d.pts.map((v,i)=>lead[i]-v))),y=g=>12+g/top*(H-24);
 const unit=[1,2,5,10,20,50,100,200].find(u=>top/u<=5);let o=`<rect x="${x(rnd-1)-step/2}" y="0" width="${step}" height="${H}" rx="6" fill="#0071e3" fill-opacity=".1"/>`;
 for(let g=0;g<=top;g+=unit)o+=`<line x1="0" x2="${w}" y1="${y(g)}" y2="${y(g)}" stroke="#e3e3e8"/><text x="0" y="${y(g)-5}" fill="#6e6e73">${g||'Leader'}</text>`;
 const ends=six.map(d=>({d,y:y(lead[n-1]-d.pts[n-1])})).sort((a,b)=>a.y-b.y);ends.forEach((e,i)=>{e.t=i?Math.max(e.y,ends[i-1].t+17):e.y});
 const over=Math.max(0,ends.at(-1).t-H+4);for(let i=ends.length-1,max=H-4;over&&i>=0;i--){ends[i].t=Math.min(ends[i].t,max);max=ends[i].t-17}
 const rival=Y.drivers.find(d=>d.pos=='2'),ink=d=>d==champ?colour(d.team):d==rival?'#1d1d1f':'#c7c7cc';
 for(const {d,y:v,t} of [...ends].sort((a,b)=>(a.d==champ)-(b.d==champ)||(a.d==rival)-(b.d==rival))){const p=d.pts.map((q,i)=>[x(i),y(lead[i]-q)]),on=d==champ||d==rival;
  o+=`<path d="${path(p)}" fill="none" stroke="${ink(d)}" stroke-width="${on?3:1.75}" stroke-linejoin="round"/><circle cx="${p[rnd-1][0]}" cy="${p[rnd-1][1]}" r="${on?4.5:3.5}" fill="${ink(d)}" stroke="#fff" stroke-width="2"/><path d="M${x(n-1)+5} ${v}L${w+6} ${t}" stroke="#c7c7cc" fill="none"/><text x="${w+10}" y="${t+4}" fill="${on?'#1d1d1f':'#6e6e73'}" ${on?'style="font-weight:700"':''}>${last(d.id)}</text>`}
 s.innerHTML=o}

/* Same track, different years */
const trackOf=(y,r)=>LAYOUTS.find(t=>t.races.some(q=>q[0]==y&&q[1]==r)),key=r=>r.y+'-'+r.r;
const SESSION={Q:['Qualifying','Q'],R:['Race','race'],SQ:['Sprint quali','sprint Q'],S:['Sprint','sprint']};
const chart=comparison(),PLACES=new Map(),WEEKENDS=new Map();
let D=null,picks=[],wanted;
/* Fetched once each; a failed fetch is forgotten so it can be tried again. */
const once=(map,url)=>{if(!map.has(url))map.set(url,load(url).then(d=>d.trace?decode(d):d).catch(e=>{map.delete(url);throw e}));return map.get(url)};
const raceOf=k=>D.races.find(r=>key(r)==k),raceName=r=>r.y+(D.races.some(o=>o!=r&&o.y==r.y)?' '+r.gp:'');
const quickest=v=>Object.keys(v).sort((a,b)=>fastest(v[a])[1]-fastest(v[b])[1]);
/* Laps for one card, keeping the session and driver where that weekend has them. */
async function choose(k,s,d,c,taken=[]){
 const[y,r]=k.split('-'),W=await once(WEEKENDS,`/api/tracks/${D.id}/${y}/${r}`);if(!W.laps[s])s=Object.keys(SESSION).find(s=>W.laps[s]);
 if(!s)throw Error(`${raceName(raceOf(k))} has no reliable laps.`);
 const v=W.laps[s],all=quickest(v);if(!v[d])d=all.find(d=>!taken.includes(k+s+d))??all[0];return{k,W,s,d,c,lap:fastest(v[d])[0]}}
/* Show the result of `work`, unless a newer choice was made while it loaded. */
async function change(work,focus){
 const mine=wanted={};for(const i of['lapslots','cmp']){$(i).classList.add('busy');$(i).inert=true}$('lapsay').textContent='Loading laps…';
 try{const p=await work();if(wanted!=mine)return;picks=p;$('lapsay').textContent='';$('lapslots').inert=false;lapsNow();if(focus){const el=focus();el&&el.focus()}}
 catch(e){if(wanted!=mine)return;$('lapsay').textContent=e.message;picks.length?lapCards():$('lapslots').innerHTML=''}
 finally{if(wanted==mine)for(const i of['lapslots','cmp']){$(i).classList.remove('busy');$(i).inert=false}}}
function track(id,first){$('track').value=id;chart.stop();
 return change(async()=>{const page=await once(PLACES,'/api/tracks/'+id);if($('track').value!=id)return picks;
  D={...page,id};const all=D.races.map(key),a=all.includes(first)?first:all[0],b=a==all.at(-1)?all[0]:all.at(-1);chart.reset();picks=[];
  return Promise.all([choose(a,'Q','',0),choose(b,'Q','',1)])})}
$('track').innerHTML=LAYOUTS.sort((a,b)=>a.name.localeCompare(b.name)).map(t=>`<option value="${t.id}">${t.name}, ${t.races.at(-1)[0]}–${t.races[0][0]}</option>`).join('');
$('track').onchange=e=>track(e.target.value);
$('here').onclick=()=>{track(trackOf(Y.year,rnd).id,Y.year+'-'+rnd);glide($('years'))};
const mine=p=>p.W.laps[p.s][p.d],lapOf=p=>mine(p).find(l=>l[0]==p.lap),surname=p=>D.names[p.d][1];
function lapCards(){const ref=lapOf(picks[0])[1];
 $('lapslots').innerHTML=picks.map((p,i)=>{const r=raceOf(p.k),l=lapOf(p),v=p.W.laps[p.s],S=Object.keys(SESSION).filter(s=>s=='Q'||s=='R'||p.W.laps[s]);return`<div class="slot" role="group" aria-label="Lap ${i+1}" data-i="${i}" style="--c:${SLOT[p.c]}">
  <div class="row"><select data-k="k" aria-label="Season">${D.races.map(q=>`<option value="${key(q)}" ${q==r?'selected':''}>${raceName(q)}</option>`).join('')}</select>${picks.length>1?`<button class="x" aria-label="Remove ${surname(p)} ${raceName(r)}">×</button>`:''}</div>
  <div class="seg">${S.map(s=>`<button data-s="${s}" aria-pressed="${p.s==s}" ${p.W.laps[s]?'':'disabled title="No reliable telemetry for this session"'}>${SESSION[s][0]}</button>`).join('')}</div>
  <select data-k="d" aria-label="Driver, quickest first">${quickest(v).map(d=>`<option value="${d}" ${d==p.d?'selected':''}>${D.names[d][0]}</option>`).join('')}</select>
  <select data-k="lap" aria-label="Lap">${mine(p).map(q=>`<option value="${q[0]}" ${q==l?'selected':''}>Lap ${q[0]} · ${time(q[1])}${lapNote(q,mine(p),p.W.best[p.s]?.[p.d])}${cap(q[2])}</option>`).join('')}</select>
  <div class="time">${time(l[1])}<small>${i?sign((l[1]-ref)/1000,3):'Reference'}</small></div></div>`}).join('')+(picks.length<4?'<button class="add" id="addlap">+ Add a lap</button>':'')}
function lapsNow(){lapCards();
 chart.show(D,picks.map(p=>{const y=raceName(raceOf(p.k)),twin=picks.some(o=>o!=p&&o.k==p.k&&o.d==p.d);return{...trace(p.W.raw,D.n,lapOf(p)),c:p.c,who:`${surname(p)} ${y}`,label:`${surname(p)} ${y} ${SESSION[p.s][1]} lap ${p.lap}`,tag:`${p.d} ${raceOf(p.k).y}${twin?` ${p.s}${p.lap}`:''}`}}))}
const swap=(i,p)=>picks.map((o,j)=>j==i?p:o),inCard=(i,sel)=>()=>$('lapslots').children[i].querySelector(sel);
$('lapslots').onchange=e=>{const i=+e.target.closest('.slot').dataset.i,p=picks[i],k=e.target.dataset.k,v=e.target.value;
 change(async()=>swap(i,k=='lap'?{...p,lap:+v}:await choose(k=='k'?v:p.k,p.s,k=='d'?v:p.d,p.c)),inCard(i,`[data-k=${k}]`))};
$('lapslots').onclick=e=>{const b=e.target.closest('button');if(!b)return;
 if(b.id=='addlap'){const r=D.races.find(r=>!picks.some(p=>p.k==key(r)))??D.races[0],c=[0,1,2,3].find(c=>!picks.some(p=>p.c==c)),n=picks.length;
  return change(async()=>[...picks,await choose(key(r),picks.at(-1).s,'',c,picks.map(p=>p.k+p.s+p.d))],inCard(n,'select'))}
 const i=+b.closest('.slot').dataset.i,p=picks[i];
 if(b.dataset.s)change(async()=>swap(i,await choose(p.k,b.dataset.s,p.d,p.c)),inCard(i,`[data-s=${b.dataset.s}]`));
 else change(async()=>picks.filter((_,j)=>j!=i),()=>$('addlap'))};

/* Records */
const BIT={wins:v=>v&1,podiums:v=>v>>1&1,poles:v=>v>>2},LEAST=30;
for(const d of H.drivers){d.run=[...d.run].map(c=>parseInt(c,16));d.starts=d.run.length;for(const k in BIT)d[k]=d.run.reduce((t,v)=>t+BIT[k](v),0)}
let who='drivers',what='wins',how='total';
for(const [id,set] of Object.entries({who:v=>who=v,what:v=>what=v,how:v=>how=v}))$(id).onclick=e=>{const v=e.target.dataset.v;if(v){set(v);records()}};
function records(){press($('who'),who);press($('what'),what);press($('how'),how);
 const share=how=='share'&&what in BIT;$('how').hidden=!(what in BIT);
 const list=H[who].filter(d=>d[what]&&(!share||d.starts>=LEAST)).map(d=>({d,v:share?d[what]/d.starts*100:d[what]})).sort((a,b)=>b.v-a.v||a.d.starts-b.d.starts).slice(0,10);
 $('bn').textContent=share?`Percentage of races started, for ${who} with at least ${LEAST} starts. It allows for seasons that were much shorter in the past.`:what=='titles'&&who=='teams'?'Constructors’ championships, awarded since 1958.':who=='teams'&&what=='podiums'?'Races with at least one car on the podium.':'';
 $('bars').innerHTML=list.map(({d,v})=>`<div class="bar"><span class="sub">${1+list.filter(o=>o.v>v).length}</span><span>${d.name}<small>${d.first==d.last?d.first:d.first+'–'+(d.last==LAST?'':d.last)}</small></span><i style="--w:${v/list[0].v*100}%"></i><b>${share?v.toFixed(1)+'%':v}</b></div>`).join('')}

/* Careers */
const find=n=>H.drivers.find(d=>d.name.toLowerCase()==n.trim().toLowerCase()),start=['Lewis Hamilton','Michael Schumacher','Max Verstappen','Ayrton Senna'];
$('names').innerHTML=H.drivers.map(d=>`<option value="${d.name}">`).join('');
let slots=start.map((n,c)=>({d:find(n),c})),metric='wins',at=Infinity;
const sum=(d,n)=>{let t=0;for(let i=0;i<Math.min(n,d.starts);i++)t+=BIT[metric](d.run[i]);return t};
$('metric').onclick=e=>{const v=e.target.dataset.v;if(v){metric=v;cards()}};
$('careers').onchange=e=>{const s=slots[e.target.dataset.i],d=find(e.target.value);if(d&&!slots.some(o=>o!=s&&o.d==d))s.d=d;at=Infinity;cards()};
$('careers').onclick=e=>{const b=e.target.closest('button');if(!b)return;
 if(b.id=='add'){slots.push({d:[...H.drivers].sort((a,b)=>b.wins-a.wins).find(d=>!slots.some(s=>s.d==d)),c:[0,1,2,3].find(c=>!slots.some(s=>s.c==c))})}else slots.splice(b.dataset.x,1);at=Infinity;cards()};
$('careers').addEventListener('focusin',e=>e.target.matches('input')&&e.target.select());
function cards(){press($('metric'),metric);
 $('careers').innerHTML=slots.map(({d,c},i)=>`<div class="slot" style="--c:${SLOT[c]}"><div class="row"><input list="names" value="${d.name}" data-i="${i}" aria-label="Driver ${i+1}, type a name">${slots.length>1?`<button class="x" data-x="${i}" aria-label="Remove ${d.name}">×</button>`:''}</div><div class="time">${d[metric]}<small>${metric=='poles'?plural(d[metric],'pole').split(' ')[1]:d[metric]==1?metric.slice(0,-1):metric}</small></div><div class="note">${plural(d.starts,'start')}, ${d.first}–${d.last==LAST?'':d.last}${d.titles?`<br>${plural(d.titles,'title')}`:''}</div></div>`).join('')+(slots.length<4?'<button class="add" id="add">+ Add a driver</button>':'');
 career()}
let grid;
function career(){
 const s=$('career'),W=s.clientWidth,H=s.clientHeight,n=Math.max(...slots.map(s=>s.d.starts)),top=Math.max(1,...slots.map(s=>s.d[metric])),w=W-96,x=i=>28+i/n*(w-28),y=v=>H-26-v/top*(H-44);
 const unit=[1,2,5,10,20,50,100].find(u=>top/u<=5),wide=[5,10,20,50,100].find(u=>n/u<=(W<500?4:9));at=Math.min(at,n);let o='';grid={n,w,x};
 for(let v=0;v<=top;v+=unit)o+=`<line x1="28" x2="${w}" y1="${y(v)}" y2="${y(v)}" stroke="#333336"/><text x="20" y="${y(v)+4}" text-anchor="end" fill="#a1a1a6">${v}</text>`;
 for(let v=wide;v<=n;v+=wide)o+=`<text x="${x(v)}" y="${H-4}" text-anchor="middle" fill="#a1a1a6">${v}${v==wide?' starts':''}</text>`;
 const ends=slots.map(({d,c})=>({d,c,x:x(d.starts),y:y(d[metric])})).sort((a,b)=>a.y-b.y);ends.forEach((e,i)=>{e.t=e.y;for(const p of ends.slice(0,i))if(Math.abs(p.x-e.x)<110)e.t=Math.max(e.t,p.t+18)});
 for(const e of ends){let t=0;const p=[[x(0),y(0)]];e.d.run.forEach((c,i)=>{const hit=BIT[metric](c);t+=hit;if(hit||i==e.d.starts-1)p.push([x(i+(hit?0:1)),y(t-hit)],[x(i+1),y(t)])});
  o+=`<path d="${path(p)}" fill="none" stroke="${SLOT[e.c]}" stroke-width="2.5" stroke-linejoin="round"/><circle cx="${e.x}" cy="${e.y}" r="4.5" fill="${SLOT[e.c]}" stroke="#000" stroke-width="2"/><text x="${e.x+9}" y="${e.t+4}" fill="#f5f5f7" stroke="#000" stroke-width="4" paint-order="stroke">${e.d.short}</text>`}
 s.innerHTML=o+`<line id="cur" y1="4" y2="${H-26}" stroke="#f5f5f7"/>`;cursor(at)}
function cursor(i){at=clamp(Math.round(i),1,grid.n);const l=$('cur');l.setAttribute('x1',grid.x(at));l.setAttribute('x2',grid.x(at));l.style.opacity=at==grid.n?0:1;
 const s=$('career');s.setAttribute('aria-valuemin',1);s.setAttribute('aria-valuemax',grid.n);s.setAttribute('aria-valuenow',at);s.setAttribute('aria-valuetext',`After ${plural(at,'start')}: ${slots.map(s=>`${s.d.name} ${sum(s.d,at)}`).join(', ')}`);
 $('tally').innerHTML=`<div class="sub"><span></span><span>After ${plural(at,'start')}</span><span>${metric[0].toUpperCase()+metric.slice(1)}</span><span>Share</span></div>`+slots.map(({d,c})=>{const v=sum(d,at),n=Math.min(at,d.starts);return`<div style="--c:${SLOT[c]}"><i></i><span>${d.name}${d.starts<at?` <span class="sub">(${d.starts} starts)</span>`:''}</span><span>${v}</span><span>${(v/n*100).toFixed(0)}%</span></div>`}).join('')}
$('career').onkeydown=scrub($('career'),k=>cursor(at+k),X=>cursor((X-28)/(grid.w-28)*grid.n));
let width=innerWidth;addEventListener('resize',()=>{if(innerWidth==width)return;width=innerWidth;Y&&gap();career();chart.redraw()});
records();cards();track((LAYOUTS.find(t=>t.id=='monza-7')??LAYOUTS[0]).id);const asked=+new URLSearchParams(location.search).get('year');go(champs.some(c=>c.y==asked)?asked:LAST);if(year==asked)YEARS.get(asked).then(()=>$('season').scrollIntoView(),()=>{});
