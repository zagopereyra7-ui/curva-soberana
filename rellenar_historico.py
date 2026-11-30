"""Reconstruye hacia atrás el histórico de variables (datos/variables_historial.csv) con las mismas fórmulas de la página.

Fuentes con historia pública:
  - EMBI (argentinadatos), A3500 y caución (BCRA): desde DESDE.
  - Precios de cierre de los bonos del canje 2020 (data912/historical, desde sep-2021): MEP y CCL (AL30), brecha,
    TIR de Globales y Bonares (precio D pasado a cable con AL30C/AL30D, como la página), spread propio contra la
    curva de Treasuries de ESE día (Tesoro de EE.UU.) y prima de ley (Nelson-Siegel conjunto, igual que la página).
No se pueden reconstruir (no hay historia pública de precios): AO27/AO28/AN29 (forward post cambio de gobierno) y LECAP
(breakevens de inflación y dólar): esas series arrancan el día que se empezaron a guardar.

Diferencia con la página: hacia atrás entran todos los bonos del canje (la página saca los ilíquidos del día); la
liquidación se toma T+1. Las filas que ya existen (guardadas en el cierre real) no se tocan.

Uso: python rellenar_historico.py
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta
from pathlib import Path

import calculos as c
import dolares as D
import instrumentos as I
import riesgo_pais as RP
import rendimientos as R
import variables as V

BASE = Path(__file__).parent
DESDE = "2020-09-01"


def ust_historica(desde: int, hasta: int) -> dict[date, list[tuple[float, float]]]:
    out = {}
    for anio in range(desde, hasta + 1):
        txt = RP._bajar("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                        f"{anio}/all?type=daily_treasury_yield_curve&field_tdr_date_value={anio}&page&_format=csv", texto=True)
        for fila in csv.DictReader(io.StringIO(txt)):
            m, d_, a = fila["Date"].split("/")
            out[date(int(a), int(m), int(d_))] = [(t, float(fila[k])) for k, t in RP.UST_PLAZOS if fila.get(k)]
    return out


def main() -> None:
    hoy = date.today()
    fam = json.loads((BASE / "bonos.json").read_text(encoding="utf-8"))["familias"]
    precios = {}
    for f in fam.values():
        for tk in f["bonos"]:
            precios[tk + "D"], _ = R.historia("bonds", tk + "D")
    for tk in ("AL30", "AL30C"):
        precios[tk], _ = R.historia("bonds", tk)
    a3500 = I.serie_bcra(5, DESDE, hoy.isoformat())
    cauc = I.serie_bcra(150, DESDE, hoy.isoformat())
    embi = dict(RP.serie())
    ust = ust_historica(2021, hoy.year)
    ust_f = sorted(ust)

    filas = {f["fecha"]: f for f in V.leer()}
    fechas = sorted({k.isoformat() for k in a3500} | set(embi) | {k.isoformat() for k in precios["AL30D"]})
    n_nuevas = 0
    for fs in fechas:
        if fs < DESDE or fs >= hoy.isoformat() or fs in filas and filas[fs].get("mep"):
            continue   # las filas guardadas en el cierre real no se pisan
        d = date.fromisoformat(fs)
        v = {"fecha": fs, "embi": embi.get(fs), "a3500": a3500.get(d), "caucion": cauc.get(d)}
        al30, al30d, al30c = precios["AL30"].get(d), precios["AL30D"].get(d), precios["AL30C"].get(d)
        if al30 and al30d:
            v["mep"] = al30 / al30d
        if al30 and al30c and al30d and 0.8 < al30c / al30d <= 1.05:   # mismo filtro que la página: AL30C sin operar da CCL falso
            v["ccl"] = al30 / al30c
            if v["a3500"]:
                v["brecha"] = (v["ccl"] / v["a3500"] - 1) * 100
        canje = al30c / al30d if al30c and al30d and 0.8 < al30c / al30d <= 1.05 else 1.0
        liq = c.liquidacion_t1(d)
        bonos = []
        for f in fam.values():
            for tk, ley in f["bonos"].items():
                p = precios[tk + "D"].get(d)
                if not p:
                    continue
                try:
                    r = c.valuar(f, p * canje, liq)
                except Exception:  # noqa: BLE001
                    continue
                if 0 < r.tir < 1.5:
                    bonos.append(("GD (ley NY)" if ley.endswith("York") else "AL/AE (ley arg.)", tk, r.tir * 100, r.duration_mod))
        if len(bonos) >= 6:
            ns = D.ajuste_ns({g: [(md, y) for gg, _, y, md in bonos if gg == g] for g in ("GD (ley NY)", "AL/AE (ley arg.)")})
            if "AL/AE (ley arg.)" in ns and "GD (ley NY)" in ns:
                v["prima_ley"] = (ns["AL/AE (ley arg.)"]["ns"][0] - ns["GD (ley NY)"]["ns"][0]) * 100
            u = next((x for x in reversed(ust_f) if x <= d), None)
            if u and (d - u).days <= 5:
                sp = []
                for g, tk, y, md in bonos:
                    if g == "GD (ley NY)":
                        tir_sa = 2 * ((1 + y / 100) ** 0.5 - 1) * 100
                        sp.append((tir_sa - RP.interpolar(ust[u], md * (1 + tir_sa / 200))) * 100)
                if sp:
                    v["spread_propio"] = sum(sp) / len(sp)
        filas[fs] = {**filas.get(fs, {}), **{k: x for k, x in v.items() if x is not None}}
        n_nuevas += 1
    V._escribir(list(filas.values()))
    print(f"filas reconstruidas: {n_nuevas}; total {len(filas)} ({min(filas)} a {max(filas)})")


if __name__ == "__main__":
    main()
