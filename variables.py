"""Histórico diario de las variables clave de la página y el gráfico de cómo se fueron moviendo.

Cada cierre (no en la vista preliminar) se agrega una fila a datos/variables_historial.csv con los números que
ya calculó la página: riesgo país, spread propio, A3500/MEP/CCL, dólar e inflación implícitos a 3 meses, forward
post cambio de gobierno, prima de ley, caución. Si la misma fecha se corre dos veces, se reemplaza.

Las que tienen historia pública (EMBI, A3500, caución) se completan hacia atrás desde DESDE_RELLENO la primera
vez; las que salen de cálculos propios arrancan el día que se empezaron a guardar.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent
ARCHIVO = BASE / "datos" / "variables_historial.csv"
DESDE_RELLENO = "2026-11-02"

# id, nombre, unidad (para el eje y el formato), grupo del selector
VARIABLES = [
    ("embi", "Riesgo país (EMBI)", "pb", "Riesgo"),
    ("spread_propio", "Spread propio Globales vs UST", "pb", "Riesgo"),
    ("forward_post", "Forward post cambio de gobierno", "%", "Riesgo"),
    ("tir_antes", "TIR bonos que cobran antes del cambio", "%", "Riesgo"),
    ("tir_despues", "TIR Bonares posteriores", "%", "Riesgo"),
    ("prima_ley", "Prima ley argentina (NS)", "pb", "Riesgo"),
    ("a3500", "Dólar oficial A3500", "$", "Dólar"),
    ("mep", "Dólar MEP (AL30)", "$", "Dólar"),
    ("ccl", "Dólar CCL (AL30)", "$", "Dólar"),
    ("brecha", "Brecha CCL vs A3500", "%", "Dólar"),
    ("dolar_3m", "A3500 implícito a ~3 meses", "$", "Dólar"),
    ("inf_3m", "Inflación breakeven 3 meses (mensual)", "%", "Pesos"),
    ("inf_rem_3m", "Inflación REM 3 meses (mensual)", "%", "Pesos"),
    ("caucion", "Caución a 1 día (TNA)", "%", "Pesos"),
    ("pd_actual", "Default por año con el gobierno actual (ley arg.)", "%", "Riesgo 2027"),
    ("pd_post", "Default por año en los 2 años después del cambio (ley arg.)", "%", "Riesgo 2027"),
    ("pd_post_ny", "Default por año en los 2 años después del cambio (ley NY)", "%", "Riesgo 2027"),
    ("pd_largo", "Default por año, tramo largo (ley arg.)", "%", "Riesgo 2027"),
    ("tamar_esp", "TAMAR esperada, bono TAMAR más largo", "%", "Pesos"),
]
COLS = ["fecha"] + [v[0] for v in VARIABLES]


def num(s) -> float | None:
    """'$ 1.650,2' / '28,9%' / '+175 pb' -> float (formato argentino)."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    m = re.search(r"-?[\d.]+(?:,\d+)?", re.sub(r"<.*?>", "", str(s)).replace("−", "-"))
    return float(m.group(0).replace(".", "").replace(",", ".")) if m else None


def leer() -> list[dict]:
    if not ARCHIVO.exists():
        return []
    with ARCHIVO.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _escribir(filas: list[dict]) -> None:
    ARCHIVO.parent.mkdir(exist_ok=True)
    with ARCHIVO.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        for f in sorted(filas, key=lambda r: r["fecha"]):
            w.writerow({k: ("" if f.get(k) in (None, "") else (f[k] if k == "fecha" else round(float(f[k]), 4))) for k in COLS})


def _relleno(hasta: str, embi: list | None) -> dict[str, dict]:
    """EMBI, A3500 y caución hacia atrás (tienen historia pública)."""
    import instrumentos as I
    out: dict[str, dict] = {}
    for f, v in embi or []:
        if DESDE_RELLENO <= f < hasta:
            out.setdefault(f, {"fecha": f})["embi"] = v
    for var, col in ((5, "a3500"), (150, "caucion")):
        try:
            for d, v in I.serie_bcra(var, DESDE_RELLENO, hasta).items():
                if d.isoformat() < hasta:
                    out.setdefault(d.isoformat(), {"fecha": d.isoformat()})[col] = v
        except Exception as e:  # noqa: BLE001
            print(f"relleno {col}:", e)
    return out


def registrar(fecha: str, valores: dict, embi: list | None = None) -> None:
    filas = {f["fecha"]: f for f in leer()}
    if not filas:
        filas.update(_relleno(fecha, embi))
    filas[fecha] = {"fecha": fecha, **{k: v for k, v in valores.items() if v is not None}}
    _escribir(list(filas.values()))


def recolectar(d: dict, rp: dict | None, k: dict, salto: str, curva_usd: str, di_res: dict | None = None, tm: dict | None = None) -> dict:
    """Los números ya calculados por la página (mismos cálculos, sin recalcular nada)."""
    v: dict = {}
    if rp:
        v["embi"] = rp["serie"][-1][1]
        if rp.get("spread"):
            v["spread_propio"] = rp["spread"]["promedio"]
    if d.get("a3500"):
        v["a3500"] = d["a3500"][max(d["a3500"])]
    p = d.get("precios", {})
    al30, al30d, al30c = ((p.get(t) or {}).get("c") for t in ("AL30", "AL30D", "AL30C"))
    if al30 and al30d:
        v["mep"] = al30 / al30d
    if al30 and al30c:
        v["ccl"] = al30 / al30c
        if v.get("a3500"):
            v["brecha"] = (v["ccl"] / v["a3500"] - 1) * 100
    v["dolar_3m"] = num(k.get("dolar"))
    v["inf_3m"] = num(k.get("inf"))
    v["inf_rem_3m"] = num(k.get("inf_rem"))
    v["forward_post"] = num(k.get("forward"))
    m = re.search(r"rinden <b>(.*?)</b>.*?<b>(.*?)</b> en promedio", salto, re.S)
    if m:
        v["tir_antes"], v["tir_despues"] = num(m.group(1)), num(m.group(2))
    m = re.search(r"diferencia de nivel NS\): ([+\-−]?\d+) pb", curva_usd)
    if m:
        v["prima_ley"] = num(m.group(1))
    if di_res:
        for col, key in (("pd_actual", "antes"), ("pd_post", "despues"), ("pd_post_ny", "despues_ny"), ("pd_largo", "largo")):
            v[col] = None if di_res.get(key) is None else di_res[key] * 100
    if tm and tm.get("bonos"):
        v["tamar_esp"] = max(tm["bonos"], key=lambda b: b["vto"])["tamar_futura"]
    try:
        import instrumentos as I
        c = I.serie_bcra(150, DESDE_RELLENO, date.today().isoformat())
        v["caucion"] = c[max(c)] if c else None
    except Exception as e:  # noqa: BLE001
        print("caución:", e)
    return v


ESTILOS = """
#vh .vh-barra{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
#vh select{font:inherit;padding:6px 8px;border:1px solid var(--borde,#ccc);border-radius:8px;background:var(--fondo-2,transparent);color:inherit;max-width:100%}
#vh-graf{width:100%;min-height:240px}
#vh-graf svg{display:block;width:100%}
#vh .vh-kpi{display:flex;gap:18px;flex-wrap:wrap;margin:6px 0 2px}
#vh .vh-kpi div{min-width:110px}
#vh .vh-kpi small{display:block;color:var(--mut,#777);font-size:12px}
#vh .vh-kpi b{font-size:18px}
"""

SCRIPT = r"""<script>(async()=>{
const D=await cargarDatos('vh-datos');
const sel=document.getElementById('vh-var'), sel2=document.getElementById('vh-var2');
const fmt=(v,u)=>v==null?'–':(u==='$'?'$ '+v.toLocaleString('es-AR',{maximumFractionDigits:2}):u==='pb'?Math.round(v).toLocaleString('es-AR')+' pb':v.toLocaleString('es-AR',{maximumFractionDigits:2})+'%');
const fF=s=>s.slice(8,10)+'/'+s.slice(5,7)+'/'+s.slice(2,4);
let per='12';
function corte(){if(per==='todo')return '0000';const u=D.filas[D.filas.length-1][0],d=new Date(u+'T12:00:00');d.setMonth(d.getMonth()-(+per));return d.toISOString().slice(0,10)}
function serie(id){const i=D.cols.findIndex(c=>c[0]===id),c0=corte();return D.filas.filter(f=>f[i+1]!=null&&f[0]>=c0).map(f=>[f[0],f[i+1]])}
document.querySelectorAll('#vh [data-vper]').forEach(b=>b.addEventListener('click',()=>{per=b.dataset.vper;document.querySelectorAll('#vh [data-vper]').forEach(x=>{x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b)});dibujar()}));
function dibujar(){
  const g=document.getElementById('vh-graf'), c1=D.cols.find(c=>c[0]===sel.value), c2=D.cols.find(c=>c[0]===sel2.value);
  const s1=serie(sel.value), s2=c2?serie(sel2.value):[];
  const k=document.getElementById('vh-kpi');
  const delta=(s,n)=>s.length>n?s[s.length-1][1]-s[s.length-1-n][1]:null;
  const dtxt=(v,u)=>v==null?'–':(v>0?'+':'')+(u==='pb'?Math.round(v)+' pb':u==='$'?v.toLocaleString('es-AR',{maximumFractionDigits:2}):v.toLocaleString('es-AR',{maximumFractionDigits:2})+' pp');
  k.innerHTML=s1.length?`<div><small>Último (${fF(s1[s1.length-1][0])})</small><b>${fmt(s1[s1.length-1][1],c1[2])}</b></div><div><small>Δ 1 rueda</small><b>${dtxt(delta(s1,1),c1[2])}</b></div><div><small>Δ 5 ruedas</small><b>${dtxt(delta(s1,5),c1[2])}</b></div><div><small>Ruedas guardadas</small><b>${s1.length}</b></div>`:'';
  if(s1.length<2){g.innerHTML=`<p class="mut">${c1[1]}: sin historia pública; se guarda en cada cierre desde que se agregó. El gráfico aparece con la segunda rueda.</p>`;return}
  const W=Math.max(g.clientWidth,300),H=W<600?240:300,ml=58,mr=c2&&s2.length>1?58:14,mt=14,mb=26;
  const fechas=[...new Set([...s1,...s2].map(p=>p[0]))].sort(), t=f=>new Date(f+'T12:00:00').getTime();
  const t0=t(fechas[0]),t1=t(fechas[fechas.length-1])||t0+1, X=f=>ml+(t(f)-t0)/((t1-t0)||1)*(W-ml-mr);
  const esc=(s)=>{let lo=Math.min(...s.map(p=>p[1])),hi=Math.max(...s.map(p=>p[1]));const pad=(hi-lo)*.08||Math.abs(hi)*.02||1;return[lo-pad,hi+pad]};
  const [a,b]=esc(s1), Y=v=>mt+(b-v)/(b-a)*(H-mt-mb);
  let svg=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${c1[1]}">`;
  for(let i=0;i<=4;i++){const v=a+(b-a)*i/4,y=Y(v);svg+=`<line x1="${ml}" x2="${W-mr}" y1="${y}" y2="${y}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${y+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${fmt(v,c1[2]).replace(' pb','')}</text>`}
  const n=Math.min(6,fechas.length);for(let i=0;i<n;i++){const f=fechas[Math.round(i*(fechas.length-1)/Math.max(n-1,1))];svg+=`<text x="${X(f)}" y="${H-8}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${fF(f)}</text>`}
  svg+=`<polyline fill="none" stroke="#1f5fa8" stroke-width="2" points="${s1.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  if(s1.length<90)s1.forEach(p=>svg+=`<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="2.5" fill="#1f5fa8"/>`);
  svg+=`<line id="vh-cruz" y1="${mt}" y2="${H-mb}" stroke="currentColor" opacity="0" stroke-dasharray="3 3"/><rect x="${ml}" y="${mt}" width="${W-ml-mr}" height="${H-mt-mb}" fill="transparent" id="vh-zona"/>`;
  if(c2&&s2.length>1){const [a2,b2]=esc(s2),Y2=v=>mt+(b2-v)/(b2-a2)*(H-mt-mb);
    for(let i=0;i<=4;i++){const v=a2+(b2-a2)*i/4;svg+=`<text x="${W-mr+6}" y="${Y2(v)+4}" font-size="11" fill="#c8321e" opacity=".8">${fmt(v,c2[2]).replace(' pb','')}</text>`}
    svg+=`<polyline fill="none" stroke="#c8321e" stroke-width="1.6" stroke-dasharray="5 3" points="${s2.map(p=>X(p[0])+','+Y2(p[1])).join(' ')}"/>`}
  g.innerHTML=svg+'</svg><div id="vh-tip" class="mut" style="min-height:1.4em"></div>'+(c2&&s2.length>1?`<p class="mut"><span style="color:#1f5fa8">━</span> ${c1[1]} (eje izq.) · <span style="color:#c8321e">╍</span> ${c2[1]} (eje der.)</p>`:'');
  const zona=g.querySelector('#vh-zona'),cruz=g.querySelector('#vh-cruz'),tip=g.querySelector('#vh-tip'),m2=new Map(s2);
  const mover=e=>{const r=zona.getBoundingClientRect(),x=(e.touches?e.touches[0].clientX:e.clientX)-r.left,sx=W/g.querySelector('svg').getBoundingClientRect().width;
    let best=s1[0];for(const p of s1){if(Math.abs(X(p[0])-(ml+x*sx))<Math.abs(X(best[0])-(ml+x*sx)))best=p}
    cruz.setAttribute('x1',X(best[0]));cruz.setAttribute('x2',X(best[0]));cruz.setAttribute('opacity','.5');
    tip.innerHTML=`<b>${fF(best[0])}</b> · ${c1[1]}: <b>${fmt(best[1],c1[2])}</b>`+(c2&&m2.has(best[0])?` · ${c2[1]}: <b>${fmt(m2.get(best[0]),c2[2])}</b>`:'')};
  zona.addEventListener('mousemove',mover);zona.addEventListener('touchmove',mover,{passive:true});
}
sel.addEventListener('change',dibujar);sel2.addEventListener('change',dibujar);
let r;addEventListener('resize',()=>{clearTimeout(r);r=setTimeout(dibujar,150)});dibujar();
})()</script>"""


def seccion() -> str:
    filas = leer()
    datos = {"cols": [list(v) for v in VARIABLES], "desde": filas[0]["fecha"] if filas else date.today().isoformat(),
             "filas": [[f["fecha"]] + [float(f[c]) if f.get(c) not in (None, "") else None for c in COLS[1:]] for f in filas]}
    grupos: dict[str, list] = {}
    for i, n, u, g in VARIABLES:
        grupos.setdefault(g, []).append(f'<option value="{i}">{n}</option>')
    opts = "".join(f'<optgroup label="{g}">{"".join(o)}</optgroup>' for g, o in grupos.items())
    propias = filas[-1]["fecha"] if filas else "–"
    return f"""<h2 id="historia">Cómo se fueron moviendo</h2>
<p class="lead">Serie diaria de las variables de la página, guardada en cada cierre (datos/variables_historial.csv, descargable desde GitHub).
Hacia atrás (desde sep-2020) se reconstruyó con las mismas fórmulas todo lo que tiene precios públicos: EMBI, A3500, caución, MEP, CCL,
brecha, spread propio contra la curva de Treasuries de cada día y prima de ley (Nelson-Siegel). Forward post cambio de gobierno, breakevens,
probabilidad de default por tramo y TAMAR esperada no tienen historia pública de precios (AO27/AO28, LECAP): se guardan desde el 30/11/2026.</p>
<div id="vh"><div class="vh-barra"><label>Variable <select id="vh-var">{opts}</select></label>
<label>Comparar con <select id="vh-var2"><option value="">—</option>{opts}</select></label>
<div class="toggle" role="group" aria-label="Período">{"".join(f'<button type="button" data-vper="{k}" aria-pressed="{str(k == "12").lower()}"{' class="on"' if k == "12" else ""}>{n}</button>' for k, n in (("1", "1M"), ("6", "6M"), ("12", "1A"), ("36", "3A"), ("todo", "Desde 2020")))}</div></div>
<div class="vh-kpi" id="vh-kpi"></div><div id="vh-graf"></div>
<p class="mut">Última fila guardada: {propias}. <a href="https://github.com/zagopereyra7-ui/curva-soberana/blob/main/datos/variables_historial.csv">Bajar el CSV</a>.</p></div>
<script type="application/json" id="vh-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""
