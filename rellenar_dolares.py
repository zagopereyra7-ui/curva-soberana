"""Reconstruye hacia atrás datos/dolares_historial.csv (TIR y duración de los bonos en dólares) para el Semanal.

Solo se puede con los bonos del canje 2020 (Globales GD y Bonares AL/AE): son los únicos con historia pública de
precios (data912/historical, desde sep-2021). Se valúan con las mismas fórmulas que la página: precio D (dólar MEP)
pasado a cable con AL30C/AL30D, liquidación T+1, flujos de bonos.json.
AO/AN y BOPREAL no tienen historia pública: arrancan el 30/11/2026, cuando se empezaron a guardar.

Las filas que ya existen (guardadas en el cierre real) no se tocan.
Uso: python rellenar_dolares.py [desde=2025-01-01]
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

import calculos as c
import rendimientos as R

BASE = Path(__file__).parent
ARCHIVO = BASE / "datos" / "dolares_historial.csv"
CAMPOS = ["fecha", "ticker", "grupo", "precio", "tir", "md", "ops", "spread"]   # ops/spread: los guarda dolares.py desde 04/12/2026


def main() -> None:
    desde = date.fromisoformat(sys.argv[1] if len(sys.argv) > 1 else "2025-01-01")
    fam = json.loads((BASE / "bonos.json").read_text(encoding="utf-8"))["familias"]
    viejas = list(csv.DictReader(open(ARCHIVO, encoding="utf-8")))
    ya = {r["fecha"] for r in viejas}
    precios = {tk: R.historia("bonds", tk)[0] for tk in ("AL30D", "AL30C")}
    for f in fam.values():
        for tk in f["bonos"]:
            precios.setdefault(tk + "D", R.historia("bonds", tk + "D")[0])
    fechas = sorted(d for d in precios["AL30D"] if desde <= d and d.isoformat() not in ya and d < date.today())
    nuevas, sin_canje = [], 0
    for d in fechas:
        al30c, al30d = precios["AL30C"].get(d), precios["AL30D"].get(d)
        if not (al30c and al30d and 0.8 < al30c / al30d <= 1.05):   # sin precio cable confiable ese día: no se inventa
            sin_canje += 1
            continue
        canje, liq = al30c / al30d, c.liquidacion_t1(d)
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
                    nuevas.append({"fecha": d.isoformat(), "ticker": tk, "grupo": "GD (ley NY)" if ley.endswith("York") else "AL/AE (ley arg.)",
                                   "precio": f"{r.precio:.4f}", "tir": f"{r.tir * 100:.4f}", "md": f"{r.duration_mod:.4f}"})
    todas = sorted(viejas + nuevas, key=lambda r: (r["fecha"], r["grupo"], r["ticker"]))
    with open(ARCHIVO, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS, restval="")
        w.writeheader()
        w.writerows(todas)
    print(f"días reconstruidos: {len({r['fecha'] for r in nuevas})} ({len(nuevas)} filas); "
          f"días sin precio cable confiable: {sin_canje}; total {len({r['fecha'] for r in todas})} días")


if __name__ == "__main__":
    main()
