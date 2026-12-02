"""Series mensuales para el modelo de escenarios (escenarios.py).

Baja y guarda en datos/macro/series.json, una fila por mes (AAAA-MM):
  ipc       inflación mensual % (BCRA, var. 27; INDEC)
  tc        dólar oficial mayorista promedio del mes (BCRA A3500, var. 5)
  blue      dólar blue promedio del mes (Bluelytics, desde 2011)
  badlar    BADLAR bancos privados, % TNA promedio del mes (BCRA, var. 7)
  reservas  reservas brutas a fin de mes, millones de US$ (BCRA, var. 1)
  embi      riesgo país promedio del mes, pb (riesgo_pais.serie)
  emae      EMAE desestacionalizado (INDEC, datos.gob.ar)
  salario   índice de salarios (INDEC, desde oct-2016)
  primario  resultado primario del mes, millones de $ (IMIG, desde 2016)
  ust10     tasa del Tesoro de EE.UU. a 10 años % (Yahoo ^TNX)
  vix       VIX (Yahoo ^VIX)
  soja      soja, US$/bushel (Yahoo ZS=F)
  petroleo  WTI US$/barril (Yahoo CL=F)
  dxy       índice dólar (Yahoo DX-Y.NYB)

Ojo: el IPC de 2007-2015 fue manipulado (INDEC intervenido); escenarios.py no usa esos años para estimar.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
DEST = BASE / "datos" / "macro" / "series.json"
UA = {"User-Agent": "Mozilla/5.0 (curva-soberana)"}
DESDE = "2003-01-01"


def _get(url: str, timeout: int = 90) -> bytes:
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception:  # noqa: BLE001
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"No pude bajar {url}")


def _mes(d) -> str:
    return (d if isinstance(d, str) else d.isoformat())[:7]


def _mensual(puntos, como: str = "prom") -> dict[str, float]:
    """Puntos diarios (fecha, valor) -> {AAAA-MM: promedio o último del mes}."""
    g: dict = defaultdict(list)
    for f, v in sorted(puntos):
        if v is not None:
            g[_mes(f)].append(v)
    return {m: (sum(v) / len(v) if como == "prom" else v[-1]) for m, v in g.items()}


def _bcra(var: int) -> list:
    import instrumentos as I
    out, a = [], int(DESDE[:4])
    hoy = date.today()
    while a <= hoy.year:                          # la API devuelve hasta 3000 datos: de a 5 años
        b = min(a + 4, hoy.year)
        out += list(I.serie_bcra(var, f"{a}-01-01", f"{b}-12-31").items())
        a = b + 1
    return out


def _datosgob(serie: str) -> dict[str, float]:
    u = f"https://apis.datos.gob.ar/series/api/series/?ids={serie}&limit=1000&format=json&start_date={DESDE}"
    d = json.loads(_get(u))
    return {r[0][:7]: r[1] for r in d["data"] if r[1] is not None}


def _yahoo(sim: str) -> dict[str, float]:
    # diario y promedio del mes (las series mensuales de Yahoo corren los meses de los futuros)
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sim)}?period1=1041379200&period2=4102444800&interval=1d"
    r = json.loads(_get(u))["chart"]["result"][0]
    ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
    return _mensual([(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), c) for t, c in zip(ts, cl) if c is not None])


def _blue() -> dict[str, float]:
    d = json.loads(_get("https://api.bluelytics.com.ar/v2/evolution.json"))
    return _mensual([(x["date"], x["value_sell"]) for x in d if x["source"] == "Blue"])


def bajar() -> dict:
    series: dict[str, dict] = {}
    pasos = {
        "ipc": lambda: _mensual(_bcra(27), "ult"),
        "tc": lambda: _mensual(_bcra(5)),
        "badlar": lambda: _mensual(_bcra(7)),
        "reservas": lambda: _mensual(_bcra(1), "ult"),
        "embi": lambda: _mensual(__import__("riesgo_pais").serie()),
        "emae": lambda: _datosgob("143.3_NO_PR_2004_A_31"),
        "salario": lambda: _datosgob("149.1_TL_INDIIOS_OCTU_0_21"),
        "primario": lambda: _datosgob("452.3_RESULTADO_RIO_0_M_18_54"),
        "blue": _blue,
        "ust10": lambda: _yahoo("^TNX"),
        "vix": lambda: _yahoo("^VIX"),
        "soja": lambda: {k: v / 100 for k, v in _yahoo("ZS=F").items()},
        "petroleo": lambda: _yahoo("CL=F"),
        "dxy": lambda: _yahoo("DX-Y.NYB"),
    }
    viejo = json.loads(DEST.read_text(encoding="utf-8")) if DEST.exists() else {}
    for k, f in pasos.items():
        try:
            series[k] = f()
            print(f"{k}: {len(series[k])} meses, {min(series[k])} a {max(series[k])}")
        except Exception as e:  # noqa: BLE001
            print(f"{k}: ERROR {e} (queda lo guardado)")
            series[k] = (viejo.get("series") or {}).get(k, {})
    out = {"actualizado": date.today().isoformat(), "series": series}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def cargar() -> dict:
    return json.loads(DEST.read_text(encoding="utf-8"))["series"] if DEST.exists() else bajar()["series"]


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    bajar()
