'use strict';
const $=id=>document.getElementById(id);
const key=location.hash.slice(1)||sessionStorage.getItem('access');
history.replaceState(null,'','/');
if(key) sessionStorage.setItem('access',key);
let reports=[], active=false, controller, chosen;
const names={overview:'Audit-Übersicht',history:'Verlauf',reports:'Berichte',settings:'Einstellungen'};
const date=t=>new Date(t).toLocaleString('de-DE');
const count=r=>r.results.filter(x=>!x.ok).length;
const label=r=>'Audit #'+r.id;
function el(tag,text,cls){
 const node=document.createElement(tag);
 if(text!=null) node.textContent=text;
 if(cls) node.className=cls;
 return node;
}
function button(text,action,cls='button'){
 const b=el('button',text,cls);b.onclick=action;return b;
}
function error(msg=''){
 $('error').textContent=msg;$('error').hidden=!msg;
}
async function request(url,options={}){
 const res=await fetch(url,{...options,headers:{Authorization:'Bearer '+key}});
 if(res.status===403) throw Error('Öffne den aktuellen privaten Startlink aus deinem Terminal.');
 if(res.status===409) throw Error('Ein anderer Audit läuft bereits. Versuche es gleich erneut.');
 if(!res.ok) throw Error('Serverfehler '+res.status+'. Prüfe die lokale Berichtsablage.');
 return res;
}
function route(view){
 document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!==view);
 document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
 $('page-title').textContent=names[view];$('heroStart').hidden=view!=='overview';
 window.scrollTo(0,0);
}
function finding(c){
 const row=el('div',null,'finding'),left=el('div');
 left.append(el('b',c.name),el('small',c.detail));
 row.append(left,el('span',c.ok?'Bestanden':'Hinweis',c.ok?'tag':'tag warn'));return row;
}
function detail(r){
 const d=$('reportDetail');d.replaceChildren();
 if(!r){d.textContent='Noch keine Berichte vorhanden.';return}
 const box=el('div',null,'reportdetail'),actions=el('div',null,'actions');
 box.append(el('h2',label(r)+' · Dashboard-Selbsttest'),el('p',date(r.start)+' · '+r.ms+' ms · '+r.results.length+' Prüfungen'),...r.results.map(finding));
 actions.append(button('JSON exportieren',()=>{
 const a=el('a');a.download='MForce-'+r.id+'.json';
 a.href=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 },'button primary'),button('Drucken / PDF',()=>window.print()));
 box.append(actions);d.append(box);
}
function openReport(r){detail(r);route('reports')}
function render(){
 const r=reports[0];
 $('empty').hidden=!!r||active;$('summary').hidden=!r||active;
 if(r){
 const n=r.results.length,w=count(r);
 $('latest').textContent=label(r);$('date').textContent=date(r.start);
 $('total').textContent=n;$('pass').textContent=n-w;$('nwarn').textContent=w;
 $('ring').innerHTML=Array.from({length:64},(_,i)=>'<path d="M60 4v9" stroke="'+(i<Math.round(64*(n-w)/n)?'#68e4c4':'#ffbf78')+'" stroke-width="3.3" transform="rotate('+i*360/64+' 60 60)"/>').join('');
 $('issues').replaceChildren(...r.results.filter(x=>!x.ok).map(finding));
 if(!w) $('issues').append(el('p','Keine Hinweise in den ausgewählten Prüfungen.'));
 $('openLast').onclick=()=>openReport(r);
 }
 for(const id of ['recent','historyList','reportList']){
 const list=$(id);list.replaceChildren();
 if(!r)list.append(el('p','Keine Einträge.','pad'));
 for(const item of reports.slice(0,id==='recent'?3:100)){
 const row=el('div',null,'reportrow'),t=el('div');
 t.append(el('b',label(item)),el('small',date(item.start)+' · '+count(item)+(count(item)===1?' Hinweis':' Hinweise')));
 row.append(t,button('Ansehen →',()=>openReport(item),'link'));list.append(row);
 }
 }
 detail(r);
}
async function load(){
 const state=await (await request('/state')).json();
 reports=state.reports;$('host').textContent=location.host;$('limit').textContent='Letzte '+state.limit+' Berichte';
 $('checklist').replaceChildren();
 state.checks.forEach(([name,desc],i)=>{
 const l=el('label',null,'check'),input=el('input'),s=el('span');
 input.type='checkbox';input.value=i;input.checked=true;
 s.append(el('b',name),el('small',desc));l.append(input,s);$('checklist').append(l);
 });
 render();$('heroStart').disabled=false;
}
const selection=()=>[...document.querySelectorAll('#checklist input:checked')].map(i=>i.value).join('');
$('setup').onchange=()=>$('start').disabled=!selection();
$('heroStart').onclick=()=>$('setup').showModal();
$('close').onclick=()=>$('setup').close();
$('back').onclick=()=>{$('live').hidden=true;render()};
$('stop').onclick=()=>controller?.abort();
function progress(p){
 $('pct').textContent=p+'%';$('bar').style.width=p+'%';document.querySelector('.progress').setAttribute('aria-valuenow',p);
}
$('start').onclick=async()=>{
 const ids=selection();if(!ids||active)return;
 $('setup').close();error();active=true;controller=new AbortController();
 $('log').replaceChildren();progress(0);$('runState').textContent='Läuft';$('current').textContent='Verbinde …';
 $('summary').hidden=$('empty').hidden=$('result').hidden=$('back').hidden=$('heroStart').disabled=true;
 $('live').hidden=$('stop').hidden=false;
 let saved=false,done=0;
 try{
 const res=await request('/audit?checks='+ids,{method:'POST',signal:controller.signal});
 const reader=res.body.getReader(),decoder=new TextDecoder();let pending='';
 while(true){
 const chunk=await reader.read();if(chunk.done)break;
 pending+=decoder.decode(chunk.value,{stream:true});
 const lines=pending.split('\n');pending=lines.pop();
 for(const line of lines){
 const e=JSON.parse(line);let msg;
 if(e.action==='error')throw Error(e.message);
 if(e.action==='begin')msg=e.name+' wird geprüft …';
 if(e.action==='checked'){msg=e.result.name+' · '+(e.result.ok?'Bestanden':'Hinweis');progress(Math.round(++done/ids.length*100))}
 if(e.action==='saved'){
 saved=true;msg=label(e.report)+' gespeichert';$('runState').textContent='Fertig';$('result').hidden=false;
 $('result').onclick=()=>openReport(e.report);
 reports=[e.report,...reports].slice(0,100);render();
 }
 $('current').textContent=msg;$('log').append(el('div',new Date(e.at).toLocaleTimeString('de-DE')+'  '+msg));
 }
 }
 if(!saved)throw Error('Verbindung vor Bestätigung des Berichts beendet.');
 }catch(e){
 $('runState').textContent=e.name==='AbortError'?'Unterbrochen':'Fehler';
 $('current').textContent=e.name==='AbortError'?'Übertragung abgebrochen. Bereits gespeicherte Berichte bleiben erhalten.':e.message;
 }finally{
 active=false;$('stop').hidden=true;$('back').hidden=false;$('heroStart').disabled=false;controller=null;
 }
};
document.querySelectorAll('[data-view],[data-go]').forEach(b=>b.onclick=()=>route(b.dataset.view||b.dataset.go));
$('heroStart').disabled=true;
load().catch(e=>error(e.message));
