"""Simulador de licitaciones en pesos, mes a mes (Monitor de deuda pública).

Parte de lo que vence en pesos cada mes (stock al día: Secretaría de Finanzas + comunicados de licitación).
El usuario elige cuánto se renueva (rollover) y con qué instrumentos, con una regla general y excepciones por mes.
Lo que se emite vuelve a vencer en el mes que corresponde a su plazo, con sus intereses, y se encadena.
Lo que no se renueva se paga con el colchón de pesos del Tesoro (depósitos en el BCRA).
"""
from __future__ import annotations

import json
from datetime import date

PESOS = {"Pesos (tasa fija)": "fija", "Pesos (tasa variable)": "fija", "CER": "cer", "Dólar linked": "dl"}


def exportar(sd: dict | None, es: dict | None, lq: dict | None) -> dict | None:
    if not sd or not es:
        return None
    tc = sd["tc_hoy"]
    hoy = date.today().isoformat()
    items = []
    for s in sd["stock"]:
        t = PESOS.get(s["moneda"])
        if not t or s["dentro_del_estado"] or s["vto"] < hoy:
            continue
        items.append({"tk": s["ticker"] or s["nombre"][:24], "t": t, "vto": s["vto"], "b": round(s["usd_hoy"] * tc / 1e6, 4)})
    colchon = None
    if lq and lq.get("depositos", {}).get("pesos"):
        p = lq["depositos"]["pesos"]
        colchon = {"valor": round(p["valor"] / 1e6, 3), "fecha": p["fecha"]}
    return {"hoy": hoy, "tc": tc, "items": items, "curvas": es["curvas"], "rem": es.get("rem"), "techos": es.get("techos") or {},
            "colchon": colchon, "ultima": sd.get("ultima_licitacion")}


ESTILOS = """
#li .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 10px}
#li .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#li .ctr output{font-size:15px;color:var(--fg);font-weight:700;font-variant-numeric:tabular-nums}
#li .ctr input[type=range]{accent-color:var(--acento)}
#li .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#li .edita{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:10px 0 6px;font-size:14px}
#li .edita b{font-size:16px}
#li .edita .exc{background:#c98a00;color:#fff;border-radius:999px;padding:2px 9px;font-size:11.5px;font-weight:600}
#li .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:6px 0 12px}
#li .kpi{border:1px solid var(--line);border-radius:12px;padding:10px 14px;background:var(--card)}
#li .kpi small{display:block;font-size:11.5px;color:var(--mut)}#li .kpi b{font-size:19px}#li .kpi span{display:block;font-size:12px;color:var(--mut)}
#li .neg{color:var(--pierde)}
#li .ley{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--mut);margin:4px 0}
#li .ley i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
#li #li-graf svg{display:block;width:100%}
#li #li-graf g[data-m]{cursor:pointer}
#li tr.sel td{background:color-mix(in srgb,var(--acento) 14%,transparent)!important}
#li tr.exc td:first-child::after{content:' ✎';color:#c98a00}
#li td input[type=number]{width:62px;font:inherit;text-align:right}
#li .tabla{max-height:520px;overflow:auto}
"""

SCRIPT = r"""<script>(()=>{
const E=JSON.parse(document.getElementById('li-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
const interp=(c,t)=>{if(!c||!c.length)return null;if(t<=c[0][0])return c[0][1];for(let i=1;i<c.length;i++)if(t<=c[i][0])return c[i-1][1]+(c[i][1]-c[i-1][1])*(t-c[i-1][0])/(c[i][0]-c[i-1][0]);return c[c.length-1][1]};
const C=E.curvas,H=24,h0=new Date(E.hoy+'T12:00:00'),Y0=h0.getFullYear(),M0=h0.getMonth();
const lab=m=>{const k=M0+m;return MES[k%12]+" '"+String(Y0+Math.floor(k/12)).slice(2)};
const labL=m=>{const k=M0+m;return MES[k%12]+' '+(Y0+Math.floor(k/12))};
const mesDe=f=>{const [y,mm]=f.split('-').map(Number);return (y-Y0)*12+(mm-1-M0)};
// instrumentos para renovar: [id, nombre, tipo, plazo en meses, color]
const INS=[['L3','LECAP 3 meses','fija',3,'#9cc3ee'],['L6','LECAP 6 meses','fija',6,'#5b9be0'],['L12','LECAP 12 meses','fija',12,'#2f6fbf'],
  ['B24','BONCAP 24 meses','fija',24,'#173f78'],['C12','CER 12 meses','cer',12,'#e3a64a'],['C24','CER 24 meses','cer',24,'#b45309'],['D6','Dólar linked 6 meses','dl',6,'#7b3fa0']];
const tasa=(t,pl)=>{const v=interp(C[t],pl/12);return v!=null?v:{fija:30,cer:8,dl:5}[t]};
// escenario macro: inflación y devaluación anuales para los próximos 3 años (mercado: tasa fija contra CER y dólar linked; o REM)
let esc='mercado';
function macro(){const inf=[],dev=[];
  for(let k=0;k<4;k++){if(esc==='rem'&&E.rem){const r=E.rem.inf,y=String(Y0+k),u=r[y]??r[Object.keys(r).sort().pop()];inf.push(u);dev.push((E.rem.dev||{})[y]??u)}
    else{const t=Math.min(k+1,2),fi=interp(C.fija,t),cr=interp(C.cer,t),dl=interp(C.dl,t);
      const pi=(fi!=null&&cr!=null)?((1+fi/100)/(1+cr/100)-1)*100:25;inf.push(pi);dev.push((fi!=null&&dl!=null)?((1+fi/100)/(1+dl/100)-1)*100:pi)}}
  return {inf,dev}}
// cuánto vale al vencer algo emitido en el mes a por pl meses
function crece(t,r,a,pl,MC){let f=Math.pow(1+r/100,pl/12);if(t!=='fija'){for(let m=a;m<a+pl;m++){const k=Math.min(3,Math.floor(m/12));f*=Math.pow(1+(t==='cer'?MC.inf[k]:MC.dev[k])/100,1/12)}}return f}
// regla general por defecto: la mezcla de las licitaciones del último año (promedio por mes de cada tipo)
const T=E.techos||{},pm=k=>((T[k]||{}).prom_mes||0),tot=['lecap','boncap','cer2','cer5','dl'].reduce((s,k)=>s+pm(k),0)||1;
const r5=v=>Math.round(v/5)*5;
const HIST=(()=>{const m={L3:r5(pm('lecap')/tot*100/3),L6:r5(pm('lecap')/tot*100/3),B24:r5(pm('boncap')/tot*100),C12:r5(pm('cer2')/tot*100/2),C24:r5((pm('cer2')/2+pm('cer5'))/tot*100),D6:r5(pm('dl')/tot*100)};
  m.L12=Math.max(0,100-Object.values(m).reduce((a,b)=>a+b,0));return m})();
const PRE={hist:['Como el último año',HIST],corto:['Todo a 3 meses',{L3:100}],medio:['LECAP 6 y 12 meses',{L6:50,L12:50}],largo:['Alargar (12 y 24 meses)',{L12:30,B24:30,C24:40}],cer:['Más CER',{L6:30,C12:30,C24:40}]};
let gen={roll:100,mix:{...HIST}};const exc={};let sel=-1;   // sel = -1: regla general; si no, el mes que se edita
let colchon0=E.colchon?E.colchon.valor:0;
const regla=m=>exc[m]||gen;
function correr(){const MC=macro();
  const orig=Array(H).fill(0),detO=Array.from({length:H},()=>[]),nuevo=Array.from({length:H},()=>({})),detN=Array.from({length:H},()=>[]),despues={};
  for(const x of E.items){const m=mesDe(x.vto);if(m<0)continue;const pl=Math.max(0,(new Date(x.vto)-h0)/864e5/30.4);
    const v=x.b*crece(x.t,tasa(x.t,Math.max(1,pl)),0,Math.round(pl),MC);   // valor de mercado de hoy llevado al vencimiento
    if(m<H){orig[m]+=v;detO[m].push([x.tk,v])}else despues.orig=(despues.orig||0)+v}
  let col=colchon0,interes=0,emit=0,plazoP=0;const filas=[];
  for(let m=0;m<H;m++){const nv=Object.values(nuevo[m]).reduce((a,b)=>a+b,0),vence=orig[m]+nv,R=regla(m),roll=vence*R.roll/100;
    const sw=Object.values(R.mix).reduce((a,b)=>a+b,0)||1;
    for(const [id,,t,pl] of INS){const w=(R.mix[id]||0)/sw;if(w<=0)continue;const q=roll*w,r=tasa(t,pl),v=q*crece(t,r,m,pl,MC);interes+=v-q;emit+=q;plazoP+=q*pl;
      if(m+pl<H){nuevo[m+pl][id]=(nuevo[m+pl][id]||0)+v;detN[m+pl].push([id,m,v])}else despues[id]=(despues[id]||0)+v}
    col+=roll-vence;filas.push({m,orig:orig[m],nuevo:nv,vence,roll:R.roll,renueva:roll,col,exc:!!exc[m]})}
  return {filas,nuevo,detO,detN,despues,interes,emit,plazo:emit?plazoP/emit:0,MC}}
function dibujar(){const S=correr(),F=S.filas;
  // gráfico: lo que vence cada mes (lo que ya existía + lo emitido en la simulación, por instrumento) y el colchón
  const g=$('li-graf'),W=Math.max(g.clientWidth,320),Hh=W<600?250:300,ml=44,mr=10,mt=14,mb=26;
  const y1=Math.max(...F.map(f=>f.vence),...F.map(f=>f.col),1)*1.1,y0=Math.min(0,...F.map(f=>f.col))*1.1;
  const bw=(W-ml-mr)/H*.7,X=i=>ml+(i+.5)*(W-ml-mr)/H,Y=v=>mt+(y1-v)/(y1-y0)*(Hh-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Vencimientos en pesos por mes">`;
  const paso=y1>80?20:y1>30?10:5;
  for(let v=Math.ceil(y0/paso)*paso;v<=y1;v+=paso)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity="${v===0?.4:.08}"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v}</text>`;
  F.forEach((f,i)=>{let a=0;const cap=[['orig','Lo que ya existía','#8a8a94',f.orig]].concat(INS.map(([id,n,,,c])=>[id,n,c,S.nuevo[i][id]||0]));
    const det=S.detO[i].sort((x,y)=>y[1]-x[1]),dn=S.detN[i];
    const th=`<b>${labL(i)}</b>: vencen <b>$ ${nf(f.vence,1)} billones</b><table>`+(det.length?`<tr><td colspan="2"><b>Lo que ya existía</b></td></tr>`+det.slice(0,6).map(([t,v])=>`<tr><td>${t}</td><td>${nf(v,2)}</td></tr>`).join('')+(det.length>6?`<tr><td>y ${det.length-6} más</td><td></td></tr>`:''):'')+
      (dn.length?`<tr><td colspan="2"><b>Emitido en la simulación</b></td></tr>`+dn.map(([id,desde,v])=>`<tr><td>${INS.find(x=>x[0]===id)[1]}, emitida en ${lab(desde)}</td><td>${nf(v,2)}</td></tr>`).join(''):'')+
      `</table>Se renueva el ${f.roll}%${f.exc?' (excepción de este mes)':''}; colchón al cierre: $ ${nf(f.col,1)} billones.<br><span style="opacity:.7">Tocá la barra para cambiar este mes.</span>`;
    s+=`<g data-m="${i}" data-tip="${at(th)}"><rect x="${X(i)-bw/2-2}" y="${mt}" width="${bw+4}" height="${Hh-mt-mb}" fill="${i===sel?'var(--hover)':'transparent'}"/>`;
    cap.forEach(([,,c,v])=>{if(v<=0)return;s+=`<rect x="${X(i)-bw/2}" y="${Y(a+v)}" width="${bw}" height="${Y(a)-Y(a+v)}" fill="${c}" opacity=".9"/>`;a+=v});
    if(f.exc)s+=`<text x="${X(i)}" y="${Y(a)-4}" text-anchor="middle" font-size="11" fill="#c98a00">✎</text>`;
    s+=`</g>`;if(i%(W<600?3:2)===0)s+=`<text x="${X(i)}" y="${Hh-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${lab(i)}</text>`});
  s+=`<polyline fill="none" stroke="var(--pierde)" stroke-width="2.2" points="${F.map((f,i)=>X(i)+','+Y(f.col)).join(' ')}"/>`;
  g.innerHTML=s+'</svg>';
  // indicadores
  const v12a=F.slice(0,12).reduce((a,f)=>a+f.orig,0),v12b=F.slice(12,24).reduce((a,f)=>a+f.vence,0),min=F.reduce((a,f)=>f.col<a.col?f:a,F[0]);
  $('li-kpis').innerHTML=`<div class="kpi"><small>Plazo promedio de lo que emitís</small><b>${nf(S.plazo,1)} meses</b><span>lo que ya existe vence en promedio en ${nf(E.items.reduce((a,x)=>a+x.b*Math.max(0,mesDe(x.vto)),0)/Math.max(1e-9,E.items.reduce((a,x)=>a+x.b,0)),1)} meses</span></div>`+
    `<div class="kpi"><small>Lo que hay que licitar en el segundo año</small><b>$ ${nf(v12b,0)} billones</b><span>en el primero, $ ${nf(F.slice(0,12).reduce((a,f)=>a+f.vence,0),0)} billones. Suma cada renovación: algo a 3 meses vuelve a vencer 4 veces por año (y en pesos de cada mes, con inflación)</span></div>`+
    `<div class="kpi"><small>Intereses de lo que emitís</small><b>$ ${nf(S.interes,1)} billones</b><span>los que se pagan al vencer, en los 24 meses y después</span></div>`+
    `<div class="kpi"><small>Colchón más bajo</small><b class="${min.col<0?'neg':''}">$ ${nf(min.col,1)} billones</b><span>en ${labL(min.m)}${min.col<0?': no alcanza, haría falta que el BCRA le preste al Tesoro (emisión)':''}; hoy $ ${nf(colchon0,1)}</span></div>`;
  // tabla mes a mes
  $('li-tabla').innerHTML='<tr><th>Mes</th><th class="n">Vence lo que ya existía</th><th class="n">Vence lo emitido en la simulación</th><th class="n">Total</th><th class="n">Se renueva (%)</th><th class="n">Se renueva</th><th class="n">Colchón al cierre</th></tr>'+
    F.map(f=>`<tr data-m="${f.m}" class="${f.m===sel?'sel':''} ${f.exc?'exc':''}"><td>${labL(f.m)}</td><td class="n">${nf(f.orig,1)}</td><td class="n">${nf(f.nuevo,1)}</td><td class="n"><b>${nf(f.vence,1)}</b></td><td class="n"><input type="number" data-roll="${f.m}" value="${f.roll}" min="0" max="200" step="5"></td><td class="n">${nf(f.renueva,1)}</td><td class="n ${f.col<0?'neg':''}">${nf(f.col,1)}</td></tr>`).join('')+
    `<tr><td colspan="7" style="color:var(--mut)">Después de ${labL(H-1)} vencen $ ${nf(Object.values(S.despues).reduce((a,b)=>a+b,0),1)} billones más (lo que ya existía y lo emitido a plazos largos).</td></tr>`;
  $('li-macro').innerHTML=`Escenario ${esc==='rem'?'REM':'de mercado'}: inflación ${S.MC.inf.slice(0,2).map(v=>nf(v,0)+'%').join(' y ')} y devaluación ${S.MC.dev.slice(0,2).map(v=>nf(v,0)+'%').join(' y ')} en los próximos 2 años (para CER y dólar linked). Tasas de emisión: las de hoy de la curva para cada plazo (${INS.map(([id,,t,pl])=>id+' '+nf(tasa(t,pl),1)+'%').join(', ')}).`;
  window.DEUDA=window.DEUDA||{};DEUDA.lic={filas:F.map(f=>[labL(f.m),+f.orig.toFixed(2),+f.nuevo.toFixed(2),+f.vence.toFixed(2),f.roll,+f.renueva.toFixed(2),+f.col.toFixed(2)]),gen:{...gen,mix:{...gen.mix}},exc:JSON.parse(JSON.stringify(exc))}}
function panel(){const R=sel<0?gen:(exc[sel]||gen),es=sel>=0&&exc[sel];
  $('li-quien').innerHTML=sel<0?`<span>Estás cambiando la <b>regla general</b> (todos los meses sin excepción)</span>`:
    `<span>Estás cambiando <b>${labL(sel)}</b></span>${es?'<span class="exc">excepción</span> <button type="button" class="chip" data-acc="quitar">Volver a la regla general</button>':'<small style="opacity:.75">(por ahora usa la regla general: si cambiás algo, queda como excepción)</small>'} <button type="button" class="chip" data-acc="gen">Editar la regla general</button>`;
  const sw=Object.values(R.mix).reduce((a,b)=>a+b,0);
  $('li-roll').value=R.roll;$('li-roll-o').textContent=R.roll+'%';
  INS.forEach(([id])=>{$('li-'+id).value=R.mix[id]||0;$('li-'+id+'-o').textContent=(R.mix[id]||0)+'%'});
  $('li-suma').textContent=sw===100?'':`La mezcla suma ${sw}%: se reparte en proporción.`}
function editar(f){const R=sel<0?gen:(exc[sel]||(exc[sel]={roll:gen.roll,mix:{...gen.mix}}));f(R);panel();dibujar()}
const raiz=$('li');
$('li-ctr').innerHTML=`<label>Se renueva <output id="li-roll-o"></output><input type="range" id="li-roll" min="0" max="150" step="5"><small>% de lo que vence; más de 100% suma pesos al colchón</small></label>`+
  INS.map(([id,n,t,pl])=>`<label>${n} <output id="li-${id}-o"></output><input type="range" id="li-${id}" min="0" max="100" step="5"><small>hoy ${nf(tasa(t,pl),1)}%${t==='cer'?' + CER':t==='dl'?' + dólar':' anual'}</small></label>`).join('');
$('li-pre').innerHTML='<span>Probá:</span>'+Object.entries(PRE).map(([k,[n]])=>`<button type="button" class="chip" data-pre="${k}">${n}</button>`).join('');
raiz.addEventListener('input',e=>{const id=e.target.id||'';if(id==='li-roll')editar(R=>R.roll=+e.target.value);else if(id.startsWith('li-')&&INS.some(x=>'li-'+x[0]===id))editar(R=>R.mix[id.slice(3)]=+e.target.value);else if(id==='li-col'){colchon0=+e.target.value||0;dibujar()}});
raiz.addEventListener('change',e=>{const m=e.target.dataset.roll;if(m!=null){sel=+m;editar(R=>R.roll=+e.target.value||0)}});
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-pre],[data-acc],[data-esc],g[data-m],tr[data-m]');if(!b||e.target.tagName==='INPUT')return;
  if(b.dataset.pre){editar(R=>R.mix={...PRE[b.dataset.pre][1]})}
  else if(b.dataset.acc==='quitar'){delete exc[sel];panel();dibujar()}
  else if(b.dataset.acc==='gen'){sel=-1;panel();dibujar()}
  else if(b.dataset.esc){esc=b.dataset.esc;raiz.querySelectorAll('[data-esc]').forEach(c=>c.classList.toggle('on',c===b));dibujar()}
  else {sel=+b.dataset.m;panel();dibujar();$('li-quien').scrollIntoView({block:'nearest',behavior:'smooth'})}});
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(dibujar,150)});
panel();dibujar();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    c = datos.get("colchon") or {"valor": 0, "fecha": "–"}
    return f"""<style>{ESTILOS}</style><section class="card" id="licitaciones"><div class="eti">Licitaciones</div><h2>Simulador de licitaciones en pesos, mes a mes</h2>
<p class="lead">Decidí cuánto se renueva de lo que vence cada mes y con qué instrumentos. Lo que emitís vuelve a vencer cuando corresponde según su plazo, con sus intereses, y ahí decidís de nuevo.</p>
<div id="li">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Armá una regla general (cuánto se renueva y con qué). Para cambiar un mes en particular, tocá su barra o su fila: queda como excepción.</span></div><div><i>→</i><span><b>Qué ves</b>Qué vence cada mes (gris: lo que ya existe; colores: lo que emitiste vos), cómo se va moviendo el colchón de pesos (línea roja) y si en algún mes no alcanza.</span></div></div>
<div class="fila"><span>Escenario:</span><button type="button" class="chip on" data-esc="mercado">Mercado</button><button type="button" class="chip" data-esc="rem">REM</button>
<label style="font-size:12.5px">Colchón de partida: $ <input type="number" id="li-col" value="{c['valor']}" step=".5" style="width:70px"> billones <small style="opacity:.7">(depósitos del Tesoro en el BCRA al {c['fecha'][8:10]}/{c['fecha'][5:7]})</small></label></div>
<div class="edita" id="li-quien"></div>
<div class="fila" id="li-pre"></div>
<div class="ctr" id="li-ctr"></div>
<p class="ds-ref" id="li-suma"></p>
<div class="kpis" id="li-kpis"></div>
<div class="ley"><span><i style="background:#8a8a94"></i>Lo que ya existía</span><span><i style="background:#9cc3ee"></i>LECAP 3m</span><span><i style="background:#5b9be0"></i>LECAP 6m</span><span><i style="background:#2f6fbf"></i>LECAP 12m</span><span><i style="background:#173f78"></i>BONCAP 24m</span><span><i style="background:#e3a64a"></i>CER 12m</span><span><i style="background:#b45309"></i>CER 24m</span><span><i style="background:#7b3fa0"></i>Dólar linked 6m</span><span><i style="background:var(--pierde);height:3px"></i>Colchón</span><span>· billones de pesos de cada mes</span></div>
<div id="li-graf"></div>
<p class="ds-ref" id="li-macro"></p>
<details class="detalle" open><summary>Mes a mes (podés cambiar el % de cada mes en la tabla)</summary><div class="tabla"><table id="li-tabla"></table></div></details>
<p class="mut">Vencimientos: stock al día en pesos, CER y dólar linked sin la deuda dentro del Estado (Secretaría de Finanzas y comunicados de licitación hasta el {datos.get('ultima') or '–'}). El stock está a valor de mercado de hoy; para saber cuánto se paga al vencer se lo lleva a esa fecha con la tasa de la curva para su plazo (y la inflación o la devaluación del escenario en CER y dólar linked): es una aproximación.
Lo que se emite: cada mes, lo que vence por el % que se renueva, repartido según la mezcla, a la tasa de hoy de la curva para ese plazo (tasa fija: LECAP y BONCAP; CER: tasa real + inflación; dólar linked: tasa + devaluación). Vuelve a vencer al cumplir el plazo, con sus intereses. Las LECAP pagan todo al vencer (capitalizan).
Colchón: depósitos del Tesoro en pesos en el BCRA; baja con lo que no se renueva y sube si se renueva más de lo que vence. No incluye el superávit primario, los cupones de BONCAP y CER antes del vencimiento, ni las compras de dólares del Tesoro. Las tasas de emisión no cambian con lo que se emite; en la realidad, emitir mucho de un plazo sube su tasa.</p>
</div>
<script type="application/json" id="li-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""
