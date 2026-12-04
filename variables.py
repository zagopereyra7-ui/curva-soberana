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
    ("tamar_esp", "TAMAR esperada (bono TAMAR más largo con LECAP gemela)", "%", "Pesos"),
]
COLS = ["fecha"] + [v[0] for v in VARIABLES]

# 01/12/2026: más variables con historia pública, solo para el gráfico (no van al CSV propio). Se bajan en cada corrida y
# quedan en datos/series_extra.json: si una fuente falla, se usa lo último guardado.
EXTRAS = [  # id, nombre, unidad, grupo, fuente
    ("reservas", "Reservas internacionales (BCRA)", "US$ M", "Dinero y reservas", ("bcra", 1)),
    ("base", "Base monetaria", "$ M", "Dinero y reservas", ("bcra", 15)),
    ("depositos", "Depósitos en pesos", "$ M", "Dinero y reservas", ("bcra", 21)),
    ("prestamos", "Préstamos al sector privado", "$ M", "Dinero y reservas", ("bcra", 26)),
    ("m2_ia", "M2 privado, variación interanual", "%", "Dinero y reservas", ("bcra", 25)),
    ("badlar", "BADLAR bancos privados (TNA)", "%", "Pesos", ("bcra", 7)),
    ("tamar", "TAMAR bancos privados (TNA)", "%", "Pesos", ("bcra", 136)),
    ("inf_mes", "Inflación mensual (IPC)", "%", "Inflación y actividad", ("bcra", 27)),
    ("inf_ia", "Inflación interanual (IPC)", "%", "Inflación y actividad", ("bcra", 28)),
    ("inf_esp12", "Inflación esperada 12 meses (REM)", "%", "Inflación y actividad", ("bcra", 29)),
    ("tasa_real", "Tasa real mensual (caución − inflación)", "%", "Inflación y actividad", ("calc", "tasa_real")),
    ("emae", "Actividad económica (EMAE, desestacionalizado)", "índice", "Inflación y actividad", ("indec", "143.3_NO_PR_2004_A_31")),
    ("ust10", "Treasury 10 años", "%", "Mundo", ("global", "ust10")),
    ("dxy", "Dólar global (DXY)", "índice", "Mundo", ("global", "dxy")),
    ("soja", "Soja (Chicago)", "US¢/bushel", "Mundo", ("global", "soja")),
    ("brent", "Petróleo Brent", "US$/barril", "Mundo", ("global", "brent")),
]
# Pares que tiene sentido mirar juntos: (variable, comparar con, título, qué mirar)
RELACIONES = [
    ("a3500", "ccl", "Dólar oficial y CCL", "Cuando se separan, sube la brecha: el mercado paga más por el dólar libre que por el oficial."),
    ("embi", "reservas", "Riesgo país y reservas", "Más reservas = más con qué pagar: en general, cuando suben las reservas baja el riesgo país."),
    ("brecha", "reservas", "Brecha y reservas", "Con reservas que caen, la brecha suele abrirse: el mercado anticipa que el oficial no se sostiene."),
    ("inf_mes", "tasa_real", "Inflación y tasa real", "Si la tasa real es negativa, el plazo fijo o la caución pierden contra la inflación."),
    ("inf_mes", "inf_3m", "Inflación: dato y lo que espera el mercado", "La inflación que descuentan los bonos contra la que después se publica."),
    ("emae", "inf_ia", "Actividad e inflación", "Bajar la inflación suele costar actividad al principio; la pregunta es cuánto y por cuánto tiempo."),
    ("base", "inf_ia", "Base monetaria e inflación", "Emisión de pesos e inflación: la relación existe pero con rezago y no es mecánica."),
    ("embi", "ust10", "Riesgo país y tasa de EE.UU.", "Si sube la tasa de EE.UU., los emergentes suelen pagar más; lo que no acompaña es riesgo propio."),
    ("embi", "soja", "Riesgo país y soja", "La soja trae dólares: precios altos ayudan a las reservas y suelen bajar el riesgo país."),
]
SERIES_EXTRA = BASE / "datos" / "series_extra.json"


def _bajar_extras() -> dict[str, list]:
    """{id: [[fecha, valor], ...]} de todas las EXTRAS, con lo guardado como respaldo."""
    import urllib.request
    try:
        viejo = json.loads(SERIES_EXTRA.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        viejo = {}
    out: dict[str, list] = {}
    hoy = date.today().isoformat()
    for i, _, _, _, (tipo, ref) in EXTRAS:
        try:
            if tipo == "bcra":
                import instrumentos as I
                serie = {}
                for a in range(2020, date.today().year + 1):   # la API devuelve hasta 3000 datos: de a un año
                    serie.update(I.serie_bcra(ref, f"{a}-01-01", min(f"{a}-12-31", hoy)))
                out[i] = sorted([k.isoformat(), v] for k, v in serie.items())
            elif tipo == "indec":
                u = f"https://apis.datos.gob.ar/series/api/series/?ids={ref}&start_date=2020-01-01&limit=1000&format=json"
                d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8.4.0"}), timeout=40))
                out[i] = [[f, v] for f, v in d["data"] if v is not None]
            elif tipo == "global":
                g = json.loads((BASE / "datos" / "mercados_globales.json").read_text(encoding="utf-8"))
                out[i] = [p for p in g[ref]["puntos"] if p[0] >= "2020-01-01"]
        except Exception as e:  # noqa: BLE001
            print(f"serie extra {i}:", e)
        if not out.get(i) and viejo.get(i):
            out[i] = viejo[i]
    # tasa real mensual: caución promedio del mes (TNA/12) contra la inflación del mes
    cauc: dict[str, list] = {}
    for f in leer():
        if f.get("caucion"):
            cauc.setdefault(f["fecha"][:7], []).append(float(f["caucion"]))
    out["tasa_real"] = [[f, round(((1 + sum(cauc[f[:7]]) / len(cauc[f[:7]]) / 1200) / (1 + v / 100) - 1) * 100, 3)]
                        for f, v in out.get("inf_mes", []) if f[:7] in cauc]
    try:
        SERIES_EXTRA.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("series_extra:", e)
    return out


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
        # Desde 04/12/2026: el bono más largo CON LECAP de comparación real. Los que vencen después de la última LECAP
        # usan una tasa fija extrapolada (indicativo) y daban ~8 pp menos que el resto.
        firmes = [b for b in tm["bonos"] if not b.get("indicativo")]
        if firmes:
            v["tamar_esp"] = max(firmes, key=lambda b: b["vto"])["tamar_futura"]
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
#vh .vh-rel{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0 6px}
#vh .vh-rel span{font-size:12.5px;color:var(--mut);margin-right:2px}
#vh .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#vh .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#vh .vh-que{font-size:14px;margin:6px 0 4px;min-height:1.2em;border-left:3px solid var(--acento);padding-left:10px}
#vh .vh-que:empty{display:none}
"""

SCRIPT = r"""<script>(async()=>{
const D=await cargarDatos('vh-datos');
const sel=document.getElementById('vh-var'), sel2=document.getElementById('vh-var2');
const fmt=(v,u)=>v==null?'–':(u==='$'?'$ '+v.toLocaleString('es-AR',{maximumFractionDigits:2}):u==='pb'?Math.round(v).toLocaleString('es-AR')+' pb':u==='%'?v.toLocaleString('es-AR',{maximumFractionDigits:2})+'%':v.toLocaleString('es-AR',{maximumFractionDigits:Math.abs(v)>999?0:2})+' '+u);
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
  const dtxt=(v,u)=>v==null?'–':(v>0?'+':'')+(u==='pb'?Math.round(v)+' pb':u==='%'?v.toLocaleString('es-AR',{maximumFractionDigits:2})+' pp':v.toLocaleString('es-AR',{maximumFractionDigits:Math.abs(v)>999?0:2}));
  k.innerHTML=s1.length?`<div><small>Último (${fF(s1[s1.length-1][0])})</small><b>${fmt(s1[s1.length-1][1],c1[2])}</b></div><div><small>Contra el dato anterior</small><b>${dtxt(delta(s1,1),c1[2])}</b></div><div><small>Contra el inicio del período</small><b>${dtxt(s1.length>1?s1[s1.length-1][1]-s1[0][1]:null,c1[2])}</b></div>`:'';
  if(s1.length<2){g.innerHTML=`<p class="mut">${c1[1]}: sin historia pública; se guarda en cada cierre desde que se agregó. El gráfico aparece con la segunda rueda.</p>`;return}
  const W=Math.max(g.clientWidth,300),H=W<600?240:300,ml=58,mr=c2&&s2.length>1?58:14,mt=14,mb=26;
  const fechas=[...new Set([...s1,...s2].map(p=>p[0]))].sort(), t=f=>new Date(f+'T12:00:00').getTime();
  const t0=t(fechas[0]),t1=t(fechas[fechas.length-1])||t0+1, X=f=>ml+(t(f)-t0)/((t1-t0)||1)*(W-ml-mr);
  const esc=(s)=>{let lo=Math.min(...s.map(p=>p[1])),hi=Math.max(...s.map(p=>p[1]));const pad=(hi-lo)*.08||Math.abs(hi)*.02||1;return[lo-pad,hi+pad]};
  const [a,b]=esc(s1), Y=v=>mt+(b-v)/(b-a)*(H-mt-mb);
  let svg=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${c1[1]}">`;
  for(let i=0;i<=4;i++){const v=a+(b-a)*i/4,y=Y(v);svg+=`<line x1="${ml}" x2="${W-mr}" y1="${y}" y2="${y}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${y+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${fmt(v,c1[2]).replace(/ [^0-9].*$/,'')}</text>`}
  const n=Math.min(6,fechas.length);for(let i=0;i<n;i++){const f=fechas[Math.round(i*(fechas.length-1)/Math.max(n-1,1))];svg+=`<text x="${X(f)}" y="${H-8}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${fF(f)}</text>`}
  svg+=`<polyline fill="none" stroke="#1f5fa8" stroke-width="2" points="${s1.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  if(s1.length<90)s1.forEach(p=>svg+=`<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="2.5" fill="#1f5fa8"/>`);
  svg+=`<line id="vh-cruz" y1="${mt}" y2="${H-mb}" stroke="currentColor" opacity="0" stroke-dasharray="3 3"/><rect x="${ml}" y="${mt}" width="${W-ml-mr}" height="${H-mt-mb}" fill="transparent" id="vh-zona"/>`;
  if(c2&&s2.length>1){const [a2,b2]=esc(s2),Y2=v=>mt+(b2-v)/(b2-a2)*(H-mt-mb);
    for(let i=0;i<=4;i++){const v=a2+(b2-a2)*i/4;svg+=`<text x="${W-mr+6}" y="${Y2(v)+4}" font-size="11" fill="#c8321e" opacity=".8">${fmt(v,c2[2]).replace(/ [^0-9].*$/,'')}</text>`}
    svg+=`<polyline fill="none" stroke="#c8321e" stroke-width="1.6" stroke-dasharray="5 3" points="${s2.map(p=>X(p[0])+','+Y2(p[1])).join(' ')}"/>`}
  g.innerHTML=svg+'</svg><div id="vh-tip" class="mut" style="min-height:1.4em"></div>'+(c2&&s2.length>1?`<p class="mut"><span style="color:#1f5fa8">━</span> ${c1[1]} (eje izq.) · <span style="color:#c8321e">╍</span> ${c2[1]} (eje der.)</p>`:'');
  const zona=g.querySelector('#vh-zona'),cruz=g.querySelector('#vh-cruz'),tip=g.querySelector('#vh-tip'),m2=new Map(s2);
  const mover=e=>{const r=zona.getBoundingClientRect(),x=(e.touches?e.touches[0].clientX:e.clientX)-r.left,sx=W/g.querySelector('svg').getBoundingClientRect().width;
    let best=s1[0];for(const p of s1){if(Math.abs(X(p[0])-(ml+x*sx))<Math.abs(X(best[0])-(ml+x*sx)))best=p}
    cruz.setAttribute('x1',X(best[0]));cruz.setAttribute('x2',X(best[0]));cruz.setAttribute('opacity','.5');
    tip.innerHTML=`<b>${fF(best[0])}</b> · ${c1[1]}: <b>${fmt(best[1],c1[2])}</b>`+(c2&&m2.has(best[0])?` · ${c2[1]}: <b>${fmt(m2.get(best[0]),c2[2])}</b>`:'')};
  zona.addEventListener('mousemove',mover);zona.addEventListener('touchmove',mover,{passive:true});
}
const que=document.getElementById('vh-que'),chips=[...document.querySelectorAll('#vh .vh-rel .chip')];
const perA=k=>{per=k;document.querySelectorAll('#vh [data-vper]').forEach(x=>{x.classList.toggle('on',x.dataset.vper===k);x.setAttribute('aria-pressed',x.dataset.vper===k)})};
chips.forEach(b=>b.addEventListener('click',()=>{sel.value=b.dataset.a;sel2.value=b.dataset.b;chips.forEach(x=>x.classList.toggle('on',x===b));que.textContent=b.dataset.t;if(per!=='todo'&&per!=='36')perA('36');dibujar()}));
const libre=()=>{chips.forEach(x=>x.classList.remove('on'));que.textContent='';dibujar()};sel.addEventListener('change',libre);sel2.addEventListener('change',libre);
if(chips[0])chips[0].click();
let r;addEventListener('resize',()=>{clearTimeout(r);r=setTimeout(dibujar,150)});if(!chips[0])dibujar();
})()</script>"""


def html_esc(t: str) -> str:
    import html
    return html.escape(t, quote=True)


def seccion() -> str:
    filas = leer()
    ext = _bajar_extras()
    todas = [list(v) for v in VARIABLES] + [list(v[:4]) for v in EXTRAS]
    ancho = len(COLS) - 1 + len(EXTRAS)
    por_fecha = {f["fecha"]: [float(f[c]) if f.get(c) not in (None, "") else None for c in COLS[1:]] + [None] * len(EXTRAS) for f in filas}
    for j, v in enumerate(EXTRAS):
        for fch, val in ext.get(v[0], []):
            por_fecha.setdefault(fch, [None] * ancho)[len(COLS) - 1 + j] = val
    datos = {"cols": todas, "desde": min(por_fecha) if por_fecha else date.today().isoformat(),
             "filas": [[f] + por_fecha[f] for f in sorted(por_fecha)]}
    grupos: dict[str, list] = {}
    for i, n, u, g in todas:
        grupos.setdefault(g, []).append(f'<option value="{i}">{n}</option>')
    opts = "".join(f'<optgroup label="{g}">{"".join(o)}</optgroup>' for g, o in grupos.items())
    propias = filas[-1]["fecha"] if filas else "–"
    return f"""<h2 id="historia">Cómo se fueron moviendo</h2>
<p class="lead">Elegí una relación (o dos variables cualquiera) y mirá cómo se movieron juntas desde 2020.</p>
<p class="mut">Variables propias: serie diaria guardada en cada cierre (datos/variables_historial.csv). Hacia atrás (desde sep-2020) se reconstruyó con las mismas
fórmulas todo lo que tiene precios públicos: EMBI, A3500, caución, MEP, CCL, brecha, spread propio y prima de ley. Forward post cambio de gobierno, breakevens,
probabilidad de default por tramo y TAMAR esperada se guardan desde el 30/11/2026. Variables de contexto: API del BCRA (reservas, dinero, tasas, IPC, REM),
INDEC vía datos.gob.ar (EMAE) y Yahoo (Treasury, DXY, soja, Brent; mensuales). Tasa real: caución promedio del mes (TNA/12) contra la inflación del mes.</p>
<div id="vh"><div class="vh-barra"><label>Variable <select id="vh-var">{opts}</select></label>
<label>Comparar con <select id="vh-var2"><option value="">—</option>{opts}</select></label>
<div class="toggle" role="group" aria-label="Período">{"".join(f'<button type="button" data-vper="{k}" aria-pressed="{str(k == "12").lower()}"{' class="on"' if k == "12" else ""}>{n}</button>' for k, n in (("1", "1M"), ("6", "6M"), ("12", "1A"), ("36", "3A"), ("todo", "Desde 2020")))}</div></div>
<div class="vh-rel"><span>Relaciones para mirar:</span>{"".join(f'<button type="button" class="chip" data-a="{a}" data-b="{b}" data-t="{html_esc(t)}">{n}</button>' for a, b, n, t in RELACIONES)}</div>
<p class="vh-que" id="vh-que"></p>
<div class="vh-kpi" id="vh-kpi"></div><div id="vh-graf"></div>
<p class="mut">Última fila guardada: {propias}. <a href="https://github.com/zagopereyra7-ui/curva-soberana/blob/main/datos/variables_historial.csv">Bajar el CSV</a>.</p></div>
<script type="application/json" id="vh-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""
