"""La página única (docs/index.html): todo en un solo lugar, en este orden.

1. Curva soberana en dólares (TIR contra duration modificada).
2. Dólar que espera el mercado (LECAP/BONCAP contra dollar linked).
3. Inflación que espera el mercado (LECAP/BONCAP contra CER).
4. ¿Quién le ganó a la inflación? (rendimientos.py): selector con las 30 especies más operadas del día.
5. Qué hizo la IA.
El detalle de cada sección va detrás de un botón. Arma las secciones con las mismas funciones de dolares.py y
pesos.py (no recalcula nada distinto) y las junta. La página técnica completa de actualizar.py queda en tecnico.html.
Diseño: barra fija con navegación (marca la sección visible), tema claro/oscuro, una tarjeta por sección.

Correr: python pagina.py  -> docs/index.html (o docs/preliminar.html con la rueda abierta)
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path

import actualizar as A
import dolares as D
import nelson_siegel as N
import pesos as P
import rem as R
import rendimientos as RN
import variables as V
import simulador as SIM
_ULT: dict = {}
import riesgo_pais as RP

BASE = Path(__file__).parent

# Un solo script para todos los botones de dos opciones: cada grupo maneja solo sus propios gráficos.
SCRIPT = ("<script>document.querySelectorAll('.toggle').forEach(t=>t.querySelectorAll('button[data-g]').forEach(b=>b.onclick=()=>"
          "t.querySelectorAll('button').forEach(x=>{x.classList.toggle('on',x===b);document.getElementById(x.dataset.g).hidden=x!==b})))</script>")

SECCIONES = [("riesgo", "Riesgo país", "Riesgo país"), ("dolares", "Curva USD", "Curva en dólares"), ("salto", D.CG_CORTO.capitalize(), "Riesgo político"),
             ("dolar", "Dólar", "Devaluación breakeven"), ("inflacion", "Inflación", "Inflación breakeven"),
             ("inflacion-vs", "Comparador", "Rendimientos vs. inflación"), ("historia", "Histórico", "Cómo se fueron moviendo"),
             ("ia", "IA", "Qué hizo la IA")]
AUTOR = ("Zago Pereyra", "https://www.linkedin.com/in/zago-pereyra-50bb212b2")

ESTILO_UX = """
.sim-cta{display:flex;flex-direction:column;gap:3px;margin:14px 0 0;padding:14px 16px;border-radius:12px;background:var(--acento);color:#fff;text-decoration:none;box-shadow:var(--sombra)}
.sim-cta b{font-size:16px}.sim-cta span{font-size:13.5px;opacity:.92}.sim-cta:hover{filter:brightness(1.08)}
.nav a.nav-sim{color:var(--acento);font-weight:600}
:root{--bg:#f5f4f0;--card:#fff;--fg:#17171a;--mut:#6b6a72;--line:#e6e3dc;--hover:#f3f1ec;--gana:#2f8a4e;--pierde:#c8321e;--acento:#1f5fa8;--sombra:0 1px 2px rgba(20,20,30,.05),0 4px 16px rgba(20,20,30,.05)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111113;--card:#1a1a1d;--fg:#ececee;--mut:#9b9aa3;--line:#2c2c31;--hover:#222226;--gana:#4cba72;--pierde:#e8604c;--acento:#6ea6e6;--sombra:none}}
:root[data-theme="dark"]{--bg:#111113;--card:#1a1a1d;--fg:#ececee;--mut:#9b9aa3;--line:#2c2c31;--hover:#222226;--gana:#4cba72;--pierde:#e8604c;--acento:#6ea6e6;--sombra:none}
:root[data-theme="dark"]{--c1:#6ea6e6;--c2:#e48a52;--rem:#f2f2f2;--c3:#5cc282;--prom:#3d5f86}
:root[data-theme="light"]{--c1:#1f5fa8;--c2:#b4541a;--rem:#111;--c3:#2f8a4e;--prom:#9cb7d8}
html{scroll-behavior:smooth}
body{background:var(--bg);color:var(--fg);font:15px/1.55 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
main{max-width:1080px;margin:0 auto;padding:0 16px 64px}
.top{position:sticky;top:0;z-index:10;background:var(--bg);background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.top-in{max-width:1080px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:16px}
.marca{font-weight:700;font-size:15px;white-space:nowrap;color:var(--fg);text-decoration:none}.marca span{color:var(--acento)}
.nav{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;margin:0;flex:1;min-width:0}.nav::-webkit-scrollbar{display:none}
.nav a{font-size:13.5px;padding:6px 11px;border:0;border-radius:8px;text-decoration:none;color:var(--mut);background:none;white-space:nowrap}
.nav a:hover{color:var(--fg);background:var(--hover)}.nav a.on{color:var(--fg);background:var(--card);box-shadow:var(--sombra);font-weight:600}
.tema{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:8px;width:34px;height:32px;cursor:pointer;flex:none}
@media (max-width:600px){.marca{display:none}}
.hero{padding:40px 0 8px}
.hero h1{font-size:clamp(26px,4.4vw,38px);line-height:1.15;letter-spacing:-.02em;margin:0 0 12px;max-width:820px}
.intro{font-size:16.5px;color:var(--mut);max-width:760px;margin:0 0 16px}
.meta{display:flex;flex-wrap:wrap;gap:8px}.meta span{font-size:12.5px;color:var(--mut);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:4px 11px}
.meta .vivo::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--gana);margin-right:6px;vertical-align:1px}
.mapa{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin:24px 0 8px}
.mapa a{display:block;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;text-decoration:none;color:var(--fg);box-shadow:var(--sombra);transition:transform .15s,border-color .15s}
.mapa a:hover{transform:translateY(-2px);border-color:var(--acento)}
.mapa .tile b{display:block;font-size:26px;font-weight:650;letter-spacing:-.01em;margin:2px 0}.mapa .tile b em{font-style:normal;font-size:13px;font-weight:400;color:var(--mut)}
.tile span{font-size:12.5px;color:var(--mut)}
.meta a{color:var(--acento);text-decoration:none;font-weight:600}
.nota-dia{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acento);border-radius:14px;padding:6px 20px 10px;margin:16px 0 0;box-shadow:var(--sombra)}
.nota-dia .eti{margin-top:10px}.nota-dia ul{margin:6px 0;padding-left:18px}.nota-dia li{margin:5px 0}
.mapa small{display:block;font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--acento);font-weight:600}.mapa b{font-size:15px}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:8px 28px 24px;margin:20px 0;box-shadow:var(--sombra);scroll-margin-top:70px}
@media (max-width:600px){.card{padding:4px 16px 18px;border-radius:14px}}
.card h2{border-top:0;margin:4px 0 6px;padding-top:0;font-size:22px;letter-spacing:-.01em}
.card h3{font-size:16px;margin:26px 0 6px}
.eti{display:inline-block;font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--acento);font-weight:600;margin-top:20px}
.lead{color:var(--mut);max-width:780px}
.graf,.kpi{background:var(--bg);border-radius:12px}
.toggle{border-radius:10px;background:var(--bg);padding:3px;gap:2px;border:1px solid var(--line);overflow:visible}
.toggle button{border-radius:7px;background:none;color:var(--mut)}
.toggle button.on{background:var(--card);color:var(--fg);box-shadow:var(--sombra);font-weight:600}
.detalle summary{border-radius:10px;font-size:14px}
table{font-variant-numeric:tabular-nums} th{text-transform:uppercase;letter-spacing:.03em;font-size:11px}
.pie{margin:40px 0 0;padding:20px 0;border-top:1px solid var(--line);font-size:13px;color:var(--mut);display:flex;flex-wrap:wrap;gap:8px 20px}
.pie a{color:var(--mut)}
"""

SCRIPT_UX = """<script>(()=>{
const r=document.documentElement,b=document.querySelector('.tema');
const pon=t=>{r.dataset.theme=t;b.textContent=t==='dark'?'☀':'☾';try{localStorage.setItem('tema',t)}catch(e){}};
let t=null;try{t=localStorage.getItem('tema')}catch(e){}
pon(t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
b.onclick=()=>pon(r.dataset.theme==='dark'?'light':'dark');
const links=[...document.querySelectorAll('.nav a')];
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting)links.forEach(a=>a.classList.toggle('on',a.hash==='#'+e.target.id))}),{rootMargin:'-45% 0px -50% 0px'});
document.querySelectorAll('section.card[id]').forEach(s=>io.observe(s));
})()</script>"""


def partes(pagina: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Estilos, lo que va antes del primer <h2> y las secciones (título, html) de una página ya armada."""
    estilo = re.search(r"<style>(.*?)</style>", pagina, re.S).group(1)
    main = re.search(r"<main>(.*)</main>", pagina, re.S).group(1)
    main = re.sub(r"<script>.*?</script>", "", main, flags=re.S)
    trozos = re.split(r"(?=<h2[ >])", main)
    secciones = [(re.sub(r"<.*?>", "", re.search(r"<h2[^>]*>(.*?)</h2>", t, re.S).group(1)).strip(), t) for t in trozos[1:]]
    return estilo, trozos[0], secciones


def en_tarjetas(cuerpo: str) -> str:
    """Una tarjeta por cada <h2 id=...>; un <h2> sin id queda como subtítulo (h3) dentro de la tarjeta anterior."""
    cuerpo = re.sub(r"<h2>(.*?)</h2>", r"<h3>\1</h3>", cuerpo, flags=re.S)
    trozos = re.split(r'(?=<h2 id=")', cuerpo)
    etiquetas = {i: e for i, _, e in SECCIONES}
    out = trozos[0]
    for t in trozos[1:]:
        sid = re.match(r'<h2 id="([^"]+)"', t).group(1)
        t = re.sub(r'<h2 id="[^"]+"', "<h2", t, count=1)
        out += f'<section class="card" id="{sid}"><div class="eti">{etiquetas.get(sid, "")}</div>{t}</section>\n'
    return out


def _num(txt: str) -> float | None:
    m = re.search(r"-?[\d.]+(?:,\d+)?", txt or "")
    return float(m.group(0).replace(".", "").replace(",", ".")) if m else None


def quien_acierta() -> str:
    """Error publicado de la inflación implícita contra lo que pasó (backtest.py): mercado, REM y Top 10."""
    import json
    f = BASE / "datos" / "backtest" / "resumen.json"
    if not f.exists():
        return ""
    todo = json.loads(f.read_text(encoding="utf-8"))
    t = todo["total"]
    filas = "".join(f'<tr><td>{n}</td><td class="n">{t[k]["error_abs"]:.2f} pp</td><td class="n">{t[k]["sesgo"] + 0:+.2f} pp</td></tr>'.replace(".", ",")
                    for k, n in (("mercado", "Mercado (breakeven)"), ("rem", "REM mediana"), ("top10", "REM Top 10")))
    veredicto = ("Muestra chica: todavía no alcanza para declarar ganador." if t["ediciones"] < 6 or t.get("ventanas_distintas", 1) < 3
                 else ("El mercado le erró menos que el REM." if t["mercado"]["error_abs"] < t["rem"]["error_abs"] else "El REM le erró menos que el mercado."))
    return (f'<h3>¿Quién acierta? Error contra la inflación que se publicó</h3><div class="tabla"><table><tr><th>Fuente</th><th class="n">Error absoluto medio</th>'
            f'<th class="n">Sesgo</th></tr>{filas}</table></div><p class="mut">pp de inflación mensual promedio de cada ventana CER, {t["casos"]} casos, '
            f'{t["ediciones"]} ediciones del REM, {t.get("ventanas_distintas", 1)} ventana(s) distinta(s), desde {date.fromisoformat(todo["desde"]):%d/%m/%Y}. Sesgo negativo = esperaba menos inflación de la que hubo. '
            f'<b>{veredicto}</b> El breakeven incluye prima por riesgo de inflación y liquidez, así que no es un pronóstico puro.</p>')


def nota_del_dia(d: dict, rp: dict | None, k: dict) -> str:
    """Tres líneas armadas por reglas con los números del día (sin IA): qué se movió, el contexto y qué mirar."""
    import csv
    lineas = []
    if rp:
        s = rp["serie"]
        dpb = s[-1][1] - s[-2][1]
        lineas.append(f'Riesgo país <b>{s[-1][1]:,.0f} pb</b> ({dpb:+,.0f} pb en la rueda, {s[-1][1] - s[-6][1]:+,.0f} en la semana).'.replace(",", "."))
    pr = d.get("precios", {})
    gd = [x["pct_change"] for t, x in pr.items() if t.startswith("GD") and t.endswith("D") and x.get("pct_change") is not None]
    al = [x["pct_change"] for t, x in pr.items() if (t.startswith("AL") or t.startswith("AE")) and t.endswith("D") and x.get("pct_change") is not None]
    if gd and al:
        lineas[-1:] = [(lineas[-1] + " " if lineas else "") + f'Globales {sum(gd) / len(gd):+.1f}% y Bonares {sum(al) / len(al):+.1f}% en precio (promedio simple).'.replace(".", ",", 2)]
    # tasa fija: TIR promedio de las LECAP/BONCAP comunes con el último cierre guardado
    try:
        hoy_fija = {f["ticker"]: f["tir"] for f in d["filas"] if f["curva"] == "pesos_fija" and f.get("tir") is not None and not f["revisar"]}
        prev: dict[str, dict[str, float]] = {}
        with open(BASE / "datos" / "historial.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["curva"] == "pesos_fija" and r["fecha_precio"] < d["cierre"] and r["tir"]:
                    prev.setdefault(r["fecha_precio"], {})[r["ticker"]] = float(r["tir"])
        if prev and hoy_fija:
            ult = prev[max(prev)]
            comunes = [t for t in hoy_fija if t in ult]
            if comunes:
                dt = sum(hoy_fija[t] - ult[t] for t in comunes) / len(comunes) * 100
                prom = f'{sum(hoy_fija.values()) / len(hoy_fija):.1f}%'.replace(".", ",")
                lineas.append(f'Tasa fija: TIR promedio {prom} ({dt:+.0f} pb contra el cierre del {date.fromisoformat(max(prev)):%d/%m}). '
                              f'Breakeven a 3 meses: inflación {k.get("inf", "–")} mensual (REM {k.get("inf_rem", "–")}) '
                              f'y A3500 {k.get("dolar", "–")} ({k.get("dolar_rem", "")}).')
    except Exception as e:  # noqa: BLE001
        print("nota del día:", e)
    mirar = []
    if k.get("forward"):
        mirar.append(f'forward del tramo posterior a {D.CG_CORTO} en {k["forward"]}')
    pronto = sorted((f["dias"], f["ticker"]) for f in d["filas"] if f["curva"] in ("pesos_fija", "cer", "dolar_linked") and 0 <= f.get("dias", -1) <= 10)
    if pronto:
        mirar.append("vencen en 10 días: " + ", ".join(t for _, t in pronto))
    if rp and rp["saltos"] and rp["saltos"][-1]["fecha"] >= (date.fromisoformat(rp["serie"][-1][0]) - timedelta(days=10)).isoformat():
        sx = rp["saltos"][-1]
        mirar.append(f'el salto de riesgo país del {date.fromisoformat(sx["fecha"]):%d/%m} ({sx["dpb"]:+.0f} pb) no tiene evento cargado')
    if mirar:
        lineas.append("Para mirar: " + "; ".join(mirar) + ".")
    if not lineas:
        return ""
    return ('<div class="nota-dia"><div class="eti">Nota del día · armada por reglas con los datos del cierre</div><ul>' +
            "".join(f"<li>{x}</li>" for x in lineas) + "</ul></div>")


def armar(d: dict, ns, rem, preliminar: bool, ia, res) -> str:
    est_d, _, sec_d = partes(D.armar(d, preliminar))
    est_p, cabeza_p, sec_p = partes(P.armar(d, ns, rem, preliminar, ia, res))
    parrafo = re.sub(r"^.*?</div>\s*", "", cabeza_p.split("<h1>", 1)[1], count=1, flags=re.S)  # saca h1 y la línea de fuentes
    por_titulo = dict(sec_p)
    dolar_mercado = por_titulo.get("Dólar que espera el mercado", "")
    inflacion = por_titulo.get("Inflación que espera el mercado", "")
    ia_html = "".join(h for t, h in sec_p if t not in ("Dólar que espera el mercado", "Inflación que espera el mercado"))
    ia_html = ia_html.replace("<h2>Qué hizo la IA", '<h2 id="ia">Qué hizo la IA', 1)
    curva_usd = "".join(h for _, h in sec_d)
    curva_usd = curva_usd.replace("<h2>Rendimiento contra duration</h2>", '<h2 id="dolares">Bonos en dólares: rendimiento contra duration</h2>', 1)
    dolar_mercado = dolar_mercado.replace("<h2>Dólar que espera", '<h2 id="dolar">Dólar que espera', 1)
    inflacion = inflacion.replace("<h2>Inflación que espera", '<h2 id="inflacion">Inflación que espera', 1)
    comparacion = RN.seccion()
    try:
        rp = RP.calcular(d)
    except Exception as e:  # noqa: BLE001
        print("riesgo país:", e)
        rp = None
    riesgo = RP.seccion(datos=rp) if rp else ""
    # El salto de 2027 viene dentro de la página de dólares: va a su propia tarjeta, después de la curva.
    salto = ""
    m = re.search(r'<h2 id="salto">.*?(?=<details class="detalle"><summary>Ver el detalle bono por bono)', curva_usd, re.S)
    if m:
        salto, curva_usd = m.group(0), curva_usd.replace(m.group(0), "")
    inflacion += quien_acierta()
    # Números de la portada, tomados de las secciones ya armadas (mismos cálculos, sin recalcular).
    k = {}
    md = re.search(r'<div class="big">(.*?)</div><div>(.*?) de suba', dolar_mercado, re.S)
    if md:
        k["dolar"], k["dolar_suba"] = re.sub(r"<.*?>", "", md.group(1)).strip(), md.group(2).strip()
        mr = re.search(r"REM (\$[\d.,]+)", dolar_mercado)
        k["dolar_rem"] = f"REM {mr.group(1)}" if mr else ""
    mi = re.search(r'<div class="big">(.*?) <small>por mes', inflacion, re.S)
    if mi:
        k["inf"] = mi.group(1).strip()
        mr = re.search(r"REM ([\d,]+%) por mes", inflacion)
        k["inf_rem"] = mr.group(1) if mr else "–"
    mf = re.search(r"\(forward\) es\s*<b>(.*?)</b>", salto)
    if mf:
        k["forward"] = mf.group(1)
    nota = nota_del_dia(d, rp, k)
    try:  # histórico diario de las variables (solo con precios de cierre)
        vals = V.recolectar(d, rp, k, salto, curva_usd)
        if not preliminar:
            V.registrar(d["cierre"], vals, rp["serie"] if rp else None)
    except Exception as e:  # noqa: BLE001
        print("variables:", e)
    historia = V.seccion()
    tiles = []
    if rp:
        sr = rp["serie"]
        tiles.append(("riesgo", "Riesgo país (EMBI)", f'{sr[-1][1]:,.0f} pb'.replace(",", "."), f'{sr[-1][1] - sr[-2][1]:+,.0f} pb en la rueda'.replace(",", ".")))
    if k.get("dolar"):
        tiles.append(("dolar", "A3500 implícito, ~3 meses", k["dolar"], f'{k["dolar_suba"]} · {k.get("dolar_rem", "")}'))
    if k.get("inf"):
        tiles.append(("inflacion", "Inflación breakeven, 3 meses", f'{k["inf"]} <em>mensual</em>', f'REM {k["inf_rem"]}'))
    if k.get("forward"):
        tiles.append(("salto", f"Forward post {D.CG_CORTO} (Bonares)", k["forward"], "riesgo de continuidad"))
    portada = "".join(f'<a href="#{i}" class="tile"><small>{t}</small><b>{v}</b><span>{sub}</span></a>' for i, t, v, sub in tiles)
    cuerpo = en_tarjetas(parrafo + riesgo + curva_usd + salto + dolar_mercado + inflacion + comparacion + historia + ia_html)
    hay = set(re.findall(r'<section class="card" id="([^"]+)"', cuerpo))
    cierre = date.fromisoformat(d["cierre"]).strftime("%d/%m/%Y")
    rem_txt = f'REM del BCRA, edición {rem["edicion"]}' if rem else "REM no disponible"
    aviso = '<div class="aviso">Vista preliminar con precios de una rueda abierta: no es la versión publicada.</div>' if preliminar else ""
    simu = "simulador_preliminar.html" if preliminar else "simulador.html"
    nav = "".join(f'<a href="#{i}">{n}</a>' for i, n, _ in SECCIONES if i in hay) + f'<a href="{simu}" class="nav-sim">Simulador →</a>'
    _ULT.update(estilos="\n".join((est_p, est_d, ESTILO_UX, SIM.ESTILOS)), rp=rp)
    mapa = portada
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Monitor de bonos argentinos</title>
<meta name="description" content="Curva soberana, dólar e inflación que espera el mercado, y quién le ganó a la inflación. Se actualiza solo cada día hábil.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{est_p}
{est_d}
{RN.ESTILOS}
{RP.ESTILOS}
{V.ESTILOS}
{ESTILO_UX}
</style></head><body>{aviso}
<header class="top"><div class="top-in"><a class="marca" href="#">Monitor de bonos <span>AR</span></a><nav class="nav">{nav}</nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main>
<div class="hero">
<h1>Monitor de deuda soberana argentina</h1>
<p class="intro">Curvas en dólares y en pesos, breakevens de inflación y devaluación contra el REM, riesgo país con su historia de eventos y el premio
por riesgo político de {D.CAMBIO_GOBIERNO.year}. Se recalcula solo cada rueda. Las condiciones de emisión se cargan solas desde el Boletín Oficial y los comunicados de licitación (IA o reglas), y cada dato se controla contra el texto.</p>
<div class="meta"><span class="vivo">{"Precios en vivo del " + cierre + " (rueda abierta)" if preliminar else "Cierre del " + cierre}</span><span>Precios: data912</span><span>CER y A3500: BCRA</span><span>{rem_txt}</span><span>EMBI: JP Morgan</span><span>Por <a href="{AUTOR[1]}">{AUTOR[0]}</a></span></div>
<!--SALUD--><div class="mapa">{mapa}</div>
<a class="sim-cta" href="{simu}"><b>Simulador de escenarios</b><span>Poné inflación, dólar, riesgo país, default y probabilidades por gobierno: te dice cuánto rinde cada bono y cuál conviene →</span></a>
{nota}
</div>
{cuerpo}
<footer class="pie"><span>Hecho por <a href="{AUTOR[1]}">{AUTOR[0]}</a> · generado {datetime.now():%d/%m/%Y %H:%M}</span><a href="tecnico.html">Página técnica (todos los cálculos)</a>
<a href="https://github.com/zagopereyra7-ui/curva-soberana">Código en GitHub</a><a href="https://github.com/zagopereyra7-ui/curva-soberana/blob/main/METODOLOGIA.md">Metodología</a></footer>
</main>{SCRIPT}{SCRIPT_UX}</body></html>"""


def armar_simulador(d: dict, preliminar: bool) -> str:
    rp = _ULT.get("rp")
    datos = SIM.exportar(d, rp["serie"][-1][1] if rp else None)
    cierre = date.fromisoformat(d["cierre"]).strftime("%d/%m/%Y")
    aviso = '<div class="aviso">Vista preliminar con precios de una rueda abierta: no es la versión publicada.</div>' if preliminar else ""
    inicio = "preliminar.html" if preliminar else "index.html"
    cuerpo = en_tarjetas(SIM.seccion(datos))
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Simulador de escenarios</title>
<meta name="description" content="Supuestos de inflación, dólar, riesgo país y default por escenario: retorno esperado de cada bono argentino en dólares MEP.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{_ULT.get("estilos", "")}</style></head><body>{aviso}
<header class="top"><div class="top-in"><a class="marca" href="{inicio}">Monitor de bonos <span>AR</span></a><nav class="nav"><a href="{inicio}">← Volver al monitor</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main>
<div class="hero"><h1>Simulador de escenarios</h1>
<p class="intro">¿Compro este bono o no? Asigná probabilidades a cada escenario político y, para cada uno, dónde terminan inflación, dólar,
tasas y riesgo país, y si hay default con qué recupero. Precios y flujos del {cierre}; se actualiza solo cada rueda.</p></div>
{cuerpo}
<footer class="pie"><span>Hecho por <a href="{AUTOR[1]}">{AUTOR[0]}</a></span><a href="{inicio}">Monitor</a>
<a href="https://github.com/zagopereyra7-ui/curva-soberana/blob/main/simulador.py">Código del simulador</a></footer>
</main>{SCRIPT_UX}</body></html>"""


def main() -> None:
    preliminar = not A.rueda_cerrada()
    d = A.cargar()
    rem = R.cargar()
    ns = N.calcular(d["filas"], d["liq"], d["cer"], rem)
    import controles_ia
    controles_ia.correr()
    ia = P.datos_ia()
    res = None
    if not preliminar:                      # el párrafo de la IA solo con precios de cierre (sin crédito, se saltea)
        import resumen_ia
        res = P.resumen_ia_del_dia(resumen_ia, d, ns, rem)
    destino = BASE / "docs" / ("preliminar.html" if preliminar else "index.html")
    destino.write_text(armar(d, ns, rem, preliminar, ia, res), encoding="utf-8")
    try:
        sim = BASE / "docs" / ("simulador_preliminar.html" if preliminar else "simulador.html")
        sim.write_text(armar_simulador(d, preliminar), encoding="utf-8")
        print("página:", sim.name)
    except Exception as e:  # noqa: BLE001
        print("simulador:", e)
    print("página:", destino.name)


if __name__ == "__main__":
    main()
