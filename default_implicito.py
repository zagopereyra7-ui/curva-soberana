"""Probabilidad de default implícita en el precio de cada bono en dólares (curva de default).

Idea: si un bono del Tesoro de EE.UU. rinde 4,5% y el Global rinde 15%, la diferencia es lo que el mercado cobra por el
riesgo de no cobrar. Suponiendo qué se recupera si hay default (R, % del capital), se puede despejar qué probabilidad de
default hace que el valor esperado de los pagos, descontado a la tasa de EE.UU., sea igual al precio de hoy.

Modelo (intensidad constante por bono, el estándar para pasar de spreads a probabilidades):
  - probabilidad de seguir pagando hasta t: S(t) = exp(−λ·t)
  - precio = Σ pago_i · S(t_i) · DF(t_i) + Σ R · capital_vivo_i · (S(t_{i−1}) − S(t_i)) · DF(t_i)
    con DF descontando a la curva de Treasuries interpolada por plazo.
  - λ se despeja por bisección; de ahí: probabilidad de default en 1 año, hasta el próximo cambio de gobierno y hasta
    el vencimiento.
Es neutral al riesgo: incluye la prima que cobra el mercado por cargar el riesgo, así que es un techo de la probabilidad
"real". Sirve para comparar bonos entre sí (plazo, ley) y contra la probabilidad propia de cada uno.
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


def _ust(pts: list, anios: float) -> float:
    if anios <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if anios <= x1:
            return y0 + (y1 - y0) * (anios - x0) / (x1 - x0)
    return pts[-1][1]


def flujos_bono(f: dict, fam_por_tk: dict, tit: dict, liq: date) -> list[tuple[date, float, float]]:
    """[(fecha, pago total, capital vivo antes del pago)] por cada 100 de valor nominal original."""
    tk = f["ticker"]
    if tk in fam_por_tk:
        return [(x.fecha_pago, x.total, x.residual_antes) for x in c.flujos(fam_por_tk[tk]) if x.fecha_pago > liq]
    out, vivo = [], 100.0
    t = next((t for t in tit.values() if t["tipo"] == "bono_dolares" and t["fecha_vencimiento"] == f["vto"]), None)
    am = {a["fecha"]: a["porcentaje"] for a in (t or {}).get("amortizacion", [])}
    for fecha, monto in f.get("calc", {}).get("flujos", []):
        a = next((v for k, v in am.items() if abs((date.fromisoformat(k) - date.fromisoformat(fecha)).days) <= 4), 0.0)
        out.append((date.fromisoformat(fecha), monto, vivo))
        vivo -= a
    return out


def lam(flujos, precio: float, liq: date, ust: list, rec: float) -> float | None:
    def valor(l):
        v, s_ant = 0.0, 1.0
        for fecha, pago, vivo in flujos:
            t = (fecha - liq).days / 365
            df = (1 + _ust(ust, t) / 100) ** -t
            s = math.exp(-l * t)
            v += pago * s * df + rec / 100 * vivo * (s_ant - s) * df
            s_ant = s
        return v
    if valor(0) <= precio:          # rinde menos que EE.UU.: no hay riesgo de default en el precio
        return 0.0
    lo, hi = 0.0, 5.0
    if valor(hi) > precio:
        return None
    for _ in range(100):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if valor(m) > precio else (lo, m)
    return (lo + hi) / 2


def calcular(d: dict, ust: list | None, hasta_cambio: date) -> list[dict]:
    if not ust:
        return []
    fam = json.loads((BASE / "bonos.json").read_text(encoding="utf-8"))["familias"]
    por_tk = {tk: f for f in fam.values() for tk in f["bonos"]}
    liq, out = d["liq"], []
    for f in d["filas"]:
        if f["curva"] != "dolares" or not f.get("precio"):
            continue
        fl = flujos_bono(f, por_tk, d.get("tit") or {}, liq)
        if not fl:
            continue
        l = lam(fl, f["precio"], liq, ust, RECUPERO)
        l2 = lam(fl, f["precio"], liq, ust, RECUPERO_ALT)
        if l is None:
            continue
        anios = (fl[-1][0] - liq).days / 365
        tc = max(0.0, (hasta_cambio - liq).days / 365)
        pd = lambda t, x=l: 1 - math.exp(-x * t)
        ley = "NY" if f["grupo"].startswith("GD") else "AR"
        out.append({"ticker": f["ticker"], "ley": ley, "grupo": f["grupo"], "vto": fl[-1][0].isoformat(), "anios": anios,
                    "precio": f["precio"], "tir": f["tir"], "lam": l, "pd1": pd(1), "pd_cambio": pd(min(tc, anios)),
                    "pd_vto": pd(anios), "pd_vto_r25": 1 - math.exp(-l2 * anios) if l2 is not None else None,
                    "ust": _ust(ust, anios), "revisar": f.get("revisar")})
    return sorted(out, key=lambda r: r["anios"])


def _n(v, dec=1):
    return f"{v:.{dec}f}".replace(".", ",")


def _pct(v, dec=0):
    return "–" if v is None else f"{v * 100:.{dec}f}%".replace(".", ",")


def grafico(filas: list[dict]) -> str:
    """Probabilidad anual de default (1 − e^−λ) contra plazo, un punto por bono (color por ley)."""
    W, H, ml, mr, mt, mb = 720, 300, 46, 16, 14, 34
    xmax = max(r["anios"] for r in filas) * 1.05
    ymax = math.ceil(max(r["pd1"] for r in filas) * 10 + .5) / 10
    X = lambda a: ml + a / xmax * (W - ml - mr)
    Y = lambda p: mt + (1 - p / ymax) * (H - mt - mb)
    g = []
    for p in [i * ymax / 4 for i in range(5)]:
        g.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(p):.1f}" y2="{Y(p):.1f}" stroke="currentColor" opacity=".08"/>'
                 f'<text x="{ml - 6}" y="{Y(p) + 4:.1f}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">{int(p * 100)}%</text>')
    for a in range(0, int(xmax) + 1, 2 if xmax < 14 else 5):
        g.append(f'<text x="{X(a):.1f}" y="{H - 12}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">{a}</text>')
    g.append(f'<text x="{(ml + W - mr) / 2}" y="{H}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">años al vencimiento</text>')
    for ley, col in (("NY", "#c8321e"), ("AR", "#1f5fa8")):
        pts = [r for r in filas if r["ley"] == ley]
        if len(pts) > 1:
            g.append(f'<polyline fill="none" stroke="{col}" stroke-width="1.5" opacity=".5" points="'
                     + " ".join(f'{X(r["anios"]):.1f},{Y(r["pd1"]):.1f}' for r in pts) + '"/>')
        for r in pts:
            g.append(f'<circle cx="{X(r["anios"]):.1f}" cy="{Y(r["pd1"]):.1f}" r="5" fill="{col}"><title>{r["ticker"]}: {_pct(r["pd1"])} por año · {_pct(r["pd_vto"])} hasta el vencimiento</title></circle>'
                     f'<text x="{X(r["anios"]) + 7:.1f}" y="{Y(r["pd1"]) - 6:.1f}" font-size="10.5" fill="currentColor" opacity=".75">{r["ticker"]}</text>')
    return f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block" role="img" aria-label="Probabilidad de default implícita por bono">{"".join(g)}</svg>'


def seccion(filas: list[dict], cambio: date) -> str:
    if not filas:
        return ""
    gd = {r["ticker"][2:]: r for r in filas if r["ley"] == "NY"}
    al = {r["ticker"][2:]: r for r in filas if r["ticker"][:2] in ("AL", "AE")}
    pares = [(gd[k], al[k]) for k in gd if k in al]
    dif = sum(a["pd_vto"] - g["pd_vto"] for g, a in pares) / len(pares) if pares else None
    corto = min(filas, key=lambda r: r["anios"])
    resto = [r for r in filas if r is not corto and not r["revisar"]] or filas
    lo, hi = min(r["pd1"] for r in resto), max(r["pd1"] for r in resto)
    cg = cambio.strftime("%d/%m/%Y")
    filas_html = "".join(
        f'<tr class="{"gris" if r["revisar"] else ""}"><td><b>{r["ticker"]}</b></td><td>{"NY" if r["ley"] == "NY" else "Arg."}</td>'
        f'<td>{date.fromisoformat(r["vto"]):%d/%m/%Y}</td><td class="n">{_n(r["tir"])}%</td><td class="n">{_n(r["ust"], 2)}%</td>'
        f'<td class="n">{_pct(r["pd1"])}</td><td class="n">{_pct(r["pd_cambio"])}</td><td class="n"><b>{_pct(r["pd_vto"])}</b></td><td class="n">{_pct(r["pd_vto_r25"])}</td></tr>'
        for r in filas)
    return f"""<h2 id="default">Probabilidad de default implícita en los precios</h2>
<p class="lead">Cuánto riesgo de no cobrar está "pagando" el precio de cada bono. Si un Treasury al mismo plazo rinde {_n(corto["ust"])}% y el {corto["ticker"]}
rinde {_n(corto["tir"])}%, la diferencia es la compensación por el riesgo de default. Suponiendo un recupero de {RECUPERO:.0f}% del capital, el precio del {corto["ticker"]} equivale a una
probabilidad de default de <b>{_pct(corto["pd1"])} por año</b>; el resto de la curva, entre <b>{_pct(lo)} y {_pct(hi)} por año</b>.
{f'A igual plazo, los ley argentina descuentan en promedio <b>{(dif * 100):+.0f} pp</b> más de default hasta el vencimiento que los ley Nueva York.' if dif is not None else ''}</p>
<div class="tabla" style="padding:4px 0">{grafico(filas)}</div>
<p class="mut"><span style="color:#c8321e">●</span> ley Nueva York · <span style="color:#1f5fa8">●</span> ley argentina. Probabilidad de default por año que implica el precio de cada bono, según cuándo vence. Si la línea sube en los cortos, el mercado concentra el riesgo en los próximos años.</p>
<details class="detalle"><summary>Bono por bono (1 año, hasta el cambio de gobierno, hasta el vencimiento)</summary>
<div class="tabla"><table><tr><th>Bono</th><th>Ley</th><th>Vence</th><th class="n">TIR cable</th><th class="n">Treasury mismo plazo</th>
<th class="n">Por año</th><th class="n">Hasta el {cg}</th><th class="n">Hasta el vencimiento</th><th class="n">Ídem con recupero {RECUPERO_ALT:.0f}%</th></tr>{filas_html}</table></div>
<p class="mut">Cómo se calcula: para cada bono se busca la intensidad de default anual constante (λ) que hace que el valor esperado de sus pagos —si paga, el cupón y
la amortización; si no, el {RECUPERO:.0f}% del capital que quede— descontado a la curva de Treasuries, sea igual al precio de hoy (en dólar cable). Probabilidad de default
hasta t = 1 − e<sup>−λt</sup>. Es "neutral al riesgo": incluye la prima que el mercado cobra por cargar el riesgo, así que la probabilidad real que espera el mercado es menor.
Con menos recupero, la misma TIR implica menos probabilidad (última columna). Gris: bonos con poca liquidez hoy.</p></details>"""
