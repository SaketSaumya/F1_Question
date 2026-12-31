import{$,load,banner,glide}from'./shared.js';
load('/api/season').then(S=>banner(S.races),()=>{});
const IDEAS=['Who has won Monaco most often?','Which driver won the most races in 2026?','How many safety cars were there at the last race?','What is the closest title fight ever?','Who has won from the lowest place on the grid?','When may lapped cars overtake the safety car?','How heavy did an F1 car have to be in 1994?'];
let talk=[],busy=false,chat=0;
/* Answers, queries and rows are only ever added as text, never as HTML. */
const el=(tag,text='',cls='')=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
const link=(text,href,out)=>{const a=el('a',text);a.href=href;if(out){a.target='_blank';a.rel='noopener'}return a};
const say=t=>{$('say').textContent=t};
function wait(on){busy=on;for(const b of[$('send'),...$('ideas').children])b.disabled=on}

/* A row that names a race or a season opens it: Season from 2018, History before that. */
function place(row,at){const y=row[at.year],r=row[at.round];if(!Number.isInteger(y)||y<1950)return null;return y>=2018&&Number.isInteger(r)?`/?year=${y}&race=${r}`:`history.html?year=${y}`}
function table({columns,rows,more}){
 const box=el('div','','scroll'),t=el('table'),head=el('tr'),body=el('tbody'),at={year:columns.indexOf('year'),round:columns.indexOf('round')};
 const num=columns.map((c,i)=>i!=at.year&&i!=at.round&&rows.some(r=>typeof r[i]=='number')),show=v=>v===null?'–':v===true?'Yes':v===false?'No':typeof v=='number'?String(+v.toFixed(3)):v;
 columns.forEach((c,i)=>{const h=el('th',c[0].toUpperCase()+c.slice(1).replaceAll('_',' '),num[i]?'num':'');h.scope='col';head.append(h)});
 for(const r of rows){const tr=el('tr'),to=place(r,at);r.forEach((v,i)=>{const td=el('td','',num[i]?'num':'');if(to&&i==at.year)td.append(link(show(v),to));else td.textContent=show(v);td.title=show(v);tr.append(td)});body.append(tr)}
 const top=el('thead');top.append(head);t.append(top,body);box.append(t);box.tabIndex=0;box.setAttribute('role','region');box.setAttribute('aria-label','Data behind the answer');
 const out=[box];if(more)out.push(el('p',`Only the first ${rows.length} rows are shown.`,'note'));return out}
function named(f,answer){
 if(f.article)return new RegExp(`(^|[^\\w.])${f.article.replaceAll('.','\\.')}(?![\\d]|\\.\\d)`).test(answer);
 const event=f.document.match(/^\d{4} (.+?) Grand Prix:/)?.[1],car=f.document.match(/\bCar (\d+)/i)?.[1];
 if(event)return answer.includes(event)&&(!car||new RegExp(`\\bcar ${car}\\b`,'i').test(answer));
 return f.document.startsWith('International Court')?/\bcourt\b/i.test(answer):/guidelines/i.test(f.document)&&/guidelines/i.test(answer)}
function card(q,d){
 const c=el('article','','tile');c.tabIndex=-1;c.append(el('h3',q),el('p',d.answer,'text'));
 const good=d.steps.filter(s=>s.kind=='query'&&s.rows?.length).at(-1);
 if(good)c.append(...table(good));
 /* Of the documents found, cite those the answer names: rules by article, decisions by Grand Prix, rulings by the court. */
 const cited=new Map();for(const s of d.steps)for(const f of s.found??[])if(named(f,d.answer)&&cited.size<6)cited.has(f.document+f.article)||cited.set(f.document+f.article,f);
 if(cited.size){const l=el('ul','','cite');for(const f of cited.values()){const li=el('li');li.append(link(f.article?`${f.document}: ${f.title.split(' › ').at(-1)}`:f.document,`${f.url}#page=${f.page}`,true));l.append(li)}c.append(l)}
 if(d.steps.length){const m=el('details');m.append(el('summary','How this was found'));
  for(const s of d.steps)m.append(el('pre',s.kind=='query'?s.sql:`Searched the ${s.kind=='rules'?'FIA rules':'stewards’ decisions and court rulings'} for: ${s.words}`),el('span',s.error?`Didn’t work: ${s.error}`:s.kind=='query'?`${s.rows.length}${s.more?'+':''} row${s.rows.length==1?'':'s'}`:s.found.length?`Found ${[...new Set(s.found.map(f=>f.article||f.document))].join(', ')}`:'Nothing found'));
  m.append(el('p',`Written by ${d.model}.`,'note'));c.append(m)}
 else c.append(el('p','Nothing was looked up for this answer.','note'));
 return c}

async function ask(q){
 if(busy||!q)return;wait(true);say('Looking that up. This can take up to a minute.');const mine=chat;
 try{
  const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,earlier:talk})});
  const d=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(typeof d.detail=='string'?d.detail:'The server had a problem. Its terminal window shows why.');
  if(mine!=chat)return;
  talk=[...talk,{question:q,answer:d.answer.slice(0,5000)}].slice(-4);
  const c=card(q,d);$('answers').prepend(c);$('talk').hidden=false;$('q').value='';say('');glide($('talk'));c.focus({preventScroll:true});
 }catch(e){if(mine==chat)say(e instanceof TypeError?'Can’t reach the website’s server. Check that it’s still running.':e.message)}
 finally{wait(false)}}
$('form').onsubmit=e=>{e.preventDefault();ask($('q').value.trim())};
$('ideas').append(...IDEAS.map(t=>{const b=el('button',t);b.type='button';b.onclick=()=>{$('q').value=t;ask(t)};return b}));
$('clear').onclick=()=>{chat++;talk=[];$('answers').replaceChildren();$('talk').hidden=true;say('');$('q').focus()};
load('/api/ask').then(d=>d.ready||say('Ask needs a free Gemini key. Put it in the .env file as GEMINI_API_KEY=your-key, then ask away.'),e=>say(e.message));
