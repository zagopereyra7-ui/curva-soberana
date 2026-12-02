"""¿Alcanza la plata? Liquidez del Tesoro en dólares y en pesos para los próximos 12 meses (Monitor de deuda pública,
punto 2 de la crítica "como jefe del área de deuda": las reservas brutas no pagan nada).

Dólares, 12 meses:
  Usos   = pagos de bonos en dólares a privados (bono por bono) + pagos a organismos (perfil oficial) + pagos del BCRA
           en dólares que el usuario quiera sumar (BOPREAL, repos).
  Fuentes = depósitos del Tesoro en moneda extranjera en el BCRA (API del BCRA, variable 1266) + desembolsos de
           organismos (tabla editable por organismo, con los anuncios públicos y su fuente) + emisión en dólares +
           dólares que el Tesoro le compra al BCRA (editable).
  Brecha  = usos − fuentes, contra las reservas netas (no las publica el BCRA: estimaciones privadas, editables) y
           las brutas.
Pesos: depósitos del Tesoro en pesos en el BCRA (variable 1265) contra lo que vence en pesos en 30, 90 y 365 días
(stock al día de stock_diario.py): cuántos meses de vencimientos cubre el colchón.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent

# Desembolsos esperados de organismos para el Tesoro nacional, 12 meses (millones de US$). Editable en la página.
ORGANISMOS = [
    {"id": "bid", "nombre": "BID", "monto": 4000, "nacion": 75,
     "fuente": "BID, anuncio del 01/12/2026: ~US$ 6.000 M para 2027, de los cuales ~US$ 4.000 M con garantía soberana para la Nación y las provincias (el resto, BID Invest, va al sector privado). La parte de la Nación no se publicó: 75% es un supuesto."},
    {"id": "bm", "nombre": "Banco Mundial", "monto": 0, "nacion": 100, "fuente": "Sin anuncio relevado para 2027: completar."},
    {"id": "caf", "nombre": "CAF", "monto": 0, "nacion": 100, "fuente": "Sin anuncio relevado para 2027: completar."},
    {"id": "fmi", "nombre": "FMI", "monto": 0, "nacion": 100, "fuente": "Desembolsos según las revisiones del programa: completar si corresponde."},
]
RESERVAS_NETAS = {"valor": 8000, "fuente": "Estimaciones privadas de noviembre 2026: ~US$ 7.300 M (Yier, citada por iProfesional el 18/11) y ~US$ 9.400 M (cifra citada por La Nación). El BCRA no publica reservas netas."}


def exportar(dd: dict, sd: dict | None) -> dict | None:
    import instrumentos as I
    hoy = date.today()
    dep = {}
    try:
        for v, k in ((1265, "pesos"), (1266, "usd")):
            s = I.serie_bcra(v, (hoy - timedelta(days=60)).isoformat(), hoy.isoformat())
            f = max(s)
            dep[k] = {"valor": s[f], "fecha": f.isoformat(), "hace_2m": s[min(s)]}     # millones de pesos
    except Exception as e:  # noqa: BLE001
        print("liquidez (depósitos del Tesoro):", e)
        return None
    tc = (sd or {}).get("tc_hoy") or 1.0
    pu = dd.get("pagos_usd") or {}
    pagos = pu.get("pagos") or {}
    priv = sum(sum(pagos.get(g, {}).values()) for g in ("gb", "nuevos"))
    org = sum((pagos.get("org") or {}).values())
    # vencimientos en pesos (sin la deuda dentro del Estado), stock al día
    venc = {"30": 0.0, "90": 0.0, "365": 0.0}
    for x in (sd or {}).get("stock", []):
        if x["dentro_del_estado"] or x["moneda"] in ("Dólares", "Euros", "Yenes"):
            continue
        dias = (date.fromisoformat(x["vto"]) - hoy).days
        for k in venc:
            if 0 <= dias <= int(k):
                venc[k] += x["usd_hoy"] * tc                                        # millones de pesos
    return {"hoy": hoy.isoformat(), "tc": tc, "depositos": dep, "usd_privados": round(priv), "usd_organismos": round(org),
            "meses": pu.get("meses", []), "reservas_brutas": (dd.get("reservas") or {}).get("valor"), "reservas_netas": RESERVAS_NETAS,
            "organismos": ORGANISMOS, "venc_pesos": {k: round(v) for k, v in venc.items()},
            "tasa_usd": (dd.get("mercado") or {}).get("usd")}


ESTILOS = """
#lq .dos{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media (max-width:760px){#lq .dos{grid-template-columns:1fr}}
#lq table td,#lq table th{padding:7px 9px}
#lq input[type=number]{font:inherit;width:110px;text-align:right;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:7px;padding:4px 7px}
#lq .res td{font-weight:700;border-top:2px solid var(--line)}
#lq .zv{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:8px 0}@media(max-width:700px){#lq .zv{grid-template-columns:1fr}}
#lq .zv>div{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}
#lq .zv small{display:block;text-transform:uppercase;letter-spacing:.05em;font-size:11px;color:var(--mut)}#lq .zv b{font-size:17px}#lq .zv p{margin:6px 0;font-size:13.5px}#lq .zv p.f{color:var(--mut);font-size:12.5px}
#lq .zv-b{position:relative;height:10px;border-radius:6px;background:var(--hover);overflow:hidden;margin:8px 0}#lq .zv-b span{position:absolute;left:0;top:0;bottom:0;border-radius:6px}#lq .zv-b i{position:absolute;top:0;bottom:0;width:2px;background:currentColor;opacity:.35;z-index:1}
#lq .neg{color:var(--pierde)}#lq .pos{color:var(--gana)}
#lq .ds-ref{font-size:12.5px;color:var(--mut);margin:6px 0 10px}
#lq .org{display:flex;flex-wrap:wrap;gap:6px 14px;margin:4px 0}
#lq .org label{display:flex;flex-direction:column;gap:2px;font-size:11.5px;color:var(--mut)}
#lq small.f{display:block;font-size:11px;color:var(--mut);font-weight:400;line-height:1.35;max-width:420px}
"""

SCRIPT = r"""<script>(()=>{
const L=JSON.parse(document.getElementById('lq-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=0)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const tc=L.tc, depUSD=L.depositos.usd.valor/tc;
const st={bcra:0,emision:0,tasaEm:L.tasa_usd?+L.tasa_usd.toFixed(1):12,compra:0,otrosUSD:0,otrosPes:0,privPes:100,netas:L.reservas_netas.valor,org:L.organismos.map(o=>({...o}))};
function todo(){
  const desemb=st.org.reduce((s,o)=>s+o.monto*o.nacion/100,0);
  const cupon=st.emision*st.tasaEm/100/2;   // bono nuevo con cupón semestral: un cupón cae dentro de los 12 meses
  const usos=L.usd_privados+L.usd_organismos+st.bcra+cupon, fuentes=depUSD+st.otrosUSD+desemb+st.emision+st.compra, brecha=usos-fuentes;
  $('lq-dol').innerHTML=`<tr><th>Salen (12 meses)</th><th class="n">Mill. US$</th></tr>
   <tr><td>Bonos en dólares con privados (capital e intereses)</td><td class="n">${nf(L.usd_privados)}</td></tr>
   <tr><td>Organismos (FMI, BID, Banco Mundial…)</td><td class="n">${nf(L.usd_organismos)}</td></tr>
   <tr><td>Pagos del BCRA en dólares (BOPREAL, repos) <input type="number" id="lq-bcra" value="${st.bcra}" step="500"></td><td class="n">${nf(st.bcra)}</td></tr>
   ${cupon>0?`<tr><td>Primer cupón del bono nuevo en dólares<small class="f">${nf(st.emision)} al ${nf(st.tasaEm,1)}% anual, cupón semestral: cuesta US$ ${nf(st.emision*st.tasaEm/100)} M por año</small></td><td class="n">${nf(cupon)}</td></tr>`:''}
   <tr class="res"><td>Total que sale</td><td class="n">${nf(usos)}</td></tr>
   <tr><th>Entran (12 meses)</th><th></th></tr>
   <tr><td>Depósitos del Tesoro en dólares en el BCRA hoy<small class="f">${L.depositos.usd.fecha.split('-').reverse().join('/')}; hace dos meses: US$ ${nf(L.depositos.usd.hace_2m/tc)} M</small></td><td class="n">${nf(depUSD)}</td></tr>
   <tr><td>Otros dólares del Tesoro (Banco Nación, compras ya hechas) <input type="number" id="lq-otrosUSD" value="${st.otrosUSD}" step="500"><small class="f">La serie del BCRA solo ve la cuenta del Tesoro en el BCRA. Finanzas (Laborda) habló de un colchón de US$ 4.500 M para 2027 (El Cronista, noviembre 2026): si lo considerás disponible, cargalo acá.</small></td><td class="n">${nf(st.otrosUSD)}</td></tr>
   <tr><th>Organismos</th><th></th></tr>`+
   st.org.map((o,i)=>`<tr><td><b>${o.nombre}</b><div class="org"><label>Desembolsos (mill. US$)<input type="number" data-o="${i}" data-k="monto" value="${o.monto}" step="250"></label><label>Parte para la Nación (%)<input type="number" data-o="${i}" data-k="nacion" value="${o.nacion}" min="0" max="100" step="5"></label></div><small class="f">${o.fuente}</small></td><td class="n">${nf(o.monto*o.nacion/100)}</td></tr>`).join('')+
   `<tr><th>Mercado y BCRA</th><th></th></tr>
   <tr><td>Emisión de bonos en dólares<div class="org"><label>Monto (mill. US$)<input type="number" id="lq-emision" value="${st.emision}" step="500"></label><label>Tasa anual (%)<input type="number" id="lq-tasaEm" value="${st.tasaEm}" step=".5"></label></div><small class="f">La tasa no cambia los dólares que entran, pero el cupón sale (el primero, dentro de los 12 meses) y define el costo: por defecto, lo que hoy le costaría al país emitir (riesgo país + Treasury a 10 años).</small></td><td class="n">${nf(st.emision)}</td></tr>
   <tr><td>Dólares que el Tesoro le compra al BCRA <input type="number" id="lq-compra" value="${st.compra}" step="500"><small class="f">Caputo mencionó usar US$ 5.000 M del swap con China para los vencimientos (fines de noviembre 2026); comprarle dólares al BCRA baja las reservas.</small></td><td class="n">${nf(st.compra)}</td></tr>
   <tr class="res"><td>Total que entra</td><td class="n">${nf(fuentes)}</td></tr>
   <tr class="res"><td>${brecha>0?'Falta':'Sobra'}</td><td class="n ${brecha>0?'neg':'pos'}">${nf(Math.abs(brecha))}</td></tr>`;
  $('lq-kpis').innerHTML=`<div class="kpi"><small>Dólares que faltan en 12 meses</small><b class="${brecha>0?'neg':'pos'}">${brecha>0?'US$ '+nf(brecha/1000,1)+' mil M':'no falta'}</b><span>salen ${nf(usos/1000,1)} y entran ${nf(fuentes/1000,1)} (mil M)</span></div>`+
   `<div class="kpi"><small>Contra las reservas netas</small><b class="${brecha>st.netas*.5?'neg':''}">${brecha>0?nf(brecha/st.netas*100)+'%':'–'}</b><span>netas estimadas US$ ${nf(st.netas)} M <input type="number" id="lq-netas" value="${st.netas}" step="500" style="width:90px"></span></div>`+
   `<div class="kpi"><small>Contra las reservas brutas</small><b>${brecha>0&&L.reservas_brutas?nf(brecha/L.reservas_brutas*100)+'%':'–'}</b><span>brutas US$ ${nf(L.reservas_brutas||0)} M (incluyen encajes, swap y otros que no son del Tesoro)</span></div>`;
  window.DEUDA=window.DEUDA||{};DEUDA.liq={usos,fuentes,brecha,netas:st.netas,brutas:L.reservas_brutas,detalle:[['Bonos en dólares con privados',L.usd_privados],['Organismos',L.usd_organismos],['Pagos del BCRA',st.bcra],['Primer cupón del bono nuevo',cupon],['Depósitos del Tesoro en el BCRA',depUSD],['Otros dólares del Tesoro',st.otrosUSD],['Desembolsos de organismos (Nación)',desemb],['Emisión en dólares',st.emision],['Compras al BCRA',st.compra]],org:st.org.map(o=>[o.nombre,o.monto,o.nacion])};
  const P=L.depositos.pesos.valor+st.otrosPes*1e6,V={};for(const k in L.venc_pesos)V[k]=L.venc_pesos[k]*st.privPes/100;
  $('lq-pes').innerHTML=`<tr><th></th><th class="n">Billones de $</th><th class="n">El colchón cubre</th></tr>
   <tr><td>Depósitos del Tesoro en pesos en el BCRA (${L.depositos.pesos.fecha.split('-').reverse().join('/')})<small class="f">hace dos meses: $ ${nf(L.depositos.pesos.hace_2m/1e6,2)} billones. Estimaciones privadas de fines de noviembre: entre $ 3,8 y $ 5 billones.</small></td><td class="n"><b>${nf(L.depositos.pesos.valor/1e6,2)}</b></td><td></td></tr>
   <tr><td>Otros pesos del Tesoro (Banco Nación) <input type="number" id="lq-otrosPes" value="${st.otrosPes}" step=".5" style="width:80px"> billones<small class="f">no están en la serie del BCRA</small></td><td class="n">${nf(st.otrosPes,2)}</td><td></td></tr>
   <tr><td>Parte de lo que vence que está en manos privadas <input type="number" id="lq-privPes" value="${st.privPes}" min="0" max="100" step="5" style="width:64px">%<small class="f">el BCRA, el FGS y el Banco Nación también tienen LECAP, BONCAP y CER; lo que tienen ellos se suele canjear o renovar (ej.: canje del 26/11 de TZXD6, S30N6 y TTD26 del BCRA por bonos de 2027). Con datos públicos no se puede separar: elegilo.</small></td><td></td><td></td></tr>`+
   [['30','Vence en pesos en 30 días'],['90','Vence en pesos en 90 días'],['365','Vence en pesos en 12 meses']].map(([k,n])=>`<tr><td>${n}</td><td class="n">${nf(V[k]/1e6,2)}</td><td class="n">${V[k]>0?nf(Math.min(100,P/V[k]*100))+'%':'–'}</td></tr>`).join('');
  $('lq-pes-txt').innerHTML=`Con el colchón de hoy, el Tesoro puede pagar sin licitar el <b>${V['90']>0?nf(Math.min(100,P/V['90']*100)):'–'}%</b> de lo que vence en pesos en 90 días; el resto depende de renovar en las licitaciones (rollover). Un colchón chico es más riesgo de refinanciamiento.`;
  // Zona de vulnerabilidad (Cole y Kehoe, 2000): si lo que vence con privados en 12 meses supera la plata propia,
  // basta con que los inversores DEJEN DE RENOVAR (aunque nada haya cambiado) para que no se pueda pagar: crisis autocumplida.
  const vUSD=L.usd_privados+st.bcra, liqUSD=depUSD+st.otrosUSD+st.netas, rU=vUSD/Math.max(1,liqUSD);
  const mesesPes=V['365']>0?P/(V['365']/12):99;
  const nivel=r=>r<1?['fuera','Fuera de la zona','#2f8a4e']:r<2?['zona','En la zona de vulnerabilidad','#c98a00']:['alta','Muy expuesto','#c8321e'];
  const barra=(r,max)=>{const w=Math.min(100,r/max*100);return `<div class="zv-b"><i style="left:${100/max}%"></i><i style="left:${200/max}%"></i><span style="width:${w}%;background:${nivel(r)[2]}"></span></div>`};
  const nU=nivel(rU);
  $('lq-zona').innerHTML=`<div class="zv"><div><small>En dólares</small><b style="color:${nU[2]}">${nU[1]}</b>
     <p>Vence con privados en 12 meses <b>US$ ${nf(vUSD/1000,1)} mil M</b> (bonos y pagos del BCRA); dólares propios <b>US$ ${nf(liqUSD/1000,1)} mil M</b> (depósitos del Tesoro + otros + reservas netas): vence <b>${nf(rU,1)} veces</b> lo que hay.</p>${barra(rU,3)}
     <p class="f">${rU<1?'Aunque nadie renueve ni preste, se puede pagar un año entero con plata propia: una corrida no alcanza para forzar un default.':`Si los inversores dejaran de renovar y nadie prestara, la plata propia alcanza para el ${nf(Math.min(100,100/rU),0)}% de lo que vence. No hace falta que nada cambie: alcanza con que cada uno tema que los otros no renueven.`}</p></div>
   <div><small>En pesos</small><b style="color:${mesesPes>=3?'#2f8a4e':mesesPes>=1?'#c98a00':'#c8321e'}">El colchón cubre ${mesesPes>=12?'más de un año':nf(mesesPes,1)+' meses'}</b>
     <p>Vence en 12 meses <b>$ ${nf(V['365']/1e6,1)} billones</b> (el ${st.privPes}% que elegiste arriba como privado${st.privPes>=100?': incluye lo que tienen el BCRA, el FGS y el Banco Nación, que suelen renovar':''}); el colchón es <b>$ ${nf(P/1e6,1)} billones</b>. Las licitaciones son cada 15 días: el colchón dice cuántas licitaciones malas seguidas se aguantan.</p>
     <p class="f">En pesos el Tesoro no puede caer en default técnico porque el BCRA puede emitir: si no renuevan, el riesgo es inflación y presión sobre el dólar, no la cesación de pagos.</p></div></div>`;
  DEUDA.liq.zona={usd:{vence:vUSD,liquidez:liqUSD,veces:rU},pesos:{vence:V['365'],colchon:P,meses:mesesPes}}}
const raiz=$('lq');
raiz.addEventListener('change',e=>{const t=e.target,v=+t.value||0;
  if(t.dataset.o!=null)st.org[+t.dataset.o][t.dataset.k]=v;else if(t.id==='lq-bcra')st.bcra=v;else if(t.id==='lq-emision')st.emision=v;else if(t.id==='lq-compra')st.compra=v;else if(t.id==='lq-netas')st.netas=v;else if(t.id==='lq-tasaEm')st.tasaEm=v;else if(t.id==='lq-otrosUSD')st.otrosUSD=v;else if(t.id==='lq-otrosPes')st.otrosPes=v;else if(t.id==='lq-privPes')st.privPes=v;else return;todo()});
todo();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    return f"""<section class="card" id="liquidez"><div class="eti">Liquidez</div><h2>¿Alcanza la plata?</h2>
<p class="lead">Los dólares que tiene que pagar el Tesoro en los próximos 12 meses contra los que tiene o le pueden entrar, y los pesos que tiene depositados contra lo que vence. Cambiá cualquier número de la tabla.</p>
<div id="lq">
<div class="kpis" id="lq-kpis"></div>
<div class="dos"><div><h3>Dólares, próximos 12 meses</h3><div class="tabla"><table id="lq-dol"></table></div></div>
<div><h3>Pesos: el colchón</h3><div class="tabla"><table id="lq-pes"></table></div><p class="ds-ref" id="lq-pes-txt"></p></div></div>
<h3>¿Puede haber una corrida? Zona de vulnerabilidad</h3>
<p class="ds-ref">Una crisis de deuda puede pasar aunque nada cambie, solo porque los inversores temen que los demás no renueven (Cole y Kehoe). Eso es posible cuando lo que vence en el año es más que la plata propia: en esa zona, el riesgo depende del humor del mercado. Verde: fuera de la zona; amarillo: vence entre 1 y 2 veces lo que hay; rojo: más de 2 veces.</p>
<div id="lq-zona"></div>
<p class="mut">Depósitos del Tesoro en el BCRA: API del BCRA (variables 1265 en pesos y 1266 en moneda extranjera, en pesos; pasados a dólares al A3500 de hoy). Pagos en dólares: bono por bono y perfil oficial de organismos (ver "¿Le alcanza al Tesoro?" en Finanzas públicas).
Desembolsos de organismos: anuncios públicos, editables; solo cuenta la parte que va a la Nación. Reservas netas: el BCRA no las publica; el valor de partida es un punto medio de estimaciones privadas. {RESERVAS_NETAS["fuente"]}
Vencimientos en pesos: stock al día (sin la deuda dentro del Estado), valor de mercado.
Zona de vulnerabilidad: Cole y Kehoe (2000, Review of Economic Studies), crisis autocumplidas de renovación. Dólares propios = depósitos del Tesoro + otros dólares + reservas netas supuestas (los desembolsos y emisiones no cuentan porque dependen de que alguien preste). Los organismos no se incluyen en lo que vence porque suelen refinanciarse. El modelo dice cuándo una corrida es posible, no si va a pasar.</p>
</div>
<script type="application/json" id="lq-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""
