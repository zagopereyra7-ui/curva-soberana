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
            "organismos": ORGANISMOS, "venc_pesos": {k: round(v) for k, v in venc.items()}}


ESTILOS = """
#lq .dos{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media (max-width:760px){#lq .dos{grid-template-columns:1fr}}
#lq table td,#lq table th{padding:7px 9px}
#lq input[type=number]{font:inherit;width:110px;text-align:right;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:7px;padding:4px 7px}
#lq .res td{font-weight:700;border-top:2px solid var(--line)}
#lq .neg{color:var(--pierde)}#lq .pos{color:var(--gana)}
#lq .ds-ref{font-size:12.5px;color:var(--mut);margin:6px 0 10px}
#lq small.f{display:block;font-size:11px;color:var(--mut);font-weight:400;line-height:1.35;max-width:420px}
"""

SCRIPT = r"""<script>(()=>{
const L=JSON.parse(document.getElementById('lq-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=0)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const tc=L.tc, depUSD=L.depositos.usd.valor/tc;
const st={bcra:0,emision:0,compra:0,renuevaOrg:0,netas:L.reservas_netas.valor,org:L.organismos.map(o=>({...o}))};
function todo(){
  const desemb=st.org.reduce((s,o)=>s+o.monto*o.nacion/100,0);
  const usos=L.usd_privados+L.usd_organismos+st.bcra, fuentes=depUSD+desemb+st.emision+st.compra, brecha=usos-fuentes;
  $('lq-dol').innerHTML=`<tr><th>Salen (12 meses)</th><th class="n">Mill. US$</th></tr>
   <tr><td>Bonos en dólares con privados (capital e intereses)</td><td class="n">${nf(L.usd_privados)}</td></tr>
   <tr><td>Organismos (FMI, BID, Banco Mundial…)</td><td class="n">${nf(L.usd_organismos)}</td></tr>
   <tr><td>Pagos del BCRA en dólares (BOPREAL, repos) <input type="number" id="lq-bcra" value="${st.bcra}" step="500"></td><td class="n">${nf(st.bcra)}</td></tr>
   <tr class="res"><td>Total que sale</td><td class="n">${nf(usos)}</td></tr>
   <tr><th>Entran (12 meses)</th><th></th></tr>
   <tr><td>Depósitos del Tesoro en dólares en el BCRA hoy<small class="f">${L.depositos.usd.fecha.split('-').reverse().join('/')}; hace dos meses: US$ ${nf(L.depositos.usd.hace_2m/tc)} M</small></td><td class="n">${nf(depUSD)}</td></tr>`+
   st.org.map((o,i)=>`<tr><td>${o.nombre}: desembolsos <input type="number" data-o="${i}" data-k="monto" value="${o.monto}" step="250"> · para la Nación <input type="number" data-o="${i}" data-k="nacion" value="${o.nacion}" step="5" style="width:64px">%<small class="f">${o.fuente}</small></td><td class="n">${nf(o.monto*o.nacion/100)}</td></tr>`).join('')+
   `<tr><td>Emisión de bonos en dólares <input type="number" id="lq-emision" value="${st.emision}" step="500"></td><td class="n">${nf(st.emision)}</td></tr>
   <tr><td>Dólares que el Tesoro le compra al BCRA <input type="number" id="lq-compra" value="${st.compra}" step="500"><small class="f">Caputo mencionó usar US$ 5.000 M del swap con China para los vencimientos (fines de noviembre 2026); comprarle dólares al BCRA baja las reservas.</small></td><td class="n">${nf(st.compra)}</td></tr>
   <tr class="res"><td>Total que entra</td><td class="n">${nf(fuentes)}</td></tr>
   <tr class="res"><td>${brecha>0?'Falta':'Sobra'}</td><td class="n ${brecha>0?'neg':'pos'}">${nf(Math.abs(brecha))}</td></tr>`;
  $('lq-kpis').innerHTML=`<div class="kpi"><small>Dólares que faltan en 12 meses</small><b class="${brecha>0?'neg':'pos'}">${brecha>0?'US$ '+nf(brecha/1000,1)+' mil M':'no falta'}</b><span>salen ${nf(usos/1000,1)} y entran ${nf(fuentes/1000,1)} (mil M)</span></div>`+
   `<div class="kpi"><small>Contra las reservas netas</small><b class="${brecha>st.netas*.5?'neg':''}">${brecha>0?nf(brecha/st.netas*100)+'%':'–'}</b><span>netas estimadas US$ ${nf(st.netas)} M <input type="number" id="lq-netas" value="${st.netas}" step="500" style="width:90px"></span></div>`+
   `<div class="kpi"><small>Contra las reservas brutas</small><b>${brecha>0&&L.reservas_brutas?nf(brecha/L.reservas_brutas*100)+'%':'–'}</b><span>brutas US$ ${nf(L.reservas_brutas||0)} M (incluyen encajes, swap y otros que no son del Tesoro)</span></div>`;
  const P=L.depositos.pesos.valor,V=L.venc_pesos;
  $('lq-pes').innerHTML=`<tr><th></th><th class="n">Billones de $</th><th class="n">El colchón cubre</th></tr>
   <tr><td>Depósitos del Tesoro en pesos en el BCRA (${L.depositos.pesos.fecha.split('-').reverse().join('/')})<small class="f">hace dos meses: $ ${nf(L.depositos.pesos.hace_2m/1e6,2)} billones</small></td><td class="n"><b>${nf(P/1e6,2)}</b></td><td></td></tr>`+
   [['30','Vence en pesos en 30 días'],['90','Vence en pesos en 90 días'],['365','Vence en pesos en 12 meses']].map(([k,n])=>`<tr><td>${n}</td><td class="n">${nf(V[k]/1e6,2)}</td><td class="n">${V[k]>0?nf(Math.min(100,P/V[k]*100))+'%':'–'}</td></tr>`).join('');
  $('lq-pes-txt').innerHTML=`Con el colchón de hoy, el Tesoro puede pagar sin licitar el <b>${V['90']>0?nf(Math.min(100,P/V['90']*100)):'–'}%</b> de lo que vence en pesos en 90 días; el resto depende de renovar en las licitaciones (rollover). Un colchón chico es más riesgo de refinanciamiento.`}
const raiz=$('lq');
raiz.addEventListener('change',e=>{const t=e.target,v=+t.value||0;
  if(t.dataset.o!=null)st.org[+t.dataset.o][t.dataset.k]=v;else if(t.id==='lq-bcra')st.bcra=v;else if(t.id==='lq-emision')st.emision=v;else if(t.id==='lq-compra')st.compra=v;else if(t.id==='lq-netas')st.netas=v;else return;todo()});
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
<p class="mut">Depósitos del Tesoro en el BCRA: API del BCRA (variables 1265 en pesos y 1266 en moneda extranjera, en pesos; pasados a dólares al A3500 de hoy). Pagos en dólares: bono por bono y perfil oficial de organismos (ver "¿Le alcanza al Tesoro?" en Finanzas públicas).
Desembolsos de organismos: anuncios públicos, editables; solo cuenta la parte que va a la Nación. Reservas netas: el BCRA no las publica; el valor de partida es un punto medio de estimaciones privadas. {RESERVAS_NETAS["fuente"]}
Vencimientos en pesos: stock al día (sin la deuda dentro del Estado), valor de mercado.</p>
</div>
<script type="application/json" id="lq-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""
