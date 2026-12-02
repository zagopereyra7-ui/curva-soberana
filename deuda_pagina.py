"""Monitor de deuda pública: docs/deuda.html (página aparte de la de bonos, pedido 02/12/2026).

Pensado para el área de deuda pública del Ministerio de Economía. Etapas 1 y 2: la deuda hoy, indicadores de riesgo
(con la historia desde 2000), qué vence (mes a mes y año a año, por moneda) e instrumento por instrumento con descarga
a Excel. Datos: deuda_datos.py (todo público, se actualiza solo). La proyección (etapas 3 y 4) va a vivir acá.
Se llama desde pagina.py con los datos que ya calculó (simulador y sostenibilidad).
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

BASE = Path(__file__).parent

ESTILOS = """
#dp .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:16px 0}
#dp .kpi{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card);box-shadow:var(--sombra)}
#dp .kpi small{display:block;color:var(--mut);font-size:12px}
#dp .kpi b{display:block;font-size:24px;margin:3px 0 1px;font-variant-numeric:tabular-nums}
#dp .kpi span{font-size:12.5px;color:var(--mut)}
.barra100{display:flex;height:30px;border-radius:8px;overflow:hidden;margin:6px 0 4px}
.barra100 span{display:flex;align-items:center;justify-content:center;color:#fff;font-size:11.5px;font-weight:600;white-space:nowrap;overflow:hidden}
.ley{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--mut);margin:4px 0 10px}.ley i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.ind td,.ind th{padding:8px 10px}.ind td:first-child{min-width:240px}
.sem{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:0}
.sem.v{background:var(--gana)}.sem.r{background:var(--pierde)}.sem.a{background:#c98a00}
.flecha{font-size:12px;color:var(--mut)}
.cascada{font-size:13.5px;line-height:1.55;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin:0 0 8px}
.ind tr.sub td{font-size:13px;color:var(--mut);padding-top:3px;padding-bottom:3px}.ind tr.sub td:first-child{padding-left:28px}
.filtros{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.filtros select,.filtros input{font:inherit;font-size:13.5px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 9px}
.tabla-scroll{max-height:520px;overflow:auto;border:1px solid var(--line);border-radius:12px}
.tabla-scroll table{margin:0;width:100%}.tabla-scroll th{position:sticky;top:0;background:var(--card);z-index:1}
.boton{display:inline-block;font-size:13.5px;font-weight:600;padding:7px 13px;border-radius:9px;border:1px solid var(--acento);color:var(--acento);text-decoration:none}
.graf svg{display:block;width:100%}
/* ---- prolijidad (03/12) ---- */
#dp .card{padding:14px 30px 26px}
#dp .card h2{font-size:22px;margin:4px 0 4px}
#dp .ds-ref{font-size:13px;color:var(--mut);margin:4px 0 8px;max-width:820px}
#dp .card .lead{font-size:14.5px;margin:0 0 14px;max-width:760px}
#dp table{font-size:13.5px}
#dp th{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);font-weight:600;background:var(--hover)}
#dp tr:nth-child(even) td{background:color-mix(in srgb,var(--hover) 45%,transparent)}
#dp td,#dp th{padding:7px 10px}
.resumen{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acento);border-radius:14px;padding:14px 20px;margin:12px 0 4px;box-shadow:var(--sombra)}
.resumen h2{font-size:15px;margin:0 0 6px;text-transform:uppercase;letter-spacing:.06em;color:var(--acento)}
.resumen ul{margin:0;padding-left:18px}.resumen li{margin:5px 0;font-size:14.5px;line-height:1.5}
details.nota{margin-top:14px}
#proyeccion .fila:has([data-a]),#proyeccion #ds-abctl,#proyeccion details.mas,#proyeccion h3:has(+#ds-venc-txt),#proyeccion #ds-venc-txt,#proyeccion .ley:has(+#ds-venc),#proyeccion #ds-venc{display:none!important}
#informe{display:none}
@media print{body.imprimiendo>*:not(#informe){display:none!important}body.imprimiendo #informe{display:block;font:10.5px/1.4 Inter,Arial,sans-serif;color:#111}
#informe h1{font-size:16px;margin:0 0 2px}#informe h2{font-size:12.5px;margin:10px 0 3px}#informe p{margin:3px 0}#informe .m{color:#555;font-size:9.5px}
#informe .k{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:6px 0}#informe .k div{border:1px solid #ccc;border-radius:6px;padding:4px 6px}#informe .k small{display:block;color:#555;font-size:9px}#informe .k b{font-size:13px}
#informe table{width:100%;border-collapse:collapse;margin:2px 0 4px}#informe td,#informe th{border-bottom:1px solid #ddd;padding:2px 4px;text-align:left;font-size:9.5px}
@page{size:A4;margin:12mm}}
#dp td.n,#dp th.n{text-align:right;font-variant-numeric:tabular-nums}
#dp table{width:100%;border-collapse:collapse}#dp td,#dp th{border-bottom:1px solid var(--line)}
"""

SCRIPT = r"""<script>(()=>{
const D=JSON.parse(document.getElementById('dp-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>v==null?'–':(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const A=D.acreedores,pibUSD=A.total[0]/A.total[1]*100;   // millones de US$
// ---------- historia de indicadores ----------
const H=D.historia,per=H.periodos,sel=$('dp-hsel');
const ETI=k=>k.replace('Como % del PIB | ','% del PIB · ').replace(/Como % Deuda Bruta.*?\| /,'% de la deuda · ').replace('Como % de Reservas | ','% de las reservas · ').replace('Como % de Exportaciones | ','% de las exportaciones · ').replace('Como % de los Recursos Tributarios | ','% de la recaudación · ').replace(' de la Administración Central','').replace(' (3)','').replace('Vida Promedio de la Deuda Bruta','Vida promedio (años)');
sel.innerHTML=Object.keys(H.series).filter(k=>!/Excluida la elegible/.test(k.split(' | ')[1]||'')).map(k=>`<option value="${k}">${ETI(k)}</option>`).join('');
sel.value=Object.keys(H.series).find(k=>/PIB \| Deuda Bruta de la Administración Central$/.test(k))||sel.options[0].value;
function hgraf(){const k=sel.value,vs=H.series[k],anios=/años/.test(ETI(k)),f=v=>anios?v:v*100,pts=per.map((p,i)=>[p,vs[i]]).filter(p=>p[1]!=null);
  const g=$('dp-hgraf'),W=Math.max(g.clientWidth,300),H2=260,ml=44,mr=10,mt=14,mb=28,ys=pts.map(p=>f(p[1])),y1=Math.max(...ys)*1.1,X=i=>ml+i/(pts.length-1)*(W-ml-mr),Y=v=>mt+(y1-v)/y1*(H2-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H2}" role="img" aria-label="${ETI(k)}">`;
  for(let i=0;i<=4;i++){const v=y1*i/4;s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${nf(v,anios?1:0)}${anios?'':'%'}</text>`}
  pts.forEach((p,i)=>{if(i%3===0||i===pts.length-1)s+=`<text x="${X(i)}" y="${H2-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${p[0].replace('1er. Trim. ','I-').replace('2do. Trim. ','II-').replace('3er. Trim. ','III-')}</text>`});
  s+=`<polyline fill="none" stroke="var(--acento)" stroke-width="2.4" points="${pts.map((p,i)=>X(i)+','+Y(f(p[1]))).join(' ')}"/>`;
  pts.forEach((p,i)=>s+=`<circle cx="${X(i)}" cy="${Y(f(p[1]))}" r="2.6" fill="var(--acento)"><title>${p[0]}: ${nf(f(p[1]),1)}${anios?' años':'%'}</title></circle>`);
  const u=pts[pts.length-1];s+=`<text x="${X(pts.length-1)-4}" y="${Y(f(u[1]))-8}" text-anchor="end" font-size="12" font-weight="700" fill="var(--acento)">${nf(f(u[1]),1)}${anios?'':'%'}</text>`;
  g.innerHTML=s+'</svg>'}
sel.addEventListener('change',hgraf);
// ---------- vencimientos mes a mes ----------
function venc(){const g=$('dp-venc'),W=Math.max(g.clientWidth,300),H2=230,ml=40,mr=8,mt=16,mb=26;
  const T=D.pagos_usd,meses=T?T.meses:[],ins=D.instrumentos.filter(x=>!x.dentro_del_estado);
  const pes=m=>ins.filter(x=>!/Dólares|Euros|Yenes/.test(x.moneda)&&(x.vencimiento||'').slice(0,7)===m).reduce((s,x)=>s+x.vn_actualizado,0);
  const capas=[['En pesos (LECAP, BONCAP, CER, dólar linked; capital)','#6ea6e6',meses.map(pes)],['En dólares: bonos (capital e intereses)','#1f5fa8',meses.map(m=>T.pagos.gb[m]+T.pagos.nuevos[m])],['En dólares: organismos','#b45309',meses.map(m=>T.pagos.org[m])]];
  const tot=meses.map((_,i)=>capas.reduce((s,c)=>s+c[2][i],0)),y1=Math.max(1000,Math.ceil(Math.max(...tot)/5000)*5000),bw=(W-ml-mr)/meses.length*.62,X=i=>ml+(i+.5)*(W-ml-mr)/meses.length,Y=v=>mt+(y1-v)/y1*(H2-mt-mb);
  const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
  let s=`<svg viewBox="0 0 ${W} ${H2}" role="img" aria-label="Vencimientos por mes y moneda">`;
  for(let v=0;v<=y1;v+=y1/5)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${nf(v/1000,0)}</text>`;
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  meses.forEach((m,i)=>{let y0=0;
    const det=ins.filter(x=>!/Dólares|Euros|Yenes/.test(x.moneda)&&(x.vencimiento||'').slice(0,7)===m).sort((a,b)=>b.vn_actualizado-a.vn_actualizado);
    const fila=(n,v)=>`<tr><td>${n}</td><td>US$ ${nf(v,0)} M</td></tr>`;
    const th=`<b>${MES[+m.slice(5)-1]} ${m.slice(0,4)}</b> · total US$ ${nf(tot[i]/1000,1)} mil M<table>`+
      (det.length?`<tr><td colspan="2"><b>En pesos</b> (se renuevan en las licitaciones)</td></tr>`+det.slice(0,8).map(x=>fila(`${x.ticker||x.nombre.slice(0,26)} · vence ${x.vencimiento.slice(8,10)}/${x.vencimiento.slice(5,7)} · ${x.moneda}`,x.vn_actualizado)).join('')+(det.length>8?`<tr><td>y ${det.length-8} más</td><td></td></tr>`:''):'')+
      `<tr><td colspan="2"><b>En dólares</b></td></tr>`+fila('Globales y Bonares (bonistas)',T.pagos.gb[m])+fila('Bonos nuevos en dólares (AO27, AO28, AN29)',T.pagos.nuevos[m])+fila('Organismos (FMI, BID, Banco Mundial…)',T.pagos.org[m])+'</table>';
    s+=`<g data-tip="${at(th)}">`;
    capas.forEach(([,c,v])=>{const x=v[i];if(x>0)s+=`<rect x="${X(i)-bw/2}" y="${Y(y0+x)}" width="${bw}" height="${Y(y0)-Y(y0+x)}" fill="${c}" opacity=".85"/>`;y0+=x});s+='</g>';
    s+=`<text x="${X(i)}" y="${Y(y0)-4}" text-anchor="middle" font-size="10.5" font-weight="600" fill="currentColor">${nf(y0/1000,1)}</text><text x="${X(i)}" y="${H2-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${MES[+m.slice(5)-1]} '${m.slice(2,4)}</text>`});
  g.innerHTML=s+'</svg>';
  $('dp-venc-ley').innerHTML=capas.map(([n,c])=>`<span><i style="background:${c}"></i>${n}</span>`).join('')+'<span>· miles de millones de US$</span>';
  const tp=capas[0][2].reduce((a,b)=>a+b,0),td=capas[1][2].reduce((a,b)=>a+b,0)+capas[2][2].reduce((a,b)=>a+b,0);
  $('dp-venc-txt').innerHTML=`En los próximos 12 meses vencen <b>US$ ${nf(tp/1000,1)} mil millones en pesos</b> y hay que pagar <b>US$ ${nf(td/1000,1)} mil millones en dólares</b> (sin la deuda dentro del Estado).`}
// ---------- tabla de instrumentos ----------
const tb=$('dp-tabla'),fm=$('dp-fmon'),ft=$('dp-ftipo'),fq=$('dp-fq'),fe=$('dp-fest');
const monedas=[...new Set(D.instrumentos.map(x=>x.moneda))],tipos=[...new Set(D.instrumentos.map(x=>x.tipo))].sort();
fm.innerHTML='<option value="">Todas las monedas</option>'+monedas.map(m=>`<option>${m}</option>`).join('');
ft.innerHTML='<option value="">Todos los tipos</option>'+tipos.map(m=>`<option>${m}</option>`).join('');
function tabla(){const q=fq.value.toLowerCase();const xs=D.instrumentos.filter(x=>(!fm.value||x.moneda===fm.value)&&(!ft.value||x.tipo===ft.value)&&(!q||x.nombre.toLowerCase().includes(q)||(x.ticker||'').toLowerCase().includes(q))&&(fe.checked||!x.dentro_del_estado)).sort((a,b)=>(a.vencimiento||'9').localeCompare(b.vencimiento||'9'));
  const tot=xs.reduce((s,x)=>s+x.vn_actualizado,0);
  tb.innerHTML='<tr><th>Bono</th><th>Instrumento (nombre oficial)</th><th>Tipo</th><th>Moneda</th><th>Vence</th><th class="n">Mill. US$</th><th class="n">% del PIB</th><th class="n">Precio hoy</th><th class="n">TIR hoy</th></tr>'+xs.map(x=>`<tr><td><b>${x.ticker||'–'}</b></td><td>${x.nombre}${x.dentro_del_estado?' <small class="mut">(dentro del Estado)</small>':''}</td><td>${x.tipo}</td><td>${x.moneda}</td><td>${(x.vencimiento||'').split('-').reverse().join('/')}</td><td class="n">${nf(x.vn_actualizado,0)}</td><td class="n">${nf(x.vn_actualizado/pibUSD*100,2)}</td><td class="n">${x.precio?nf(x.precio,2):'–'}</td><td class="n">${x.tir!=null?nf(x.tir,1)+'%':'–'}</td></tr>`).join('')+
   `<tr><td></td><td><b>Total (${xs.length})</b></td><td></td><td></td><td></td><td class="n"><b>${nf(tot,0)}</b></td><td class="n"><b>${nf(tot/pibUSD*100,1)}</b></td><td></td><td></td></tr>`}
// tipos en cascada: al elegir una moneda, solo los tipos que existen en esa moneda
function opcionesTipo(){const ts=[...new Set(D.instrumentos.filter(x=>(!fm.value||x.moneda===fm.value)&&(fe.checked||!x.dentro_del_estado)).map(x=>x.tipo))].sort(),prev=ft.value;
  ft.innerHTML='<option value="">Todos los tipos</option>'+ts.map(m=>`<option>${m}</option>`).join('');ft.value=ts.includes(prev)?prev:''}
fm.addEventListener('input',opcionesTipo);fe.addEventListener('input',opcionesTipo);opcionesTipo();
[fm,ft,fq,fe].forEach(e=>e.addEventListener('input',tabla));
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{hgraf();venc()},150)});hgraf();venc();tabla();
})()</script>"""


def _n(v, d=1):
    return "–" if v is None else f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _serie(h, patron):
    import re
    k = next((k for k in h["series"] if re.search(patron, k)), None)
    if not k:
        return None, None
    vals = h["series"][k]
    hoy = next((v for v in reversed(vals) if v is not None), None)
    # "hace un año": el último dato anual anterior (columna del año pasado)
    anual = [(p, v) for p, v in zip(h["periodos"], vals) if v is not None and p.isdigit()]
    return hoy, (anual[-1][1] if anual else None)


def html(d: dict, estrategia: str = "", sd: dict | None = None, liquidez: str = "", proyeccion: str = "") -> str:
    a = d["acreedores"]
    pib_usd = a["total"][0] / a["total"][1] * 100
    h = d["historia"]
    sup = (d.get("superavit") or {}).get("valor")
    gfn = (d["a31_total_12m"] / pib_usd * 100 - (sup or 0)) if d.get("a31_total_12m") else None
    bc = d.get("bcra") or {}
    cons = a["total"][1] - min(.95 * a["agencias"][1], bc.get("tenencias_musd", 0) / pib_usd * 100) + bc.get("pasivos_musd", 0) / pib_usd * 100
    neta = a["privados"][1] + a["elegible"][1] + a["multi"][1]
    # indicadores: (nombre, qué riesgo mide, valor hoy, valor del último año completo, unidad, umbral, mayor = más riesgo)
    ind = []
    hoy, ant = _serie(h, r"PIB \| Deuda Bruta de la Administración Central$")
    ind.append(("Deuda bruta / PIB", "Solvencia", hoy * 100, ant * 100 if ant else None, "%", 70, True))
    if gfn is not None:
        ind.append(("Necesidades brutas de financiamiento, 12 meses / PIB", "Liquidez (todo lo que vence más el déficit)", gfn, None, "%", 15, True))
    for nombre, riesgo, patron, un, mult in (
            ("Deuda en moneda extranjera / deuda total", "Cambiario", r"Deuda \| Deuda en Moneda Extranjera|Excluida.*\| Deuda en Moneda Extranjera", "%", 100),
            ("Deuda ajustable por CER / deuda total", "Inflación", r"\| Deuda Ajustable por CER", "%", 100),
            ("Deuda a tasa variable / deuda total", "Tasa de interés", r"\| Deuda con Tasa Variable", "%", 100),
            ("Vencimientos de capital a 2 años / deuda total", "Refinanciamiento", r"\| Servicios de Capital", "%", 100),
            ("Vida promedio de la deuda", "Refinanciamiento", r"\| Vida Promedio", " años", 1),
            ("Intereses pagados / PIB", "Costo", r"PIB \| Intereses Totales Pagados", "%", 100),
            ("Intereses pagados / recaudación", "Costo", r"Tributarios \| Intereses Totales Pagados", "%", 100),
            ("Deuda en moneda extranjera / reservas", "Cambiario", r"Reservas \| Deuda en Moneda Extranjera", "%", 100)):
        hoy, ant = _serie(h, patron)
        if hoy is not None:
            ind.append((nombre, riesgo, hoy * mult, ant * mult if ant is not None else None, un, None, nombre != "Vida promedio de la deuda"))
    filas = []
    for nombre, riesgo, hoy, ant, un, umbral, mayor_peor in ind:
        sem = ""
        if umbral:
            sem = '<span class="sem r"></span>' if hoy > umbral else '<span class="sem a"></span>' if hoy > umbral * .85 else '<span class="sem v"></span>'
        var = ""
        if ant is not None:
            dif = hoy - ant
            peor = (dif > 0) == mayor_peor
            var = f'<span class="flecha" style="color:var({"--pierde" if peor and abs(dif) > .05 else "--gana" if abs(dif) > .05 else "--mut"})">{"▲" if dif > 0 else "▼"} {_n(abs(dif))}{"" if un == " años" else " pp"}</span>'
        filas.append(f'<tr><td>{sem}{nombre}</td><td class="mut">{riesgo}</td><td class="n"><b>{_n(hoy)}{un}</b></td><td class="n">{_n(ant) + un if ant is not None else "–"}</td><td>{var}</td>'
                     f'<td class="mut">{"umbral FMI " + _n(umbral, 0) + "%" if umbral else ""}</td></tr>')
        if nombre.startswith("Deuda en moneda extranjera / reservas") and d.get("fx_plazo") and (d.get("reservas") or {}).get("valor"):
            res = d["reservas"]["valor"]
            for h, txt in (("12", "1 año"), ("24", "2 años"), ("36", "3 años"), ("60", "5 años")):
                filas.append(f'<tr class="sub"><td>· lo que hay que pagar en {txt}</td><td>US$ {_n(d["fx_plazo"][h] / 1000, 1)} mil M</td>'
                             f'<td class="n"><b>{_n(d["fx_plazo"][h] / res * 100, 0)}%</b></td><td></td><td></td><td class="mut">de las reservas brutas</td></tr>')
    colA = [("Agencias del Estado (BCRA, FGS, BNA)", a["agencias"][1], "#8a8a94"), ("Privados", a["privados"][1] + a["elegible"][1], "#c8321e"),
            ("Organismos (FMI, BID, BM…)", a["multi"][1], "#b45309")]
    p = d.get("monedas") or {}
    ins = d["instrumentos"]
    mon = {}
    for x in ins:
        k = "Moneda extranjera" if x["moneda"] in ("Dólares", "Euros", "Yenes") else x["moneda"]
        mon[k] = mon.get(k, 0) + x["vn_actualizado"]
    prest = a["total"][0] - sum(mon.values())
    colM = [("Moneda extranjera (bonos y letras)", mon.get("Moneda extranjera", 0), "#1f5fa8"), ("Préstamos (organismos y otros, en moneda extranjera)", prest, "#b45309"),
            ("CER", mon.get("CER", 0), "#2f8a4e"), ("Pesos tasa fija", mon.get("Pesos (tasa fija)", 0), "#6ea6e6"),
            ("Pesos tasa variable", mon.get("Pesos (tasa variable)", 0), "#7b3fa0"), ("Dólar linked", mon.get("Dólar linked", 0), "#c98a00")]
    totM = sum(v for _, v, _ in colM)
    barra = lambda cols, tot: ('<div class="barra100">' + "".join(f'<span style="width:{v / tot * 100:.2f}%;background:{c}" title="{n}: {_n(v / tot * 100)}%">{_n(v / tot * 100, 0) + "%" if v / tot > .07 else ""}</span>' for n, v, c in cols) +
                               '</div><div class="ley">' + "".join(f'<span><i style="background:{c}"></i>{n}</span>' for n, _, c in cols) + "</div>")
    v = d.get("vencimientos") or {}
    anios = v.get("anios37", [])[:10]
    pes, fx = v.get("pesos", []), v.get("fx", [])
    vfilas = "".join(f'<tr><td>{"2.º sem. " + x if i == 0 else x}</td><td class="n">{_n(pes[i] if i < len(pes) else 0, 1)}</td><td class="n">{_n(fx[i] if i < len(fx) else 0, 1)}</td>'
                     f'<td class="n"><b>{_n((pes[i] if i < len(pes) else 0) + (fx[i] if i < len(fx) else 0), 1)}</b></td></tr>' for i, x in enumerate(anios))
    datos = {k: d[k] for k in ("instrumentos", "historia", "acreedores", "pagos_usd") if k in d}
    # ---- el día a día: calendario de 90 días, demanda de las licitaciones y stock al día (stock_diario.py) ----
    dia = ""
    if sd:
        tc = sd["tc_hoy"]
        en_pesos = lambda c: c["moneda"] not in ("Dólares", "Euros", "Yenes")
        filas_cal = "".join(
            f'<tr><td>{c["fecha"][8:10]}/{c["fecha"][5:7]}</td><td>{c["que"]}</td><td>{c["moneda"]}</td>'
            f'<td class="n">{"$ " + _n(c["usd"] * tc / 1e6, 2) + " billones" if en_pesos(c) else "US$ " + _n(c["usd"], 0) + " M"}</td><td class="n">{_n(c["usd"], 0)}</td></tr>'
            for c in sd["calendario"])
        tot_p = sum(c["usd"] for c in sd["calendario"] if en_pesos(c))
        tot_d = sum(c["usd"] for c in sd["calendario"] if not en_pesos(c))
        filas_dem = "".join(
            f'<tr><td>{x["fecha"][8:10]}/{x["fecha"][5:7]}/{x["fecha"][2:4]}</td><td class="n">$ {_n(x["ofertado"] / 1e6, 2)}</td><td class="n">$ {_n(x["adjudicado"] / 1e6, 2)}</td>'
            f'<td class="n"><b style="color:var({"--pierde" if x["cobertura"] < 1.15 else "--fg"})">{_n(x["cobertura"], 2)}</b></td><td class="mut">{", ".join(x["instrumentos"][:6])}</td></tr>'
            for x in reversed(sd["demanda"][-8:]))
        mon = {}
        for x in sd["stock"]:
            if not x["dentro_del_estado"]:
                k = "Moneda extranjera" if x["moneda"] in ("Dólares", "Euros", "Yenes") else x["moneda"]
                mon[k] = mon.get(k, 0) + x["usd_hoy"]
        filas_st = "".join(f'<tr><td>{k}</td><td class="n">{_n(v / 1000, 1)}</td><td class="n">{_n(v / pib_usd * 100, 1)}%</td></tr>' for k, v in sorted(mon.items(), key=lambda kv: -kv[1]))
        n_lic = sum(1 for x in sd["stock"] if x["fuente"].startswith("licitación"))
        dia = f"""<section class="card" id="dia"><div class="eti">El día a día</div><h2>Lo que viene: los próximos 90 días</h2>
<p class="lead">Qué vence y qué hay que pagar hasta el {(date.fromisoformat(sd["hoy"]) + __import__("datetime").timedelta(days=90)).strftime("%d/%m/%Y")}, con el stock actualizado con las licitaciones (la última, del {sd["ultima_licitacion"][8:10]}/{sd["ultima_licitacion"][5:7]}).</p>
<div class="kpis"><div class="kpi"><small>Vence en pesos en 90 días</small><b>$ {_n(tot_p * tc / 1e6, 1)} billones</b><span>US$ {_n(tot_p / 1000, 1)} mil millones; se renueva en las licitaciones</span></div>
<div class="kpi"><small>Hay que pagar en dólares en 90 días</small><b>US$ {_n(tot_d / 1000, 1)} mil M</b><span>bonos en dólares con privados (sin organismos)</span></div></div>
<div class="tabla-scroll" style="max-height:360px"><table><tr><th>Fecha</th><th>Qué</th><th>Moneda</th><th class="n">Monto</th><th class="n">Mill. US$</th></tr>{filas_cal}</table></div>
<p class="ds-ref">Cómo salió cada licitación (demanda, tasas contra el mercado, plazo): <a href="#lic-informe">Informe de cada licitación</a>.</p>
<h3>Títulos y letras al día, por moneda (sin la deuda dentro del Estado)</h3>
<div class="tabla"><table><tr><th>Moneda</th><th class="n">Mil millones de US$</th><th class="n">% del PIB</th></tr>{filas_st}</table></div>
<p class="mut">Stock al día: el oficial de la Secretaría de Finanzas al {d.get("periodo", "")}, actualizado con el "valor nominal en circulación" que publica cada comunicado de licitación ({n_lic} instrumentos tomados de las licitaciones; {sd["comunicados"]} comunicados leídos). Montos en pesos a dólares al A3500 de hoy ($ {_n(tc, 2)}); valor de mercado cuando el instrumento cotiza.
No incluye canjes ni rescates posteriores a la última licitación, ni préstamos de organismos. Demanda: valor efectivo ofertado contra adjudicado de cada licitación (en rojo, menos de 1,15: poca demanda de sobra).
Rollover: no se calcula, porque los comunicados no informan todo lo que vencía en cada licitación (canjes, rescates, instrumentos de otras licitaciones) y la estimación no cerraba contra el dato publicado por el mercado.</p></section>"""
    from pagina import ESTILO_UX, SCRIPT_UX   # mismos colores y tema claro/oscuro que la página de bonos
    from estrategia import ESTILOS as ES_EST
    from liquidez import ESTILOS as LQ_EST
    from sostenibilidad import ESTILOS as SO_EST
    from sostenibilidad import ESTILOS as _so  # noqa: F401
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Monitor de deuda pública</title>
<meta name="description" content="La deuda pública argentina con datos oficiales, instrumento por instrumento: composición, indicadores de riesgo, vencimientos y proyección. Se actualiza solo.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{ESTILO_UX}{ESTILOS}{ES_EST}{LQ_EST}{SO_EST}</style></head><body>
<header class="top"><div class="top-in"><a class="marca" href="deuda.html">Monitor de deuda pública <span>AR</span></a>
<nav class="nav"><a href="#dia">90 días</a><a href="#lic-informe"><b>Licitaciones</b></a><a href="#hoy">Hoy</a><a href="#riesgo">Riesgo</a><a href="#historia">Historia</a><a href="#vence">Qué vence</a><a href="#instrumentos">Instrumentos</a><a href="#licitaciones"><b>Simulador</b></a><a href="#proyeccion">Sostenibilidad</a><a href="#exportar">Exportar</a><a href="escenarios.html">Escenarios</a><a href="elecciones.html">Elecciones</a><a href="index.html">Bonos</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main id="dp">
<div class="hero"><h1>Monitor de deuda pública</h1>
<p class="intro">La deuda de la Administración Central con datos oficiales, instrumento por instrumento. Se actualiza sola cuando la Secretaría de Finanzas publica.</p>
<div class="meta"><span>Datos al {d.get("periodo", "")}</span><span>Secretaría de Finanzas · INDEC · BCRA · Ministerio de Economía</span><span>Por <a href="https://www.linkedin.com/in/zago-pereyra-50bb212b2">Zago Pereyra</a></span></div>
<div class="kpis">
<div class="kpi"><small>Deuda bruta</small><b>{_n(a["total"][1])}% del PIB</b><span>US$ {_n(a["total"][0] / 1000, 1)} mil millones</span></div>
<div class="kpi"><small>Tesoro + BCRA</small><b>{_n(cons)}% del PIB</b><span>sin la deuda con el BCRA (Tesoro y BCRA como una sola caja)</span></div>
<div class="kpi"><small>Con privados y organismos internacionales</small><b>{_n(neta)}% del PIB</b><span>sin ninguna deuda dentro del Estado (BCRA, FGS, Banco Nación…)</span></div>
<div class="kpi"><small>Necesidades de financiamiento, 12 meses</small><b>{_n(gfn)}% del PIB</b><span>todo lo que vence, más intereses, menos el superávit</span></div>
</div>
<p class="cascada"><b>De una medida a la otra:</b> deuda bruta <b>{_n(a["total"][1])}%</b> → menos la deuda con el BCRA ({_n(a["total"][1] - cons)} pp) → <b>Tesoro + BCRA {_n(cons)}%</b> → menos la deuda con el FGS, el Banco Nación y otros organismos del Estado ({_n(cons - neta)} pp) → <b>con privados y organismos internacionales {_n(neta)}%</b>.
"Organismos internacionales" son el FMI, el BID, el Banco Mundial y otros; "organismos del Estado" son el BCRA, el FGS de la ANSES, el Banco Nación y otros entes públicos.</p></div>

{dia}
{liquidez}
<section class="card" id="hoy"><div class="eti">La deuda hoy</div><h2>Con quién y en qué moneda</h2>
<p class="lead">Quién tiene la deuda y en qué moneda está. Todo expresado en dólares, también la deuda en pesos.</p>
<h3>Por acreedor</h3>{barra(colA, sum(x for _, x, _ in colA))}
<h3>Por moneda</h3>{barra(colM, totM)}
<p class="mut">Por acreedor: presentación trimestral de la Secretaría de Finanzas. Por moneda: suma de los instrumentos (valor actualizado) y los préstamos por diferencia con el total.</p></section>

<section class="card" id="riesgo"><div class="eti">Riesgo</div><h2>Indicadores de riesgo de la deuda</h2>
<p class="lead">Los indicadores que usa un área de deuda pública para medir cuánto riesgo tiene la cartera: de refinanciamiento, de tasa, cambiario y de inflación.</p>
<div class="tabla"><table class="ind"><tr><th>Indicador</th><th>Mide el riesgo</th><th class="n">Hoy</th><th class="n">Fin del año pasado</th><th>Cambio</th><th></th></tr>{"".join(filas)}</table></div>
<p class="mut">Semáforo: umbrales del marco del FMI para países emergentes con acceso al mercado (deuda 70% del PIB, necesidades brutas de financiamiento 15% del PIB por año); amarillo desde el 85% del umbral.
"Necesidades de financiamiento": capital e intereses que vencen en los 12 meses del perfil oficial (cuadro A.3.1, incluye las LECAP que se renuevan y la deuda dentro del Estado) menos el superávit primario. Resto: cuadro A.4.7 de la Secretaría de Finanzas.
Flechas: rojo si el cambio aumenta el riesgo, verde si lo baja. Moneda extranjera por plazo: capital e intereses en moneda extranjera que vencen (bonos bono por bono, organismos según su perfil oficial; sin la deuda dentro del Estado), acumulados, contra las reservas brutas del BCRA de hoy: no es lo mismo que la deuda venza en un año que en diez.</p></section>

<section class="card" id="historia"><div class="eti">Historia</div><h2>Cómo evolucionaron, desde 2000</h2>
<p class="lead">Elegí un indicador y mirá su evolución: el canje de 2005, el desendeudamiento hasta 2011, la deuda de 2016-2019, el canje de 2020, la devaluación de 2023.</p>
<div class="filtros"><select id="dp-hsel" aria-label="Indicador"></select></div>
<div class="graf" id="dp-hgraf"></div>
<p class="mut">Fuente: Secretaría de Finanzas, cuadro A.4.7 (anual hasta el año pasado y trimestral el año en curso). En % del PIB, la deuda se mide al tipo de cambio de fin de período: el pico de 2023 es por la devaluación de diciembre.</p></section>

<section class="card" id="vence"><div class="eti">Qué vence</div><h2>Qué vence, mes a mes y año a año</h2>
<p class="lead">Lo que hay que pagar o renovar, por moneda. Sin la deuda dentro del Estado.</p>
<p id="dp-venc-txt"></p><div class="ley" id="dp-venc-ley"></div><div class="graf" id="dp-venc"></div>
<h3>Capital que vence por año (miles de millones de US$)</h3>
<p class="ds-ref">Solo la deuda que <b>existe hoy</b>. Los pesos casi desaparecen después de 2028 porque la deuda en pesos es corta (LECAP, BONCAP, CER de 1 a 2 años): lo que vence se va a renovar con deuda nueva que todavía no existe, y por eso no figura acá. Para ver cómo podría quedar, usá la estrategia de financiamiento más abajo.</p>
<div class="tabla"><table><tr><th>Año</th><th class="n">En pesos</th><th class="n">En moneda extranjera</th><th class="n">Total</th></tr>{vfilas}</table></div>
<p class="mut">Mes a mes: en pesos, el valor actualizado de cada instrumento que vence (las LECAP y BONCAP pagan además los intereses capitalizados: el pago real es algo mayor); en dólares, pagos de bonos bono por bono (capital e intereses) y organismos (perfil oficial).
Año a año: capital (cuadro A.3.7), incluida la deuda dentro del Estado. Todo al tipo de cambio de la fecha de los datos.</p></section>

<section class="card" id="instrumentos"><div class="eti">Instrumentos</div><h2>Instrumento por instrumento</h2>
<p class="lead">Todos los títulos y letras en circulación. Filtrá, buscá y bajá la tabla a Excel.</p>
<div class="filtros"><select id="dp-fmon" aria-label="Moneda"></select><select id="dp-ftipo" aria-label="Tipo"></select><input id="dp-fq" type="search" placeholder="Buscar (ej. AL30, TZX27, LECAP, 2027)" aria-label="Buscar">
<label><input type="checkbox" id="dp-fest"> incluir deuda dentro del Estado</label><a class="boton" href="datos/deuda_instrumentos.csv" download>Bajar a Excel (CSV)</a></div>
<div class="tabla-scroll"><table id="dp-tabla"></table></div>
<p class="mut">Secretaría de Finanzas, {d["fuente"]}: cuadros A.1.7 (pesos), A.1.8 (CER) y A.1.9 (moneda extranjera). Valor nominal actualizado (con CER o capitalización) en millones de US$ al tipo de cambio de la fecha de los datos. No incluye préstamos de organismos internacionales, que figuran como total en la sección "La deuda hoy". Bono, precio y TIR: los del mercado de hoy (data912), cuando el instrumento cotiza; en dólares, precio y TIR de la especie en dólares MEP; CER, TIR real; tasa fija, TIR nominal.</p></section>

{estrategia}
{proyeccion}
<section class="card" id="exportar"><div class="eti">Exportar</div><h2>Llevate el escenario</h2>
<p class="lead">Bajá todo lo que estás viendo, con tus supuestos de ahora, a Excel, o armá un informe de una página para imprimir o guardar en PDF.</p>
<div class="filtros"><button type="button" class="boton" id="ex-xls">Bajar a Excel (todas las tablas)</button><button type="button" class="boton" id="ex-pdf">Informe de una página (PDF)</button></div>
<p class="mut">El Excel trae una hoja por tabla: el simulador mes a mes (pesos y dólares), supuestos y proyección año por año, pruebas de estrés, indicadores de riesgo e instrumentos. El informe se abre en la ventana de impresión: elegí "Guardar como PDF". Ambos usan los valores que tengas cargados en cada herramienta en este momento.</p></section>
<div id="informe" aria-hidden="true"></div>
<script>addEventListener('DOMContentLoaded',()=>{{
const $=id=>document.getElementById(id),D=JSON.parse($('dp-datos').textContent);
const nf=(v,d=1)=>v==null||isNaN(v)?'–':(+v).toLocaleString('es-AR',{{minimumFractionDigits:d,maximumFractionDigits:d}});
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const hoy=new Date().toISOString().slice(0,10);
const filasDOM=sel=>[...document.querySelectorAll(sel+' tr')].map(tr=>[...tr.children].map(td=>td.innerText.replace(/\s+/g,' ').trim()));
// ---------- Excel (SpreadsheetML: Excel lo abre como libro con varias hojas, sin librerías) ----------
function celda(v){{const n=typeof v==='number'&&isFinite(v);return `<Cell><Data ss:Type="${{n?'Number':'String'}}">${{n?v:v==null?'':esc(v)}}</Data></Cell>`}}
function hoja(nombre,filas){{return `<Worksheet ss:Name="${{esc(nombre).slice(0,31)}}"><Table>${{filas.map(f=>`<Row>${{f.map(celda).join('')}}</Row>`).join('')}}</Table></Worksheet>`}}
$('ex-xls').onclick=()=>{{const X=window.DEUDA||{{}},hojas=[];
  const p=X.proy;if(p){{hojas.push(hoja('Supuestos',[['Supuesto','Valor']].concat(Object.entries(p.st).map(([k,v])=>[k,v])).concat([['vista',p.vista],['fecha',hoy]])));
    hojas.push(hoja('Proyeccion',[['Año','Total % PIB','Privados','Organismos internacionales','Estado / otros']].concat(p.filas)))}}
  if(X.estres)hojas.push(hoja('Estres',[['Prueba','Deuda máxima 10 años','Deuda final','Necesidades de financiamiento máx. 3 años']].concat(X.estres.filas.map(f=>[f.n,+f.max.toFixed(1),+f.fin.toFixed(1),+f.nbf.toFixed(1)]))));
  if(X.estr)hojas.push(hoja('Estrategias',[['Estrategia','Costo % PIB/año','Riesgo de costo','Deuda al final % PIB','% moneda extranjera','% CER','% vence 12 meses','Vida promedio','% colocado como se quería']].concat(X.estr.filas.map(f=>[f.n,+f.costo.toFixed(2),+f.riesgo.toFixed(2),+f.deuda.toFixed(1),+f.fx.toFixed(1),+f.cer.toFixed(1),+f.v12.toFixed(1),+f.vida.toFixed(2),+f.ok.toFixed(0)])).concat([[],['Mezcla de tu estrategia (%)']]).concat(Object.entries(X.estr.mix))));
  if(X.informe){{hojas.push(hoja('Licitacion '+X.informe.fecha,[['Instrumento','Tipo','Vence','Dias','Colocado (billones $)','Ofertado/adjudicado','TEM %','TIREA corte %','Mercado dia anterior %','Diferencia (pb)']].concat(X.informe.filas).concat([[],['Resumen',X.informe.texto]])));
    hojas.push(hoja('Licitaciones serie',[['Fecha','Adjudicado (billones)','Ofertado (billones)','Demanda (ofertado/adjudicado)','Plazo promedio (dias)','% vence despues de oct-2027','Corte vs mercado (pb)','% tasa fija','% CER','% TAMAR','% dolar linked','% dual','% dolares']].concat(X.informe.hist)))}}
  if(X.licComp)hojas.push(hoja('Costo y riesgo',[['Cómo se renueva','Intereses (billones $ de hoy)','Costo extra en estrés','Plazo promedio (meses)','Licitar por mes 2.º año (billones de hoy)','Colchón más bajo']].concat(X.licComp)));
  if(X.licUSD)hojas.push(hoja('Simulador dolares',[['Mes','Bonistas (US$ M)','Organismos','Intereses bono nuevo','Refinanciado','Desembolsos','Compras al BCRA','Colchón al cierre']].concat(X.licUSD)));
  if(X.lic)hojas.push(hoja('Licitaciones',[['Mes','Vence lo que ya existía (billones $)','Vence lo emitido en la simulación','Total','Se renueva %','Se renueva','Colchón al cierre']].concat(X.lic.filas)));
  if(X.liq)hojas.push(hoja('Liquidez',[['Concepto','Mill. US$']].concat(X.liq.detalle.map(([n,v])=>[n,Math.round(v)])).concat([['Total que sale',Math.round(X.liq.usos)],['Total que entra',Math.round(X.liq.fuentes)],['Falta (si es positivo)',Math.round(X.liq.brecha)],['Reservas netas supuestas',X.liq.netas],['Reservas brutas',X.liq.brutas]])));
  hojas.push(hoja('Indicadores',filasDOM('.ind')));
  hojas.push(hoja('Instrumentos',[['Bono','Instrumento','Tipo','Moneda','Vence','Mill. US$','Precio','TIR','Dentro del Estado']].concat(D.instrumentos.map(x=>[x.ticker||'',x.nombre,x.tipo,x.moneda,x.vencimiento||'',x.vn_actualizado,x.precio??'',x.tir??'',x.dentro_del_estado?'sí':'no']))));
  const xml=`<?xml version="1.0"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">${{hojas.join('')}}</Workbook>`;
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([xml],{{type:'application/vnd.ms-excel'}}));a.download=`monitor_deuda_${{hoy}}.xls`;document.body.appendChild(a);a.click();a.remove()}};
// ---------- Informe de una página ----------
$('ex-pdf').onclick=()=>{{const X=window.DEUDA||{{}},inf=$('informe');document.body.appendChild(inf);
  const tabla=(t,f)=>`<table><tr>${{t.map(x=>`<th>${{esc(x)}}</th>`).join('')}}</tr>${{f.map(r=>`<tr>${{r.map(x=>`<td>${{esc(x)}}</td>`).join('')}}</tr>`).join('')}}</table>`;
  const kp=[...document.querySelectorAll('.hero .kpi')].map(k=>`<div><small>${{esc(k.querySelector('small').innerText)}}</small><b>${{esc(k.querySelector('b').innerText)}}</b></div>`).join('');
  let h=`<h1>Monitor de deuda pública · informe del ${{hoy.split('-').reverse().join('/')}}</h1><p class="m">Administración Central. Datos oficiales (Secretaría de Finanzas, INDEC, BCRA) y supuestos del usuario. Por Zago Pereyra.</p><div class="k">${{kp}}</div>`;
  if(X.informe)h+=`<h2>Última licitación elegida (${{X.informe.fecha.split('-').reverse().join('/')}})</h2><p>${{esc(X.informe.texto)}}</p>`;
  h+=`<h2>Indicadores de riesgo</h2>`+tabla(['Indicador','Riesgo','Hoy','Fin del año pasado'],filasDOM('.ind').slice(1).map(r=>r.slice(0,4)));
  if(X.proy){{const st=X.proy.st;h+=`<h2>Proyección a 10 años (${{esc(X.proy.vista)}})</h2><p>Supuestos: crecimiento ${{nf(st.g)}}%, superávit primario ${{nf(st.pb)}}% del PIB, tasa en dólares para deuda nueva ${{nf(st.iusd)}}%, suba del dólar real ${{nf(st.dq,0)}}% el primer año. ${{esc(X.proy.kpis.split(String.fromCharCode(10)).filter(Boolean).join(' · '))}}</p>`}}
  if(X.estres)h+=tabla(['Prueba de estrés','Deuda máx. 10 años','Deuda final','Necesidades de financiamiento máx.'],X.estres.filas.map(f=>[f.n,nf(f.max,0)+'%',nf(f.fin,0)+'%',nf(f.nbf,0)+'%']));
  if(X.estr)h+=`<h2>Estrategia de financiamiento (escenario ${{esc(X.estr.base)}})</h2>`+tabla(['Estrategia','Costo % PIB','Riesgo','% ME','% vence 12m','Colocado'],X.estr.filas.map(f=>[f.n,nf(f.costo,2),nf(f.riesgo,2),nf(f.fx,0)+'%',nf(f.v12,0)+'%',nf(f.ok,0)+'%']));
  if(X.liq)h+=`<h2>Liquidez en dólares, 12 meses</h2><p>Salen US$ ${{nf(X.liq.usos/1000)}} mil M, entran US$ ${{nf(X.liq.fuentes/1000)}} mil M: ${{X.liq.brecha>0?'faltan':'sobran'}} US$ ${{nf(Math.abs(X.liq.brecha)/1000)}} mil M (${{nf(Math.abs(X.liq.brecha)/X.liq.netas*100,0)}}% de las reservas netas supuestas de US$ ${{nf(X.liq.netas,0)}} M).</p>`;
  h+=`<p class="m">Fuentes y método: ver la página. Las proyecciones son ejercicios con supuestos, no pronósticos.</p>`;
  inf.innerHTML=h;document.body.classList.add('imprimiendo');window.print();setTimeout(()=>document.body.classList.remove('imprimiendo'),500)}};
}})</script>
<footer class="pie"><span>Hecho por <a href="https://www.linkedin.com/in/zago-pereyra-50bb212b2">Zago Pereyra</a> · generado {datetime.now():%d/%m/%Y %H:%M}</span><a href="index.html">Monitor de bonos</a></footer>
</main>
<script type="application/json" id="dp-datos">{json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")}</script>{SCRIPT}{SCRIPT_UX}</body></html>"""


def resumen(d: dict, sd: dict | None) -> str:
    """Cinco frases con lo más importante, armadas con los datos del día."""
    a = d["acreedores"]
    pib = a["total"][0] / a["total"][1] * 100
    fr = []
    h = d["historia"]
    serie = next((v for k, v in h["series"].items() if k.endswith("PIB | Deuda Bruta de la Administración Central")), None)
    anual = [v for p, v in zip(h["periodos"], serie or []) if p.isdigit() and v is not None]
    if anual:
        dif = a["total"][1] - anual[-1] * 100
        fr.append(f"La deuda bruta es <b>{_n(a['total'][1])}% del PIB</b> ({'bajó' if dif < 0 else 'subió'} {_n(abs(dif))} puntos desde fin del año pasado); con privados y organismos internacionales, <b>{_n(a['privados'][1] + a['elegible'][1] + a['multi'][1])}%</b>.")
    if sd:
        en_pesos = lambda c: c["moneda"] not in ("Dólares", "Euros", "Yenes")
        tp = sum(c["usd"] for c in sd["calendario"] if en_pesos(c))
        td = sum(c["usd"] for c in sd["calendario"] if not en_pesos(c))
        fr.append(f"En los próximos 90 días vencen <b>$ {_n(tp * sd['tc_hoy'] / 1e6, 1)} billones en pesos</b> (se renuevan en las licitaciones) y hay que pagar <b>US$ {_n(td / 1000, 1)} mil millones en dólares</b> a privados.")
        dem = sd.get("demanda") or []
        if dem:
            u = dem[-1]
            fr.append(f"En la última licitación ({u['fecha'][8:10]}/{u['fecha'][5:7]}) hubo <b>{_n(u['cobertura'], 2)} pesos ofertados por cada peso adjudicado</b>{': poca demanda de sobra' if u['cobertura'] < 1.15 else ''}.")
    fx = d.get("fx_plazo") or {}
    res = (d.get("reservas") or {}).get("valor")
    if fx and res:
        fr.append(f"En 12 meses hay que pagar <b>US$ {_n(fx['12'] / 1000, 1)} mil millones en moneda extranjera</b>, el {_n(fx['12'] / res * 100, 0)}% de las reservas brutas (y bastante más de las netas).")
    embi = (d.get("mercado") or {}).get("embi")
    if embi:
        fr.append(f"El riesgo país está en <b>{_n(embi, 0)} puntos</b>: el mercado cobra el riesgo de 2027 y por eso hoy alargar plazos es caro (los CER y los bonos en dólares posteriores a 2027 rinden 9% a 13% real).")
    return '<div class="resumen"><h2>En cinco frases</h2><ul>' + "".join(f"<li>{x}</li>" for x in fr) + "</ul></div>"


def escribir(sim: dict | None, so: dict | None) -> None:
    import deuda_datos as DD
    d = DD.armar(sim, so)
    if not d:
        return
    est, esd = "", None
    try:
        import estrategia as ES
        esd = ES.exportar(sim, d)
        est = ES.seccion(esd)
    except Exception as e:  # noqa: BLE001
        print("estrategia:", e)
    sd = None
    try:
        import stock_diario as SD
        sd = SD.armar(d, sim)
    except Exception as e:  # noqa: BLE001
        print("stock diario:", e)
    lq, lqd = "", None
    try:
        import liquidez as LQ
        lqd = LQ.exportar(d, sd)
        lq = LQ.seccion(lqd)
    except Exception as e:  # noqa: BLE001
        print("liquidez:", e)
    try:
        import licitaciones as LI
        est = LI.seccion(LI.exportar(sd, esd, lqd, d))   # el simulador reemplaza a Estrategia y Liquidez (quedan en el código)
        lq = ""
    except Exception as e:  # noqa: BLE001
        print("licitaciones:", e)
    inf = ""
    try:
        import informe as INF
        inf = INF.seccion(INF.exportar(sd, (LI.exportar(sd, esd, lqd, d) or {}).get("colchon")))
    except Exception as e:  # noqa: BLE001
        print("informe:", e)
    pr = ""
    try:
        import sostenibilidad as SOS
        if so:
            pr = '<section class="card" id="proyeccion"><div class="eti">Sostenibilidad</div>' + SOS.seccion(so) + "</section>"
    except Exception as e:  # noqa: BLE001
        print("proyección:", e)
    pagina = html(d, est, sd, lq, pr)
    # resumen de 5 frases arriba de todo
    try:
        pagina = pagina.replace('<section class="card" id="dia">', resumen(d, sd) + '\n<section class="card" id="dia">', 1)
        if inf:   # el informe de licitaciones va enseguida después de "Lo que viene"
            k = pagina.find('<section class="card" id="dia">')
            k = pagina.find("</section>", k) + len("</section>")
            pagina = pagina[:k] + "\n" + inf + pagina[k:]
    except Exception as e:  # noqa: BLE001
        print("resumen:", e)
    # notas metodológicas plegadas: cada párrafo largo de fuentes/método pasa a "Cómo se calcula"
    import re as _re
    pagina = _re.sub(r'<p class="mut"([^>]*)>(.{220,}?)</p>', lambda m: f'<details class="nota"><summary>Cómo se calcula, fuentes y notas</summary><p{m.group(1)}>{m.group(2)}</p></details>', pagina, flags=_re.S)
    (BASE / "docs" / "deuda.html").write_text(pagina, encoding="utf-8")
    print("página: deuda.html")
