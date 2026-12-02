"""Página docs/elecciones.html: ¿con qué economía gana o pierde el oficialismo? Argentina 1985-2025 y hoy."""
from __future__ import annotations

import json
import math
from pathlib import Path

BASE = Path(__file__).parent

# variables que se muestran: (clave, título, unidad, explicación)
VARS = [
    ("acel", "¿La inflación viene bajando o subiendo?", "puntos",
     "Inflación de los últimos 3 meses (anualizada) contra la de 12 meses. Negativo: viene bajando."),
    ("sal_mandato", "Salario real contra el inicio del mandato", "%",
     "¿La gente gana más o menos (descontada la inflación) que cuando asumió el gobierno?"),
    ("act_mandato", "Actividad contra el inicio del mandato", "%", "Cuánto creció la economía desde que asumió el gobierno."),
    ("act_12", "Actividad en los últimos 12 meses", "%", "Crecimiento del último año (antes de 1993, PIB del último año completo)."),
    ("sal_12", "Salario real en los últimos 12 meses", "%", "Variación del salario real en el último año."),
    ("des", "Desempleo", "%", "Tasa de desocupación (último dato publicado)."),
]

ESTILOS = r"""
#el .tira{border:1px solid var(--line);border-radius:12px;padding:10px 14px;background:var(--card);margin:10px 0}
#el .tira h4{margin:0;font-size:14px}#el .tira p{margin:2px 0 4px;font-size:12.5px;color:var(--mut)}
#el .tira .r{font-size:12.5px;margin-top:2px}#el .tira .r b{color:var(--fg)}
#el svg text{fill:var(--mut);font-size:10.5px}
#el .hall{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin:12px 0}
#el .hall div{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:var(--card);font-size:13.5px}
#el .hall b{display:block;font-size:15px;margin-bottom:3px}
#el .hoy{border:2px solid var(--acento);border-radius:12px;padding:10px 14px;margin:12px 0;background:var(--card)}
#el .hoy ul{margin:4px 0 0;padding-left:18px;font-size:14px}
#el td.si{color:var(--gana);font-weight:600}#el td.no{color:var(--pierde);font-weight:600}
"""

SCRIPT = r"""<script>(()=>{
const R=JSON.parse(document.getElementById('el-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>v==null||!isFinite(v)?'–':(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
const F=R.filas,H=R.hoy,VERDE='#2f8a4e',ROJO='#c8321e';
// una tira por variable: cada elección es un punto (verde ganó, rojo perdió; grande presidencial, chico legislativa; hueco = dudoso)
function tira([k,tit,u,exp]){const pts=F.filter(r=>r[k]!=null);if(!pts.length)return '';
  const TOPE={acel:45}[k]||1e9,cl=v=>Math.max(-TOPE,Math.min(TOPE,v));   // valores extremos (hiperinflación) al borde
  const vs=pts.map(r=>cl(r[k])).concat(H[k]!=null?[H[k]]:[]),lo=Math.min(...vs),hi=Math.max(...vs),pad=(hi-lo)*.06||1,x0=lo-pad,x1=hi+pad;
  const W=900,Hh=92,X=v=>20+(cl(v)-x0)/(x1-x0)*(W-40);
  const med=g=>{const a=pts.filter(r=>r.gano===g).map(r=>r[k]).sort((a,b)=>a-b),n=a.length;return n?(n%2?a[(n-1)/2]:(a[n/2-1]+a[n/2])/2):null};
  const mg=med(true),mp=med(false);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" style="width:100%;height:auto">`;
  if(x0<0&&x1>0)s+=`<line x1="${X(0)}" x2="${X(0)}" y1="6" y2="${Hh-20}" stroke="currentColor" opacity=".25"/>`;
  [[mg,VERDE,'mediana de los que ganaron'],[mp,ROJO,'mediana de los que perdieron']].forEach(([m,c,t])=>{if(m!=null)s+=`<line x1="${X(m)}" x2="${X(m)}" y1="6" y2="${Hh-20}" stroke="${c}" stroke-dasharray="4 3" opacity=".7" data-tip="${at(t+': '+nf(m))}"/>`});
  pts.forEach((r,i)=>{const y=r.tipo==='presidencial'?30:56,c=r.gano?VERDE:ROJO,rad=r.tipo==='presidencial'?8:5.5;
    s+=`<circle cx="${X(r[k])}" cy="${y}" r="${rad}" fill="${r.dudoso?'var(--card)':c}" stroke="${c}" stroke-width="2" opacity=".85" data-tip="${at('<b>'+r.fecha.slice(0,4)+' · '+r.tipo+'</b><br>Gobierno: '+r.gobierno+'<br>'+(r.gano?'Ganó el oficialismo':'Perdió el oficialismo')+' ('+r.ganador+')'+(r.dudoso?' · resultado discutible':'')+'<br>'+tit+': <b>'+nf(r[k])+'</b>')}"/>`;
    if(r.tipo==='presidencial')s+=`<text x="${X(r[k])}" y="${y-12}" text-anchor="middle">${r.fecha.slice(2,4)}</text>`});
  if(H[k]!=null)s+=`<path d="M${X(H[k])},64 l8,14 l-16,0 z" fill="var(--acento)" data-tip="${at('<b>Hoy</b> (último dato)<br>'+tit+': <b>'+nf(H[k])+'</b>')}"/><text x="${X(H[k])}" y="${Hh-2}" text-anchor="middle" style="fill:var(--acento);font-weight:700">hoy</text>`;
  s+=`<text x="20" y="${Hh-2}">${TOPE<1e9&&lo<=-TOPE?'≤ ':''}${nf(x0,0)}</text><text x="${W-20}" y="${Hh-2}" text-anchor="end">${nf(x1,0)} ${u}</text></svg>`;
  const lado=H[k]!=null&&mg!=null&&mp!=null?(Math.abs(H[k]-mg)<Math.abs(H[k]-mp)?'<b style="color:'+VERDE+'">más cerca de los que ganaron</b>':'<b style="color:'+ROJO+'">más cerca de los que perdieron</b>'):'';
  return `<div class="tira"><h4>${tit}</h4><p>${exp} Correlación con ganar: <b>${nf(R.corr[k],2)}</b>${R.corrP[k]!=null?' (solo presidenciales: '+nf(R.corrP[k],2)+')':''}.</p>${s}<div class="r">Ganaron: mediana ${nf(mg)} · perdieron: ${nf(mp)} · hoy: <b>${nf(H[k])}</b> → ${lado}</div></div>`}
$('el-tiras').innerHTML=R.vars.map(tira).join('');
// tabla
const C=[['inf_12','Inflación 12m'],['acel','Bajando (−) / subiendo (+)'],['act_12','Actividad 12m'],['act_mandato','Actividad desde que asumió'],['sal_12','Salario real 12m'],['sal_mandato','Salario real desde que asumió'],['des','Desempleo']];
$('el-tabla').innerHTML='<tr><th>Elección</th><th>Gobierno</th><th>Oficialismo</th>'+C.map(c=>`<th class="n">${c[1]}</th>`).join('')+'</tr>'+
  F.concat([H]).map(r=>`<tr${r===H?' style="font-weight:700;background:var(--hover)"':''}><td>${r===H?'Hoy (último dato)':r.fecha.split('-').reverse().join('/')+' <small class="mut">'+r.tipo+'</small>'}</td><td>${r.gobierno}</td><td class="${r.gano==null?'':r.gano?'si':'no'}">${r.gano==null?'?':r.gano?'Ganó':'Perdió'}${r.dudoso?' *':''}</td>`+C.map(([k])=>`<td class="n">${nf(r[k])}</td>`).join('')+'</tr>').join('')})()</script>"""


def calcular() -> dict:
    import numpy as np
    import elecciones as E
    R = E.calcular()
    for r in R["filas"] + [R["hoy"]]:
        if r.get("inf_3m") is not None and r.get("inf_12") is not None:
            r["acel"] = round(100 * (math.log(1 + r["inf_3m"] / 100) - math.log(1 + r["inf_12"] / 100)), 1)
            r["linf"] = r["inf_12"]
    corr, corrP = {}, {}
    for k, *_ in VARS:
        kk = "linf_log" if k == "linf" else k
        a = [(math.log(1 + r[k] / 100) if k == "linf" else r[k], 1.0 if r["gano"] else 0.0, r["tipo"]) for r in R["filas"] if r.get(k) is not None]
        corr[k] = round(float(np.corrcoef([x for x, _, _ in a], [y for _, y, _ in a])[0, 1]), 2)
        p = [(x, y) for x, y, t in a if t == "presidencial"]
        corrP[k] = round(float(np.corrcoef(*zip(*p))[0, 1]), 2) if len(p) > 3 else None
    vars_ = sorted(VARS, key=lambda v: -abs(corr[v[0]]))
    return {**R, "corr": corr, "corrP": corrP, "vars": vars_}


def html(R: dict) -> str:
    from deuda_pagina import ESTILOS as DP_EST
    from pagina import ESTILO_UX, SCRIPT_UX
    H = {k: (f"{v:.1f}".replace(".", ",") if isinstance(v, float) else v) for k, v in R["hoy"].items()}
    Hn = R["hoy"]
    ok = lambda c: "✅" if c else "⚠️"
    datos = json.dumps(R, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Economía y elecciones</title>
<meta name="description" content="Con qué economía ganó o perdió el oficialismo en cada elección argentina desde 1985, y cómo llega hoy.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{ESTILO_UX}{DP_EST}{ESTILOS}</style></head><body>
<header class="top"><div class="top-in"><a class="marca" href="elecciones.html">Economía y elecciones <span>AR</span></a>
<nav class="nav"><a href="escenarios.html">Escenarios</a><a href="deuda.html">Deuda</a><a href="index.html">Bonos</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main id="dp"><div class="hero"><h1>¿Con qué economía gana el oficialismo?</h1>
<p class="intro">Las 21 elecciones nacionales desde 1985 (9 presidenciales y 12 legislativas): cómo llegaban la inflación, la actividad, el salario real y el desempleo el día de votar, con el último dato que se conocía. Y cómo llega hoy el gobierno a 2027.</p></div>
<section class="card" id="el"><div class="eti">Lo que dicen los datos</div><h2>Tres patrones</h2>
<div class="hall"><div><b>No importa cuánta inflación hay, sino hacia dónde va</b>Con 532% anual, el oficialismo ganó en 1985 porque venía bajando (Plan Austral). Con inflación cero, perdió en 1997.</div>
<div><b>¿Estás mejor que cuando asumió el gobierno?</b>El salario real contra el inicio del mandato es lo que más separa a los que ganan (+13% en el medio) de los que pierden (−4%). El último año pesa menos.</div>
<div><b>Las recesiones se pagan</b>1999, 2001, 2009 y 2019: la actividad venía cayendo y el oficialismo perdió. Pesa más en las presidenciales. El desempleo, en cambio, casi no separa.</div></div>
<div class="hoy"><b>Cómo llega hoy (último dato publicado)</b><ul>
<li>{ok(Hn.get("acel", 0) < 0)} Inflación {"bajando" if Hn.get("acel", 0) < 0 else "subiendo"}: {H.get("inf_3m")}% anualizada en los últimos 3 meses contra {H.get("inf_12")}% en 12 meses.</li>
<li>{ok((Hn.get("sal_mandato") or 0) > 0)} Salario real {H.get("sal_mandato")}% contra diciembre de 2023.</li>
<li>{ok((Hn.get("act_mandato") or 0) > 0)} Actividad {H.get("act_mandato")}% desde el inicio del mandato.</li>
<li>{ok((Hn.get("act_12") or 0) > 0)} Actividad {H.get("act_12")}% en los últimos 12 meses{"" if (Hn.get("act_12") or 0) > 0 else ": es la señal en contra, y en las presidenciales es de las que más pesan"}.</li></ul></div>
<h3>Variable por variable (ordenadas por cuánto separan a los que ganan de los que pierden)</h3>
<p class="ley"><span><i style="background:#2f8a4e;border-radius:50%"></i>Ganó el oficialismo</span><span><i style="background:#c8321e;border-radius:50%"></i>Perdió</span><span>Arriba (grande, con el año): presidenciales · abajo (chico): legislativas · hueco: resultado discutible</span><span><i style="background:var(--acento)"></i>Hoy</span></p>
<div id="el-tiras"></div>
<details class="det"><summary>La tabla completa</summary><div class="tabla"><table id="el-tabla"></table></div>
<p class="ds-ref">* Discutibles: 2003 (Duhalde no había sido electo; el PJ fue con tres candidatos), 2009 y 2013 (el oficialismo salió primero en el país pero perdió Buenos Aires y se leyó como derrota).</p></details>
<p class="mut">Último dato publicado antes de votar: inflación con un mes de demora, actividad y salarios con dos, desempleo con tres. Inflación: INDEC vía BCRA; 2007-2016, IPC de San Luis (el INDEC estaba intervenido). Actividad: EMAE desestacionalizado (desde 1993; antes, PIB anual del Banco Mundial). Salarios: salario real 1985-89, salario industrial por obrero 1990-2001, salarios privados registrados 2001-2016 e índice de salarios del INDEC desde 2016, empalmados por variación; el salario contra el inicio del mandato no se calcula para mandatos que empiezan en la hiperinflación (1989-90). Desempleo: EPH (anual hasta 2002, trimestral desde 2003).
Correlación: entre la variable y ganar (1) o perder (0), en las 21 elecciones. Son pocos casos: sirven para ver patrones, no para calcular probabilidades. La economía no lo explica todo (candidatos, oposición unida o dividida, escándalos).</p>
</section></main>
<script type="application/json" id="el-datos">{datos}</script>{SCRIPT}{SCRIPT_UX}</body></html>"""


def escribir() -> None:
    (BASE / "docs" / "elecciones.html").write_text(html(calcular()), encoding="utf-8")
    print("página: elecciones.html")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    escribir()
