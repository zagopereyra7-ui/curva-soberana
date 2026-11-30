"""Riesgo país: serie histórica, línea de tiempo de eventos y spread propio de los Globales contra los Treasuries.

- Serie: EMBI Argentina de JP Morgan (puntos básicos), vía api.argentinadatos.com, desde 1999. Copia en
  datos/riesgo_pais.json por si la fuente no responde.
- Mercados para comparar (eje derecho, uno a la vez): Treasury a 10 años, soja, petróleo Brent, dólar global (DXY) y
  bonos emergentes en dólares (ETF EMB). Yahoo Finance, semanal. Copia en datos/mercados_globales.json.
- Eventos: datos/eventos.json (curados a mano, con categoría). Para cada uno se mide la reacción: riesgo país la rueda
  anterior contra 5 ruedas después.
- Saltos sin evento: ruedas en que el riesgo país se movió 8% o más (y al menos 60 pb) sin un evento cargado a ±7 días.
  Es la lista de "qué pasó acá" para investigar y sumar a eventos.json.
- Spread propio: TIR de cada Global (pasada a semestral, como la cotiza el mercado) menos el Treasury de igual
  duration (curva diaria del Tesoro de EE.UU., interpolada). El promedio se compara con el EMBI: si se separan mucho,
  algo está mal en los precios o en el cálculo.
"""
from __future__ import annotations

import csv
import io
import json
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0"}
COPIA_RP = BASE / "datos" / "riesgo_pais.json"
COPIA_GLOB = BASE / "datos" / "mercados_globales.json"
EVENTOS = BASE / "datos" / "eventos.json"
CATEGORIAS = {
    "arg_politica": "Política argentina", "arg_medidas": "Leyes y medidas", "deuda": "Deuda y FMI",
    "tasas": "Tasas internacionales", "geopolitica": "Guerras y geopolítica", "commodities": "Precios de intercambio",
    "externo": "Elecciones y crisis afuera",
}
GLOBALES = [  # (id, símbolo Yahoo, nombre, unidad)
    ("ust10", "^TNX", "Treasury 10 años", "%"),
    ("soja", "ZS=F", "Soja (Chicago)", "US¢/bushel"),
    ("brent", "BZ=F", "Petróleo Brent", "US$/barril"),
    ("dxy", "DX-Y.NYB", "Dólar global (DXY)", "índice"),
    ("emb", "EMB", "Bonos emergentes (ETF EMB)", "US$"),
]
UST_PLAZOS = [("1 Mo", 1 / 12), ("2 Mo", 2 / 12), ("3 Mo", .25), ("4 Mo", 1 / 3), ("6 Mo", .5), ("1 Yr", 1), ("2 Yr", 2),
              ("3 Yr", 3), ("5 Yr", 5), ("7 Yr", 7), ("10 Yr", 10), ("20 Yr", 20), ("30 Yr", 30)]


def _bajar(url: str, texto: bool = False):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()
    return r.decode("utf-8") if texto else json.loads(r)


def serie() -> list[tuple[str, float]]:
    try:
        d = _bajar("https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais")
        s = sorted((x["fecha"], float(x["valor"])) for x in d if x.get("valor"))
        if len(s) < 1000:
            raise ValueError("serie corta")
        COPIA_RP.write_text(json.dumps(s), encoding="utf-8")
        return s
    except Exception as e:  # noqa: BLE001
        print("riesgo país: uso la copia guardada,", e)
        return [tuple(x) for x in json.loads(COPIA_RP.read_text(encoding="utf-8"))]


def globales() -> dict:
    out = {}
    viejo = json.loads(COPIA_GLOB.read_text(encoding="utf-8")) if COPIA_GLOB.exists() else {}
    for gid, sim, nombre, unidad in GLOBALES:
        try:
            pts = {}
            for rango, intervalo in (("max", "1mo"), ("10y", "1wk")):     # mensual para lo viejo, semanal los últimos 10 años
                r = _bajar(f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sim)}?range={rango}&interval={intervalo}")["chart"]["result"][0]
                cierres = r["indicators"]["quote"][0]["close"]
                nuevos = {datetime.fromtimestamp(t, tz=timezone.utc).date().isoformat(): round(c, 3) for t, c in zip(r["timestamp"], cierres) if c}
                if intervalo == "1wk" and nuevos:
                    pts = {f: v for f, v in pts.items() if f < min(nuevos)}
                pts.update(nuevos)
            out[gid] = {"nombre": nombre, "unidad": unidad, "puntos": sorted(pts.items())}
        except Exception as e:  # noqa: BLE001
            print("mercados globales:", sim, e)
            if gid in viejo:
                out[gid] = viejo[gid]
    COPIA_GLOB.write_text(json.dumps(out), encoding="utf-8")
    return out


def curva_ust() -> tuple[str, list[tuple[float, float]]] | None:
    """Curva par de los Treasuries del último día publicado: [(años, rendimiento %)]."""
    hoy = date.today()
    for anio in (hoy.year, hoy.year - 1):
        try:
            txt = _bajar("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                         f"{anio}/all?type=daily_treasury_yield_curve&field_tdr_date_value={anio}&page&_format=csv", texto=True)
            fila = next(csv.DictReader(io.StringIO(txt)))
            pts = [(t, float(fila[k])) for k, t in UST_PLAZOS if fila.get(k)]
            m, d_, a = fila["Date"].split("/")
            return f"{a}-{m}-{d_}", pts
        except Exception as e:  # noqa: BLE001
            print("Treasuries:", anio, e)
    return None


def interpolar(pts: list[tuple[float, float]], x: float) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def spread_propio(d: dict) -> dict | None:
    ust = curva_ust()
    if not ust:
        return None
    fecha_ust, pts = ust
    bonos = []
    for f in d["filas"]:
        if f.get("grupo") == "GD (ley NY)" and f.get("tir") is not None and f.get("md") and not f.get("revisar"):
            tir_sa = 2 * ((1 + f["tir"] / 100) ** 0.5 - 1) * 100    # TIR efectiva anual (en %) -> semestral, en %
            dur = f["md"] * (1 + tir_sa / 200)                       # Macaulay aproximada para buscar el Treasury
            t = interpolar(pts, dur)
            bonos.append({"ticker": f["ticker"], "tir_sa": tir_sa, "ust": t, "spread": (tir_sa - t) * 100, "dur": dur})
    if not bonos:
        return None
    return {"fecha_ust": fecha_ust, "bonos": bonos, "promedio": sum(b["spread"] for b in bonos) / len(bonos), "ust": pts}


def reacciones(s: list[tuple[str, float]], eventos: list[dict]) -> list[dict]:
    fechas = [x[0] for x in s]
    import bisect
    out = []
    for e in sorted(eventos, key=lambda e: e["fecha"]):
        i = bisect.bisect_left(fechas, e["fecha"])
        if i == 0 or i >= len(s):
            continue
        antes = s[i - 1][1]
        j = min(i + 4, len(s) - 1)                                  # 5 ruedas contando la del evento
        despues = s[j][1]
        out.append({**e, "antes": antes, "despues": despues, "dpb": despues - antes, "dpct": (despues / antes - 1) * 100})
    return out


def saltos(s: list[tuple[str, float]], eventos: list[dict]) -> list[dict]:
    fe = [date.fromisoformat(e["fecha"]) for e in eventos]
    out = []
    for (f0, v0), (f1, v1) in zip(s, s[1:]):
        if v0 > 0 and abs(v1 / v0 - 1) >= 0.08 and abs(v1 - v0) >= 60 and (date.fromisoformat(f1) - date.fromisoformat(f0)).days <= 5:
            d1 = date.fromisoformat(f1)
            if not any(abs((d1 - x).days) <= 7 for x in fe):
                out.append({"fecha": f1, "antes": v0, "despues": v1, "dpb": v1 - v0, "dpct": (v1 / v0 - 1) * 100})
    return out


def calcular(d: dict | None = None) -> dict:
    s = serie()
    ev = json.loads(EVENTOS.read_text(encoding="utf-8"))["eventos"]
    sp = None
    if d:
        try:
            sp = spread_propio(d)
        except Exception as e:  # noqa: BLE001
            print("spread propio:", e)
    return {"serie": s, "eventos": reacciones(s, ev), "saltos": saltos(s, ev), "globales": globales(),
            "categorias": CATEGORIAS, "spread": sp}


def variacion(s, ruedas: int) -> float | None:
    return s[-1][1] - s[-1 - ruedas][1] if len(s) > ruedas else None


SCRIPT = r"""<script>(async()=>{
const D=await cargarDatos('rp-datos'), raiz=document.getElementById('rp');
const S=D.serie.map(([f,v])=>[new Date(f+'T12:00:00'),v]);
let desde='5', glob='', log=false; const cats=new Set(Object.keys(D.categorias));
const fmtF=d=>d.toLocaleDateString('es-AR',{day:'2-digit',month:'2-digit',year:'numeric'});
const pb=v=>Math.round(v).toLocaleString('es-AR');
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const col={arg_politica:'#1f5fa8',arg_medidas:'#7b3fa0',deuda:'#c8321e',tasas:'#0e8fa3',geopolitica:'#b45309',commodities:'#2f8a4e',externo:'#6b6a72'};
function dibujar(){
  const g=document.getElementById('rp-graf'), W=Math.max(g.clientWidth,300), H=W<600?300:380, ml=48, mr=glob?54:14, mt=26, mb=28;
  const fin=S[S.length-1][0], ini=desde==='todo'?S[0][0]:new Date(fin.getFullYear()-(+desde),fin.getMonth(),fin.getDate());
  const pts=S.filter(p=>p[0]>=ini); if(pts.length<2){g.innerHTML='';return}
  const t0=pts[0][0].getTime(), t1=fin.getTime(), X=t=>ml+(t-t0)/(t1-t0)*(W-ml-mr);
  let lo=Math.min(...pts.map(p=>p[1])), hi=Math.max(...pts.map(p=>p[1]));
  const tr=log?Math.log:(v=>v); lo=log?lo*.9:Math.max(0,lo-(hi-lo)*.08); hi=log?hi*1.1:hi+(hi-lo)*.08;
  const Y=v=>mt+(tr(hi)-tr(v))/(tr(hi)-tr(lo))*(H-mt-mb);
  let o=`<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Riesgo país">`;
  const ticks=[]; if(log){[100,200,300,500,700,1000,1500,2000,3000,5000,7000].forEach(v=>{if(v>=lo&&v<=hi)ticks.push(v)})}else{const p=[50,100,200,250,500,1000,2000][[50,100,200,250,500,1000,2000].findIndex(p=>(hi-lo)/p<=7)]||2000;for(let v=Math.ceil(lo/p)*p;v<=hi;v+=p)ticks.push(v)}
  ticks.forEach(v=>o+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" class="grid"/><text x="${ml-6}" y="${Y(v)+4}" class="eje" text-anchor="end">${pb(v)}</text>`);
  const anios=(t1-t0)/3.156e10, paso=anios>12?4:anios>6?2:anios>2.5?1:0;
  for(let y=pts[0][0].getFullYear()+1;y<=fin.getFullYear();y++){if(paso&&y%paso)continue;const t=new Date(y,0,1).getTime();if(t<t0)continue;o+=`<text x="${X(t)}" y="${H-8}" class="eje" text-anchor="middle">${y}</text>`}
  if(!paso){for(let m=new Date(pts[0][0].getFullYear(),pts[0][0].getMonth()+1,1);m<=fin;m.setMonth(m.getMonth()+(anios>1?3:1)))o+=`<text x="${X(m.getTime())}" y="${H-8}" class="eje" text-anchor="middle">${m.toLocaleDateString('es-AR',{month:'short',year:'2-digit'})}</text>`}
  const evs=D.eventos.filter(e=>cats.has(e.cat)&&new Date(e.fecha)>=ini);
  evs.forEach((e,i)=>{const x=X(new Date(e.fecha+'T12:00:00').getTime());o+=`<line x1="${x}" x2="${x}" y1="${mt-6}" y2="${H-mb}" stroke="${col[e.cat]}" stroke-opacity=".45" stroke-dasharray="2 3"/><circle cx="${x}" cy="${mt-8}" r="5" fill="${col[e.cat]}" class="rp-ev" data-i="${D.eventos.indexOf(e)}"><title>${esc(fmtF(new Date(e.fecha+'T12:00:00'))+' · '+e.titulo+' · '+(e.dpb>0?'+':'')+pb(e.dpb)+' pb en 5 ruedas')}</title></circle>`});
  if(raiz.querySelector('#rp-saltos').checked)D.saltos.filter(s=>new Date(s.fecha)>=ini).forEach(s=>{const x=X(new Date(s.fecha+'T12:00:00').getTime());o+=`<rect x="${x-3}" y="${H-mb-8}" width="6" height="8" fill="var(--mut)"><title>${esc(fmtF(new Date(s.fecha+'T12:00:00'))+': '+(s.dpb>0?'+':'')+pb(s.dpb)+' pb en una rueda, sin evento cargado')}</title></rect>`});
  if(glob&&D.globales[glob]){const G=D.globales[glob], gp=G.puntos.map(([f,v])=>[new Date(f+'T12:00:00'),v]).filter(p=>p[0]>=ini);
    if(gp.length>1){const gl=Math.min(...gp.map(p=>p[1])),gh=Math.max(...gp.map(p=>p[1])),GY=v=>mt+(gh-v)/(gh-gl||1)*(H-mt-mb);
      o+=`<polyline fill="none" stroke="var(--c2)" stroke-width="1.6" opacity=".85" points="${gp.map(p=>X(p[0].getTime()).toFixed(1)+','+GY(p[1]).toFixed(1)).join(' ')}"/>`;
      [gl,(gl+gh)/2,gh].forEach(v=>o+=`<text x="${W-mr+6}" y="${GY(v)+4}" class="eje" fill="var(--c2)">${v.toLocaleString('es-AR',{maximumFractionDigits:v<20?2:0})}</text>`)}}
  const paso2=Math.max(1,Math.floor(pts.length/1400));
  o+=`<polyline fill="none" stroke="var(--fg)" stroke-width="1.8" points="${pts.filter((p,i)=>i%paso2===0||i===pts.length-1).map(p=>X(p[0].getTime()).toFixed(1)+','+Y(p[1]).toFixed(1)).join(' ')}"/>`;
  const u=pts[pts.length-1]; o+=`<circle cx="${X(u[0].getTime())}" cy="${Y(u[1])}" r="4" fill="var(--fg)"/>`;
  o+=`<line id="rp-cruz" y1="${mt}" y2="${H-mb}" stroke="var(--mut)" visibility="hidden"/><rect x="${ml}" y="${mt}" width="${W-ml-mr}" height="${H-mt-mb}" fill="transparent" id="rp-hit"/></svg><div id="rp-tip" class="rp-tip" hidden></div>`;
  g.innerHTML=o;
  const hit=g.querySelector('#rp-hit'), cruz=g.querySelector('#rp-cruz'), tip=g.querySelector('#rp-tip');
  hit.onmousemove=ev=>{const r=hit.getBoundingClientRect(), t=t0+(ev.clientX-r.left)/r.width*(t1-t0);let k=pts.findIndex(p=>p[0].getTime()>=t);if(k<0)k=pts.length-1;const p=pts[k];
    cruz.setAttribute('x1',X(p[0].getTime()));cruz.setAttribute('x2',X(p[0].getTime()));cruz.setAttribute('visibility','visible');
    let extra='';if(glob&&D.globales[glob]){const G=D.globales[glob];let best=null;for(const [f,v] of G.puntos){if(new Date(f+'T12:00:00')<=p[0])best=v}if(best!=null)extra=`<br>${esc(G.nombre)}: ${best.toLocaleString('es-AR')}`}
    tip.innerHTML=`<b>${fmtF(p[0])}</b><br>Riesgo país: ${pb(p[1])} pb${extra}`;tip.hidden=false;
    const gx=ev.clientX-g.getBoundingClientRect().left;tip.style.left=Math.min(gx+12,g.clientWidth-170)+'px';tip.style.top='34px'};
  hit.onmouseleave=()=>{cruz.setAttribute('visibility','hidden');tip.hidden=true};
  const filas=evs.slice().reverse().map(e=>`<tr><td class="n">${fmtF(new Date(e.fecha+'T12:00:00'))}</td><td><span class="rp-punto" style="background:${col[e.cat]}"></span>${esc(e.titulo)}</td><td class="mut">${esc(D.categorias[e.cat])}</td><td class="n">${pb(e.antes)}</td><td class="n">${pb(e.despues)}</td><td class="n ${e.dpb>0?'sube':'baja'}">${e.dpb>0?'+':''}${pb(e.dpb)}</td></tr>`).join('');
  document.getElementById('rp-tabla').innerHTML=filas?`<table><tr><th class="n">Fecha</th><th>Evento</th><th>Tipo</th><th class="n">Rueda previa</th><th class="n">5 ruedas después</th><th class="n">Reacción (pb)</th></tr>${filas}</table>`:'<p class="mut">Sin eventos en el período elegido.</p>';
}
document.getElementById('rp-cats').innerHTML=Object.entries(D.categorias).map(([k,n])=>`<label class="chip"><input type="checkbox" value="${k}" checked><span><i class="rp-punto" style="background:${col[k]}"></i>${n}</span></label>`).join('');
raiz.addEventListener('change',e=>{if(e.target.closest('#rp-cats')){e.target.checked?cats.add(e.target.value):cats.delete(e.target.value)}if(e.target.id==='rp-glob')glob=e.target.value;dibujar()});
raiz.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.rango){desde=b.dataset.rango;raiz.querySelectorAll('[data-rango]').forEach(x=>x.classList.toggle('on',x===b))}
  else if(b.dataset.escala){log=b.dataset.escala==='log';raiz.querySelectorAll('[data-escala]').forEach(x=>x.classList.toggle('on',x===b))}else return;dibujar()});
addEventListener('resize',()=>{clearTimeout(window._rpT);window._rpT=setTimeout(dibujar,150)});
dibujar();
})()</script>"""


def estudio(eventos: list[dict], anios: int = 10) -> str:
    """Qué mueve al riesgo país: reacción promedio por tipo de evento en los últimos 'anios' años (rueda previa contra 5 ruedas
    después). En % del nivel, para comparar 2018 (≈600 pb) con 2023 (≈2.500 pb)."""
    import statistics as st
    desde = (date.today() - timedelta(days=365 * anios)).isoformat()
    ev = [e for e in eventos if e["fecha"] >= desde]
    if not ev:
        return ""
    filas, det = [], []
    for cat, nombre in CATEGORIAS.items():
        xs = sorted([e for e in ev if e["cat"] == cat], key=lambda e: e["dpct"])
        if not xs:
            continue
        pcts = [e["dpct"] for e in xs]
        filas.append((st.mean(abs(x) for x in pcts), nombre, len(xs), st.mean(pcts), st.median(pcts), sum(x > 0 for x in pcts) / len(xs), xs[-1], xs[0]))
        det.append(f'<details class="detalle"><summary>{nombre} ({len(xs)})</summary><div class="tabla"><table><tr><th>Fecha</th><th>Evento</th><th class="n">pb</th><th class="n">%</th></tr>'
                   + "".join(f'<tr><td>{date.fromisoformat(e["fecha"]):%d/%m/%Y}</td><td>{e["titulo"]}</td><td class="n {"neg" if e["dpb"] > 0 else "pos"}">{e["dpb"]:+.0f}</td>'
                             f'<td class="n {"neg" if e["dpb"] > 0 else "pos"}">{f"{e['dpct']:+.1f}".replace(".", ",")}%</td></tr>' for e in sorted(xs, key=lambda e: e["fecha"], reverse=True))
                   + "</table></div></details>")
    cf = lambda v, sg=True: (f"{v:+.1f}" if sg else f"{v:.1f}").replace(".", ",")
    filas.sort(reverse=True)
    ext = max(abs(f[3]) for f in filas) or 1
    barra = lambda v: (f'<div class="evb"><i style="left:{50 if v >= 0 else 50 - abs(v) / ext * 50:.1f}%;width:{abs(v) / ext * 50:.1f}%;'
                       f'background:{"var(--pierde)" if v > 0 else "var(--gana)"}"></i></div>')
    tabla = "".join(f'<tr><td><b>{n}</b>{"<br><small class=mut>muestra chica</small>" if k < 5 else ""}</td><td class="n">{k}</td><td>{barra(m)}</td><td class="n {"neg" if m > 0 else "pos"}"><b>{cf(m)}%</b></td>'
                    f'<td class="n">{cf(md)}%</td><td class="n">{su * 100:.0f}%</td><td class="mut" style="font-size:12.5px">{mx["titulo"]} ({mx["dpct"]:+.0f}%)</td>'
                    f'<td class="mut" style="font-size:12.5px">{mn["titulo"]} ({mn["dpct"]:+.0f}%)</td></tr>' for _, n, k, m, md, su, mx, mn in filas)
    top = filas[0]
    return f"""<h3>Qué mueve al riesgo país: reacción por tipo de evento, últimos {anios} años</h3>
<p class="clave">Lo que más lo mueve es <b>{top[1].lower()}</b>: {cf(top[3])}% en promedio en las 5 ruedas siguientes ({top[2]} eventos; se movió en promedio {cf(top[0], False)}% para algún lado).</p>
<div class="tabla"><table><tr><th>Tipo de evento</th><th class="n">Eventos</th><th style="min-width:120px"></th><th class="n">Reacción promedio</th><th class="n">Mediana</th><th class="n">Veces que subió</th><th>La peor</th><th>La mejor</th></tr>{tabla}</table></div>
<details class="detalle"><summary>Ver los eventos de cada tipo</summary>{"".join(det)}</details>"""


def seccion(d: dict | None = None, datos: dict | None = None) -> str:
    try:
        datos = datos or calcular(d)
    except Exception as e:  # noqa: BLE001
        print("riesgo país:", e)
        return ""
    s = datos["serie"]
    ult_f, ult = s[-1]
    d1, d5, d20 = variacion(s, 1), variacion(s, 5), variacion(s, 21)
    hace1a = [v for f, v in s if f <= (date.fromisoformat(ult_f) - timedelta(days=365)).isoformat()]
    d250 = ult - hace1a[-1] if hace1a else None
    ff = lambda v: "–" if v is None else f"{v:+,.0f}".replace(",", ".")
    kpis = (f'<div class="kpi"><div class="mut">EMBI Argentina ({date.fromisoformat(ult_f):%d/%m/%Y})</div><div class="big">{ult:,.0f} <small>pb</small></div>'
            f'<div class="mut">1 rueda {ff(d1)} · 1 semana {ff(d5)} · 1 mes {ff(d20)} · 1 año {ff(d250)} pb</div></div>').replace(",", ".")
    sp = datos.get("spread")
    tabla_sp = ""
    if sp:
        dif = sp["promedio"] - ult
        kpis += (f'<div class="kpi"><div class="mut">Spread propio de los Globales (UST al {date.fromisoformat(sp["fecha_ust"]):%d/%m/%Y})</div>'
                 f'<div class="big">{sp["promedio"]:,.0f} <small>pb</small></div><div class="mut">{dif:+,.0f} pb contra el EMBI · promedio simple de {len(sp["bonos"])} Globales</div></div>').replace(",", ".")
        filas = "".join(f'<tr><td><b>{b["ticker"]}</b></td><td class="n">{b["tir_sa"]:.2f}%</td><td class="n">{b["dur"]:.2f}</td><td class="n">{b["ust"]:.2f}%</td><td class="n">{b["spread"]:,.0f}</td></tr>'.replace(",", "X").replace(".", ",").replace("X", ".")
                        for b in sp["bonos"])
        tabla_sp = ('<h3>Spread por bono contra el Treasury de igual duration</h3><div class="tabla"><table><tr><th>Bono</th><th class="n">TIR (semestral)</th>'
                    f'<th class="n">Duration (años)</th><th class="n">Treasury interpolado</th><th class="n">Spread (pb)</th></tr>{filas}</table></div>'
                    '<p class="mut">TIR efectiva anual pasada a capitalización semestral (convención de los Treasuries). Duration de Macaulay aproximada = MD × (1 + TIR/2). '
                    'Curva par diaria del Tesoro de EE.UU., interpolación lineal. El EMBI pondera por valor de mercado y usa spread sobre la curva cupón cero: '
                    'diferencias de 30-80 pb con este promedio simple son esperables.</p>')
    saltos = datos["saltos"]
    t_saltos = "".join(f'<tr><td class="n">{date.fromisoformat(x["fecha"]):%d/%m/%Y}</td><td class="n">{x["antes"]:,.0f}</td><td class="n">{x["despues"]:,.0f}</td>'
                       f'<td class="n">{x["dpb"]:+,.0f}</td><td class="n">{x["dpct"]:+.1f}%</td></tr>'.replace(",", "X").replace(".", ",").replace("X", ".")
                       for x in reversed(saltos[-25:]))
    opciones = "".join(f'<option value="{k}">{v["nombre"]}</option>' for k, v in datos["globales"].items())
    js = json.dumps({k: datos[k] for k in ("serie", "eventos", "saltos", "globales", "categorias")}, ensure_ascii=False).replace("</", "<\\/")
    return f"""<h2 id="riesgo">Riesgo país: historia y eventos</h2>
<p class="lead">EMBI Argentina desde 1999 con los hechos que lo movieron. Cada evento muestra la reacción medida (rueda previa contra 5 ruedas después).
Se puede superponer un mercado global para separar lo local de lo internacional.</p>
<div class="kpis">{kpis}</div>
<div id="rp">
<div class="rn-barra">
<div class="toggle" role="group" aria-label="Período"><button type="button" data-rango="1">1A</button><button type="button" data-rango="3">3A</button><button type="button" data-rango="5" class="on">5A</button><button type="button" data-rango="10">10A</button><button type="button" data-rango="todo">Desde 1999</button></div>
<div class="toggle" role="group" aria-label="Escala"><button type="button" data-escala="lin" class="on">Lineal</button><button type="button" data-escala="log">Log</button></div>
<label class="rp-sel">Comparar con <select id="rp-glob"><option value="">nada</option>{opciones}</select></label>
<label class="rp-sel"><input type="checkbox" id="rp-saltos" checked> saltos sin evento</label>
</div>
<div id="rp-cats" class="chips" style="margin:12px 0 4px"></div>
<div id="rp-graf" class="rp-graf"></div>
{estudio(datos["eventos"])}
<details class="detalle"><summary>Eventos del período del gráfico y su reacción</summary><div class="tabla" id="rp-tabla"></div></details>
</div>
<script type="application/json" id="rp-datos">{js}</script>
{SCRIPT}
<details class="detalle"><summary>Saltos sin evento cargado ({len(saltos)})</summary>
<p class="mut">Ruedas con una variación de 8% o más (y al menos 60 pb) sin un evento cargado a ±7 días: lo que falta explicar. Se agregan en datos/eventos.json.</p>
<div class="tabla"><table><tr><th class="n">Fecha</th><th class="n">Antes</th><th class="n">Después</th><th class="n">pb</th><th class="n">%</th></tr>{t_saltos}</table></div></details>
<details class="detalle"><summary>Spread propio contra Treasuries y fuentes</summary>{tabla_sp}
<p class="mut">Fuentes: EMBI de JP Morgan vía argentinadatos.com; Treasuries: U.S. Department of the Treasury; soja, Brent, DXY y EMB: Yahoo Finance (semanal).
Eventos: lista curada en el repositorio, con la fecha en que el mercado lo pudo operar.</p></details>"""


ESTILOS = """
.evb{height:10px;background:var(--line);border-radius:4px;position:relative}.evb:after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:var(--mut);opacity:.5}
.evb i{position:absolute;top:0;bottom:0;border-radius:4px}
.rp-graf{position:relative;background:var(--bg);border:1px solid var(--line);border-radius:12px;margin:8px 0;min-height:300px}
.rp-graf svg{display:block}.rp-ev{cursor:pointer}
.rp-tip{position:absolute;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:12.5px;box-shadow:var(--sombra);min-width:150px}
.rp-sel{font-size:13px;color:var(--mut);display:flex;align-items:center;gap:6px}
.rp-sel select{font:inherit;font-size:13px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);padding:4px 8px}
.rp-punto{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}
td.sube{color:var(--pierde);font-weight:600} td.baja{color:var(--gana);font-weight:600}
#rp-tabla{max-height:440px;overflow-y:auto}
#rp-tabla th{position:sticky;top:0;background:var(--card)}
"""


if __name__ == "__main__":
    x = calcular()
    print(len(x["serie"]), x["serie"][-1], len(x["eventos"]), "eventos,", len(x["saltos"]), "saltos sin evento")
    for e in x["eventos"][-8:]:
        print(e["fecha"], e["titulo"], round(e["dpb"]))
    for s in x["saltos"][-10:]:
        print("salto", s)
    print({k: len(v["puntos"]) for k, v in x["globales"].items()})
