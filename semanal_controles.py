"""Controles de calidad de los datos del Semanal, ANTES de que la IA los lea.

Cada control devuelve {grupo, que, estado: ok|aviso|falla, detalle}. Lo que no pasa un control se EXCLUYE de los
hechos (la IA no lo ve y la página lo marca); si falla algo crítico, el informe no se arma.

1. Frescura: cada serie tiene su último dato dentro del atraso tolerado para su frecuencia.
2. Saltos raros: el último cambio no puede ser varias veces más grande que lo normal para esa serie,
   ni ser un pico que se revierte (dato malo de un día).
3. Segunda fuente: A3500, MEP y CCL se contrastan con argentinadatos.com (otra fuente independiente).
4. Coherencia entre datos: brecha = CCL/A3500 − 1, CCL ≥ MEP, riesgo país vs. spread propio,
   dólar descontado creciente con el plazo, breakeven dentro de su banda y en rango razonable.
5. Curvas: un bono cuya TIR se aleja mucho de sus vecinos queda fuera; cambios semanales enormes también.
"""
from __future__ import annotations

import json
import math
import urllib.request

import pandas as pd

import feriados as F

# atraso máximo tolerado (días hábiles para diarias; días corridos para semanales/mensuales)
ATRASO = {"diaria": 2, "reservas": 3, "semanal": 9, "mensual": 75}
FREQ = {"a3500": "diaria", "mep": "diaria", "ccl": "diaria", "brecha": "diaria", "embi": "diaria", "caucion": "diaria",
        "tamar": "diaria", "badlar": "diaria", "reservas": "reservas", "inf_mes": "mensual", "inf_esp12": "mensual",
        "ust10": "semanal", "dxy": "semanal", "soja": "semanal", "brent": "semanal"}
SEGUNDA_FUENTE = {"a3500": "mayorista", "mep": "bolsa", "ccl": "contadoconliqui"}
TOL_SEGUNDA = 1.5          # % de diferencia tolerada contra la otra fuente
UMBRAL_VECINOS = {"pesos_fija": 4.0, "cer": 3.0, "dolar_linked": 6.0, "usd": 4.0}   # pp de TIR
MAX_CAMBIO_SEMANAL_PB = {"pesos_fija": 600, "cer": 600, "dolar_linked": 900, "usd": 500}


def _hab(a: pd.Timestamp, b: pd.Timestamp) -> int:
    n, d = 0, a.date()
    while d < b.date():
        d += pd.Timedelta(days=1).to_pytimedelta()
        if F.es_habil(d):
            n += 1
    return n


def control(grupo, que, estado, detalle=""):
    return {"grupo": grupo, "que": que, "estado": estado, "detalle": detalle}


# ------------------------------------------------------------------ variables del tablero

def controlar_variable(vid: str, nombre: str, s: pd.Series, f: pd.Timestamp) -> list[dict]:
    out = []
    s = s[s.index <= f].dropna()
    if s.empty:
        return [control("Frescura", nombre, "falla", "sin datos")]
    ult = s.index[-1]
    fr = FREQ.get(vid, "diaria")
    atraso = _hab(ult, f) if fr in ("diaria", "reservas") else (f - ult).days
    tope = ATRASO[fr] + (31 if fr == "mensual" else 0)   # el dato mensual de octubre sale a mediados de noviembre
    if fr == "mensual":
        atraso = (f - (ult + pd.offsets.MonthEnd(0))).days
        tope = ATRASO[fr]
    out.append(control("Frescura", nombre, "ok" if atraso <= tope else "aviso",
                       f"último dato {ult.date().isoformat()} ({atraso} {'días hábiles' if fr in ('diaria', 'reservas') else 'días'} de atraso, tope {tope})"))
    if fr in ("diaria", "reservas", "semanal") and len(s) > 30:
        x = s[s > 0]
        r = (x.apply(math.log).diff().dropna()) if vid not in ("brecha",) else s.diff().dropna()
        base = r.iloc[-121:-1]
        mad = (base - base.median()).abs().median() or 1e-9
        ult_r = r.iloc[-1]
        z = abs(ult_r - base.median()) / (1.4826 * mad)
        # pico que se revierte: el anteúltimo cambio fue grande y el último lo deshace
        pico = False
        if len(r) > 2:
            z_ant = abs(r.iloc[-2] - base.median()) / (1.4826 * mad)
            pico = z_ant > 8 and z > 8 and (r.iloc[-2] * r.iloc[-1] < 0)
        if z > 10:
            out.append(control("Saltos", nombre, "aviso", f"el último cambio es {z:.0f} veces el desvío habitual: revisar antes de usar"))
        elif pico:
            out.append(control("Saltos", nombre, "aviso", "pico de un día que se revirtió: el dato del día anterior es dudoso"))
        else:
            out.append(control("Saltos", nombre, "ok", f"último cambio dentro de lo habitual ({z:.1f} desvíos)"))
    return out


def segunda_fuente(vid: str, nombre: str, valor: float, fecha: str) -> dict:
    casa = SEGUNDA_FUENTE[vid]
    y, m, d = fecha.split("-")
    url = f"https://api.argentinadatos.com/v1/cotizaciones/dolares/{casa}/{y}/{m}/{d}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "semanal"}), timeout=20) as r:
            j = json.loads(r.read())
        otro = float(j["venta"])
    except Exception as e:  # noqa: BLE001
        return control("Segunda fuente", nombre, "aviso", f"no se pudo contrastar con argentinadatos ({type(e).__name__})")
    dif = (valor / otro - 1) * 100
    est = "ok" if abs(dif) <= TOL_SEGUNDA else "aviso"
    return control("Segunda fuente", nombre, est, f"nuestro {valor:,.2f} vs. argentinadatos {otro:,.2f} ({dif:+.2f}%)")


# ------------------------------------------------------------------ coherencia entre datos

def coherencia(vals: dict, extra: dict) -> list[dict]:
    out = []
    a, mep, ccl, br = (vals.get(k) for k in ("a3500", "mep", "ccl", "brecha"))
    if a and ccl and br is not None:
        calc = (ccl / a - 1) * 100
        out.append(control("Coherencia", "Brecha = CCL / A3500 − 1", "ok" if abs(calc - br) < 0.15 else "aviso",
                           f"guardada {br:.2f}% vs. recalculada {calc:.2f}%"))
    if mep and ccl:
        out.append(control("Coherencia", "CCL ≥ MEP", "ok" if ccl >= mep * 0.985 else "aviso",
                           f"CCL {ccl:,.2f} vs. MEP {mep:,.2f}"))
    if a and mep:
        out.append(control("Coherencia", "MEP en rango del oficial", "ok" if 0.9 < mep / a < 1.5 else "aviso",
                           f"MEP/A3500 = {mep / a:.3f}"))
    emb, sp = vals.get("embi"), extra.get("spread_propio")
    if emb and sp:
        out.append(control("Coherencia", "Riesgo país vs. spread propio (bonos GD)", "ok" if abs(emb - sp) < 300 else "aviso",
                           f"EMBI {emb:.0f} pb vs. propio {sp:.0f} pb"))
    return out


def controlar_dolar(filas: list[dict]) -> list[dict]:
    out, malos = [], []
    tcs = [(f["vto"], f["tc_mercado"]) for f in filas]
    for (v0, t0), (v1, t1) in zip(tcs, tcs[1:]):
        if t1 < t0 * 0.995:
            malos.append(f"{v1} ({t1:,.0f}) < {v0} ({t0:,.0f})")
    out.append(control("Coherencia", "Dólar descontado crece con el plazo", "ok" if not malos else "aviso",
                       "sin saltos para atrás" if not malos else "; ".join(malos)))
    raros = [f["ticker"] for f in filas if not (-5 < f["devaluacion_pct"] < 80)]
    out.append(control("Coherencia", "Devaluación implícita en rango", "ok" if not raros else "aviso",
                       "entre −5% y 80%" if not raros else "fuera de rango: " + ", ".join(raros)))
    return out, set(x.split(" ")[0] for x in malos) | set(raros)


def controlar_inflacion(filas: list[dict]) -> tuple[list[dict], set]:
    fuera = set()
    for f in filas:
        if not (0 < f["mercado"] < 10):
            fuera.add(f["desde"])
    return [control("Coherencia", "Breakeven mensual en rango (0% a 10%)", "ok" if not fuera else "aviso",
                    "todos en rango" if not fuera else "fuera: " + ", ".join(sorted(fuera)))], fuera


# ------------------------------------------------------------------ curvas

def fuera_de_curva(pts: list[dict], umbral: float) -> set[str]:
    """Bonos cuya TIR se aleja más de `umbral` pp de la mediana de sus (hasta) 4 vecinos y de su vecino más cercano."""
    pts = sorted(pts, key=lambda p: p["md"])
    malos = set()
    for i, p in enumerate(pts):
        vec = [q["tir"] for j, q in enumerate(pts) if j != i and abs(j - i) <= 2]
        if len(vec) >= 2:
            med = float(pd.Series(vec).median())
            # además tiene que estar lejos de su vecino más cercano en duración: dos bonos parecidos que forman
            # su propio tramo (por ejemplo dos series de BOPREAL) se confirman uno a otro y no se excluyen
            cerca = min((q for j, q in enumerate(pts) if j != i), key=lambda q: abs(q["md"] - p["md"]))
            if abs(p["tir"] - med) > umbral and abs(p["tir"] - cerca["tir"]) > umbral:
                malos.add(p["ticker"])
    return malos


def controlar_curva(nombre: str, clave: str, pts: list[dict]) -> tuple[list[dict], set, set]:
    out = []
    malos = fuera_de_curva(pts, UMBRAL_VECINOS[clave])
    out.append(control("Curvas", f"{nombre}: bonos alineados con sus vecinos", "ok" if not malos else "aviso",
                       f"{len(pts)} bonos" + ("" if not malos else "; fuera de curva (se excluyen): " + ", ".join(sorted(malos)))))
    grandes = {p["ticker"] for p in pts if abs(p.get("cambio_pb", 0)) > MAX_CAMBIO_SEMANAL_PB[clave]}
    out.append(control("Curvas", f"{nombre}: cambios semanales razonables", "ok" if not grandes else "aviso",
                       "todos por debajo de " + str(MAX_CAMBIO_SEMANAL_PB[clave]) + " pb" if not grandes
                       else "cambio demasiado grande (no se usa el cambio): " + ", ".join(sorted(grandes))))
    if len(pts) - len(malos) < 3:
        out.append(control("Curvas", f"{nombre}: bonos suficientes", "falla", f"quedan {len(pts) - len(malos)} bonos"))
    return out, malos, grandes
