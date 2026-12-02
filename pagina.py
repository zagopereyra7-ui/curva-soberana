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

import json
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
import default_implicito as DI
import carry as CA
import herramientas_usd as HU
import sostenibilidad as SO
import tesoro as TZ

CARGA = ("<script>window.cargarDatos=id=>{const el=document.getElementById(id);return el.dataset.src?"
         "fetch(el.dataset.src).then(r=>r.json()):Promise.resolve(JSON.parse(el.textContent))}</script>")
DIFERIDOS = ("rp-datos", "vh-datos")
import riesgo_pais as RP

BASE = Path(__file__).parent

# Un solo script para todos los botones de dos opciones: cada grupo maneja solo sus propios gráficos.
SCRIPT = ("<script>document.querySelectorAll('.toggle').forEach(t=>t.querySelectorAll('button[data-g]').forEach(b=>b.onclick=()=>"
          "t.querySelectorAll('button').forEach(x=>{x.classList.toggle('on',x===b);document.getElementById(x.dataset.g).hidden=x!==b})))</script>")

SECCIONES = [("riesgo2027", f"Riesgo {D.CAMBIO_GOBIERNO.year}", "Datos"), ("carry", "Carry", "Análisis"), ("riesgo", "Riesgo país", "Análisis"),
             ("herramientas", "Bonos en dólares", "Simulador"), ("simulador", "Un bono", "Simulador"),
             ("inflacion-vs", "Comparador", "Simulador"), ("sostenibilidad", "Deuda pública", "Finanzas públicas"), ("tesoro", "¿Le alcanza?", "Finanzas públicas"),
             ("dolares", "Curva USD", "Datos"), ("dolar", "Dólar", "Datos"), ("inflacion", "Inflación", "Datos"),
             ("historia", "Histórico", "Datos"), ("ia", "Método", "Cómo se hace")]
# Pedido 01/12/2026: arriba se elige qué ver. Cada sección va a una sola vista (id, nombre, para qué sirve).
# 01/12: la vista Análisis se sacó a pedido ("sobra todo menos riesgo político", que pasó a Datos). Carry y nota del día quedan ocultos.
VISTAS = [("simuladores", "Simuladores", "Mové tus supuestos y mirá qué pasa"),
          ("publicas", "Finanzas públicas", "¿La deuda sube o baja? Probá tus supuestos"),
          ("datos", "Datos", "Implícitos, series históricas y cómo se calcula")]
VISTA_DE = {"riesgo2027": "datos", "carry": "datos", "riesgo": "datos",
            "herramientas": "simuladores", "simulador": "simuladores", "inflacion-vs": "simuladores", "sostenibilidad": "publicas", "tesoro": "publicas",
            "dolares": "datos", "dolar": "datos", "inflacion": "datos", "historia": "datos", "ia": "datos"}
# Secciones escondidas por ahora (pedido 30/11/2026): se siguen calculando, solo no se muestran. Para volver a mostrarlas, sacarlas de acá.
OCULTAS = {"riesgo", "dolares", "carry"}
AUTOR = ("Zago Pereyra", "https://www.linkedin.com/in/zago-pereyra-50bb212b2")

ESTILO_UX = """
/* ---- pulido visual ---- */
main{max-width:1120px}
.hero{padding:34px 0 4px}
.hero h1{font-size:clamp(26px,3.6vw,34px);margin:0 0 6px}
.intro{font-size:15.5px;margin:0 0 12px}
.card{padding:10px 32px 26px;margin:22px 0;border-radius:18px}
.card h2{font-size:clamp(19px,2.2vw,23px);letter-spacing:-.015em;line-height:1.25;margin:6px 0 6px}
.card .lead{font-size:14.5px;color:var(--mut);max-width:720px;margin:0 0 16px}
.card h3{font-size:15px;margin:28px 0 10px;letter-spacing:-.005em}
.card p{max-width:820px}
.clave{border-left:3px solid var(--acento);background:var(--hover);padding:10px 14px;border-radius:8px;font-size:14.5px;margin:10px 0 16px;max-width:none!important}
.tabla{border:1px solid var(--line);border-radius:12px;padding:0 4px}
.tabla table{margin:0}
td,th{padding:8px 10px}
tbody tr:hover td,table tr:hover td{background:var(--hover)}
details.detalle{margin:14px 0 0}
details.nota,details.nota[open]{margin:22px 0 0;padding:12px 0 0;border:none;border-top:1px dashed var(--line);border-radius:0;background:none;box-shadow:none}
details.nota summary{font-size:12.5px;color:var(--mut);cursor:pointer;list-style:none;display:inline-flex;align-items:center;gap:6px}
details.nota summary::-webkit-details-marker{display:none}
details.nota summary::before{content:"i";display:inline-grid;place-items:center;width:16px;height:16px;border-radius:50%;border:1px solid var(--mut);font-size:10.5px;font-weight:700;font-style:italic}
details.nota[open] summary{color:var(--fg)}
details.nota p{font-size:12.5px;color:var(--mut);line-height:1.6;margin:8px 0;max-width:900px}
.mapa{gap:12px;margin:18px 0 6px}
.mapa a{padding:16px 18px}
.mapa .tile small{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--acento);font-weight:600}
.mapa .tile b{font-size:30px}
@media (max-width:600px){.card{padding:6px 16px 18px}.mapa{grid-template-columns:1fr 1fr;gap:8px}.mapa a{padding:12px}.mapa .tile b{font-size:21px}.mapa .tile small{font-size:9.5px}.tile span{font-size:11px;line-height:1.35;display:block}.meta span{font-size:11.5px}}
.bloque{display:flex;flex-direction:column;gap:2px;margin:44px 0 0;padding:0 4px 4px;border-bottom:2px solid var(--line)}
.bloque b{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut)}.bloque span{font-size:13.5px;color:var(--mut)}
.concl{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px 8px;margin:16px 0 0;box-shadow:var(--sombra)}
.concl-t{font-weight:700;font-size:16px;margin:0 0 8px}.concl-t span{font-weight:400;font-size:12px;color:var(--mut);margin-left:8px}
.ci{display:grid;grid-template-columns:110px 1fr;gap:12px;padding:9px 0;border-top:1px solid var(--line)}
.ci p{margin:0;line-height:1.5}.ci-l{font-size:11.5px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--acento);padding-top:2px}
@media (max-width:600px){.ci{grid-template-columns:1fr;gap:2px}}
.sim-cta{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;margin:10px 0 0;padding:11px 16px;border-radius:12px;border:1px solid var(--acento);color:var(--fg);text-decoration:none;background:var(--card)}
.sim-cta b{font-size:15px;color:var(--acento)}.sim-cta span{font-size:13.5px;color:var(--mut)}.sim-cta:hover{background:var(--hover)}
.nav a.nav-sim{color:var(--acento);font-weight:600}
/* ---- vistas (01/12) ---- */
.selector{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:22px 0 4px}
.selector a{display:flex;flex-direction:column;gap:3px;padding:14px 18px;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--fg);text-decoration:none;box-shadow:var(--sombra);transition:border-color .15s}
.selector a b{font-size:17px}.selector a span{font-size:13px;color:var(--mut);line-height:1.4}
.selector a:hover{border-color:var(--mut)}
.selector a.on{border:2px solid var(--acento);padding:13px 17px}.selector a.on b{color:var(--acento)}
@media (max-width:600px){.selector{gap:6px}.selector a{padding:10px}.selector a.on{padding:9px}.selector a b{font-size:15px}.selector a span{display:none}}
.nav{justify-content:center}
.vista[hidden]{display:none}
.tip{position:fixed;z-index:50;display:none;max-width:340px;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.18);padding:9px 11px;font-size:12.5px;line-height:1.45;pointer-events:none}
.tip b{font-weight:700}.tip table{border-collapse:collapse;width:100%;margin-top:4px}.tip td{padding:1px 0;border:0;font-size:12px}.tip td:last-child{text-align:right;padding-left:10px;font-variant-numeric:tabular-nums}
[data-tip]{cursor:help}
.guia{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:4px 0 16px}
.guia>div{display:flex;gap:10px;align-items:flex-start;padding:10px 14px;border-radius:12px;background:var(--hover);font-size:13.5px;line-height:1.45}
.guia i{flex:none;display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--acento);color:#fff;font-style:normal;font-size:12px;font-weight:700}
.guia b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--acento);margin-bottom:1px}
@media (max-width:600px){.guia{grid-template-columns:1fr}}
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
// tooltip: cualquier elemento con data-tip (HTML) muestra el detalle al pasar el mouse o tocar
const tip=document.createElement('div');tip.className='tip';document.body.appendChild(tip);
const mover=e=>{const x=e.touches?e.touches[0].clientX:e.clientX,y=e.touches?e.touches[0].clientY:e.clientY,w=tip.offsetWidth,h=tip.offsetHeight;
  tip.style.left=Math.min(innerWidth-w-8,Math.max(8,x+14))+'px';tip.style.top=(y+h+20>innerHeight?y-h-12:y+14)+'px'};
document.addEventListener('mouseover',e=>{const t=e.target.closest('[data-tip]');if(!t){tip.style.display='none';return}tip.innerHTML=t.getAttribute('data-tip');tip.style.display='block';mover(e)});
document.addEventListener('mousemove',e=>{if(tip.style.display==='block')mover(e)});
document.addEventListener('touchstart',e=>{const t=e.target.closest('[data-tip]');if(!t){tip.style.display='none';return}tip.innerHTML=t.getAttribute('data-tip');tip.style.display='block';mover(e)},{passive:true});
const r=document.documentElement,b=document.querySelector('.tema');
const pon=t=>{r.dataset.theme=t;b.textContent=t==='dark'?'☀':'☾';try{localStorage.setItem('tema',t)}catch(e){}};
let t=null;try{t=localStorage.getItem('tema')}catch(e){}
pon(t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
b.onclick=()=>pon(r.dataset.theme==='dark'?'light':'dark');
// Vistas: Análisis / Simuladores / Datos. El link (#vista o #sección) decide cuál se muestra.
const vistas=[...document.querySelectorAll('.vista')],botones=[...document.querySelectorAll('[data-vista]')];
const mostrar=(v,ir)=>{vistas.forEach(x=>x.hidden=x.id!=='v-'+v);botones.forEach(x=>x.classList.toggle('on',x.dataset.vista===v));
  dispatchEvent(new Event('resize'));if(ir){const el=document.getElementById(ir);if(el)el.scrollIntoView()}};
const desdeHash=()=>{const h=decodeURIComponent(location.hash.slice(1));if(!h){mostrar('simuladores');return}
  if(document.getElementById('v-'+h)){mostrar(h);return}
  const el=document.getElementById(h),v=el&&el.closest('.vista');mostrar(v?v.id.slice(2):'simuladores',v?h:null)};
botones.forEach(b=>b.onclick=e=>{e.preventDefault();history.pushState(null,'','#'+b.dataset.vista);mostrar(b.dataset.vista);
  const s=document.querySelector('.selector');if(s&&scrollY>s.offsetTop)s.scrollIntoView()});
addEventListener('hashchange',desdeHash);addEventListener('popstate',desdeHash);desdeHash();
})()</script>"""


def partes(pagina: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Estilos, lo que va antes del primer <h2> y las secciones (título, html) de una página ya armada."""
    estilo = re.search(r"<style>(.*?)</style>", pagina, re.S).group(1)
    main = re.search(r"<main>(.*)</main>", pagina, re.S).group(1)
    main = re.sub(r"<script>.*?</script>", "", main, flags=re.S)
    trozos = re.split(r"(?=<h2[ >])", main)
    secciones = [(re.sub(r"<.*?>", "", re.search(r"<h2[^>]*>(.*?)</h2>", t, re.S).group(1)).strip(), t) for t in trozos[1:]]
    return estilo, trozos[0], secciones


LEADS = {
    "riesgo": "Qué tipo de hecho mueve al riesgo país y cuánto: 80 eventos con la reacción medida, y la serie desde 1999.",
    "dolares": "TIR contra duration por ley, con la curva ajustada. Por encima de su curva, el bono está barato contra sus vecinos.",
    "riesgo2027": "Cuánto riesgo de no cobrar pone el mercado antes y después del cambio de gobierno. Dos mediciones que llegan a lo mismo.",
    "dolar": "Dólar oficial que descuentan los bonos en pesos, contra el REM y el techo de la banda.",
    "inflacion": "Inflación que descuenta la tasa fija contra los bonos CER, comparada con el REM.",
    "carry": "Hasta qué dólar conviene la tasa fija y qué TAMAR espera el mercado.",
    "inflacion-vs": "Retorno total en pesos contra la referencia que elijas: la inflación, el dólar oficial, el CCL, el oro, el plazo fijo o cualquier inversión de la lista.",
    "historia": "Elegí una relación (o dos variables cualquiera) y mirá cómo se movieron juntas desde 2020.",
}


def pulir(sid: str, t: str) -> str:
    """Una tarjeta más limpia: subtítulo corto y todo lo metodológico (el subtítulo largo y las notas al pie que no están dentro
    de un desplegable) en un único 'Cómo se calcula' plegado al final."""
    notas = []
    m = re.search(r'<p class="lead">(.*?)</p>', t, re.S)
    if m and sid in LEADS:
        notas.append(m.group(1))
        t = t.replace(m.group(0), f'<p class="lead">{LEADS[sid]}</p>', 1)
    partes = re.split(r"(<details.*?</details>|<script.*?</script>)", t, flags=re.S)
    for i in range(0, len(partes), 2):
        for p in re.findall(r'<p class="mut"[^>]*>.*?</p>', partes[i], re.S):
            notas.append(re.sub(r'^<p class="mut"[^>]*>|</p>$', "", p))
            partes[i] = partes[i].replace(p, "", 1)
    t = "".join(partes)
    if notas:
        t += '<details class="nota"><summary>Cómo se calcula, fuentes y notas</summary>' + "".join(f"<p>{n}</p>" for n in notas) + "</details>"
    return t


def en_tarjetas(cuerpo: str) -> str:
    """Una tarjeta por cada <h2 id=...>; un <h2> sin id queda como subtítulo (h3) dentro de la tarjeta anterior."""
    cuerpo = re.sub(r"<h2>(.*?)</h2>", r"<h3>\1</h3>", cuerpo, flags=re.S)
    trozos = re.split(r'(?=<h2 id=")', cuerpo)
    etiquetas = {i: e for i, _, e in SECCIONES}
    out = trozos[0]
    for t in trozos[1:]:
        sid = re.match(r'<h2 id="([^"]+)"', t).group(1)
        t = re.sub(r'<h2 id="[^"]+"', "<h2", t, count=1)
        out += f'<section class="card" id="{sid}"><div class="eti">{etiquetas.get(sid, "")}</div>{pulir(sid, t)}</section>\n'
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


def conclusion(d: dict, rp: dict | None, k: dict, di: dict | None, vals: dict) -> str:
    """'Lo que dice hoy el mercado': una línea por tema, armada por reglas con los números del día (sin IA)."""
    import csv
    items = []
    if rp:
        s = rp["serie"]
        hoy, dpb = s[-1][1], s[-1][1] - s[-2][1]
        anio = [v for f, v in s if f >= (date.fromisoformat(s[-1][0]) - timedelta(days=365)).isoformat()]
        pos = sum(v <= hoy for v in anio) / len(anio) if anio else None
        rango = "" if pos is None else (" · en la parte alta del último año" if pos > .8 else " · en la parte baja del último año" if pos < .2 else " · en la mitad del rango del último año")
        mil = lambda v, signo=False: (f"{v:+,.0f}" if signo else f"{v:,.0f}").replace(",", ".")
        if "riesgo" not in OCULTAS:
            items.append(("Riesgo país", f'<b>{mil(hoy)} pb</b> ({mil(dpb, True)} en la rueda, {mil(hoy - s[-6][1], True)} en la semana){rango}.'))
    if di:
        r = DI.resumen(di)
        t = (f'El mercado pone <b>{DI.rango(r["antes_r25"], r["antes"])}</b> de default por año mientras gobierna el oficialismo (hasta el {D.CAMBIO_GOBIERNO:%d/%m/%Y}) y <b>{DI.rango(r["despues_r25"], r["despues"])}</b> en {r["tramo"]} '
             f'(ley argentina, según el recupero que se suponga; Nueva York {DI._pct(r["despues_ny"])})')
        items.append(("Riesgo 2027", t + (f'. Forward de los Bonares después de {D.CAMBIO_GOBIERNO.year}: <b>{k["forward"]}</b>.' if k.get("forward") else ".")))
    if vals.get("prima_ley") is not None:
        items.append(("Ley", f'Los Bonares (ley argentina) rinden <b>{abs(vals["prima_ley"]):.0f} pb {"más" if vals["prima_ley"] >= 0 else "menos"}</b> que los Globales al mismo plazo (prima de ley, Nelson-Siegel).'))
    try:
        hoy_fija = {f["ticker"]: f["tir"] for f in d["filas"] if f["curva"] == "pesos_fija" and f.get("tir") is not None and not f["revisar"]}
        prev: dict[str, dict[str, float]] = {}
        with open(BASE / "datos" / "historial.csv", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row["curva"] == "pesos_fija" and row["fecha_precio"] < d["cierre"] and row["tir"]:
                    prev.setdefault(row["fecha_precio"], {})[row["ticker"]] = float(row["tir"])
        txt = ""
        if hoy_fija:
            prom = f'{sum(hoy_fija.values()) / len(hoy_fija):.1f}%'.replace(".", ",")
            txt = f"Tasa fija: TIR promedio <b>{prom}</b>"
            if prev:
                ult = prev[max(prev)]
                com = [t for t in hoy_fija if t in ult]
                if com:
                    txt += f' ({sum(hoy_fija[t] - ult[t] for t in com) / len(com) * 100:+.0f} pb contra el {date.fromisoformat(max(prev)):%d/%m})'
            txt += ". "
        inf, rem = V.num(k.get("inf")), V.num(k.get("inf_rem"))
        if inf is not None and rem is not None:
            txt += (f'Inflación que descuenta la tasa fija a 3 meses: <b>{k["inf"]} mensual</b> contra {k["inf_rem"]} del REM: '
                    f'{abs(inf - rem):.2f} pp por mes de diferencia, que en buena parte es prima de riesgo, no pronóstico. '.replace(".", ",", 1))
        if k.get("dolar"):
            txt += f'Dólar oficial implícito a 3 meses: <b>{k["dolar"]}</b> ({k.get("dolar_rem", "")}).'
        if txt:
            items.append(("Pesos", txt))
    except Exception as e:  # noqa: BLE001
        print("conclusión pesos:", e)
    mirar = []
    pronto = sorted((f["dias"], f["ticker"]) for f in d["filas"] if f["curva"] in ("pesos_fija", "cer", "dolar_linked") and 0 <= f.get("dias", -1) <= 10)
    if pronto:
        mirar.append("vencen en 10 días: " + ", ".join(t for _, t in pronto))
    if rp and rp["saltos"] and rp["saltos"][-1]["fecha"] >= (date.fromisoformat(rp["serie"][-1][0]) - timedelta(days=10)).isoformat():
        sx = rp["saltos"][-1]
        mirar.append(f'salto de riesgo país del {date.fromisoformat(sx["fecha"]):%d/%m} ({sx["dpb"]:+.0f} pb) sin evento cargado')
    if mirar:
        items.append(("Para mirar", "; ".join(mirar).capitalize() + "."))
    if not items:
        return ""
    return ('<div class="concl"><div class="concl-t">Lo que dice hoy el mercado <span>armado por reglas con los datos del cierre</span></div>'
            + "".join(f'<div class="ci"><span class="ci-l">{l}</span><p>{t}</p></div>' for l, t in items) + "</div>")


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


def armar(d: dict, ns, rem, preliminar: bool, ia, res, guardar: bool | None = None, en_vivo: bool = False) -> str:
    guardar = (not preliminar) if guardar is None else guardar
    est_d, _, sec_d = partes(D.armar(d, preliminar))   # D.armar solo guarda con la rueda cerrada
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
    try:
        di = DI.calcular(d, ((rp or {}).get("spread") or {}).get("ust"), D.CAMBIO_GOBIERNO)
    except Exception as e:  # noqa: BLE001
        print("default implícito:", e)
        di = None
    try:
        carry_filas, tm = CA.carry(d, rem), CA.tamar(d, ns)
        seccion_carry = CA.seccion(carry_filas, tm, d["a3500"][max(d["a3500"])])
    except Exception as e:  # noqa: BLE001
        print("carry/TAMAR:", e)
        tm, seccion_carry = None, ""
    vals: dict = {}
    try:  # histórico diario de las variables (solo con precios de cierre)
        vals = V.recolectar(d, rp, k, salto, curva_usd, DI.resumen(di) if di else None, tm)
        if guardar:
            V.registrar(d["cierre"], vals, rp["serie"] if rp else None)
    except Exception as e:  # noqa: BLE001
        print("variables:", e)
    historia = V.seccion()
    riesgo2027 = DI.seccion(di, salto, k.get("forward"))
    nota = conclusion(d, rp, k, di, vals)
    try:
        sim_datos = SIM.exportar(d, rp["serie"][-1][1] if rp else None, k, ((rp or {}).get("spread") or {}).get("ust"), D.CAMBIO_GOBIERNO)
        simulador = SIM.seccion(sim_datos)
        try:
            herramientas = HU.seccion(HU.exportar(sim_datos, ((rp or {}).get("spread") or {}).get("ust"), D.CAMBIO_GOBIERNO))
        except Exception as e:  # noqa: BLE001
            print("herramientas:", e)
            herramientas = ""
        import json
        (BASE / "datos" / "controles_modelos.json").write_text(json.dumps(
            {"fecha": d["cierre"], "simulador_tir": SIM.control(sim_datos), "default_ajuste": DI.control(di)}, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001  (sin simulador la página sale igual)
        print("simulador:", e)
        simulador, herramientas = "", ""
        sim_datos = None
    so_datos = None
    try:
        so_datos = SO.exportar(sim_datos)
        sostenib = SO.seccion(so_datos)
    except Exception as e:  # noqa: BLE001
        print("sostenibilidad:", e)
        sostenib = ""
    try:   # ¿Le alcanza al Tesoro?: pagos en dólares de los próximos 12 meses
        xl = sorted((BASE / "datos" / "fuentes").glob("deuda_publica_*.xlsx"), key=lambda q: q.stat().st_mtime)[-1]
        tesoro = TZ.seccion(TZ.calcular(sim_datos, xl, (so_datos or {}).get("reservas"))) if sim_datos else ""
    except Exception as e:  # noqa: BLE001
        print("tesoro:", e)
        tesoro = ""
    try:   # página aparte: Monitor de deuda pública (docs/deuda.html)
        import deuda_pagina
        deuda_pagina.escribir(sim_datos, so_datos)
    except Exception as e:  # noqa: BLE001
        print("deuda.html:", e)
    try:   # página aparte: Escenarios macro (docs/escenarios.html); las series se bajan una vez por día
        import macro_datos
        if not macro_datos.DEST.exists() or json.loads(macro_datos.DEST.read_text(encoding="utf-8")).get("actualizado") != date.today().isoformat():
            macro_datos.bajar()
        import escenarios_pagina
        escenarios_pagina.escribir()
    except Exception as e:  # noqa: BLE001
        print("escenarios.html:", e)
    try:   # página aparte: Economía y elecciones (docs/elecciones.html); series históricas una vez por semana
        import elecciones as EL
        if not EL.DEST.exists() or (date.today() - date.fromisoformat(json.loads(EL.DEST.read_text(encoding="utf-8"))["actualizado"])).days >= 7:
            EL.bajar()
        import elecciones_pagina
        elecciones_pagina.escribir()
    except Exception as e:  # noqa: BLE001
        print("elecciones.html:", e)
    tiles = []
    if rp:
        sr = rp["serie"]
        if "riesgo" not in OCULTAS:
            tiles.append(("riesgo", "Riesgo país (EMBI)", f'{sr[-1][1]:,.0f} pb'.replace(",", "."), f'{sr[-1][1] - sr[-2][1]:+,.0f} pb en la rueda'.replace(",", ".")))
    if k.get("dolar"):
        tiles.append(("dolar", "A3500 implícito, ~3 meses", k["dolar"], f'{k["dolar_suba"]} · {k.get("dolar_rem", "")}'))
    if k.get("inf"):
        tiles.append(("inflacion", "Inflación breakeven, 3 meses", f'{k["inf"]} <em>mensual</em>', f'REM {k["inf_rem"]}'))
    if di:
        rs = DI.resumen(di)
        tiles.insert(1, ("riesgo2027", f"Default por año en {rs['tramo']}", DI.rango(rs["despues_r25"], rs["despues"]),
                         f'implícito, ley arg., recupero 25–40% · con el gobierno actual {DI.rango(rs["antes_r25"], rs["antes"])}'))
    portada = "".join(f'<a href="#{i}" class="tile"><small>{t}</small><b>{v}</b><span>{sub}</span></a>' for i, t, v, sub in tiles)
    cuerpo = en_tarjetas(parrafo + riesgo2027 + herramientas + simulador + sostenib + tesoro + seccion_carry + riesgo + curva_usd + dolar_mercado + inflacion + comparacion + historia + ia_html)
    for sid in OCULTAS:
        cuerpo = re.sub(rf'<section class="card" id="{sid}".*?</section>\n?', "", cuerpo, count=1, flags=re.S)
    # Cada tarjeta a su vista, en el orden de SECCIONES (lo que no es tarjeta queda arriba de Análisis)
    tarjetas = dict(re.findall(r'(?s)<section class="card" id="([^"]+)"(.*?</section>\n?)', cuerpo))
    suelto = re.sub(r'(?s)<section class="card" id="[^"]+".*?</section>\n?', "", cuerpo).strip()
    en_vista = {v: "".join(f'<section class="card" id="{i}"{tarjetas[i]}' for i, _, _ in SECCIONES
                           if i in tarjetas and VISTA_DE.get(i, "datos") == v) for v, _, _ in VISTAS}
    cierre = date.fromisoformat(d["cierre"]).strftime("%d/%m/%Y")
    rem_txt = f'REM {rem["edicion"]}' if rem else "sin REM"
    aviso = '<div class="aviso">Vista preliminar con precios de una rueda abierta: no es la versión publicada.</div>' if preliminar else ""
    nav = "".join(f'<a href="#{v}" data-vista="{v}">{n}</a>' for v, n, _ in VISTAS)
    selector = '<nav class="selector" aria-label="Qué querés ver">' + "".join(
        f'<a href="#{v}" data-vista="{v}"><b>{n}</b><span>{t}</span></a>' for v, n, t in VISTAS) + '</nav>'
    mapa = portada
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Monitor de bonos argentinos</title>
<meta name="description" content="Riesgo soberano argentino: curva en dólares, probabilidad de default implícita, riesgo político 2027, breakevens en pesos y simulador de escenarios. Se actualiza solo cada rueda.">{CARGA}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{est_p}
{est_d}
{RN.ESTILOS}
{RP.ESTILOS}
{V.ESTILOS}
{DI.ESTILOS}
{HU.ESTILOS}
{SIM.ESTILOS}
{SO.ESTILOS}
{TZ.ESTILOS}
{ESTILO_UX}
</style></head><body>{aviso}
<header class="top"><div class="top-in"><a class="marca" href="#">Monitor de bonos <span>AR</span></a><nav class="nav">{nav}</nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main>
<div class="hero">
<h1>Monitor de deuda soberana argentina</h1>
<p class="intro">Qué descuentan hoy los precios de la deuda argentina. Se actualiza solo cada rueda.</p>
<div class="meta"><span class="vivo">{"Precios en vivo del " + cierre + " (rueda abierta)" if (preliminar or en_vivo) else "Cierre del " + cierre}</span><span>data912 · BCRA · JP Morgan · {rem_txt}</span><span>Por <a href="{AUTOR[1]}">{AUTOR[0]}</a></span></div>
<!--SALUD-->
{selector}
</div>
<div class="vista" id="v-simuladores">{en_vista["simuladores"]}</div>
<div class="vista" id="v-publicas" hidden>{en_vista["publicas"]}</div>
<div class="vista" id="v-datos" hidden>{suelto}{en_vista["datos"]}</div>
<footer class="pie"><span>Hecho por <a href="{AUTOR[1]}">{AUTOR[0]}</a> · generado {datetime.now():%d/%m/%Y %H:%M}</span><a href="tecnico.html">Página técnica (todos los cálculos)</a>
<a href="https://github.com/zagopereyra7-ui/curva-soberana">Código en GitHub</a><a href="https://github.com/zagopereyra7-ui/curva-soberana/blob/main/METODOLOGIA.md">Metodología</a></footer>
</main>{SCRIPT}{SCRIPT_UX}</body></html>"""


def diferir(html: str) -> str:
    """Saca los datos pesados (EMBI desde 1999, histórico de variables) a docs/datos/*.json: la página carga primero y
    los gráficos los piden después. La vista preliminar los deja adentro para poder abrirla como archivo local."""
    carpeta = BASE / "docs" / "datos"
    carpeta.mkdir(exist_ok=True)
    for i in DIFERIDOS:
        m = re.search(rf'<script type="application/json" id="{i}">(.*?)</script>', html, re.S)
        if m:
            (carpeta / f"{i}.json").write_text(m.group(1), encoding="utf-8")
            html = html.replace(m.group(0), f'<script type="application/json" id="{i}" data-src="datos/{i}.json"></script>')
    return html


def main() -> None:
    cerrada, ahora = A.rueda_cerrada(), A.publicar_ahora()
    preliminar = not cerrada and not ahora      # "publicar ahora": versión publicada con precios en vivo, sin guardar historiales
    d = A.cargar()
    rem = R.cargar()
    ns = N.calcular(d["filas"], d["liq"], d["cer"], rem)
    import controles_ia
    controles_ia.correr()
    ia = P.datos_ia()
    res = None
    if cerrada:                             # el párrafo de la IA solo con precios de cierre (sin crédito, se saltea)
        import resumen_ia
        res = P.resumen_ia_del_dia(resumen_ia, d, ns, rem)
    destino = BASE / "docs" / ("preliminar.html" if preliminar else "index.html")
    html = armar(d, ns, rem, preliminar, ia, res, guardar=cerrada, en_vivo=ahora and not cerrada)
    destino.write_text(html if preliminar else diferir(html), encoding="utf-8")
    print("página:", destino.name)


if __name__ == "__main__":
    main()
