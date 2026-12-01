"""Riesgo político / probabilidad de default implícita en los precios de los bonos en dólares.

Idea: si un Treasury rinde 4,5% y un Global rinde 15%, la diferencia paga el riesgo de no cobrar. Suponiendo qué se
recupera en un default (R, % del capital vivo), se despeja qué probabilidad de default hace que el valor esperado de los
pagos, descontado a la curva cero cupón de EE.UU., sea igual al precio de hoy.

Dos versiones:
1. Bono por bono: una intensidad de default constante λ por bono (fácil de leer, pero cada bono tiene la suya).
2. Curva por tramos (bootstrap), una por ley: λ constante dentro de cada tramo [hoy → cambio de gobierno → … ]. El primer
   tramo lo fijan los bonos que vencen en él; el siguiente se resuelve con los que vencen después, ya con el anterior fijo.
   Así se separa el riesgo de los próximos años del de más adelante, que es la pregunta de 2027.
Probabilidad de default en un año dentro de un tramo = 1 − e^−λ. Es neutral al riesgo (incluye la prima que cobra el
mercado por cargar el riesgo): es un techo de la probabilidad que espera el mercado.

Curva de descuento: los rendimientos par de los Treasuries (cupón semestral) se pasan a tasas cero cupón por bootstrap.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import calculos as c

BASE = Path(__file__).parent
RECUPERO = 40.0          # % del capital vivo: referencia habitual para soberanos emergentes (2020: ~55; 2005: ~30)
RECUPERO_ALT = 25.0
LEYES = (("AR", "Ley argentina", "#1f5fa8"), ("NY", "Ley Nueva York", "#c8321e"))


# ---------- curva de EE.UU. ----------
def _interp(pts: list, x: float) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def ceros(par: list) -> list[tuple[float, float]]:
    """Rendimientos par (% , cupón semestral) -> tasas cero cupón efectivas anuales (%), cada medio año hasta 30.
    Hasta 1 año son letras: el rendimiento (equivalente bono) se toma como cero cupón."""
    out, dfs = [], {}
    for k in range(1, 61):
        t = k / 2
        y = _interp(par, t) / 100
        if t <= 1:
            df = (1 + y / 2) ** (-2 * t)
        else:
            cup = y / 2
            df = (1 - cup * sum(dfs[j] for j in range(1, k))) / (1 + cup)
        dfs[k] = df
        out.append((t, (df ** (-1 / t) - 1) * 100))
    corto = [(t, ((1 + _interp(par, t) / 200) ** 2 - 1) * 100) for t in (1 / 12, .25)]
    return corto + out


def _df(cero: list, t: float) -> float:
    return (1 + _interp(cero, max(t, 1e-6)) / 100) ** -max(t, 0)


# ---------- bonos ----------
def flujos_bono(f: dict, fam_por_tk: dict, tit: dict, liq: date) -> list[tuple[float, float, float]]:
    """[(años desde hoy, pago total, capital vivo antes del pago)] por cada 100 de valor nominal original."""
    tk = f["ticker"]
    if tk in fam_por_tk:
        return [((x.fecha_pago - liq).days / 365, x.total, x.residual_antes) for x in c.flujos(fam_por_tk[tk]) if x.fecha_pago > liq]
    out, vivo = [], 100.0
    t = next((t for t in tit.values() if t["tipo"] == "bono_dolares" and t["fecha_vencimiento"] == f["vto"]), None)
    am = {a["fecha"]: a["porcentaje"] for a in (t or {}).get("amortizacion", [])}
    for fecha, monto in f.get("calc", {}).get("flujos", []):
        a = next((v for k, v in am.items() if abs((date.fromisoformat(k) - date.fromisoformat(fecha)).days) <= 4), 0.0)
        out.append(((date.fromisoformat(fecha) - liq).days / 365, monto, vivo))
        vivo -= a
    return out


def valor(flujos, cero: list, rec: float, integral) -> float:
    """Valor esperado de los pagos: si sigue pagando, el pago; si cae entre dos pagos, el recupero del capital vivo.
    integral(t) = ∫₀ᵗ λ: probabilidad de seguir pagando hasta t = e^−integral(t)."""
    v, s_ant = 0.0, 1.0
    for t, pago, vivo in flujos:
        s, df = math.exp(-integral(t)), _df(cero, t)
        v += pago * s * df + rec / 100 * vivo * (s_ant - s) * df
        s_ant = s
    return v


def lam_constante(flujos, precio: float, cero: list, rec: float) -> float | None:
    f = lambda l: valor(flujos, cero, rec, lambda t: l * t)
    if f(0) <= precio:
        return 0.0
    lo, hi = 0.0, 5.0
    if f(hi) > precio:
        return None
    for _ in range(80):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) > precio else (lo, m)
    return (lo + hi) / 2


def integral_tramos(cortes: list[float], lams: list[float]):
    """∫₀ᵗ λ con λ constante por tramo: cortes = fin de cada tramo (el último, infinito)."""
    def f(t):
        acc, ini = 0.0, 0.0
        for fin, l in zip(cortes, lams):
            if t <= fin:
                return acc + l * (t - ini)
            acc += l * (fin - ini)
            ini = fin
        return acc + lams[-1] * (t - ini)
    return f


SUAVIDAD = 0.3          # penalidad chica a los saltos de λ entre tramos posteriores al cambio de gobierno


def bootstrap(bonos: list[dict], cero: list, cortes: list[float], rec: float = RECUPERO) -> list[dict]:
    """λ por tramo para un grupo de bonos (una ley), ajustando todos los tramos juntos: minimiza el error de precio (en % del
    precio) de todos los bonos + una penalidad a los saltos entre tramos. Sin penalidad, con bonos que amortizan y pocos
    bonos por tramo, el ajuste de a un tramo da escalones absurdos (95% y después 0%)."""
    if not bonos:
        return [{"desde": cortes[i - 1] if i else 0.0, "hasta": cortes[i], "lam": None, "errores": {}} for i in range(len(cortes))]
    def objetivo(ls):
        integ = integral_tramos(cortes, ls)
        # error en "puntos de TIR" aproximados (error de precio % / vida media): así un bono corto pesa lo mismo que uno largo
        e = sum(((valor(b["flujos"], cero, rec, integ) - b["precio"]) / b["precio"] * 100 / b["vm"]) ** 2 for b in bonos)
        # sin penalidad en el corte del cambio de gobierno: ese quiebre es justamente lo que se quiere medir
        return e + SUAVIDAD * sum(((a - b) * 10) ** 2 for a, b in zip(ls[1:], ls[2:]))
    for b in bonos:
        b["vm"] = max(.25, sum(t * p for t, p, _ in b["flujos"]) / sum(p for _, p, _ in b["flujos"]))
    ini = sorted(b["lam"] for b in bonos)[len(bonos) // 2]
    ls = [ini] * len(cortes)
    # 01/12/2026: el primer tramo (gobierno actual) lo fijan SOLO los bonos que cobran todo antes del cambio (AO27). Antes se
    # ajustaba junto con el resto y los bonos largos lo arrastraban hacia arriba (daba 7-9% por año con el AO27 rindiendo como
    # un Treasury). Ahora se fija primero y los demás tramos se ajustan con ese valor dado.
    cortos = [lam_constante(b["flujos"], b["precio"], cero, rec) for b in bonos if b["anios"] <= cortes[0]]
    cortos = [x for x in cortos if x is not None]
    fijo0 = bool(cortos)
    if fijo0:
        ls[0] = sum(cortos) / len(cortos)
    for _ in range(14):
        for k in range(1 if fijo0 else 0, len(cortes)):
            lo, hi = 0.0, 2.0
            for _ in range(36):
                m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
                a, b = ls[:], ls[:]
                a[k], b[k] = m1, m2
                lo, hi = (lo, m2) if objetivo(a) < objetivo(b) else (m1, hi)
            ls[k] = (lo + hi) / 2
    integ = integral_tramos(cortes, ls)
    errores = {b["ticker"]: valor(b["flujos"], cero, rec, integ) - b["precio"] for b in bonos}
    # tramos sin ningún bono que venza en ellos ni después: no se informan
    ultimo = max(b["anios"] for b in bonos)
    hay_antes = any(b["anios"] <= cortes[0] for b in bonos)   # sin bonos antes del cambio de gobierno, el primer tramo no se puede medir
    return [{"desde": cortes[i - 1] if i else 0.0, "hasta": cortes[i],
             "lam": None if (i == 0 and not hay_antes) or (cortes[i - 1] if i else 0.0) >= ultimo else ls[i],
             "errores": errores} for i in range(len(cortes))]


def calcular(d: dict, ust_par: list | None, cambio: date) -> dict | None:
    if not ust_par:
        return None
    cero = ceros(ust_par)
    fam = json.loads((BASE / "bonos.json").read_text(encoding="utf-8"))["familias"]
    por_tk = {tk: f for f in fam.values() for tk in f["bonos"]}
    liq = d["liq"]
    bonos = []
    for f in d["filas"]:
        if f["curva"] != "dolares" or not f.get("precio") or f["grupo"].startswith("BOPREAL"):
            continue
        fl = flujos_bono(f, por_tk, d.get("tit") or {}, liq)
        if not fl:
            continue
        l, l2 = lam_constante(fl, f["precio"], cero, RECUPERO), lam_constante(fl, f["precio"], cero, RECUPERO_ALT)
        if l is None:
            continue
        anios = fl[-1][0]
        tc = max(0.0, (cambio - liq).days / 365)
        bonos.append({"ticker": f["ticker"], "ley": "NY" if f["grupo"].startswith("GD") else "AR", "vto": f["vto"], "anios": anios,
                      "precio": f["precio"], "tir": f["tir"], "lam": l, "pd1": 1 - math.exp(-l), "pd_cambio": 1 - math.exp(-l * min(tc, anios)),
                      "pd_vto": 1 - math.exp(-l * anios), "pd_vto_r25": 1 - math.exp(-l2 * anios) if l2 is not None else None,
                      "ust": _interp(cero, anios), "revisar": bool(f.get("revisar")), "flujos": fl})
    if not bonos:
        return None
    bonos.sort(key=lambda b: b["anios"])
    a = cambio.year
    fechas = [cambio, date(a + 3, 1, 1), date(a + 6, 1, 1), date(a + 10, 1, 1), date(a + 40, 1, 1)]
    cortes = [(x - liq).days / 365 for x in fechas]
    nombres = [f"Gobierno actual (hasta el {cambio:%d/%m/%Y})", f"{a + 1}–{a + 2}", f"{a + 3}–{a + 5}", f"{a + 6}–{a + 9}", f"{a + 10} en adelante"]
    curvas = {ley: bootstrap([b for b in bonos if b["ley"] == ley], cero, cortes) for ley, _, _ in LEYES}
    # sensibilidad: con recupero 25% y sin los bonos marcados con poca liquidez
    r25 = {ley: bootstrap([b for b in bonos if b["ley"] == ley], cero, cortes, RECUPERO_ALT) for ley, _, _ in LEYES}
    liq_ok = {ley: bootstrap([b for b in bonos if b["ley"] == ley and not b["revisar"]], cero, cortes) for ley, _, _ in LEYES}
    return {"bonos": bonos, "curvas": curvas, "r25": r25, "liquidos": liq_ok, "cortes": cortes, "nombres": nombres, "cambio": cambio, "liq": liq}


# ---------- presentación ----------
def _n(v, dec=1):
    return f"{v:.{dec}f}".replace(".", ",")


def _pct(v, dec=0):
    return "–" if v is None else f"{v * 100:.{dec}f}%".replace(".", ",")


def _anual(l):
    return None if l is None else 1 - math.exp(-l)


def resumen(r: dict) -> dict:
    """Números clave para la portada y la conclusión: default por año antes y después del cambio de gobierno (ley arg.)."""
    ar, ny, a25 = r["curvas"]["AR"], r["curvas"]["NY"], r["r25"]["AR"]
    return {"antes": _anual(ar[0]["lam"]), "despues": _anual(ar[1]["lam"]), "despues_ny": _anual(ny[1]["lam"]),
            "largo": _anual(ar[3]["lam"]), "largo_ny": _anual(ny[3]["lam"]), "tramo": r["nombres"][1], "tramo_largo": r["nombres"][3],
            "antes_r25": _anual(a25[0]["lam"]), "despues_r25": _anual(a25[1]["lam"]), "largo_r25": _anual(a25[3]["lam"]),
            "despues_liq": _anual(r["liquidos"]["AR"][1]["lam"])}


def rango(a, b) -> str:
    """'30–38%' con el menor primero (recupero 25% da menos probabilidad que 40%)."""
    xs = sorted(x for x in (a, b) if x is not None)
    if not xs:
        return "–"
    return _pct(xs[0]) if len(xs) == 1 or round(xs[0] * 100) == round(xs[-1] * 100) else f"{xs[0] * 100:.0f}–{xs[-1] * 100:.0f}%"


def grafico(r: dict) -> str:
    """Probabilidad de default por año, en escalones por tramo, una línea por ley."""
    W, H, ml, mr, mt, mb = 720, 280, 46, 16, 22, 34
    xmax = min(22.0, max(b["anios"] for b in r["bonos"]) + 1)
    vals = [_anual(x["lam"]) for ley in r["curvas"].values() for x in ley if x["lam"] is not None]
    ymax = next(x for x in (.2, .4, .6, .8, 1.0, 2.0) if x >= max(vals) * 1.08)
    X = lambda a: ml + min(a, xmax) / xmax * (W - ml - mr)
    Y = lambda p: mt + (1 - p / ymax) * (H - mt - mb)
    g = []
    for p in [i * ymax / 4 for i in range(5)]:
        g.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(p):.1f}" y2="{Y(p):.1f}" stroke="currentColor" opacity=".08"/>'
                 f'<text x="{ml - 6}" y="{Y(p) + 4:.1f}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">{round(p * 100)}%</text>')
    liq = r["liq"]
    for anio in range(liq.year + 1, liq.year + int(xmax) + 1, 2 if xmax < 14 else 4):
        x = X((date(anio, 1, 1) - liq).days / 365)
        g.append(f'<text x="{x:.1f}" y="{H - 12}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">{anio}</text>')
    xc = X(r["cortes"][0])
    g.append(f'<line x1="{xc:.1f}" x2="{xc:.1f}" y1="{mt - 8}" y2="{H - mb}" stroke="currentColor" stroke-dasharray="3 3" opacity=".45"/>'
             f'<text x="{xc + 5:.1f}" y="{mt - 2}" font-size="11" fill="currentColor" opacity=".75">cambio de gobierno</text>')
    for ley, nombre, col in LEYES:
        pts = []
        for x in r["curvas"][ley]:
            if x["lam"] is None:
                continue
            p = _anual(x["lam"])
            pts += [(X(x["desde"]), Y(p)), (X(min(x["hasta"], xmax)), Y(p))]
        if pts:
            g.append(f'<polyline fill="none" stroke="{col}" stroke-width="2.5" points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) + '"/>')
        for b in r["bonos"]:
            if b["ley"] == ley and b["anios"] <= xmax:
                g.append(f'<circle cx="{X(b["anios"]):.1f}" cy="{H - mb + 1}" r="3" fill="{col}" opacity=".6"><title>{b["ticker"]} vence acá</title></circle>')
    return (f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block" role="img" aria-label="Probabilidad de default por año según el tramo">{"".join(g)}</svg>')


ESTILOS = """
.rp27-k{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:14px 0}
.rp27-k div{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--hover)}
.rp27-k small{display:block;color:var(--mut);font-size:12px}
.rp27-k b{display:block;font-size:24px;margin:2px 0;font-variant-numeric:tabular-nums}
.rp27-k span{font-size:12.5px;color:var(--mut)}
.rp27-ley{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--mut);margin:4px 0 0}
.rp27-ley i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:middle;margin-right:6px}
"""


def seccion(r: dict | None, salto_html: str, forward: str | None) -> str:
    """Tarjeta única 'Riesgo político': default por tramo (bootstrap) + forward entre Bonares + detalle bono por bono."""
    cambio = r["cambio"] if r else None
    anio = cambio.year if cambio else ""
    # el bloque del salto llega con su <h2>: pasa a subtítulo dentro de esta tarjeta
    salto_html = salto_html.replace('<h2 id="salto">', "<h3>", 1).replace("</h2>", "</h3>", 1) if salto_html else ""
    salto_html = salto_html.replace("<h3>Riesgo político: el salto de", "<h3>Medición 2 · Forward entre Bonares: el salto de", 1)
    if not r:
        return f'<h2 id="riesgo2027">Riesgo político {anio}</h2>{salto_html}'
    s = resumen(r)
    tabla = "".join(f'<tr><td>{n}</td>' + "".join(f'<td class="n"><b>{_pct(_anual(r["curvas"][ley][i]["lam"]))}</b></td>' for ley, _, _ in LEYES)
                    + f'<td class="n">{_pct(_anual(r["r25"]["AR"][i]["lam"]))}</td><td class="n">{_pct(_anual(r["liquidos"]["AR"][i]["lam"]))}</td></tr>'
                    for i, n in enumerate(r["nombres"]))
    poco = ", ".join(b["ticker"] for b in r["bonos"] if b["revisar"]) or "ninguno"
    bonos = "".join(
        f'<tr class="{"gris" if b["revisar"] else ""}"><td><b>{b["ticker"]}</b></td><td>{"NY" if b["ley"] == "NY" else "Arg."}</td>'
        f'<td>{date.fromisoformat(b["vto"]):%d/%m/%Y}</td><td class="n">{_n(b["tir"])}%</td><td class="n">{_n(b["ust"], 2)}%</td>'
        f'<td class="n">{_pct(b["pd1"])}</td><td class="n">{_pct(b["pd_cambio"])}</td><td class="n"><b>{_pct(b["pd_vto"])}</b></td><td class="n">{_pct(b["pd_vto_r25"])}</td>'
        f'<td class="n">{_n(r["curvas"][b["ley"]][0]["errores"].get(b["ticker"], 0), 2)}</td></tr>'
        for b in r["bonos"])
    k3 = (f'<div><small>Forward de los Bonares después de {anio}</small><b>{forward}</b><span>tasa implícita del tramo post cambio de gobierno</span></div>' if forward else "")
    return f"""<h2 id="riesgo2027">Riesgo político {anio}: cuánto cobra el mercado después del cambio de gobierno</h2>
<p class="lead">Los bonos que cobran todo antes del {cambio:%d/%m/%Y} rinden mucho menos que los que dependen del gobierno siguiente. Dos formas de medirlo que
llegan a lo mismo: el mercado pone el riesgo de no cobrar <b>después</b> de {anio}.</p>
<div class="rp27-k">
<div><small>Default por año con el gobierno actual (hasta el {cambio:%d/%m/%Y})</small><b>{rango(s["antes_r25"], s["antes"])}</b><span>sale del AO27, que vence el 29/10/2027: 5 días después de las elecciones, así que su precio ya carga el riesgo electoral (y una prima por liquidez)</span></div>
<div><small>Default por año en {s["tramo"]}</small><b>{rango(s["despues_r25"], s["despues"])}</b><span>ley argentina · ley Nueva York {_pct(s["despues_ny"])}</span></div>
<div><small>Default por año en {s["tramo_largo"]}</small><b>{rango(s["largo_r25"], s["largo"])}</b><span>ley argentina · ley Nueva York {_pct(s["largo_ny"])}</span></div>
{k3}</div>
<h3>Medición 1 · Probabilidad de default por año, por tramo</h3>
<div class="tabla" style="padding:4px 0">{grafico(r)}</div>
<div class="rp27-ley">{"".join(f'<span><i style="background:{col}"></i>{n}</span>' for _, n, col in LEYES)}<span>· puntos abajo: vencimientos que fijan cada tramo</span></div>
<div class="tabla"><table><tr><th>Tramo</th>{"".join(f'<th class="n">{n}</th>' for _, n, _ in LEYES)}<th class="n">Ley arg., recupero {RECUPERO_ALT:.0f}%</th><th class="n">Ley arg., sin bonos poco líquidos</th></tr>{tabla}</table></div>
<p class="mut">Probabilidad de default dentro de cada año del tramo que hace que el valor esperado de los pagos (recupero {RECUPERO:.0f}% del capital), descontado a la curva cero
cupón de EE.UU., sea igual al precio de hoy. Ajuste conjunto de todos los tramos de cada ley (error medido en puntos de TIR, con una penalidad chica a los saltos entre tramos
posteriores al cambio de gobierno; en ese corte no hay penalidad porque es el quiebre que se quiere medir). Ley Nueva York no tiene bonos que venzan antes del cambio de gobierno: ese tramo no se puede medir. Es un techo:
incluye la prima que el mercado cobra por cargar el riesgo. Sensibilidad: con menos recupero, la misma TIR implica menos probabilidad (los rangos de arriba
van de recupero {RECUPERO_ALT:.0f}% a {RECUPERO:.0f}%); la última columna rehace el ajuste sin los bonos con poca liquidez hoy ({poco}): si cambia mucho, ese tramo depende de precios poco confiables.</p>
{salto_html}
<details class="detalle"><summary>Bono por bono (λ constante por bono) y error del ajuste por tramos</summary>
<div class="tabla"><table><tr><th>Bono</th><th>Ley</th><th>Vence</th><th class="n">TIR cable</th><th class="n">Treasury cero</th><th class="n">Por año</th>
<th class="n">Hasta el {cambio:%d/%m/%Y}</th><th class="n">Hasta el vencimiento</th><th class="n">Ídem recupero {RECUPERO_ALT:.0f}%</th><th class="n">Error del ajuste (US$)</th></tr>{bonos}</table></div>
<p class="mut">Por bono: una sola intensidad de default para toda su vida (fácil de leer, pero no separa tramos). Error del ajuste: precio del modelo por tramos menos precio de mercado, por cada 100 nominales
(con 2–4 bonos por tramo no puede ser cero; más de US$ 1 indica un bono caro o barato contra su ley). Gris: poca liquidez hoy.</p></details>"""


def control(r: dict | None) -> list[str]:
    """Control diario del ajuste por tramos: error de precio de cada bono contra su curva (US$ por 100 nominales).
    Más de US$ 5 indica que el ajuste no representa a ese bono (o un precio raro)."""
    if not r:
        return []
    return [f"{t} ({e:+.1f})" for ley in r["curvas"].values() for t, e in ley[0]["errores"].items() if abs(e) > 5]
