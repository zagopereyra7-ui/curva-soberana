"""¿Le alcanza al Tesoro? Pagos de deuda en DÓLARES de los próximos 12 meses contra las reservas.

Cómo se arma (01/12/2026), después de comparar con el gráfico de Facimex Research (vencimientos en dólares 2026-27,
sin tenencias intra sector público) que publicó Francisco Aldaya:
  - Bonos en moneda extranjera: el monto en circulación de cada uno (Secretaría de Finanzas, cuadro A.1.9, valor nominal
    residual) por su cronograma de pagos (cupones y amortizaciones, los mismos que usa la página) = cuánto se paga cada
    mes, capital E intereses. Los Globales en euros se calculan con el cronograma del Global en dólares equivalente.
  - Se EXCLUYE la deuda dentro del Estado que figura en ese cuadro: letras compradas por el BCRA y letras intra sector
    público. Las tenencias de Globales y Bonares del FGS y del Banco Nación no se pueden separar con datos públicos:
    el usuario elige qué parte está en manos del Estado.
  - Organismos (FMI, BID, Banco Mundial, bilaterales): perfil mensual oficial de capital e interés (cuadro A.3.1, julio
    2026 a junio 2027); los meses siguientes repiten el mismo mes del año anterior.
  - Pagos del BCRA en dólares (BOPREAL, repos): no hay un cronograma público ordenado; el usuario puede sumarlos.
Correr: python tesoro.py (imprime los pagos por mes).
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent

# nombre en el cuadro A.1.9 -> bono de la página cuyo cronograma se usa
MAPA = [(r"GLOBAL/U\$S/1,00%/09-07-2029", "GD29", "gb"), (r"GLOBAL/U\$S/STEP UP/09-07-2030", "GD30", "gb"),
        (r"GLOBAL/U\$S/STEP UP/09-07-2035", "GD35", "gb"), (r"GLOBAL/U\$S/STEP UP/09-01-2038", "GD38", "gb"),
        (r"GLOBAL/U\$S/STEP UP/09-07-2041", "GD41", "gb"), (r"GLOBAL/U\$S/STEP UP/09-07-2046", "GD46", "gb"),
        (r"R\.A\./U\$S/1,00%/09-07-2029", "AL29", "gb"), (r"R\.A\./U\$S/STEP UP/09-07-2030", "AL30", "gb"),
        (r"R\.A\./U\$S/STEP UP/09-07-2035", "AL35", "gb"), (r"R\.A\./U\$S/STEP UP/09-01-2038", "AE38", "gb"),
        (r"R\.A\./U\$S/STEP UP/09-07-2041", "AL41", "gb"),
        (r"GLOBAL/EUR/0,50%/09-07-2029", "GD29", "gb"), (r"GLOBAL/EUR/0,125%/09-07-2030", "GD30", "gb"),
        (r"GLOBAL/EUR/STEP UP/09-07-2035", "GD35", "gb"), (r"GLOBAL/EUR/STEP UP/09-01-2038", "GD38", "gb"),
        (r"GLOBAL/EUR/STEP UP/09-07-2041", "GD41", "gb"), (r"GLOBAL/EUR/STEP UP/09-07-2046", "GD46", "gb"),
        (r"BONTE/U\$S/6,00%/29-10-2027", "AO27", "nuevos"), (r"BONTE/U\$S/6,00%/31-10-2028", "AO28", "nuevos"),
        (r"BONTE/U\$S/6,50%/30-11-2029", "AN29", "nuevos")]
INTRA = re.compile(r"BCRA|INTRA-SP", re.I)


def leer(xlsx: Path) -> tuple[list[dict], dict, list[str]]:
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    bonos, sin_mapa, intra = [], [], 0.0
    for r in wb["A.1.9"].iter_rows(values_only=True):
        if not r:
            continue
        nombre = next((x for x in r if isinstance(x, str) and "/" in x), None)
        nums = [x for x in r if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if not nombre or len(nums) < 3 or nombre.strip().upper().startswith(("BONOS DE LA", "TOTAL")):
            continue
        residual = float(nums[-2]) / 1000                     # miles de US$ -> millones de US$
        if INTRA.search(nombre):
            intra += residual
            continue
        m = next(((tk, g) for rx, tk, g in MAPA if re.search(rx, nombre)), None)
        if m:
            bonos.append({"nombre": nombre, "ticker": m[0], "grupo": m[1], "residual": residual})
        elif residual > 1:
            sin_mapa.append(f"{nombre} (US$ {residual:,.0f} M)")
    # A.3.1: organismos, mensual (miles de US$)
    org: dict[str, float] = {}
    f31 = [r for r in wb["A.3.1"].iter_rows(values_only=True)]
    anios = next(r for r in f31 if r and 2026 in r)
    meses = next(r for r in f31 if r and any(isinstance(x, str) and x.strip() == "Julio" for x in r))
    nombres = {"Enero": 1, "Febrero": 2, "Marzo": 3, "Abril": 4, "Mayo": 5, "Junio": 6, "Julio": 7, "Agosto": 8,
               "Septiembre": 9, "Octubre": 10, "Noviembre": 11, "Diciembre": 12}
    cols, anio = [], None
    for i, x in enumerate(meses):
        if isinstance(anios[i], int):
            anio = anios[i]
        if isinstance(x, str) and x.strip() in nombres:
            a = anio if nombres[x.strip()] >= 7 else (anio if anio and anio > 2026 else 2027)
            cols.append((i, f"{a}-{nombres[x.strip()]:02d}"))
    for r in f31:
        lab = (next((x for x in r if isinstance(x, str)), "") or "").strip()
        if lab in ("ORGANISMOS INTERNACIONALES", "ORGANISMOS OFICIALES"):
            for i, k in cols:
                if isinstance(r[i], (int, float)):
                    org[k] = org.get(k, 0.0) + float(r[i]) / 1000
    return bonos, org, sin_mapa + [f"excluido por ser deuda dentro del Estado: US$ {intra:,.0f} M"]


def calcular(sim: dict, xlsx: Path, reservas: dict | None) -> dict | None:
    bonos, org, notas = leer(xlsx)
    flujos = {a["id"]: a["flujos"] for a in sim["activos"] if a["tipo"] == "usd"}
    hoy = date.today()
    meses = [f"{hoy.year + (hoy.month - 1 + k) // 12}-{(hoy.month - 1 + k) % 12 + 1:02d}" for k in range(12)]
    pagos = {g: {m: 0.0 for m in meses} for g in ("gb", "nuevos", "org")}
    meses24 = [f"{hoy.year + (hoy.month - 1 + k) // 12}-{(hoy.month - 1 + k) % 12 + 1:02d}" for k in range(24)]
    pagos24 = {g: {m: 0.0 for m in meses24} for g in ("gb", "nuevos", "org")}   # para el simulador de licitaciones
    anual2027 = {"gb": 0.0, "nuevos": 0.0}
    for b in bonos:
        fl = flujos.get(b["ticker"])
        if not fl:
            notas.append(f"{b['nombre']}: sin cronograma en la página")
            continue
        resto = sum(x[2] for x in fl) or 100.0            # capital que queda por cada 100 originales
        for f, i, am in fl:
            monto = b["residual"] * (i + am) / resto
            if f[:7] in pagos[b["grupo"]]:
                pagos[b["grupo"]][f[:7]] += monto
            if f[:7] in pagos24[b["grupo"]]:
                pagos24[b["grupo"]][f[:7]] += monto
            if f[:4] == "2027":
                anual2027[b["grupo"]] += monto
    for m in meses:                                         # organismos: dato oficial o el mismo mes del año anterior
        prev = f"{int(m[:4]) - 1}{m[4:]}"
        pagos["org"][m] = org.get(m, org.get(prev, 0.0))
    for m in meses24:
        prev, prev2 = f"{int(m[:4]) - 1}{m[4:]}", f"{int(m[:4]) - 2}{m[4:]}"
        pagos24["org"][m] = org.get(m, org.get(prev, org.get(prev2, 0.0)))
    return {"meses": meses, "pagos": pagos, "meses24": meses24, "pagos24": pagos24, "anual2027": anual2027, "reservas": reservas, "notas": notas, "fuente": xlsx.name}


ESTILOS = """
#tz .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 12px}
#tz .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#tz .ctr output{font-size:15px;color:var(--fg);font-weight:700}
#tz .ctr input[type=range]{accent-color:var(--acento)}
#tz .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#tz .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:0 0 12px}
#tz .kpi{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}
#tz .kpi small{display:block;color:var(--mut);font-size:12px}
#tz .kpi b{display:block;font-size:24px;margin:3px 0 1px;font-variant-numeric:tabular-nums}
#tz .kpi span{font-size:12.5px;color:var(--mut)}
#tz .sube{color:var(--pierde)}#tz .baja{color:var(--gana)}
#tz .ley{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--mut);margin:4px 0 6px}#tz .ley i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
#tz-graf svg{display:block;width:100%}
"""

SCRIPT = r"""<script>(()=>{
const T=JSON.parse(document.getElementById('tz-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'],lab=m=>MES[+m.slice(5)-1]+" '"+m.slice(2,4);
const st={estado:20,renuevaPriv:0,renuevaOrg:100,bcra:0};
function todo(){for(const k in st){$('tz-'+k).value=st[k];$('tz-'+k+'-o').textContent=k==='bcra'?'US$ '+nf(st[k],0)+' M':nf(st[k],0)+'%'}
  const M=T.meses,P=T.pagos,priv=1-st.estado/100;
  const capas=[['Globales y Bonares (privados)','#1f5fa8',M.map(m=>P.gb[m]*priv)],['Bonos nuevos en dólares (AO27, AO28, AN29)','#6ea6e6',M.map(m=>P.nuevos[m]*priv)],
    ['Organismos (FMI, BID, Banco Mundial…)','#b45309',M.map(m=>P.org[m])],['BCRA: BOPREAL, repos (lo que sumes)','#7b3fa0',M.map(()=>st.bcra/12)]];
  const tot=M.map((_,i)=>capas.reduce((s,c)=>s+c[2][i],0)),total=tot.reduce((a,b)=>a+b,0);
  const priv12=capas[0][2].concat(capas[1][2]).reduce((a,b)=>a+b,0),org12=capas[2][2].reduce((a,b)=>a+b,0);
  const poner=priv12*(1-st.renuevaPriv/100)+org12*(1-st.renuevaOrg/100)+st.bcra,res=T.reservas?T.reservas.valor:null;
  $('tz-kpis').innerHTML=`<div class="kpi"><small>Pagos de deuda en dólares, próximos 12 meses</small><b>US$ ${nf(total/1000,1)} mil M</b><span>${lab(M[0])} a ${lab(M[11])}; capital e intereses</span></div>`+
    `<div class="kpi"><small>Dólares que hay que poner (lo que no se renueva)</small><b class="${res&&poner>res*.3?'sube':''}">US$ ${nf(poner/1000,1)} mil M</b><span>con privados ${nf(priv12/1000,1)} y organismos ${nf(org12/1000,1)} (mil M)</span></div>`+
    (res?`<div class="kpi"><small>Contra las reservas brutas del BCRA</small><b class="${poner>res*.3?'sube':'baja'}">${nf(poner/res*100,0)}%</b><span>reservas US$ ${nf(res/1000,1)} mil M (${T.reservas.fecha.split('-').reverse().join('/')}); las netas son bastante menores</span></div>`:'');
  const g=$('tz-graf'),W=Math.max(g.clientWidth,300),H=230,ml=40,mr=8,mt=16,mb=26,y1=Math.max(1000,Math.ceil(Math.max(...tot)/1000)*1000),bw=(W-ml-mr)/M.length*.62,X=i=>ml+(i+.5)*(W-ml-mr)/M.length,Y=v=>mt+(y1-v)/y1*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Pagos de deuda en dólares por mes">`;
  for(let v=0;v<=y1;v+=1000)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v/1000}</text>`;
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  M.forEach((m,i)=>{let y0=0;
    const th=`<b>${lab(m)}</b> · US$ ${nf(tot[i],0)} M<table>`+capas.map(([n,,v])=>`<tr><td>${n}</td><td>US$ ${nf(v[i],0)} M</td></tr>`).join('')+'</table>'+(/-0[17]$/.test(m)?'<span style="opacity:.7">Los Globales y Bonares pagan el 9 de enero y el 9 de julio.</span>':'');
    s+=`<g data-tip="${at(th)}">`;
    capas.forEach(([,c,v])=>{const x=v[i];if(x>0)s+=`<rect x="${X(i)-bw/2}" y="${Y(y0+x)}" width="${bw}" height="${Y(y0)-Y(y0+x)}" fill="${c}" opacity=".85"/>`;y0+=x});s+='</g>';
    if(y0>300)s+=`<text x="${X(i)}" y="${Y(y0)-4}" text-anchor="middle" font-size="10.5" font-weight="600" fill="currentColor">${nf(y0/1000,1)}</text>`;
    s+=`<text x="${X(i)}" y="${H-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${lab(m)}</text>`});
  g.innerHTML=s+'</svg>';
  $('tz-ley').innerHTML=capas.map(([n,c])=>`<span><i style="background:${c}"></i>${n}</span>`).join('')+'<span>· miles de millones de US$</span>'}
document.getElementById('tz').addEventListener('input',e=>{const k=(e.target.id||'').replace('tz-','');if(k in st){st[k]=+e.target.value;todo()}});
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(todo,150)});todo();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    rng = lambda k, n, mn, mx, st, ayuda: f'<label>{n} <output id="tz-{k}-o"></output><input type="range" id="tz-{k}" min="{mn}" max="{mx}" step="{st}"><small>{ayuda}</small></label>'
    a27 = datos["anual2027"]
    n0 = lambda v: f"{v:,.0f}".replace(",", ".")
    return f"""<h2 id="tesoro">¿Le alcanza al Tesoro? Los dólares de los próximos 12 meses</h2>
<p class="lead">Cuánto hay que pagar en dólares mes a mes, cuánto se puede renovar y qué parte de las reservas se lleva.</p>
<div id="tz">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí cuánto se renueva con privados y con organismos, y si querés sumá los pagos en dólares del BCRA.</span></div><div><i>→</i><span><b>Qué ves</b>Los pagos en dólares de cada mes y cuántos dólares hay que poner contra las reservas.</span></div></div>
<div class="ctr">
{rng("renuevaPriv", "Con privados, se renueva", 0, 100, 5, "0% = se paga todo; hoy el Tesoro casi no emite en dólares en el exterior")}
{rng("renuevaOrg", "Organismos: prestan de nuevo", 0, 100, 5, "lo habitual es que el FMI y el BID desembolsen más o menos lo que cobran")}
{rng("estado", "Globales y Bonares en manos del Estado (FGS, Banco Nación)", 0, 40, 5, "no se paga afuera; Facimex estima que más del 80% está en manos privadas")}
{rng("bcra", "Sumar pagos del BCRA en dólares (BOPREAL, repos)", 0, 20000, 500, "en 12 meses; no hay un cronograma público ordenado")}
</div>
<div class="kpis" id="tz-kpis"></div>
<div class="ley" id="tz-ley"></div>
<div id="tz-graf"></div>
<p class="mut">Bonos en dólares: monto en circulación de cada uno (Secretaría de Finanzas, {datos["fuente"]}, cuadro A.1.9) por su cronograma de cupones y amortizaciones; los Globales en euros con el cronograma del Global en dólares equivalente.
Organismos: perfil mensual oficial de capital e interés (cuadro A.3.1, julio 2026 a junio 2027); los meses siguientes repiten el mismo mes del año anterior. Se excluye la deuda dentro del Estado que figura en el cuadro (letras del BCRA e intra sector público).
Control contra otra fuente: para todo 2027 este cálculo da US$ {n0(a27["gb"])} M de Globales y Bonares y US$ {n0(a27["nuevos"])} M de los bonos nuevos (AO27, AO28, AN29); Facimex Research (publicado por Francisco Aldaya, junio 2026) estimaba US$ 10.300 M de Globales y Bonares, US$ 12.700 M de organismos, US$ 7.000 M de BOPREAL y US$ 5.300 M de repos.
Reservas: brutas, BCRA. {"; ".join(datos["notas"])}.</p>
</div>
<script type="application/json" id="tz-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    import actualizar as A, riesgo_pais as RP, simulador as SIM, dolares as D
    d = A.cargar()
    rp = RP.calcular(d)
    sim = SIM.exportar(d, rp["serie"][-1][1], {}, (rp.get("spread") or {}).get("ust"), D.CAMBIO_GOBIERNO)
    x = sorted((BASE / "datos" / "fuentes").glob("deuda_publica_*.xlsx"))[-1]
    r = calcular(sim, x, None)
    for m in r["meses"]:
        print(m, {g: round(r["pagos"][g][m]) for g in r["pagos"]})
    print("2027:", {k: round(v) for k, v in r["anual2027"].items()}, r["notas"])
