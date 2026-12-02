"""Reservas del BCRA: brutas y netas (varias definiciones) y por qué se mueven. Datos diarios de la API del BCRA.

Series (API v4, monetarias):
  1     reservas internacionales brutas (millones de US$)
  77    variación diaria de las reservas = 78 + 79 + 80 + 81 + 82:
  78      compra de divisas (el BCRA compra o vende dólares en el mercado)
  79      operaciones con organismos internacionales (FMI, BID, Banco Mundial: desembolsos y pagos)
  80      otras operaciones del sector público (pagos de bonos del Tesoro, depósitos y retiros del Tesoro)
  81      efectivo mínimo (encajes: los dólares que los bancos depositan en el BCRA)
  82      otras operaciones (valuación del oro y las monedas, BOPREAL, pases, etc.)
  1243  cuentas corrientes en moneda extranjera en el BCRA = encajes de los bancos (millones de US$)
  1266  depósitos del gobierno en el BCRA en moneda extranjera (millones de $; se pasa a US$ con el tipo de cambio de valuación, 84)

Lo que no publica la API (swap con China, repos con bancos, deuda del BCRA con organismos) va en datos/reservas_supuestos.json,
editable, con la fecha y la fuente del último dato.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent
DEST = BASE / "datos" / "macro" / "reservas.json"
SUP = BASE / "datos" / "reservas_supuestos.json"
DESDE = 2019
SERIES = {"brutas": 1, "var": 77, "compras": 78, "organismos": 79, "sector_publico": 80, "encajes_var": 81, "otros": 82,
          "encajes": 1243, "tesoro_pesos": 1266, "tc": 84}

SUPUESTOS_INICIALES = {
    "swap_china": {"valor": 18000, "nombre": "Swap con China", "nota": "Línea de monedas con el Banco Popular de China (unos 130.000 millones de yuanes). Es un préstamo, no reservas propias. Verificar el monto vigente.", "fuente": "BCRA (comunicados) · actualizar a mano", "fecha": "2026-12-02"},
    "repos": {"valor": 0, "nombre": "Repos con bancos internacionales", "nota": "Préstamos de bancos al BCRA con bonos en garantía. Cargar el saldo vigente cuando el BCRA anuncie uno.", "fuente": "BCRA (comunicados) · actualizar a mano", "fecha": "2026-12-02"},
    "organismos_bcra": {"valor": 0, "nombre": "Otra deuda del BCRA en dólares de corto plazo", "nota": "Por ejemplo, préstamos del BIS. Cargar si hay saldo vigente.", "fuente": "Balance del BCRA · actualizar a mano", "fecha": "2026-12-02"},
}


def supuestos() -> dict:
    if not SUP.exists():
        SUP.write_text(json.dumps(SUPUESTOS_INICIALES, ensure_ascii=False, indent=1), encoding="utf-8")
    return json.loads(SUP.read_text(encoding="utf-8"))


def bajar() -> dict:
    import instrumentos as I
    hoy = date.today()
    S: dict[str, dict] = {}
    for k, v in SERIES.items():
        d: dict = {}
        for a in range(DESDE, hoy.year + 1, 4):          # la API devuelve hasta 3000 datos por pedido
            d.update({x.isoformat(): y for x, y in I.serie_bcra(v, f"{a}-01-01", f"{min(a + 3, hoy.year)}-12-31").items()})
        S[k] = d
        print(k, len(d), min(d) if d else "-", max(d) if d else "-")
    # depósitos del Tesoro en US$
    S["tesoro"] = {f: S["tesoro_pesos"][f] / S["tc"][f] for f in S["tesoro_pesos"] if S["tc"].get(f)}
    S.pop("tesoro_pesos")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps({"actualizado": hoy.isoformat(), "series": S}), encoding="utf-8")
    return S


def exportar() -> dict:
    """Una fila por día hábil: [fecha, brutas, encajes, tesoro, compras, organismos, sector público, encajes (var.), otros]."""
    S = json.loads(DEST.read_text(encoding="utf-8"))["series"] if DEST.exists() else bajar()
    fechas = sorted(S["brutas"])
    ult = {}
    filas = []
    for f in fechas:
        for k in ("encajes", "tesoro"):                  # si un día falta el dato, se usa el anterior
            if f in S[k]:
                ult[k] = S[k][f]
        r = lambda k: round(S[k].get(f, 0.0), 1)
        filas.append([f, round(S["brutas"][f]), round(ult.get("encajes", 0)), round(ult.get("tesoro", 0)),
                      r("compras"), r("organismos"), r("sector_publico"), r("encajes_var"), r("otros")])
    return {"filas": filas, "supuestos": supuestos(), "actualizado": date.today().isoformat()}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    bajar()
    E = exportar()
    print(len(E["filas"]), E["filas"][0], E["filas"][-1])
