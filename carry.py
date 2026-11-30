"""Carry en pesos y TAMAR que espera el mercado: la tercera parte del bloque de pesos.

Carry: para cada LECAP/BONCAP, a qué dólar oficial (A3500) al vencimiento da lo mismo haber hecho tasa fija en pesos que
haberse quedado en dólares (dólar de equilibrio = A3500 hoy × (1 + TIR)^(días/365)). Se compara con el techo de la banda
cambiaria a esa fecha: si el dólar de equilibrio queda por ENCIMA del techo, la tasa fija gana aunque el dólar toque el
techo (carry "cubierto por la banda"). Para quien entra y sale por MEP, la cuenta se hace con el MEP de hoy (supone la
misma brecha al vencimiento).

TAMAR: con los bonos a tasa TAMAR contra la tasa fija del mismo plazo (tamar.py), la TAMAR promedio que el mercado espera
para lo que falta de cada bono, contra la de hoy. Los duales (CER/TAMAR, TAMAR/DL) no se valúan: su pago depende del
máximo entre dos índices y necesita un modelo de opciones; quedan fuera a propósito.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import instrumentos as I

BASE = Path(__file__).parent


def _interp_fecha(pts: dict, d: date) -> float | None:
    ks = sorted(pts)
    if not ks or d < ks[0]:
        return pts[ks[0]] if ks else None
    for a, b in zip(ks, ks[1:]):
        if a <= d <= b:
            return pts[a] + (pts[b] - pts[a]) * (d - a).days / (b - a).days
    return None                               # más allá de lo proyectado: sin techo


def carry(d: dict, rem: dict | None) -> list[dict]:
    import pesos as P
    liq = d["liq"]
    fija = sorted([f for f in d["filas"] if f["curva"] == "pesos_fija" and not f["revisar"] and f["dias"] > 7
                   and not (f.get("calc") or {}).get("cupon")], key=lambda f: f["dias"])
    if not fija:
        return []
    a0 = I.valor_en(d["a3500"], liq)
    p = d["precios"]
    mep = p["AL30"]["c"] / p["AL30D"]["c"] if p.get("AL30") and p.get("AL30D") else None
    techo = P.techo_banda((rem or {}).get("total"), date.fromisoformat(fija[-1]["vto"]))
    out = []
    for f in fija:
        vto = date.fromisoformat(f["vto"])
        fac = (1 + f["tir"] / 100) ** (f["dias"] / 365)
        be = a0 * fac
        t = _interp_fecha(techo, vto)
        out.append({"ticker": f["ticker"], "vto": f["vto"], "dias": f["dias"], "tir": f["tir"],
                    "tem": ((1 + f["tir"] / 100) ** (30 / 365) - 1) * 100, "equilibrio": be, "suba": fac - 1,
                    "techo": t, "vs_techo": be / t - 1 if t else None, "equilibrio_mep": mep * fac if mep else None})
    return out


def tamar(d: dict, ns: dict | None) -> dict | None:
    import tamar as TM
    tit = d.get("tit") or {}
    liq = d["liq"]
    tt = {}
    for r in csv.DictReader(open(BASE / "datos" / "tickers.csv", encoding="utf-8-sig"), delimiter=";"):
        if r["tipo"] == "tamar" and r["estado"] == "ok" and (r["tipo"], r["vencimiento"]) in tit and r["vencimiento"] > liq.isoformat():
            tt[r["ticker"]] = tit[(r["tipo"], r["vencimiento"])]
    try:
        return TM.calcular(d["filas"], tt, d["precios"], liq, d["cer"], ns)
    except Exception as e:  # noqa: BLE001
        print("TAMAR:", e)
        return None


def _p(v, dec=1, signo=False):
    return "–" if v is None else (f"{v:+.{dec}f}%" if signo else f"{v:.{dec}f}%").replace(".", ",")


def _plata(v):
    return "–" if v is None else "$ " + f"{v:,.0f}".replace(",", ".")


def seccion(c: list[dict], tm: dict | None, a0: float) -> str:
    if not c and not (tm and tm.get("bonos")):
        return ""
    cubiertos = [x for x in c if x["vs_techo"] is not None and x["vs_techo"] > 0]
    con_techo = [x for x in c if x["vs_techo"] is not None]
    if con_techo:
        lectura = (f'<b>{len(cubiertos)} de {len(con_techo)}</b> LECAP/BONCAP con techo proyectado ganan en dólares aunque el oficial llegue al techo de la banda.'
                   if cubiertos else 'Ninguna LECAP/BONCAP alcanza para cubrir un dólar en el techo de la banda: el carry depende de que el oficial quede lejos del techo.')
    else:
        lectura = ""
    filas = "".join(
        f'<tr><td><b>{x["ticker"]}</b></td><td>{date.fromisoformat(x["vto"]):%d/%m/%Y}</td><td class="n">{_p(x["tem"], 2)}</td>'
        f'<td class="n"><b>{_plata(x["equilibrio"])}</b></td><td class="n">{_p(x["suba"] * 100)}</td><td class="n">{_plata(x["techo"])}</td>'
        f'<td class="n {"pos" if (x["vs_techo"] or 0) > 0 else "neg" if x["vs_techo"] is not None else ""}">{_p(None if x["vs_techo"] is None else x["vs_techo"] * 100, 1, True)}</td>'
        f'<td class="n">{_plata(x["equilibrio_mep"])}</td></tr>' for x in c)
    html = f"""<h2 id="carry">Carry en pesos y TAMAR</h2>
<p class="lead">¿Hasta qué dólar conviene la tasa fija? Para cada LECAP/BONCAP, el dólar oficial al vencimiento con el que da lo mismo haber estado en pesos
que en dólares (A3500 hoy {_plata(a0)}). Si queda por encima del techo de la banda, la tasa fija gana aunque el dólar toque el techo.</p>
{f'<p class="clave">{lectura}</p>' if lectura else ''}
<div class="tabla"><table><tr><th>Título</th><th>Vence</th><th class="n">TEM</th><th class="n">Dólar de equilibrio</th><th class="n">Suba que aguanta</th>
<th class="n">Techo de la banda</th><th class="n">Equilibrio vs techo</th><th class="n">Equilibrio en MEP</th></tr>{filas}</table></div>
<p class="mut">Dólar de equilibrio = A3500 hoy × (1 + TIR)<sup>días/365</sup>. Techo de la banda: publicado por el BCRA hasta dic-2026 y proyectado después con la inflación
del REM (sube por la inflación de dos meses antes). Equilibrio en MEP: lo mismo para quien entra y sale por dólar MEP (supone la misma brecha al vencimiento).
No incluye comisiones ni impuestos.</p>"""
    if tm and tm.get("bonos"):
        hoy = tm["tamar_hoy"]
        ft = "".join(
            f'<tr class="{"gris" if b["indicativo"] else ""}"><td><b>{b["ticker"]}</b></td><td>{date.fromisoformat(b["vto"]):%d/%m/%Y}</td>'
            f'<td class="n">{_p(b["margen"], 2)}</td><td class="n">{_p(b["tamar_conocida_promedio"])}</td><td class="n"><b>{_p(b["tamar_futura"])}</b></td>'
            f'<td class="n {"pos" if b["tamar_futura"] < hoy else "neg"}">{(b["tamar_futura"] - hoy) * 100:+.0f} pb</td><td>{b["tasa_fija_de"]}</td></tr>'
            for b in tm["bonos"])
        html += f"""<h3>TAMAR que espera el mercado</h3>
<p class="mut" style="margin-top:0">TAMAR de bancos privados hoy: <b>{_p(hoy)}</b> ({date.fromisoformat(tm["tamar_fecha"]):%d/%m}). Con cada bono TAMAR contra la tasa fija del mismo plazo,
la TAMAR promedio que el precio descuenta para lo que le falta al bono. Por debajo de la de hoy: el mercado espera que bajen las tasas.</p>
<div class="tabla"><table><tr><th>Bono</th><th>Vence</th><th class="n">Margen</th><th class="n">TAMAR ya conocida</th><th class="n">TAMAR esperada (lo que falta)</th>
<th class="n">vs hoy</th><th>Tasa fija usada</th></tr>{ft}</table></div>
<p class="mut">Gris: indicativo (no hay LECAP/BONCAP al mismo plazo y se usa el tramo largo). Los duales (CER/TAMAR y TAMAR/dólar) no se valúan: pagan el mayor de
dos índices y requieren un modelo de opciones.</p>"""
    return html
