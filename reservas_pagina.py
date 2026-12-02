"""Página docs/reservas.html: reservas netas del BCRA (definiciones lado a lado) y por qué se mueven."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).parent

ESTILOS = r"""
#rv .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#rv .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#rv .fila{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0}
#rv .fila>span:first-child{font-size:13px;color:var(--mut)}
#rv .esc{display:grid;grid-template-columns:minmax(180px,260px) 1fr 110px;gap:6px 12px;align-items:center;font-size:13.5px;margin:10px 0}
#rv .esc .bar{height:22px;position:relative}
#rv .esc .bar i{position:absolute;top:0;bottom:0;border-radius:4px}
#rv .esc .n{text-align:right;font-variant-numeric:tabular-nums}
#rv .esc label{display:flex;gap:6px;align-items:center;cursor:pointer}
#rv .esc input[type=number]{width:78px;font:inherit;font-size:12.5px;padding:2px 5px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
#rv .esc .tot{font-weight:700}
#rv .esc small{display:block;color:var(--mut);font-size:11.5px;font-weight:400}
#rv .txt{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card);font-size:14.5px;line-height:1.55;margin:10px 0}
#rv svg text{fill:var(--mut);font-size:10.5px}
#rv input[type=date]{font:inherit;font-size:12.5px;padding:3px 6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
#rv td.pos{color:var(--gana)}#rv td.neg{color:var(--pierde)}
"""

SCRIPT = r"""<script>(()=>{
const D=JSON.parse(document.getElementById('rv-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=0)=>v==null||!isFinite(v)?'–':(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const mm=v=>(v>=0?'+':'−')+nf(Math.abs(v));                    // millones con signo
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
const fc=f=>f.slice(8,10)+'/'+f.slice(5,7)+'/'+f.slice(2,4);
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
const F=D.filas,U=F[F.length-1],SUP=D.supuestos;
// [fecha, brutas, encajes, tesoro, compras, organismos, sector publico, encajes var, otros]
// ---------- 1. de brutas a netas ----------
const COMP=[['encajes','Encajes de los bancos',r=>r[2],'Los dólares que los ahorristas depositan en los bancos y estos dejan en el BCRA. Son de los depositantes: si los retiran, salen.'],
  ['swap_china','Swap con China',()=>SUP.swap_china.valor,SUP.swap_china.nota],
  ['repos','Repos con bancos',()=>SUP.repos.valor,SUP.repos.nota],
  ['organismos_bcra','Otra deuda del BCRA de corto plazo',()=>SUP.organismos_bcra.valor,SUP.organismos_bcra.nota],
  ['tesoro','Depósitos del Tesoro en el BCRA',r=>r[3],'Dólares del Tesoro guardados en el BCRA: cuentan en las brutas, pero son del Tesoro (los usa para pagar deuda).']];
const PRE={brutas:['Brutas',[]],mercado:['Netas (la más usada)',['encajes','swap_china','repos','organismos_bcra']],sintesoro:['Netas sin los dólares del Tesoro',['encajes','swap_china','repos','organismos_bcra','tesoro']]};
let resta=new Set(PRE.mercado[1]);
const manual=k=>k in SUP;
const netas=r=>r[1]-COMP.filter(c=>resta.has(c[0])).reduce((a,c)=>a+c[2](r),0);
function escalera(){const W=U[1];let h='',acc=W;
  const fila=(nom,v,desde,hasta,col,extra,tot)=>{const l=Math.min(desde,hasta)/W*100,w=Math.abs(hasta-desde)/W*100;
    return `<div>${nom}</div><div class="bar"><i style="left:${l}%;width:${Math.max(.4,w)}%;background:${col}"></i></div><div class="n${tot?' tot':''}">${extra||''}${v}</div>`};
  h+=fila('<b>Reservas brutas</b><small>lo que informa el BCRA cada día</small>','<b>'+nf(W)+'</b>',0,W,'#8a8a94','',true);
  COMP.forEach(([k,nom,f,nota])=>{const v=f(U),on=resta.has(k);
    h+=`<label data-tip="${at(nota)}"><input type="checkbox" data-c="${k}" ${on?'checked':''}> − ${nom}${manual(k)?`<small>supuesto: ${at(SUP[k].fuente)}</small>`:''}</label>`;
    if(on){h+=`<div class="bar"><i style="left:${(acc-v)/W*100}%;width:${Math.max(.4,v/W*100)}%;background:var(--pierde);opacity:.75"></i></div>`;acc-=v}else h+='<div class="bar"></div>';
    h+=`<div class="n">${manual(k)?`<input type="number" data-m="${k}" value="${v}" step="500">`:(on?'−':'')+nf(v)}</div>`});
  h+=fila('<b>Reservas netas</b><small>con lo que marcaste</small>','<b>'+nf(acc)+'</b>',0,acc,'var(--acento)','',true);
  $('rv-esc').innerHTML=h;
  const pre=Object.entries(PRE).find(([,p])=>p[1].length===resta.size&&p[1].every(x=>resta.has(x)));
  $('rv-pre').innerHTML='<span>Definición:</span>'+Object.entries(PRE).map(([k,p])=>`<button type="button" class="chip${pre&&pre[0]===k?' on':''}" data-p="${k}">${p[0]}</button>`).join('')+(pre?'':'<button type="button" class="chip on">La tuya</button>');
  const s=F[Math.max(0,F.length-6)],m=F[Math.max(0,F.length-22)];
  $('rv-kpis').innerHTML=`<div class="kpi"><small>Reservas brutas (${fc(U[0])})</small><b>US$ ${nf(U[1])} M</b><span>${mm(U[1]-s[1])} en la semana · ${mm(U[1]-m[1])} en el mes</span></div>
   <div class="kpi"><small>Reservas netas (${pre?pre[1][0].toLowerCase():'tu definición'})</small><b>US$ ${nf(netas(U))} M</b><span>${mm(netas(U)-netas(s))} en la semana · ${mm(netas(U)-netas(m))} en el mes</span></div>
   <div class="kpi"><small>Diferencia entre brutas y netas</small><b>US$ ${nf(U[1]-netas(U))} M</b><span>${nf((1-netas(U)/U[1])*100)}% de las brutas no es del BCRA</span></div>`;
  historia()}
function historia(){const pts=F.filter((r,i)=>i%3===0||i===F.length-1),W=900,H=220,ml=50,mr=10,mt=10,mb=24;
  const ys=pts.flatMap(r=>[r[1],netas(r)]),y0=Math.floor(Math.min(...ys,0)/10000)*10000,y1=Math.ceil(Math.max(...ys)/10000)*10000;
  const X=i=>ml+i/(pts.length-1)*(W-ml-mr),Y=v=>mt+(y1-v)/(y1-y0)*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">`;
  for(let v=y0;v<=y1;v+=10000)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity="${v===0?.35:.08}"/><text x="${ml-5}" y="${Y(v)+3}" text-anchor="end">${nf(v/1000)} mil</text>`;
  let ya='';pts.forEach((r,i)=>{if(r[0].slice(0,4)!==ya){ya=r[0].slice(0,4);s+=`<text x="${X(i)}" y="${H-6}">${ya}</text>`}});
  s+=`<polyline fill="none" stroke="#8a8a94" stroke-width="1.6" points="${pts.map((r,i)=>X(i)+','+Y(r[1])).join(' ')}"/>`;
  s+=`<polyline fill="none" stroke="var(--acento)" stroke-width="2" points="${pts.map((r,i)=>X(i)+','+Y(netas(r))).join(' ')}"/>`;
  pts.forEach((r,i)=>{if(i%4===0)s+=`<rect x="${X(i)-3}" y="${mt}" width="${(W-ml-mr)/pts.length*4}" height="${H-mt-mb}" fill="transparent" data-tip="${at('<b>'+fc(r[0])+'</b><br>Brutas: US$ '+nf(r[1])+' M<br>Netas: US$ '+nf(netas(r))+' M')}"/>`});
  $('rv-hist').innerHTML=s+'</svg>'}
// ---------- 2. por qué se movieron ----------
const CAU=[[4,'Compras del BCRA','#2f8a4e','El BCRA compra (o vende) dólares en el mercado.'],[5,'Organismos internacionales','#1f5fa8','Desembolsos y pagos al FMI, BID, Banco Mundial.'],
  [6,'Sector público','#b45309','Pagos de bonos del Tesoro y movimientos de sus depósitos.'],[7,'Encajes','#7b3fa0','Los bancos depositan o retiran dólares de los ahorristas.'],[8,'Otros y valuación','#8a8a94','Cambios de precio del oro y las monedas (yuan, euro), BOPREAL, pases.']];
let periodo='mes',desde=null,hasta=null;
function rango(){const fin=F.length-1;if(periodo==='libre'&&desde&&hasta){const a=F.findIndex(r=>r[0]>=desde),b=F.map(r=>r[0]<=hasta).lastIndexOf(true);return [Math.max(0,a-1),b]}
  const n={dia:1,semana:5,mes:21,trim:63}[periodo];if(n)return [Math.max(0,fin-n),fin];
  const ini=periodo==='anio'?(U[0].slice(0,4)+'-01-01'):periodo==='gob'?'2023-12-10':'2019-01-01';return [Math.max(0,F.findIndex(r=>r[0]>=ini)-1),fin]}
function causas(){const [a,b]=rango(),t=CAU.map(([i])=>{let s=0;for(let k=a+1;k<=b;k++)s+=F[k][i];return s}),ini=F[a][1],fin=F[b][1];
  // cascada
  const W=900,H=240,ml=60,mr=10,mt=14,mb=46,pasos=[['Al '+fc(F[a][0]),ini,0,'#8a8a94',true]];let acc=ini;
  CAU.forEach(([i,n,c],j)=>{pasos.push([n,t[j],acc,c,false]);acc+=t[j]});pasos.push(['Al '+fc(F[b][0]),fin,0,'#8a8a94',true]);
  const vals=pasos.flatMap(p=>p[4]?[p[1]]:[p[2],p[2]+p[1]]),lo=Math.min(...vals),hi=Math.max(...vals),pad=(hi-lo)*.12||100,y0=lo-pad,y1=hi+pad;
  const bw=(W-ml-mr)/pasos.length,Y=v=>mt+(y1-v)/(y1-y0)*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">`;
  pasos.forEach(([n,v,base,c,tot],j)=>{const x=ml+j*bw+bw*.15,w=bw*.7,ya=tot?Y(v):Y(Math.max(base,base+v)),hh=tot?Y(y0)-Y(v):Math.max(1.5,Math.abs(Y(base)-Y(base+v)));
    s+=`<rect x="${x}" y="${tot?Y(v):ya}" width="${w}" height="${tot?Y(y0)-Y(v):hh}" fill="${c}" opacity="${tot?.5:.85}" rx="3" data-tip="${at('<b>'+n+'</b><br>'+(tot?'US$ '+nf(v)+' M':mm(v)+' M'))}"/>
    <text x="${x+w/2}" y="${(tot?Y(v):ya)-5}" text-anchor="middle" style="fill:var(--fg);font-weight:600">${tot?nf(v):mm(v)}</text><text x="${x+w/2}" y="${H-28}" text-anchor="middle">${n.split(' ').slice(0,2).join(' ')}</text><text x="${x+w/2}" y="${H-15}" text-anchor="middle">${n.split(' ').slice(2).join(' ')}</text>`});
  $('rv-cas').innerHTML=s+'</svg>';
  // frase
  const SUJ=[['el BCRA compró','el BCRA vendió'],['los organismos internacionales aportaron','se les pagaron a los organismos internacionales'],['el sector público sumó','el sector público usó'],['los encajes sumaron','los encajes restaron'],['otros movimientos y la valuación sumaron','otros movimientos y la valuación restaron']];
  const ord=CAU.map((c,j)=>[j,t[j]]).filter(x=>Math.abs(x[1])>=1).sort((x,y)=>Math.abs(y[1])-Math.abs(x[1]));
  const frase=ord.map(([j,v])=>`${SUJ[j][v>0?0:1]} US$ ${nf(Math.abs(v))} M`);
  $('rv-txt').innerHTML=`Entre el ${fc(F[a][0])} y el ${fc(F[b][0])} las reservas brutas ${fin>=ini?'subieron':'bajaron'} <b>US$ ${nf(Math.abs(fin-ini))} M</b> (de ${nf(ini)} a ${nf(fin)}). `+(frase.length?`En el período, ${frase.slice(0,-1).join(', ')}${frase.length>1?' y ':''}${frase[frase.length-1]}.`:'')+
    ` Las reservas netas ${netas(F[b])>=netas(F[a])?'subieron':'bajaron'} US$ ${nf(Math.abs(netas(F[b])-netas(F[a])))} M.`;
  $('rv-per').innerHTML='<span>Período:</span>'+[['dia','Último día'],['semana','Semana'],['mes','Mes'],['trim','3 meses'],['anio','Este año'],['gob','Desde dic-2023'],['libre','Elegir fechas']].map(([k,n])=>`<button type="button" class="chip${periodo===k?' on':''}" data-q="${k}">${n}</button>`).join('')+
    (periodo==='libre'?` <input type="date" id="rv-d" value="${desde||F[0][0]}" min="${F[0][0]}" max="${U[0]}"> a <input type="date" id="rv-h" value="${hasta||U[0]}" min="${F[0][0]}" max="${U[0]}">`:'');
  window.DEUDA=window.DEUDA||{};DEUDA.reservas={desde:F[a][0],hasta:F[b][0],ini,fin,causas:CAU.map((c,j)=>[c[1],t[j]])};
  mensual()}
function mensual(){const M={};F.forEach((r,i)=>{if(!i)return;const k=r[0].slice(0,7);M[k]=M[k]||{c:[0,0,0,0,0],fin:r[1],net:netas(r)};CAU.forEach(([j],q)=>M[k].c[q]+=r[j]);M[k].fin=r[1];M[k].net=netas(r)});
  const ks=Object.keys(M).sort().slice(-13).reverse();
  $('rv-mes').innerHTML='<tr><th>Mes</th>'+CAU.map(c=>`<th class="n">${c[1]}</th>`).join('')+'<th class="n">Variación</th><th class="n">Brutas a fin de mes</th><th class="n">Netas</th></tr>'+
    ks.map(k=>{const x=M[k],v=x.c.reduce((a,b)=>a+b,0);return `<tr><td>${MES[+k.slice(5)-1]} ${k.slice(0,4)}</td>${x.c.map(c=>`<td class="n ${c>=1?'pos':c<=-1?'neg':''}">${Math.abs(c)<1?'·':mm(c)}</td>`).join('')}<td class="n"><b>${mm(v)}</b></td><td class="n">${nf(x.fin)}</td><td class="n">${nf(x.net)}</td></tr>`}).join('')}
// ---------- eventos ----------
const raiz=$('rv');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-p],[data-q],#rv-copiar');if(!b)return;
  if(b.id==='rv-copiar'){navigator.clipboard&&navigator.clipboard.writeText($('rv-txt').innerText).then(()=>{b.textContent='Copiado ✓';setTimeout(()=>b.textContent='Copiar texto',1500)});return}
  if(b.dataset.p){resta=new Set(PRE[b.dataset.p][1]);escalera();causas();return}
  periodo=b.dataset.q;causas()});
raiz.addEventListener('change',e=>{const t=e.target;if(t.dataset.c){t.checked?resta.add(t.dataset.c):resta.delete(t.dataset.c);escalera();causas()}
  else if(t.id==='rv-d'||t.id==='rv-h'){desde=$('rv-d').value;hasta=$('rv-h').value;causas()}});
raiz.addEventListener('input',e=>{const t=e.target;if(t.dataset.m){SUP[t.dataset.m].valor=+t.value||0;clearTimeout(window._rvt);window._rvt=setTimeout(()=>{escalera();causas()},400)}});
escalera();causas()})()</script>"""


def html(D: dict) -> str:
    from deuda_pagina import ESTILOS as DP_EST
    from pagina import ESTILO_UX, SCRIPT_UX
    u = D["filas"][-1][0]
    datos = json.dumps(D, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reservas del BCRA</title>
<meta name="description" content="Reservas brutas y netas del BCRA con distintas definiciones, y por qué se mueven: compras, deuda, organismos, encajes y valuación. Datos diarios.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{ESTILO_UX}{DP_EST}{ESTILOS}</style></head><body>
<header class="top"><div class="top-in"><a class="marca" href="reservas.html">Reservas del BCRA <span>AR</span></a>
<nav class="nav"><a href="#netas">Netas</a><a href="#causas">Por qué se mueven</a><a href="escenarios.html">Escenarios</a><a href="deuda.html">Deuda</a><a href="index.html">Bonos</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main id="dp"><div class="hero"><h1>Reservas del BCRA</h1>
<p class="intro">Cuántas reservas tiene de verdad el BCRA y por qué suben o bajan. Se actualiza cada día con los datos del BCRA.</p>
<div class="meta"><span>Último dato: {u[8:10]}/{u[5:7]}/{u[:4]}</span><span>BCRA (series diarias)</span><span>Por <a href="https://www.linkedin.com/in/zago-pereyra-50bb212b2">Zago Pereyra</a></span></div></div>
<div id="rv">
<section class="card" id="netas"><div class="eti">1</div><h2>¿Cuántas reservas son del BCRA?</h2>
<p class="lead">Las reservas brutas incluyen dólares que no son del BCRA: los de los ahorristas, préstamos de otros bancos centrales y los del Tesoro. Las netas los restan. Cada analista resta cosas distintas: marcá qué restar y mirá cómo cambia.</p>
<div class="kpis" id="rv-kpis"></div>
<div class="fila" id="rv-pre"></div>
<div class="esc" id="rv-esc"></div>
<h3>Brutas y netas desde 2019</h3>
<p class="ley"><span><i style="background:#8a8a94;height:2px"></i>Brutas</span><span><i style="background:var(--acento);height:2px"></i>Netas (con tu definición)</span><span>· millones de US$</span></p>
<div id="rv-hist"></div>
<p class="ds-ref">Para el pasado, los supuestos que no publica el BCRA (swap, repos) se aplican con su valor de hoy: el gráfico histórico de las netas es aproximado. Encajes y depósitos del Tesoro son los de cada día.</p>
</section>
<section class="card" id="causas"><div class="eti">2</div><h2>¿Por qué se movieron?</h2>
<p class="lead">El BCRA informa cada día de dónde vino cada cambio de las reservas. Elegí el período.</p>
<div class="fila" id="rv-per"></div>
<div id="rv-cas"></div>
<div class="txt" id="rv-txt"></div>
<div class="fila"><button type="button" class="chip" id="rv-copiar">Copiar texto</button></div>
<h3>Mes a mes (millones de US$)</h3>
<div class="tabla"><table id="rv-mes"></table></div>
<p class="mut">Fuente: BCRA, series diarias de reservas internacionales y su variación por origen (compra de divisas, organismos internacionales, otras operaciones del sector público, efectivo mínimo y otras), cuentas corrientes en moneda extranjera de los bancos en el BCRA (encajes) y depósitos del gobierno en moneda extranjera (pasados a dólares al tipo de cambio de valuación). "Otros y valuación" incluye el cambio de precio del oro y de las monedas distintas del dólar, los pagos de BOPREAL y los pases. Swap con China, repos y otra deuda de corto plazo: supuestos editables (no están en las series diarias); datos/reservas_supuestos.json guarda el valor, la fuente y la fecha.</p>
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
