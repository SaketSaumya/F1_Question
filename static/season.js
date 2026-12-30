import{$,load,colour,SLOT,time,sign,ord,path,clamp,day,banner,scrub,decode,trace as traced,fastest,lapNote,cap,reach,comparison}from'./shared.js';
/* The latest season, or with ?year=2021&race=10 a past one opened from the History page. */
const asked=new URLSearchParams(location.search);
const S=await load('/api/season'+(asked.has('year')?'?year='+encodeURIComponent(asked.get('year')):'')).catch(e=>{$('title').textContent='No data to show';$('text').textContent=e.message;for(const x of document.querySelectorAll('.season,#weekend,#compare,#cons'))x.hidden=true;throw e});
const END=S.races.length;
const by=Object.fromEntries(S.drivers.map(d=>[d.id,d])),name=d=>d.first+' '+d.last;
const second=new Set(S.drivers.filter((d,i)=>S.drivers.findIndex(e=>e.team==d.team)<i).map(d=>d.id));
let rnd=END,all=false,R=null,E=null,lap=0,lit=new Set(),slots=[];

/* Season */
const order=r=>[...S.drivers].sort((a,b)=>b.pts[r-1]-a.pts[r-1]);
const fin=order(END),six=fin.slice(0,6);
document.title=`F1 Question: ${S.year} season`;$('title').textContent=S.title;$('text').textContent=S.text;banner(S.races);
if(S.past)for(const a of document.querySelectorAll('nav a[href]'))a.toggleAttribute('aria-current',false),a.href.endsWith('history.html')&&a.setAttribute('aria-current','true');
$('strip').style.setProperty('--races',END);
$('race').innerHTML=S.races.map(r=>`<option value="${r.r}">${r.r}. ${r.gp}${r.sprint?' (sprint)':''}</option>`).join('');
$('strip').innerHTML=S.races.map(r=>`<button data-r="${r.r}" title="${r.gp}: ${r.win} won${r.sprint?', sprint weekend':''}" aria-label="${r.gp}, won by ${by[r.win].last}" style="--c:${colour(r.team)}"><i></i>${r.win}</button>`).join('');
function gap(){
 const s=$('gap'),W=s.clientWidth,H=s.clientHeight,w=W-84,step=w/END,x=i=>step*(i+.5),lead=S.races.map((_,i)=>Math.max(...S.drivers.map(d=>d.pts[i])));
 const top=Math.max(1,...six.flatMap(d=>d.pts.map((v,i)=>lead[i]-v))),y=g=>12+g/top*(H-24);let o='';
 o+=`<rect x="${x(rnd-1)-step/2}" y="0" width="${step}" height="${H}" rx="6" fill="#0071e3" fill-opacity=".1"/>`;
 for(let g=0;g<=top;g+=50)o+=`<line x1="0" x2="${w}" y1="${y(g)}" y2="${y(g)}" stroke="#e3e3e8"/><text x="0" y="${y(g)-5}" fill="#6e6e73">${g?g:'Leader'}</text>`;
 const ends=six.map(d=>({d,y:y(lead[END-1]-d.pts[END-1])})).sort((a,b)=>a.y-b.y);ends.forEach((e,i)=>{e.t=i?Math.max(e.y,ends[i-1].t+18):e.y});
 for(const {d,y:v,t} of ends){const p=d.pts.map((q,i)=>[x(i),y(lead[i]-q)]);
  o+=`<path d="${path(p)}" fill="none" stroke="${colour(d.team)}" stroke-width="2.5" stroke-linejoin="round" ${second.has(d.id)?'stroke-dasharray="6 4"':''}/><circle cx="${p[rnd-1][0]}" cy="${p[rnd-1][1]}" r="4.5" fill="${colour(d.team)}" stroke="#fff" stroke-width="2"/>`;
  o+=`<path d="M${x(END-1)+4} ${v}L${w+6} ${t}" stroke="#c7c7cc" fill="none"/><text x="${w+10}" y="${t+4}" fill="#1d1d1f">${d.last}</text>`}
 s.innerHTML=o}
function stand(){const o=order(rnd);
 $('sh').textContent=rnd==END?S.toGo?'Standings':'Final standings':`After ${S.races[rnd-1].gp}`;
 $('stand').innerHTML=(all?o:o.slice(0,10)).map((d,i)=>`<li><span class="sub">${i+1}</span><i class="dot" style="--c:${colour(d.team)}"></i><span>${name(d)}</span><b>${d.pts[rnd-1]}</b></li>`).join('')}
$('gap').onclick=e=>{const b=$('gap').getBoundingClientRect();go(clamp(Math.floor((e.clientX-b.left)/(b.width-84)*END)+1,1,END))};
$('strip').onclick=e=>{const b=e.target.closest('button');b&&go(+b.dataset.r)};
$('race').onchange=e=>go(+e.target.value);$('prev').onclick=()=>go(rnd-1);$('next').onclick=()=>go(rnd+1);
$('more').onclick=e=>{all=!all;e.target.textContent=all?'Show top ten':'Show all drivers';e.target.setAttribute('aria-expanded',all);stand()};

/* Race weekend */
const gpName=m=>m.gp+(S.past?' '+S.year:'');
const RACES=new Map();
function go(r){
 rnd=r;$('race').value=r;$('prev').disabled=r==1;$('next').disabled=r==END;
 for(const b of $('strip').children)b.setAttribute('aria-pressed',b.dataset.r==r);
 gap();stand();
 for(const i of['weekend','compare'])$(i).classList.add('busy');
 if(!RACES.has(r))RACES.set(r,load(`/api/races/${r}?year=${S.year}`).then(decode));
 RACES.get(r).then(d=>{if(rnd!=r)return;R=d;weekend()},e=>{RACES.delete(r);if(rnd!=r)return;chart.reset();R=null;show([]);$('rt').textContent=gpName(S.races[r-1]);$('rs').textContent=e.message})
  .finally(()=>{if(rnd==r)for(const i of['weekend','compare'])$(i).classList.remove('busy')})}
let shown='R';
$('event').onclick=e=>{const v=e.target.dataset.e;if(!v||v==shown)return;shown=v;weekend(true)};
/* Hide what this race has no data for. */
const PARTS=['event','lapt','nolaps','pair','tyret','compare'],show=on=>PARTS.forEach(i=>$(i).hidden=!on.includes(i));
function weekend(sameRace){
 const sprint=shown=='S'&&!!R.sprint;E=sprint?R.sprint:R;if(!R.sprint)shown='R';
 for(const b of $('event').children)b.setAttribute('aria-pressed',b.dataset.e==shown);
 for(const x of document.querySelectorAll('.sq'))x.hidden=!sprint;
 $('qt').textContent=sprint?'Sprint qualifying':'Qualifying';$('et').textContent=sprint?'Sprint result':'Race result';
 $('qt').parentElement.hidden=!E.quali.length; /* before 2023, Friday's qualifying set the sprint grid */
 $('views').lastElementChild.textContent=sprint?'Full sprint':'Full race';
 const m=S.races[rnd-1],w=E.result[0],p=E.quali[0],n=E.total;
 E.track=E.result.filter(d=>E.pos[d.id]?.length);E.cars=E.result.length;
 const drivable=usable().length>0;show(['pair',R.sprint&&'event',E.track.length?'lapt':'nolaps',E.stints.length&&'tyret',drivable&&'compare']);
 const pits=E.track.filter(d=>d.grid==null);
 for(const d of E.track)d.line=[d.grid??E.cars-pits.length+1+pits.indexOf(d),...E.pos[d.id].slice(0,n)];
 lap=n;lit=new Set(E.result.slice(0,3).map(d=>d.id));
 const W=by[w.id].last,from=w.grid==1?'pole':w.grid?ord(w.grid)+' on the grid':'the pit lane';
 const won=`won ${sprint?'the sprint ':''}from ${from}`,pole=p&&`${by[p.id].last} was quickest in ${sprint?'sprint qualifying':'qualifying'} with ${time(p.q.findLast(v=>v))}`;
 const story=!p?`${W} ${won}.`:p.id==w.id?`${pole} and ${won}.`:`${W} ${won}. ${pole}.`;
 $('rt').textContent=gpName(m);
 $('rs').textContent=`${day(E.date)}, ${m.circuit}, ${n} laps. ${story}`;
 const best=[0,1,2].map(i=>Math.min(...E.quali.map(d=>d.q[i]??1e9)));
 $('quali').innerHTML=E.quali.map(d=>`<tr><td>${d.pos}</td><td title="${name(by[d.id])}"><i class="dot" style="--c:${colour(d.team)}"></i><span class="long">${name(by[d.id])}</span><span class="short">${d.id}</span></td>${d.q.map((v,i)=>`<td class="num ${v?'':'none'}">${v==best[i]?`<b>${time(v)}</b>`:time(v)}</td>`).join('')}</tr>`).join('');
 $('res').innerHTML=E.result.map(d=>`<tr><td>${d.pos}</td><td title="${name(by[d.id])}"><i class="dot" style="--c:${colour(d.team)}"></i>${name(by[d.id])}</td><td class="num">${d.grid??(d.gridText=='PL'?'Pit':'–')}</td><td class="num">${(d.pos=='1'?d.time:d.gap)||d.out||(/^\d/.test(d.pos)?d.laps+' laps':d.pos)}${d.pen?`<br><span class="note">incl. ${d.pen} s penalty</span>`:''}</td></tr>`).join('');
 $('tyres').innerHTML=E.result.filter(d=>E.stints.some(s=>s[0]==d.id)).map(d=>`<div class="st"><span>${d.id}</span><div>${E.stints.filter(s=>s[0]==d.id).map(s=>`<s class="${s[3]}" title="${(s[3]||'unknown').toLowerCase()}, laps ${s[1]} to ${s[2]}" style="left:${(s[1]-1)/n*100}%;width:${(Math.min(s[2],n)-s[1]+1)/n*100}%">${(s[2]-s[1]+1)/n>.16?(s[3]||'?')[0]+(s[3]||'').slice(1).toLowerCase():''}</s>`).join('')}</div></div>`).join('');
 $('last').textContent=`Lap ${n}`;
 $('ci').textContent=`Choose up to four laps from ${m.gp}, from ${R.sprint?'any session of the weekend':'qualifying or the race'}. The first one is the reference for the gaps.`;
 chart.reset();clocks.clear();if(E.track.length)laps();if(drivable){sameRace||carry();compare()}}
const L=()=>{const W=$('lapc').clientWidth,H=560,n=E.total;return{W,H,n,x:i=>44+i/n*(W-88),y:p=>14+(p-1)*(H-44)/(E.cars-1)}};
function laps(){
 const {W,H,n,x,y}=L(),ends=[];let o='';
 for(const v of [0,...Array.from({length:Math.floor((n-4)/10)},(_,i)=>i*10+10),n])o+=`<line x1="${x(v)}" x2="${x(v)}" y1="4" y2="${H-24}" stroke="#ededf0"/><text x="${x(v)}" y="${H-4}" text-anchor="middle" fill="#6e6e73">${v||'Grid'}</text>`;
 for(const d of [...E.track].sort((a,b)=>lit.has(a.id)-lit.has(b.id))){const on=lit.has(d.id),p=d.line.map((v,i)=>v&&[x(i),y(v)]).filter(Boolean),e=p.at(-1),out=!/^\d/.test(d.pos);
  o+=`<path d="${path(p)}" fill="none" stroke="${on?colour(d.team):'#d2d2d7'}" stroke-width="${on?3:1.5}" stroke-linejoin="round" ${on&&second.has(d.id)?'stroke-dasharray="7 4"':''}/>`;
  const f=`fill="${on?'#1d1d1f':'#86868b'}" ${on?'style="font-weight:700"':''}`;
  o+=`<text x="${x(0)-10}" y="${p[0][1]+4}" text-anchor="end" ${f}>${d.id}</text>`;
  if(out)o+=`<circle cx="${e[0]}" cy="${e[1]}" r="3.5" fill="#fff" stroke="${on?colour(d.team):'#aeaeb2'}" stroke-width="2"/>`;
  else ends.push([e[1],f,d.id])}
 ends.sort((a,b)=>a[0]-b[0]).forEach((e,i)=>{if(i)e[0]=Math.max(e[0],ends[i-1][0]+15);o+=`<text x="${x(n)+10}" y="${e[0]+4}" ${e[1]}>${e[2]}</text>`});
 o+=`<line id="lapx" y1="4" y2="${H-24}" stroke="#1d1d1f"/>`;$('lapc').innerHTML=o;lapAt(lap)}
function lapAt(i){
 const {n,x}=L();lap=clamp(i,0,n);const l=$('lapx');l.setAttribute('x1',x(lap));l.setAttribute('x2',x(lap));
 const o=E.track.filter(d=>d.line[lap]).sort((a,b)=>a.line[lap]-b.line[lap]),t=lap?`Lap ${lap} of ${n}`:'Starting grid';
 $('lapn').textContent=t;const s=$('lapc');s.setAttribute('aria-valuemin',0);s.setAttribute('aria-valuemax',n);s.setAttribute('aria-valuenow',lap);s.setAttribute('aria-valuetext',`${t}: ${o.slice(0,3).map(d=>by[d.id].last).join(', ')}`);
 /* cars a lap down or retired have no position on this lap, so they go last */
 const rest=E.track.filter(d=>!d.line[lap]);
 $('chips').innerHTML=[...o,...rest].map(d=>`<button data-d="${d.id}" aria-pressed="${lit.has(d.id)}"><span>${d.line[lap]??'–'}</span><i class="dot" style="--c:${colour(d.team)}"></i>${d.id}</button>`).join('')}
$('chips').onclick=e=>{const b=e.target.closest('button');if(!b)return;const d=b.dataset.d;lit.has(d)?lit.delete(d):lit.add(d);laps();$('chips').querySelector(`[data-d=${d}]`).focus()};
$('lapc').onkeydown=scrub($('lapc'),k=>lapAt(lap+k),X=>{const {W,n}=L();R&&lapAt(Math.round((X-44)/(W-88)*n))});

/* Compare laps. A slot keeps its colour until it is removed. */
const has=(s,d)=>R.laps[s]?.[d];
/* Sessions, each with what to fall back on when a driver has no usable laps in it. */
const SESSION={Q:{name:'Qualifying',short:'Q',next:['R','SQ','S']},R:{name:'Race',short:'race',next:['Q','S','SQ']},SQ:{name:'Sprint quali',short:'sprint Q',next:['Q','S','R']},S:{name:'Sprint',short:'sprint',next:['R','SQ','Q']}};
const pick=(d,s)=>[s,...SESSION[s].next].find(k=>has(k,d)),usable=()=>R.result.map(d=>d.id).filter(d=>pick(d,'Q'));
function make(d,s,c){s=pick(d,s);return{d,s,c,lap:fastest(has(s,d))[0]}}
function carry(){ /* keep the chosen drivers when the race changes */
 const free=[...R.quali.map(d=>d.id),...usable()].filter((d,i,all)=>pick(d,'Q')&&all.indexOf(d)==i&&!slots.some(s=>s.d==d));
 slots=slots.length?slots.map(s=>make(pick(s.d,'Q')?s.d:free.shift(),s.s,s.c)):[make(free[0],'Q',0),make(free[1],'Q',1)]}
const trace=s=>traced(R.raw,R.n,has(s.s,s.d).find(l=>l[0]==s.lap));
const times=s=>(s.s=='SQ'?R.sprint:R).quali.find(q=>q.id==s.d)?.q??[];
const part=(s,l)=>{if(!s.s.endsWith('Q'))return'';const i=times(s).lastIndexOf(l[1]);return i<0?'':` · ${s.s}${i+1} best`};
/* the driver's real best, which may be a lap left out for bad telemetry */
const best=s=>s.s=='R'?R.best[s.d]:s.s=='S'?R.sprint.best[s.d]:Math.min(...times(s).filter(Boolean));
function cards(){
 const ids=usable().sort((a,b)=>by[a].last.localeCompare(by[b].last)),ref=trace(slots[0]).ms;
 $('slots').innerHTML=slots.map((s,i)=>{const ms=trace(s).ms,laps=has(s.s,s.d);return`<div class="slot" role="group" aria-label="Lap ${i+1}" data-i="${i}" style="--c:${SLOT[s.c]}">
  <div class="row"><select data-k="d" aria-label="Driver">${ids.map(d=>`<option value="${d}" ${d==s.d?'selected':''}>${name(by[d])}</option>`).join('')}</select>${slots.length>1?`<button class="x" aria-label="Remove ${by[s.d].last}">×</button>`:''}</div>
  <div class="seg">${(R.sprint?['Q','R','SQ','S']:['Q','R']).map(k=>[k,SESSION[k].name]).map(([k,t])=>`<button data-s="${k}" aria-pressed="${s.s==k}" ${has(k,s.d)?'':'disabled title="No reliable telemetry for this session"'}>${t}</button>`).join('')}</div>
  <select data-k="lap" aria-label="Lap">${laps.map(l=>`<option value="${l[0]}" ${l[0]==s.lap?'selected':''}>Lap ${l[0]} · ${time(l[1])}${lapNote(l,laps,best(s))}${part(s,l)}${cap(l[2])}</option>`).join('')}</select>
  <div class="time">${time(ms)}<small>${i?sign((ms-ref)/1000,3):'Reference'}</small></div></div>`}).join('')+(slots.length<4?`<button class="add" id="add">+ Add a driver</button>`:'')}
$('slots').onchange=e=>{const i=+e.target.closest('.slot').dataset.i,s=slots[i],k=e.target.dataset.k;
 if(k=='d')slots[i]=make(e.target.value,s.s,s.c);else s.lap=+e.target.value;compare();$('slots').children[i].querySelector(`[data-k=${k}]`).focus()};
$('slots').onclick=e=>{const b=e.target.closest('button');if(!b)return;
 if(b.id=='add'){const used=slots.map(s=>s.d),d=[...R.quali.map(q=>q.id),...usable()].find(d=>!used.includes(d)&&pick(d,'Q')),c=[0,1,2,3].find(c=>!slots.some(s=>s.c==c));
  slots.push(make(d,slots.at(-1).s,c));compare();$('slots').children[slots.length-1].querySelector('select').focus();return}
 const i=+b.closest('.slot').dataset.i;
 if(b.dataset.s){slots[i]=make(slots[i].d,b.dataset.s,slots[i].c);compare();$('slots').children[i].querySelector(`[data-s=${b.dataset.s}]`).focus()}
 else{slots.splice(i,1);compare();($('add')).focus()}};
const label=s=>`${by[s.d].last} ${SESSION[s.s].short} lap ${s.lap}`,tag=s=>s.d+(slots.some(o=>o!=s&&o.d==s.d)?` ${s.s}${s.lap}`:'');
function compare(){cards();chart.show(R,slots.map(s=>({...trace(s),c:s.c,who:by[s.d].last,label:label(s),tag:tag(s)})))}

/* The whole race on the track map. */
const clocks=new Map();
const hms=s=>`${s>=3600?Math.floor(s/3600)+':':''}${String(Math.floor(s%3600/60)).padStart(s>=3600?2:1,'0')}:${String(Math.floor(s%60)).padStart(2,'0')}`;
function lapClock(d,lap){const k=d+lap;if(!clocks.has(k)){const l=R.laps[shown]?.[d]?.find(l=>l[0]==lap);clocks.set(k,l?trace({d,s:shown,lap}).t:null)}return clocks.get(k)}
/* A fast qualifying lap's rhythm stands in where a lap has no telemetry. */
function typical(){if(!clocks.has('typical')){const d=R.quali.map(q=>q.id).find(d=>has('Q',d))??usable()[0],s=pick(d,'Q');clocks.set('typical',trace({d,s,lap:fastest(has(s,d))[0]}).t)}return clocks.get('typical')}
function usual(lap){const k='usual'+lap;if(!clocks.has(k)){const v=Object.values(E.ends).filter(e=>e.length>=lap).map(e=>e[lap-1]-(e[lap-2]??0)).sort((a,b)=>a-b);clocks.set(k,v[v.length>>1])}return clocks.get(k)}
/* Where a car is t ms into the race: laps done plus share of the current one. */
function where(d,t){
 const e=E.ends[d.id]??[],i=e.findIndex(x=>x>t);
 if(i<0)return{p:e.length,over:true,end:e.at(-1)??0,out:!/^\d/.test(d.pos)};
 const lap=i+1,from=i?e[i-1]:0,took=e[i]-from,c=lapClock(d.id,lap),ref=typical(),full=ref.at(-1),done=t-from;let f;
 if(took>240000)f=reach(ref,done/1.5)*.995; /* red flag: drive round, then wait at the line */
 else if(c)f=reach(c,done/took*c.at(-1));
 else{const lost=E.pitOut[d.id]?.includes(lap)?Math.max(0,took-usual(lap)):0,near=ref[15]/full*(took-lost)+lost; /* a pit stop is lost time early in the next lap */
  f=done<near?done/near*15/(R.n-1):reach(ref,(done-lost)/(took-lost)*full)}
 if(!i){const slot=(d.line?.[0]??E.cars)*8/R.length;f=f*(1+slot)-slot} /* grid boxes are 8 m apart */
 return{p:i+f,f,stopped:took>240000&&done>full*1.5}}
const chart=comparison({note:'Every car at the same moment of the race. Your compared drivers are in colour. Places are estimated in the pits and on laps without telemetry.',
 end:()=>Math.max(...E.result.map(d=>E.ends[d.id]?.at(-1)??0)),
 cars:()=>E.track.map(d=>({id:d.id,tag:d.id,c:SLOT[slots.find(s=>s.d==d.id)?.c]})),
 moment(t,place){
  const now=E.track.map(d=>({d,...where(d,t)}));for(const c of now)place(c.d.id,c.over?null:c.f);
  now.sort((a,b)=>!!a.out-!!b.out||b.p-a.p||(a.end??0)-(b.end??0));
  const n=E.total,lead=now[0],state=lead.over?'Finished':now.some(c=>c.stopped)&&lead.stopped?'Race stopped':t?`Lap ${Math.floor(Math.max(0,lead.p))+1} of ${n}`:'Grid';
  $('now').textContent=`${state} · ${hms(t/1000)}`;
  const h=now.map((c,i)=>{const s=slots.find(s=>s.d==c.d.id);return`<li class="${s?'mine':''}" style="--c:${s?SLOT[s.c]:''}"><span class="sub">${c.out?'Out':i+1}</span><span class="${c.out?'sub':''}">${c.d.id}</span></li>`}).join('');
  if($('field').last!==h)$('field').innerHTML=$('field').last=h}});

/* Constructors */
$('th').textContent=`${S.teams[0].name} finished ${S.teams[0].pts-S.teams[1].pts} points clear of ${S.teams[1].name}`;
$('teams').innerHTML=S.teams.map(t=>`<div class="team"><span>${t.name}</span><i style="--c:${colour(t.id)};--w:${t.pts/S.teams[0].pts*100}%"></i><b>${t.pts}</b></div>`).join('');
go(clamp(+asked.get('race')||END,1,END));if(asked.has('race'))$('weekend').scrollIntoView();
let width=innerWidth;addEventListener('resize',()=>{if(innerWidth==width)return;width=innerWidth;gap();if(!R)return;if(E.track.length)laps();if(usable().length)chart.redraw()});
