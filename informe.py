"""Informe de cada licitación (para research): qué se colocó, a qué tasa contra el mercado, cuánta demanda hubo
y cómo cambia contra las licitaciones anteriores. Todo sale de los comunicados oficiales (stock_diario.leer_comunicados)
y de los precios de cierre del día anterior (datos/historial.csv).
"""
from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
CURVA = {"pesos_fija": "fija", "cer": "cer", "dolar_linked": "dl"}
ELECCIONES = "2027-10-31"          # lo que vence después de las elecciones presidenciales de 2027


def _mercado() -> dict:
    """{fecha: {tipo: [(md, tir, ticker)]}} con los cierres guardados."""
    out: dict = {}
    f = BASE / "datos" / "historial.csv"
    if not f.exists():
        return out
    for r in csv.DictReader(f.open(encoding="utf-8")):
        t = CURVA.get(r["curva"])
        try:
            md, tir = float(r["md"]), float(r["tir"])
        except (TypeError, ValueError):
            continue
        if t and md > 0.02:                      # lo que vence en días no sirve para comparar tasas
            out.setdefault(r["fecha_precio"], {}).setdefault(t, []).append((md, tir, r["ticker"]))
    for d in out.values():
        for v in d.values():
            v.sort()
    return out


def _interp(pts: list, md: float) -> float | None:
    """TIR de mercado a esa duración: interpolación lineal; fuera del tramo, solo si está cerca (0,15 años)."""
    if len(pts) < 2:
        return None
    if md < pts[0][0]:
        return pts[0][1] if pts[0][0] - md < .15 else None
    for a, b in zip(pts, pts[1:]):
        if md <= b[0]:
            return a[1] + (b[1] - a[1]) * (md - a[0]) / (b[0] - a[0]) if b[0] > a[0] else a[1]
    return pts[-1][1] if md - pts[-1][0] < .15 else None


def exportar(sd: dict | None, colchon: dict | None = None) -> dict | None:
    import stock_diario as SD
    com = [c for c in SD.leer_comunicados() if c.get("total_ve") and c.get("ofertado_ve")][-12:]
    if not com:
        return None
    mk = _mercado()
    fechas_mk = sorted(mk)
    lic = []
    for c in com:
        f0 = date.fromisoformat(c["fecha"])
        antes = [x for x in fechas_mk if x < c["fecha"]]
        dia_mk = antes[-1] if antes and (f0 - date.fromisoformat(antes[-1])).days <= 5 else None
        curvas = mk.get(dia_mk, {}) if dia_mk else {}
        tc = c.get("tc") or 1
        ins = []
        for x in c["instrumentos"]:
            if not x.get("vto") or x.get("canje"):
                continue
            ve = x["ve_adj"] if x.get("ve_mon") == "$" and x.get("ve_adj") else (x["vno_adj"] * tc if x["moneda"] in ("usd", "dl") else x["vno_adj"])
            dias = (date.fromisoformat(x["vto"]) - f0).days
            t = "dual" if "DUAL" in x["nombre"].upper() else x["moneda"]
            tir = x.get("tirea")
            m = None
            if tir is not None and t in ("fija", "cer", "dl") and curvas.get(t):
                pts = curvas[t]
                igual = next((p for p in pts if p[2] == x["ticker"]), None)
                m = igual[1] if igual else _interp(pts, dias / 365 / (1 + tir / 100))
            ins.append({"tk": x["ticker"], "t": t, "nueva": x["nueva"], "vto": x["vto"], "d": dias, "ve": round(ve / 1e6, 4),
                        "cob": round(x["vno_of"] / x["vno_adj"], 2) if x.get("vno_adj") else None, "tir": tir, "tem": x.get("tem"),
                        "mk": round(m, 2) if m is not None else None, "pr": bool(x.get("prorrateo"))})
        lic.append({"f": c["fecha"], "of": round(c["ofertado_ve"] / 1e6, 3), "adj": round(c["total_ve"] / 1e6, 3), "n": c.get("ofertas"),
                    "tc": c.get("tc"), "dia_mk": dia_mk, "ins": ins,
                    "curvas": {t: [[round(p[0] * 365 * (1 + p[1] / 100)), round(p[1], 2), p[2]] for p in v] for t, v in curvas.items()}})
    # lo que viene: vencimientos en pesos de los próximos 15 días (sin la deuda dentro del Estado)
    prox = []
    if sd:
        hoy = date.fromisoformat(sd["hoy"])
        hasta = (hoy + timedelta(days=15)).isoformat()
        for s in sd["stock"]:
            if not s["dentro_del_estado"] and s["moneda"] not in ("Dólares", "Euros", "Yenes") and sd["hoy"] <= s["vto"] <= hasta:
                prox.append({"tk": s["ticker"] or ("BONCAP dual" if "DUAL" in s["nombre"].upper() else s["nombre"][:30]), "vto": s["vto"], "b": round(s["usd_hoy"] * sd["tc_hoy"] / 1e6, 3), "mon": s["moneda"]})
        prox.sort(key=lambda p: p["vto"])
    return {"lic": lic, "elecciones": ELECCIONES, "prox": prox, "colchon": colchon, "hoy": sd["hoy"] if sd else date.today().isoformat()}


ESTILOS = r"""
#inf .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#inf .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#inf .fila{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0}
#inf .kpis{grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
#inf .kpi span em{font-style:normal;font-weight:700}
#inf .sel{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 12px}
#inf .kpi span .up{color:var(--gana)}#inf .kpi span .dn{color:var(--pierde)}
#inf .hist{display:grid;grid-template-columns:72px 1fr 64px 64px 70px;gap:6px 10px;align-items:center;font-size:12.5px}
#inf .hist>.h{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.04em}
#inf .hist .r{cursor:pointer;display:contents}#inf .hist .r>*{padding:3px 0}
#inf .hist .r.on>*{font-weight:700}
#inf .hist .bar{display:flex;height:16px;border-radius:5px;overflow:hidden;background:var(--hover)}
#inf .hist .bar i{display:block;height:100%}
#inf .hist .n{text-align:right;font-variant-numeric:tabular-nums}
#inf .txt{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card);font-size:14px;line-height:1.55}
#inf .txt p{margin:0 0 6px}
#inf td.pos{color:var(--pierde)}#inf td.neg{color:var(--gana)}
#inf .dos{display:grid;grid-template-columns:1.1fr .9fr;gap:18px}@media(max-width:800px){#inf .dos{grid-template-columns:1fr}}
#inf svg text{fill:var(--mut);font-size:11px}
"""

SCRIPT = r"""<script>(()=>{
const E=JSON.parse(document.getElementById('inf-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const fc=f=>f.slice(8,10)+'/'+f.slice(5,7)+'/'+f.slice(2,4);
const TIPO={fija:['Tasa fija','#2f6fbf'],cer:['CER','#d08a2c'],tamar:['TAMAR','#2f8a4e'],dl:['Dólar linked','#7b3fa0'],dual:['Dual TAMAR / dólar linked','#4b8f8c'],usd:['Dólares','#8a8a94']};
const L=E.lic;let i=L.length-1,curva='fija';
// indicadores de una licitación
function ind(x){const tot=x.ins.reduce((a,b)=>a+b.ve,0)||1;const mix={};x.ins.forEach(z=>mix[z.t]=(mix[z.t]||0)+z.ve/tot*100);
  const plazo=x.ins.reduce((a,b)=>a+b.d*b.ve,0)/tot,post=x.ins.filter(z=>z.vto>E.elecciones).reduce((a,b)=>a+b.ve,0)/tot*100;
  const cm=x.ins.filter(z=>z.mk!=null&&z.tir!=null&&z.t!=='dl'),vm=cm.reduce((a,b)=>a+b.ve,0);
  const prem=vm?cm.reduce((a,b)=>a+(b.tir-b.mk)*100*b.ve,0)/vm:null;
  return {tot,mix,plazo,post,prem,cob:x.of/x.adj,cubre:vm/tot*100}}
const I=L.map(ind);
const delta=(a,b,d,suf,mejorSube)=>{if(b==null||a==null)return '';const v=a-b;if(Math.abs(v)<Math.pow(10,-d)/2)return ' · igual que la anterior';
  const c=(v>0)===mejorSube?'up':'dn';return ` · <em class="${c}">${v>0?'+':'−'}${nf(Math.abs(v),d)}${suf}</em> vs la anterior`};
function kpis(){const x=L[i],k=I[i],p=i>0?I[i-1]:null,pl=i>0?L[i-1]:null;
  $('inf-kpis').innerHTML=`<div class="kpi"><small>Adjudicado</small><b>$ ${nf(x.adj,2)} billones</b><span>ofertado $ ${nf(x.of,2)} billones${delta(x.adj,pl&&pl.adj,2,' bill.',true)}</span></div>
  <div class="kpi"><small>Demanda: ofertado por cada $ adjudicado</small><b>${nf(k.cob,2)}</b><span>${x.n?nf(x.n,0)+' ofertas':''}${delta(k.cob,p&&p.cob,2,'',true)}</span></div>
  <div class="kpi"><small>Plazo promedio de lo colocado</small><b>${nf(k.plazo,0)} días</b><span>${nf(k.plazo/30.4,1)} meses${delta(k.plazo,p&&p.plazo,0,' días',true)}</span></div>
  <div class="kpi"><small>Vence después de las elecciones de 2027</small><b>${nf(k.post,0)}%</b><span>de lo colocado${delta(k.post,p&&p.post,0,' pp',true)}</span></div>
  <div class="kpi"><small>Tasa de corte contra el mercado</small><b>${k.prem==null?'–':(k.prem>0?'+':'')+nf(k.prem,0)+' pb'}</b><span>${k.prem==null?'sin precios del día anterior':'tasa fija y CER, ponderado; + = el Tesoro pagó más que el mercado ('+nf(k.cubre,0)+'% de lo colocado)'}</span></div>`}
function tabla(){const x=L[i];
  $('inf-tabla').innerHTML='<tr><th>Instrumento</th><th>Tipo</th><th>Vence</th><th class="n">Colocado (billones)</th><th class="n">% del total</th><th class="n">Ofertado / adjudicado</th><th class="n">TEM</th><th class="n">TIREA de corte</th><th class="n">Mercado día anterior</th><th class="n">Diferencia</th></tr>'+
  x.ins.map(z=>{const df=z.mk!=null&&z.tir!=null?(z.tir-z.mk)*100:null;
    return `<tr><td><b>${z.tk}</b> <small class="mut">${z.nueva?'nueva':'reapertura'}${z.pr?' · prorrateo':''}</small></td><td><i style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${TIPO[z.t][1]};margin-right:5px"></i>${TIPO[z.t][0]}</td>
    <td>${fc(z.vto)} <small class="mut">${nf(z.d,0)} días</small></td><td class="n">${nf(z.ve,2)}</td><td class="n">${nf(z.ve/I[i].tot*100,0)}%</td><td class="n">${z.cob!=null?nf(z.cob,2):'–'}</td>
    <td class="n">${z.tem!=null?nf(z.tem,2)+'%':'–'}</td><td class="n">${z.tir!=null?nf(z.tir,2)+'%':'–'}${z.t==='cer'||z.t==='dl'?' <small class="mut">+'+(z.t==='cer'?'CER':'dólar')+'</small>':''}</td>
    <td class="n">${z.mk!=null?nf(z.mk,2)+'%':'–'}</td><td class="n ${df==null||z.t==='dl'?'':df>0?'pos':'neg'}"${z.t==='dl'&&df!=null?' style="opacity:.55" data-tip="El dólar linked casi no se opera en el secundario: la diferencia es solo una referencia y no entra en el promedio."':''}>${df==null?'–':(df>0?'+':'')+nf(df,0)+' pb'}</td></tr>`}).join('')}
function historia(){const tipos=Object.keys(TIPO);
  $('inf-hist').innerHTML='<div class="h">Licitación</div><div class="h">Qué se colocó (% por tipo)</div><div class="h n">Billones</div><div class="h n">Demanda</div><div class="h n">Plazo</div>'+
  L.map((x,j)=>{const k=I[j];return `<div class="r${j===i?' on':''}" data-j="${j}"><div>${fc(x.f)}</div><div class="bar">${tipos.filter(t=>k.mix[t]).map(t=>`<i style="width:${k.mix[t]}%;background:${TIPO[t][1]}" data-tip="${at('<b>'+TIPO[t][0]+'</b><br>'+nf(k.mix[t],0)+'% de lo colocado el '+fc(x.f)+'<br>$ '+nf(k.mix[t]*k.tot/100,2)+' billones')}"></i>`).join('')}</div>
  <div class="n">${nf(x.adj,1)}</div><div class="n" style="color:var(${k.cob<1.15?'--pierde':'--fg'})">${nf(k.cob,2)}</div><div class="n">${nf(k.plazo,0)} d</div></div>`}).join('');
  $('inf-ley').innerHTML=tipos.map(t=>`<span><i style="background:${TIPO[t][1]}"></i>${TIPO[t][0]}</span>`).join('')+'<span>· demanda en rojo: menos de 1,15</span>'}
// la curva del día anterior (gris) y las tasas de corte (color)
function grafico(){const x=L[i],mk=(x.curvas||{})[curva]||[],cut=x.ins.filter(z=>z.t===curva&&z.tir!=null);
  const disp=Object.keys(TIPO).filter(t=>['fija','cer','dl'].includes(t)&&x.ins.some(z=>z.t===t));
  if(!disp.includes(curva)&&disp.length){curva=disp[0];return grafico()}
  $('inf-curva-sel').innerHTML=disp.map(t=>`<button type="button" class="chip${t===curva?' on':''}" data-cv="${t}">${TIPO[t][0]}</button>`).join('');
  const pts=mk.map(p=>[p[0],p[1],p[2],0]).concat(cut.map(z=>[z.d,z.tir,z.tk,1]));
  if(!pts.length){$('inf-curva').innerHTML='<p class="mut">Sin datos.</p>';return}
  const W=560,Hh=260,ml=44,mr=14,mt=14,mb=30,xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
  const x0=0,x1=Math.max(...xs)*1.08,y0=Math.floor(Math.min(...ys)-1),y1=Math.ceil(Math.max(...ys)+1);
  const X=v=>ml+(v-x0)/(x1-x0)*(W-ml-mr),Y=v=>mt+(y1-v)/(y1-y0)*(Hh-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" style="width:100%;height:auto">`;const st=Math.max(1,Math.ceil((y1-y0)/6));
  for(let v=y0;v<=y1;v+=st)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end">${v}%</text>`;
  const sx=x1>700?180:x1>300?90:30;for(let v=0;v<=x1;v+=sx)s+=`<text x="${X(v)}" y="${Hh-10}" text-anchor="middle">${v}</text>`;
  s+=`<text x="${W-mr}" y="${Hh-10}" text-anchor="end">días al vencimiento</text>`;
  const m=mk.slice().sort((a,b)=>a[0]-b[0]);if(m.length>1)s+=`<polyline fill="none" stroke="#8a8a94" stroke-width="1.5" opacity=".6" points="${m.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  m.forEach(p=>s+=`<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="3.5" fill="#8a8a94" data-tip="${at('<b>'+p[2]+'</b> (mercado, '+fc(x.dia_mk)+')<br>TIREA '+nf(p[1],2)+'%<br>'+p[0]+' días')}"/>`);
  cut.forEach(z=>{s+=`<circle cx="${X(z.d)}" cy="${Y(z.tir)}" r="7" fill="${TIPO[curva][1]}" stroke="var(--card)" stroke-width="2" data-tip="${at('<b>'+z.tk+'</b> (licitación '+fc(x.f)+')<br>TIREA de corte '+nf(z.tir,2)+'%'+(z.mk!=null?'<br>mercado '+nf(z.mk,2)+'% → '+((z.tir-z.mk)>0?'+':'')+nf((z.tir-z.mk)*100,0)+' pb':'')+'<br>$ '+nf(z.ve,2)+' billones · '+z.d+' días')}"/>
    <text x="${X(z.d)+9}" y="${Y(z.tir)-8}" style="fill:var(--fg);font-weight:700">${z.tk}</text>`});
  $('inf-curva').innerHTML=s+'</svg>'+(x.dia_mk?'':'<p class="mut">No hay precios guardados del día anterior a esta licitación (el registro diario empieza el 06/11/2026).</p>')}
// texto automático: solo hechos, para copiar en un informe o un posteo
function texto(){const x=L[i],k=I[i],p=i>0?I[i-1]:null,pl=i>0?L[i-1]:null;const tipos=Object.entries(k.mix).sort((a,b)=>b[1]-a[1]);
  const fr=[];
  fr.push(`En la licitación del ${fc(x.f)} el Tesoro adjudicó $ ${nf(x.adj,2)} billones, con ofertas por $ ${nf(x.of,2)} billones (${nf(k.cob,2)} pesos ofertados por cada peso adjudicado${x.n?'; '+nf(x.n,0)+' ofertas':''})${pl?`; en la anterior (${fc(pl.f)}) había adjudicado $ ${nf(pl.adj,2)} billones con una demanda de ${nf(p.cob,2)}`:''}.`);
  fr.push(`Por tipo: ${tipos.map(([t,v])=>TIPO[t][0].replace(/^(Tasa|Dólar|Dólares|Dual)/,m=>m.toLowerCase())+' '+nf(v,0)+'%').join(', ')}. Plazo promedio de lo colocado: ${nf(k.plazo,0)} días${p?` (${nf(p.plazo,0)} en la anterior)`:''}; el ${nf(k.post,0)}% vence después de las elecciones de 2027.`);
  const tf=x.ins.filter(z=>z.t==='fija'&&z.tem!=null);if(tf.length)fr.push(`Tasa fija: ${tf.map(z=>z.tk+' a TEM '+nf(z.tem,2)+'% (TIREA '+nf(z.tir,2)+'%)').join('; ')}.`);
  const cer=x.ins.filter(z=>z.t==='cer'&&z.tir!=null);if(cer.length)fr.push(`CER: ${cer.map(z=>z.tk+' a CER + '+nf(z.tir,2)+'%').join('; ')}.`);
  if(k.prem!=null)fr.push(`Contra los precios de cierre del día anterior, las tasas de corte quedaron en promedio ${Math.abs(k.prem)<5?'en línea con el mercado':nf(Math.abs(k.prem),0)+' pb '+(k.prem>0?'por encima':'por debajo')+' del mercado'} (tasa fija y CER, ponderado por monto: ${nf(k.cubre,0)}% de lo colocado).`);
  const pr=x.ins.filter(z=>z.pr);if(pr.length)fr.push(`Hubo prorrateo en ${pr.map(z=>z.tk).join(', ')}: la demanda a la tasa de corte superó lo que se adjudicó.`);
  if(i===L.length-1&&E.prox.length){const tot=E.prox.reduce((a,b)=>a+b.b,0);fr.push(`En los próximos 15 días vencen en pesos unos $ ${nf(tot,1)} billones (${E.prox.map(z=>z.tk).slice(0,6).join(', ')})${E.colchon?`; los depósitos del Tesoro en el BCRA eran $ ${nf(E.colchon.valor,1)} billones al ${fc(E.colchon.fecha)}`:''}.`)}
  $('inf-txt').innerHTML=fr.map(f=>'<p>'+f+'</p>').join('');
  window.DEUDA=window.DEUDA||{};DEUDA.informe={fecha:x.f,texto:fr.join(' '),filas:x.ins.map(z=>[z.tk,TIPO[z.t][0],z.vto,z.d,+z.ve.toFixed(3),z.cob,z.tem,z.tir,z.mk,z.mk!=null&&z.tir!=null?Math.round((z.tir-z.mk)*100):null]),
    hist:L.map((y,j)=>[y.f,y.adj,y.of,+I[j].cob.toFixed(2),Math.round(I[j].plazo),Math.round(I[j].post),I[j].prem==null?null:Math.round(I[j].prem)].concat(Object.keys(TIPO).map(t=>Math.round(I[j].mix[t]||0))))}}
function todo(){$('inf-sel').innerHTML=L.map((x,j)=>`<button type="button" class="chip${j===i?' on':''}" data-i="${j}">${fc(x.f)}</button>`).join('');kpis();tabla();historia();grafico();texto()}
const raiz=$('inf');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-i],[data-j],[data-cv],#inf-copiar');if(!b)return;
  if(b.id==='inf-copiar'){navigator.clipboard&&navigator.clipboard.writeText($('inf-txt').innerText).then(()=>{b.textContent='Copiado ✓';setTimeout(()=>b.textContent='Copiar texto',1500)});return}
  if(b.dataset.cv){curva=b.dataset.cv;grafico();return}
  i=+(b.dataset.i??b.dataset.j);todo()});
todo()})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    return f"""<style>{ESTILOS}</style><section class="card" id="lic-informe"><div class="eti">Research</div><h2>Informe de cada licitación</h2>
<p class="lead">Qué colocó el Tesoro, a qué tasa contra el mercado y con cuánta demanda, comparado con las licitaciones anteriores. Elegí la licitación; el texto de abajo se arma solo.</p>
<div id="inf">
<div class="sel" id="inf-sel"></div>
<div class="kpis" id="inf-kpis"></div>
<h3>Instrumento por instrumento</h3>
<div class="tabla"><table id="inf-tabla"></table></div>
<div class="dos"><div><h3>Tasas de corte contra la curva del día anterior</h3><div class="fila" id="inf-curva-sel"></div><div id="inf-curva"></div>
<p class="ds-ref">Gris: los bonos en el mercado al cierre del día anterior. Color: la tasa de corte de cada instrumento licitado. Un punto arriba de la curva quiere decir que el Tesoro pagó más de lo que pedía el mercado.</p></div>
<div><h3>Las últimas licitaciones</h3><div class="hist" id="inf-hist"></div><div class="ley" id="inf-ley" style="margin-top:8px"></div>
<p class="ds-ref">Tocá una fila para ver esa licitación. Demanda: pesos ofertados por cada peso adjudicado. Plazo: promedio ponderado por monto, en días.</p></div></div>
<h3>Resumen para copiar</h3>
<div class="txt" id="inf-txt"></div>
<div class="fila" style="margin-top:8px"><button type="button" class="chip" id="inf-copiar">Copiar texto</button><span class="mut" style="font-size:12.5px">El Excel de la sección Exportar incluye esta licitación y la serie.</span></div>
<p class="mut">Fuente: comunicados oficiales de resultado de la Secretaría de Finanzas (montos en valor efectivo; los instrumentos en dólares, al tipo de cambio del comunicado). TIREA de corte: la que publica el comunicado (tasa fija: TIREA de la TEM de corte; CER y dólar linked: tasa real o en dólares, se suma el ajuste). Mercado del día anterior: TIREA de cierre del mismo instrumento si ya cotizaba (reaperturas); si es nuevo, interpolada en la curva de su tipo según la duración; sin comparación si queda fuera del tramo de la curva. La TAMAR y los duales no se comparan (no hay curva). El dólar linked se muestra pero no entra en el promedio: en el secundario casi no se opera y su precio puede estar desactualizado. Diferencia positiva: el Tesoro convalidó una tasa más alta que el mercado (pagó un premio para colocar); negativa: colocó más barato que el secundario.
Rollover: no se calcula, porque los comunicados no informan todo lo que vencía (canjes, rescates, tenencias del sector público); el dato lo publica la Secretaría en sus redes y se puede comparar a mano. Licitaciones de conversión (canjes) no se incluyen.</p>
</div>
<script type="application/json" id="inf-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    d = exportar(None)
    for x in d["lic"][-3:]:
        print(x["f"], x["adj"], x["of"], x["n"], x["dia_mk"])
        for z in x["ins"]:
            print("  ", z)
