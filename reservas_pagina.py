"""Página docs/reservas.html: reservas del BCRA medidas de cuatro formas (brutas, netas, líquidas, súper netas)
y por qué se mueven. Datos diarios del BCRA; lo que no publica la API va como supuesto editable."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).parent

ESTILOS = r"""
#rv{--c-br:#8a8a94;--c-ne:#1f5fa8;--c-li:#0f8b8d;--c-su:#5b2a86}
#rv .defs{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0 8px}
@media(max-width:900px){#rv .defs{grid-template-columns:repeat(2,1fr)}}@media(max-width:520px){#rv .defs{grid-template-columns:1fr}}
#rv .def{position:relative;text-align:left;font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px 16px 12px;cursor:pointer;box-shadow:var(--sombra);transition:transform .12s,box-shadow .12s,border-color .12s}
#rv .def:hover{transform:translateY(-2px)}
#rv .def.on{border-color:var(--c);box-shadow:0 0 0 2px var(--c) inset,var(--sombra)}
#rv .def .q{font-size:12px;color:var(--mut);min-height:30px;line-height:1.3}
#rv .def h4{margin:2px 0 6px;font-size:14px;display:flex;align-items:center;gap:7px}
#rv .def h4 i{width:10px;height:10px;border-radius:50%;background:var(--c);display:inline-block}
#rv .def b{display:block;font-size:26px;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
#rv .def .u{font-size:13px;font-weight:500;color:var(--mut)}
#rv .def .m{height:6px;border-radius:4px;background:var(--hover);margin:9px 0 6px;overflow:hidden}
#rv .def .m span{display:block;height:100%;background:var(--c);border-radius:4px}
#rv .def small{font-size:12px;color:var(--mut)}
#rv .def small em{font-style:normal;font-weight:600}
#rv .up{color:var(--gana)}#rv .dn{color:var(--pierde)}
#rv .esc{border:1px solid var(--line);border-radius:16px;background:var(--card);padding:6px 0;margin:14px 0}
#rv .fl{display:grid;grid-template-columns:44px minmax(170px,1.1fr) 2fr 120px;align-items:center;gap:10px;padding:7px 16px}
@media(max-width:700px){#rv .fl{grid-template-columns:40px 1fr 96px}#rv .fl .bar{display:none}}
#rv .fl+.fl{border-top:1px solid var(--line)}
#rv .fl.tot{background:var(--hover);font-weight:700}
#rv .fl.grp{padding:12px 16px 2px;border-top:none}
#rv .fl.grp div{grid-column:1/-1;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);font-weight:600}
#rv .fl .nom{font-size:13.5px;line-height:1.3}
#rv .fl .nom small{display:block;font-size:11.5px;color:var(--mut);font-weight:400}
#rv .bdg{display:inline-block;font-size:10.5px;font-weight:600;padding:1px 6px;border-radius:999px;background:#fff3d6;color:#8a5a00;margin-left:5px;vertical-align:1px}
:root[data-theme="dark"] #rv .bdg{background:#4a3a12;color:#ffd98a}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]) #rv .bdg{background:#4a3a12;color:#ffd98a}}
#rv .fl .bar{height:16px;position:relative;background:linear-gradient(90deg,var(--hover) 0 0) no-repeat;border-radius:4px}
#rv .fl .bar i{position:absolute;top:0;bottom:0;border-radius:4px;transition:left .25s,width .25s}
#rv .fl .v{text-align:right;font-variant-numeric:tabular-nums;font-size:14px}
#rv .fl .v input{width:92px;text-align:right;font:inherit;font-size:13.5px;padding:3px 7px;border:1px dashed var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
#rv .fl.off .nom,#rv .fl.off .v{opacity:.45}
#rv .sw{position:relative;width:34px;height:20px;display:inline-block}
#rv .sw input{opacity:0;width:0;height:0}
#rv .sw span{position:absolute;inset:0;background:var(--line);border-radius:999px;transition:.15s;cursor:pointer}
#rv .sw span:before{content:"";position:absolute;width:14px;height:14px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.15s;box-shadow:0 1px 2px rgba(0,0,0,.25)}
#rv .sw input:checked+span{background:var(--pierde)}
#rv .sw input:checked+span:before{transform:translateX(14px)}
#rv .chip{font:inherit;font-size:12.5px;padding:6px 12px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#rv .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#rv .fila{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:10px 0}
#rv .fila>span:first-child{font-size:13px;color:var(--mut);margin-right:2px}
#rv .txt{border-left:3px solid var(--acento);border-radius:0 12px 12px 0;padding:12px 16px;background:var(--hover);font-size:15px;line-height:1.6;margin:12px 0}
#rv .graf{border:1px solid var(--line);border-radius:16px;background:var(--card);padding:12px 14px 6px;margin:12px 0}
#rv svg text{fill:var(--mut);font-size:11px}
#rv svg .lbl{fill:var(--fg);font-weight:600;font-size:12px}
#rv input[type=date]{font:inherit;font-size:12.5px;padding:4px 7px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
#rv td.pos{color:var(--gana)}#rv td.neg{color:var(--pierde)}
#rv .nota{font-size:13px;color:var(--mut);margin:6px 0 0}
#rv .cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:12px 0}
#rv .cmp div{border:1px solid var(--line);border-radius:14px;padding:12px 14px;background:var(--card);font-size:13.5px;line-height:1.45}
#rv .cmp b{display:flex;align-items:center;gap:7px;font-size:14px;margin-bottom:4px}
#rv .cmp b i{width:10px;height:10px;border-radius:50%;display:inline-block}
#rv .cmp .p{color:var(--gana)}#rv .cmp .c{color:var(--pierde)}
"""

SCRIPT = r"""<script>(()=>{
const D=JSON.parse(document.getElementById('rv-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=0)=>v==null||!isFinite(v)?'–':(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const mm=v=>(v>=0?'+':'−')+nf(Math.abs(v));
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
const fc=f=>f.slice(8,10)+'/'+f.slice(5,7)+'/'+f.slice(2,4);
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
const F=D.filas,U=F[F.length-1],SUP=D.supuestos;
// fila: [fecha, brutas, encajes, tesoro, compras, organismos, sector público, encajes var, otros, precio del oro]
const sv=k=>SUP[k].valor;
const COMP=[
 {k:'encajes',g:'Deuda de corto plazo del BCRA',n:'Encajes de los bancos',f:r=>r[2],nota:'Dólares de los ahorristas que los bancos dejan en el BCRA. Si los retiran, salen de las reservas.'},
 {k:'swap_activado',g:'Deuda de corto plazo del BCRA',n:SUP.swap_activado.nombre,f:()=>sv('swap_activado'),m:1},
 {k:'repos',g:'Deuda de corto plazo del BCRA',n:SUP.repos.nombre,f:()=>sv('repos'),m:1},
 {k:'otra_cp',g:'Deuda de corto plazo del BCRA',n:SUP.otra_cp.nombre,f:()=>sv('otra_cp'),m:1},
 {k:'swap_resto',g:'Figura en las brutas pero no es propio',n:SUP.swap_resto.nombre,f:()=>sv('swap_resto'),m:1},
 {k:'tesoro',g:'Es de otros o ya está comprometido',n:'Depósitos del Tesoro en el BCRA',f:r=>r[3],nota:'Dólares del Tesoro: los usa para pagar sus bonos.'},
 {k:'bopreal',g:'Es de otros o ya está comprometido',n:SUP.bopreal.nombre,f:()=>sv('bopreal'),m:1},
 {k:'oro',g:'No se puede vender en el día',n:'Oro',f:r=>sv('oro_onzas')*r[9],nota:`${nf(sv('oro_onzas'),2)} millones de onzas al precio de cada día (hoy US$ ${nf(U[9])} la onza).`,m:'oro_onzas'},
 {k:'deg',g:'No se puede vender en el día',n:SUP.deg.nombre,f:()=>sv('deg'),m:1},
 {k:'fmi',g:'Deuda de largo plazo',n:SUP.fmi.nombre,f:()=>sv('fmi'),m:1}];
COMP.forEach(c=>{if(c.m===1){c.nota=SUP[c.k].nota;c.fuente=SUP[c.k].fuente}if(c.m==='oro_onzas')c.fuente=SUP.oro_onzas.fuente});
const NETAS=['encajes','swap_activado','repos','otra_cp','swap_resto'];
const DEF=[
 {k:'brutas',n:'Brutas',c:'var(--c-br)',q:'¿Cuánto informa el BCRA?',r:[]},
 {k:'netas',n:'Netas',c:'var(--c-ne)',q:'¿Cuántos dólares son propios? (la más usada)',r:NETAS},
 {k:'liquidas',n:'Líquidas',c:'var(--c-li)',q:'¿Cuánto puede usar mañana para frenar una corrida?',r:NETAS.concat(['oro','deg'])},
 {k:'super',n:'Súper netas',c:'var(--c-su)',q:'¿Cuánto le queda si paga todo lo comprometido?',r:NETAS.concat(['tesoro','bopreal'])}];
let sel='netas',resta=new Set(DEF[1].r);
const valor=(r,set)=>r[1]-COMP.filter(c=>set.has(c.k)).reduce((a,c)=>a+c.f(r),0);
const iPrev=n=>F[Math.max(0,F.length-1-n)];
// ---------- tarjetas ----------
function tarjetas(){const custom=!DEF.some(d=>d.r.length===resta.size&&d.r.every(x=>resta.has(x)));
  $('rv-defs').innerHTML=DEF.map(d=>{const s=new Set(d.r),v=valor(U,s),w=v-valor(iPrev(5),s),m=v-valor(iPrev(21),s);
    return `<button type="button" class="def${!custom&&sel===d.k?' on':''}" data-d="${d.k}" style="--c:${d.c}"><h4><i></i>${d.n}</h4><div class="q">${d.q}</div>
      <b>${nf(v/1000,1)}<span class="u"> mil M de US$</span></b><div class="m"><span style="width:${Math.max(0,v/U[1]*100)}%"></span></div>
      <small>${nf(v/U[1]*100,0)}% de las brutas · semana <em class="${w>=0?'up':'dn'}">${mm(w)}</em> · mes <em class="${m>=0?'up':'dn'}">${mm(m)}</em></small></button>`}).join('');
  $('rv-custom').hidden=!custom;if(custom)$('rv-custom').innerHTML=`Definición propia: <b>US$ ${nf(valor(U,resta))} M</b>`}
// ---------- escalera ----------
function escalera(){const W=U[1];let acc=W,g='',h=`<div class="fl tot"><div></div><div class="nom">Reservas brutas<small>lo que informa el BCRA el ${fc(U[0])}</small></div><div class="bar"><i style="left:0;width:100%;background:var(--c-br);opacity:.55"></i></div><div class="v">${nf(W)}</div></div>`;
  COMP.forEach(c=>{const v=c.f(U),on=resta.has(c.k);
    if(c.g!==g){g=c.g;h+=`<div class="fl grp"><div>${g}</div></div>`}
    const seg=on?`<i style="left:${Math.max(0,(acc-v)/W*100)}%;width:${Math.max(.5,v/W*100)}%;background:var(--pierde);opacity:.7"></i>`:'';
    h+=`<div class="fl${on?'':' off'}" data-tip="${at(c.nota||'')}"><div><label class="sw"><input type="checkbox" data-c="${c.k}" ${on?'checked':''}><span></span></label></div>
      <div class="nom">− ${c.n}${c.m?'<span class="bdg">supuesto</span>':''}${c.fuente?`<small>${at(c.fuente)}</small>`:''}</div><div class="bar">${seg}</div>
      <div class="v">${c.m===1?`<input type="number" data-m="${c.k}" value="${sv(c.k)}" step="500" aria-label="${at(c.n)}">`:c.m==='oro_onzas'?`<input type="number" data-m="oro_onzas" value="${sv('oro_onzas')}" step=".01" title="millones de onzas" style="width:64px"> <small class="mut">Moz</small><br>${nf(v)}`:nf(v)}</div></div>`;
    if(on)acc-=v});
  const d=DEF.find(x=>x.k===sel);
  h+=`<div class="fl tot"><div></div><div class="nom">Reservas ${resta.size?'':'brutas'}${resta.size&&d&&d.r.length===resta.size&&d.r.every(x=>resta.has(x))?d.n.toLowerCase():resta.size?'(tu definición)':''}<small>lo que queda</small></div><div class="bar"><i style="left:0;width:${Math.max(0,acc/W*100)}%;background:${d&&d.r.length===resta.size?d.c:'var(--acento)'}"></i></div><div class="v">${nf(acc)}</div></div>`;
  $('rv-esc').innerHTML=h}
// ---------- historia: las cuatro medidas ----------
function historia(){const pts=F.filter((r,i)=>i%2===0||i===F.length-1),W=980,H=260,ml=52,mr=78,mt=12,mb=26;
  const ser=DEF.map(d=>({d,s:new Set(d.r)})),vals=pts.flatMap(r=>ser.map(x=>valor(r,x.s)));
  const y0=Math.floor(Math.min(...vals,0)/10000)*10000,y1=Math.ceil(Math.max(...vals)/10000)*10000;
  const X=i=>ml+i/(pts.length-1)*(W-ml-mr),Y=v=>mt+(y1-v)/(y1-y0)*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto" id="rv-hsvg">`;
  for(let v=y0;v<=y1;v+=10000)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity="${v===0?.4:.07}"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end">${nf(v/1000)}</text>`;
  let ya='';pts.forEach((r,i)=>{if(r[0].slice(0,4)!==ya){ya=r[0].slice(0,4);s+=`<line x1="${X(i)}" x2="${X(i)}" y1="${H-mb}" y2="${H-mb+4}" stroke="currentColor" opacity=".3"/><text x="${X(i)+3}" y="${H-8}">${ya}</text>`}});
  const fin=[];
  ser.forEach(({d,s:st})=>{const ps=pts.map((r,i)=>[X(i),Y(valor(r,st))]);s+=`<polyline fill="none" stroke="${d.c}" stroke-width="${d.k===sel?2.6:1.6}" opacity="${d.k===sel?1:.75}" points="${ps.map(p=>p.join(',')).join(' ')}"/>`;
    const l=ps[ps.length-1];s+=`<circle cx="${l[0]}" cy="${l[1]}" r="3.5" fill="${d.c}"/>`;fin.push({x:l[0],y:l[1],t:nf(valor(U,st)/1000,1),c:d.c})});
  fin.sort((a,b)=>a.y-b.y);for(let i=1;i<fin.length;i++)if(fin[i].y-fin[i-1].y<14)fin[i].y=fin[i-1].y+14;   // etiquetas sin pisarse
  fin.forEach(f=>s+=`<text x="${f.x+8}" y="${f.y+4}" class="lbl" style="fill:${f.c}">${f.t}</text>`);
  s+=`<line id="rv-cx" x1="0" x2="0" y1="${mt}" y2="${H-mb}" stroke="currentColor" opacity="0"/><rect x="${ml}" y="${mt}" width="${W-ml-mr}" height="${H-mt-mb}" fill="transparent" id="rv-hov"/>`;
  $('rv-hist').innerHTML=s+'</svg>';
  const svg=$('rv-hsvg'),cx=$('rv-cx'),tip=document.querySelector('.tip');
  $('rv-hov').addEventListener('mousemove',e=>{const b=svg.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*W,i=Math.max(0,Math.min(pts.length-1,Math.round((x-ml)/(W-ml-mr)*(pts.length-1)))),r=pts[i];
    cx.setAttribute('x1',X(i));cx.setAttribute('x2',X(i));cx.setAttribute('opacity',.35);
    $('rv-hov').setAttribute('data-tip',`<b>${fc(r[0])}</b><br>`+ser.map(({d,s:st})=>`<span style="color:${d.c}">●</span> ${d.n}: US$ ${nf(valor(r,st))} M`).join('<br>'))});
  $('rv-hov').addEventListener('mouseleave',()=>cx.setAttribute('opacity',0))}
// ---------- por qué se movieron ----------
const CAU=[[4,'Compras del BCRA','#2f8a4e'],[5,'Organismos internacionales','#1f5fa8'],[6,'Sector público','#b45309'],[7,'Encajes','#7b3fa0'],[8,'Otros y valuación','#8a8a94']];
const SUJ=[['el BCRA compró','el BCRA vendió'],['los organismos internacionales aportaron','se les pagaron a los organismos internacionales'],['el sector público sumó','el sector público usó'],['los encajes sumaron','los encajes restaron'],['otros movimientos y la valuación sumaron','otros movimientos y la valuación restaron']];
let periodo='mes',desde=null,hasta=null;
function rango(){const fin=F.length-1;if(periodo==='libre'&&desde&&hasta){const a=F.findIndex(r=>r[0]>=desde),b=F.map(r=>r[0]<=hasta).lastIndexOf(true);return [Math.max(0,a-1),Math.max(0,b)]}
  const n={dia:1,semana:5,mes:21,trim:63}[periodo];if(n)return [Math.max(0,fin-n),fin];
  const ini=periodo==='anio'?(U[0].slice(0,4)+'-01-01'):'2023-12-10';return [Math.max(0,F.findIndex(r=>r[0]>=ini)-1),fin]}
function causas(){const [a,b]=rango(),t=CAU.map(([i])=>{let s=0;for(let k=a+1;k<=b;k++)s+=F[k][i];return s}),ini=F[a][1],fin=F[b][1];
  const W=980,H=270,ml=10,mr=10,mt=24,mb=48,pasos=[[fc(F[a][0]),ini,0,'var(--c-br)',1]];let acc=ini;
  CAU.forEach(([,n,c],j)=>{pasos.push([n,t[j],acc,c,0]);acc+=t[j]});pasos.push([fc(F[b][0]),fin,0,'var(--c-br)',1]);
  const vals=pasos.flatMap(p=>p[4]?[p[1]]:[p[2],p[2]+p[1]]),lo=Math.min(...vals),hi=Math.max(...vals),pad=Math.max((hi-lo)*.15,50),y0=lo-pad*2,y1=hi+pad;
  const bw=(W-ml-mr)/pasos.length,Y=v=>mt+(y1-v)/(y1-y0)*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">`;
  pasos.forEach(([n,v,base,c,tot],j)=>{const x=ml+j*bw+bw*.18,w=bw*.64,top=tot?Y(v):Y(Math.max(base,base+v)),hh=tot?Y(y0)-Y(v):Math.max(2,Math.abs(Y(base)-Y(base+v)));
    if(!tot&&j<pasos.length-1)s+=`<line x1="${x-bw*.36}" x2="${x+w}" y1="${Y(base)}" y2="${Y(base)}" stroke="currentColor" opacity=".25" stroke-dasharray="2 3"/>`;
    s+=`<rect x="${x}" y="${top}" width="${w}" height="${hh}" fill="${c}" opacity="${tot?.45:.9}" rx="5" data-tip="${at('<b>'+(tot?'Reservas brutas al '+n:n)+'</b><br>'+(tot?'US$ '+nf(v)+' M':mm(v)+' M de US$'))}"/>
     <text x="${x+w/2}" y="${top-7}" text-anchor="middle" class="lbl">${tot?nf(v):mm(v)}</text>`;
    const ws=(tot?'Al '+n:n).split(' '),mid=Math.ceil(ws.length/2);s+=`<text x="${x+w/2}" y="${H-28}" text-anchor="middle">${ws.slice(0,mid).join(' ')}</text><text x="${x+w/2}" y="${H-14}" text-anchor="middle">${ws.slice(mid).join(' ')}</text>`});
  $('rv-cas').innerHTML=s+'</svg>';
  const ord=CAU.map((c,j)=>[j,t[j]]).filter(x=>Math.abs(x[1])>=1).sort((x,y)=>Math.abs(y[1])-Math.abs(x[1]));
  const fr=ord.map(([j,v])=>`${SUJ[j][v>0?0:1]} US$ ${nf(Math.abs(v))} M`),dn=valor(F[b],resta)-valor(F[a],resta);
  $('rv-txt').innerHTML=`Entre el ${fc(F[a][0])} y el ${fc(F[b][0])} las reservas brutas ${fin>=ini?'subieron':'bajaron'} <b>US$ ${nf(Math.abs(fin-ini))} M</b>, de ${nf(ini)} a ${nf(fin)} millones. `+
    (fr.length?`En el período, ${fr.slice(0,-1).join(', ')}${fr.length>1?' y ':''}${fr[fr.length-1]}. `:'')+`Las reservas ${(DEF.find(d=>d.k===sel)||{n:'netas'}).n.toLowerCase()} ${dn>=0?'subieron':'bajaron'} US$ ${nf(Math.abs(dn))} M.`;
  $('rv-per').innerHTML='<span>Período</span>'+[['dia','Último día'],['semana','Semana'],['mes','Mes'],['trim','3 meses'],['anio','Este año'],['gob','Desde dic-2023'],['libre','Fechas…']].map(([k,n])=>`<button type="button" class="chip${periodo===k?' on':''}" data-q="${k}">${n}</button>`).join('')+
    (periodo==='libre'?` <input type="date" id="rv-d" value="${desde||F[0][0]}" min="${F[0][0]}" max="${U[0]}"> → <input type="date" id="rv-h" value="${hasta||U[0]}" min="${F[0][0]}" max="${U[0]}">`:'');
  mensual()}
function mensual(){const M={};F.forEach((r,i)=>{if(!i)return;const k=r[0].slice(0,7);M[k]=M[k]||{c:[0,0,0,0,0]};CAU.forEach(([j],q)=>M[k].c[q]+=r[j]);M[k].fin=r[1];M[k].net=valor(r,resta)});
  const ks=Object.keys(M).sort().slice(-13).reverse(),dn=(DEF.find(d=>d.k===sel)||{n:'Netas'}).n;
  $('rv-mes').innerHTML='<tr><th>Mes</th>'+CAU.map(c=>`<th class="n"><span style="color:${c[2]}">●</span> ${c[1]}</th>`).join('')+`<th class="n">Variación</th><th class="n">Brutas</th><th class="n">${dn}</th></tr>`+
    ks.map(k=>{const x=M[k],v=x.c.reduce((a,b)=>a+b,0);return `<tr><td>${MES[+k.slice(5)-1]} ${k.slice(0,4)}</td>${x.c.map(c=>`<td class="n ${c>=1?'pos':c<=-1?'neg':''}">${Math.abs(c)<1?'·':mm(c)}</td>`).join('')}<td class="n"><b>${mm(v)}</b></td><td class="n">${nf(x.fin)}</td><td class="n">${nf(x.net)}</td></tr>`}).join('')}
// ---------- todo ----------
function todo(){tarjetas();escalera();historia();causas();
  window.DEUDA=window.DEUDA||{};DEUDA.reservas={fecha:U[0],definiciones:DEF.map(d=>[d.n,Math.round(valor(U,new Set(d.r)))]),supuestos:SUP}}
const raiz=$('rv');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-d],[data-q],#rv-copiar');if(!b)return;
  if(b.id==='rv-copiar'){navigator.clipboard&&navigator.clipboard.writeText($('rv-txt').innerText).then(()=>{b.textContent='Copiado ✓';setTimeout(()=>b.textContent='Copiar texto',1500)});return}
  if(b.dataset.d){sel=b.dataset.d;resta=new Set(DEF.find(d=>d.k===sel).r);todo();return}
  periodo=b.dataset.q;causas()});
raiz.addEventListener('change',e=>{const t=e.target;if(t.dataset.c){t.checked?resta.add(t.dataset.c):resta.delete(t.dataset.c);todo()}
  else if(t.id==='rv-d'||t.id==='rv-h'){desde=$('rv-d').value;hasta=$('rv-h').value;causas()}});
raiz.addEventListener('input',e=>{const t=e.target;if(t.dataset.m){SUP[t.dataset.m].valor=+t.value||0;clearTimeout(window._rvt);window._rvt=setTimeout(()=>{tarjetas();historia();causas();
  const v=document.activeElement&&document.activeElement.dataset.m;escalera();if(v){const i=document.querySelector(`[data-m="${v}"]`);if(i){i.focus();i.setSelectionRange&&i.type!=='number'}}},500)}});
todo()})()</script>"""


def html(D: dict) -> str:
    from deuda_pagina import ESTILOS as DP_EST
    from pagina import ESTILO_UX, SCRIPT_UX
    u = D["filas"][-1][0]
    datos = json.dumps(D, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reservas del BCRA</title>
<meta name="description" content="Reservas del BCRA medidas de cuatro formas (brutas, netas, líquidas y súper netas) y por qué se mueven. Datos diarios.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{ESTILO_UX}{DP_EST}{ESTILOS}</style></head><body>
<header class="top"><div class="top-in"><a class="marca" href="reservas.html">Reservas del BCRA <span>AR</span></a>
<nav class="nav"><a href="#medidas">Cuántas hay</a><a href="#causas">Por qué se mueven</a><a href="escenarios.html">Escenarios</a><a href="deuda.html">Deuda</a><a href="index.html">Bonos</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main id="dp"><div class="hero"><h1>Reservas del BCRA</h1>
<p class="intro">Cuántos dólares tiene de verdad el BCRA, medidos de cuatro formas, y por qué suben o bajan. Con los datos diarios del BCRA.</p>
<div class="meta"><span>Último dato: {u[8:10]}/{u[5:7]}/{u[:4]}</span><span>BCRA · precio del oro</span><span>Por <a href="https://www.linkedin.com/in/zago-pereyra-50bb212b2">Zago Pereyra</a></span></div></div>
<div id="rv">
<section class="card" id="medidas"><div class="eti">1 · Cuántas hay</div><h2>Cuatro formas de medirlas</h2>
<p class="lead">Cada medida contesta una pregunta distinta. Elegí una: abajo se ve qué se resta y por qué.</p>
<div class="defs" id="rv-defs"></div>
<p class="nota" id="rv-custom" hidden></p>
<h3>De las brutas a las netas, paso a paso</h3>
<p class="nota">Prendé o apagá cada resta. Los valores con <span class="bdg">supuesto</span> no los publica el BCRA cada día: se pueden editar.</p>
<div class="esc" id="rv-esc"></div>
<h3>Las cuatro medidas desde 2019</h3>
<div class="graf"><p class="ley" style="margin:0 0 4px"><span><i style="background:var(--c-br)"></i>Brutas</span><span><i style="background:var(--c-ne)"></i>Netas</span><span><i style="background:var(--c-li)"></i>Líquidas</span><span><i style="background:var(--c-su)"></i>Súper netas</span><span>· miles de millones de US$</span></p><div id="rv-hist"></div></div>
<p class="nota">Para el pasado, los supuestos (swap, BOPREAL, DEG) se aplican con su valor de hoy: el histórico de las netas es aproximado. Encajes, depósitos del Tesoro y precio del oro son los de cada día.</p>
<details class="det"><summary>Pros y contras de cada medida</summary><div class="cmp">
<div><b><i style="background:var(--c-br)"></i>Brutas</b><span class="p">+ Dato oficial diario, sin supuestos, comparable con otros países.</span><br><span class="c">− Incluye dólares prestados o ajenos: sobrestima mucho lo que el BCRA puede usar.</span></div>
<div><b><i style="background:var(--c-ne)"></i>Netas</b><span class="p">+ Se acerca a "los dólares propios"; es la que usa la mayoría, así que se puede comparar.</span><br><span class="c">− Resta todo el swap con China aunque la parte sin usar no es deuda; resta todos los encajes aunque no se van todos juntos.</span></div>
<div><b><i style="background:var(--c-li)"></i>Líquidas</b><span class="p">+ Lo más parecido a cuánto hay para intervenir mañana en el mercado.</span><br><span class="c">− El oro se puede vender o usar de garantía en días; los DEG sirven para pagarle al FMI. Subestima.</span></div>
<div><b><i style="background:var(--c-su)"></i>Súper netas</b><span class="p">+ La más conservadora: cuánto le queda al BCRA después de todo lo comprometido. Difícil acusarla de inflar.</span><br><span class="c">− Restar los dólares del Tesoro depende de la pregunta (sirven para pagar deuda); los BOPREAL completos restan deuda que vence en años.</span></div>
<div><b>¿Y la meta del FMI?</b>La define el memorando técnico del acuerdo: resta los pasivos de corto plazo en moneda extranjera y valúa a tipos de cambio fijos del programa. Está cerca de las netas, pero no se publica a diario y sus reglas cambian con cada acuerdo.</div>
<div><b>¿Y la deuda con el FMI?</b>Es mayormente del Tesoro y vence en años. Restarla entera da un número muy negativo que no dice cuánto se puede usar mañana: por eso está apagada en las cuatro medidas (se puede prender).</div></div></details>
</section>
<section class="card" id="causas"><div class="eti">2 · Por qué se mueven</div><h2>¿De dónde vino cada cambio?</h2>
<p class="lead">El BCRA informa cada día el origen de cada variación de las reservas brutas.</p>
<div class="fila" id="rv-per"></div>
<div class="graf"><div id="rv-cas"></div></div>
<div class="txt" id="rv-txt"></div>
<div class="fila"><button type="button" class="chip" id="rv-copiar">Copiar texto</button></div>
<h3>Mes a mes</h3><p class="nota">Millones de US$.</p>
<div class="tabla"><table id="rv-mes"></table></div>
<p class="mut">Fuente: BCRA, series diarias de reservas internacionales y su variación por origen (compra de divisas, organismos internacionales, otras operaciones del sector público, efectivo mínimo y otras), cuentas corrientes en moneda extranjera de los bancos en el BCRA (encajes) y depósitos del gobierno en moneda extranjera (pasados a dólares al tipo de cambio de valuación). Oro: precio internacional diario (futuro de Nueva York) por la cantidad de onzas. "Otros y valuación" incluye el cambio de precio del oro y de las monedas distintas del dólar, los pagos de BOPREAL y los pases. Los supuestos (swap, repos, BOPREAL, DEG, deuda con el FMI, onzas de oro) están en datos/reservas_supuestos.json con su fuente y fecha.</p>
</section></div></main>
<script type="application/json" id="rv-datos">{datos}</script>{SCRIPT}{SCRIPT_UX}</body></html>"""


def escribir() -> None:
    import reservas as RV
    (BASE / "docs" / "reservas.html").write_text(html(RV.exportar()), encoding="utf-8")
    print("página: reservas.html")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    escribir()
