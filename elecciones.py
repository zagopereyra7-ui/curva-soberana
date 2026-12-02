"""¿Con qué economía llega el oficialismo a cada elección? Argentina 1985-2025 (presidenciales y legislativas).

Para cada elección se mira el último dato PUBLICADO antes de votar (lo que sabía el votante) de:
  inflación (12 meses y último mes anualizado), actividad (12 meses), salario real (12 meses),
  desempleo (nivel y cambio en 12 meses), y cómo estaba cada una contra el inicio del mandato.

Series (empalmadas por variación, así los cambios de base no meten saltos):
  inflación   BCRA var. 27 (INDEC); 2007-01 a 2016-04: IPC San Luis (el INDEC estaba intervenido)
  actividad   EMAE base 1993 (1993-2003) + EMAE base 2004 (desde 2004); antes de 1993: PIB anual (Banco Mundial)
  salarios    salario real 1986=100 (1985-1990) · salario por obrero industrial, ISO (1990-2001) ·
              índice de salarios privados registrados (2001-2016) · índice de salarios INDEC (desde oct-2016)
  desempleo   EPH puntual (anual, 1982-2002) + EPH continua (trimestral, desde 2003)
"""
from __future__ import annotations

import json
import math
import urllib.request
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent
DEST = BASE / "datos" / "macro" / "elecciones.json"
UA = {"User-Agent": "Mozilla/5.0 (curva-soberana)"}

# (fecha, tipo, ¿ganó el oficialismo?, inicio del mandato, gobierno, ganador, dudoso)
ELECCIONES = [
    ("1985-11-03", "legislativa", True, "1983-12-10", "Alfonsín (UCR)", "UCR", False),
    ("1987-09-06", "legislativa", False, "1983-12-10", "Alfonsín (UCR)", "PJ", False),
    ("1989-05-14", "presidencial", False, "1983-12-10", "Alfonsín (UCR)", "Menem (PJ)", False),
    ("1991-09-08", "legislativa", True, "1989-07-08", "Menem (PJ)", "PJ", False),
    ("1993-10-03", "legislativa", True, "1989-07-08", "Menem (PJ)", "PJ", False),
    ("1995-05-14", "presidencial", True, "1989-07-08", "Menem (PJ)", "Menem (PJ)", False),
    ("1997-10-26", "legislativa", False, "1995-07-08", "Menem (PJ)", "Alianza", False),
    ("1999-10-24", "presidencial", False, "1995-07-08", "Menem (PJ)", "De la Rúa (Alianza)", False),
    ("2001-10-14", "legislativa", False, "1999-12-10", "De la Rúa (Alianza)", "PJ", False),
    ("2003-04-27", "presidencial", True, "2002-01-02", "Duhalde (PJ)", "Kirchner (PJ)", True),
    ("2005-10-23", "legislativa", True, "2003-05-25", "Kirchner (FPV)", "FPV", False),
    ("2007-10-28", "presidencial", True, "2003-05-25", "Kirchner (FPV)", "Fernández de Kirchner (FPV)", False),
    ("2009-06-28", "legislativa", False, "2007-12-10", "Fernández de Kirchner (FPV)", "Oposición (perdió Buenos Aires)", True),
    ("2011-10-23", "presidencial", True, "2007-12-10", "Fernández de Kirchner (FPV)", "Fernández de Kirchner (FPV)", False),
    ("2013-10-27", "legislativa", False, "2011-12-10", "Fernández de Kirchner (FPV)", "Oposición (perdió Buenos Aires)", True),
    ("2015-10-25", "presidencial", False, "2011-12-10", "Fernández de Kirchner (FPV)", "Macri (Cambiemos)", False),
    ("2017-10-22", "legislativa", True, "2015-12-10", "Macri (Cambiemos)", "Cambiemos", False),
    ("2019-10-27", "presidencial", False, "2015-12-10", "Macri (Cambiemos)", "Fernández (FdT)", False),
    ("2021-11-14", "legislativa", False, "2019-12-10", "Fernández (FdT)", "Juntos por el Cambio", False),
    ("2023-10-22", "presidencial", False, "2019-12-10", "Fernández (FdT)", "Milei (LLA)", False),
    ("2025-10-26", "legislativa", True, "2023-12-10", "Milei (LLA)", "LLA", False),
]
HOY = ("2027-10-24", "presidencial", None, "2023-12-10", "Milei (LLA)", "?", False)
# meses de demora en publicarse cada dato (para usar solo lo que el votante podía saber)
DEMORA = {"ipc": 1, "act": 2, "sal": 2, "des": 3}


def _get(url: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()


def _dg(ids: str) -> dict[str, float]:
    u = f"https://apis.datos.gob.ar/series/api/series/?ids={ids}&limit=1000&format=json"
    return {r[0][:7]: r[1] for r in json.loads(_get(u))["data"] if r[1] is not None}


def _meses(a: str, b: str) -> list[str]:
    y, m = int(a[:4]), int(a[5:7])
    out = []
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def _mas(mes: str, k: int) -> str:
    y, m = int(mes[:4]), int(mes[5:7]) + k
    y += (m - 1) // 12
    return f"{y:04d}-{(m - 1) % 12 + 1:02d}"


def _empalmar(*tramos: dict) -> dict[str, float]:
    """Índices de distinta base unidos por la variación: cada tramo nuevo se reescala para coincidir en el primer mes común."""
    out: dict[str, float] = {}
    for t in tramos:
        if not t:
            continue
        ks = sorted(t)
        comun = [k for k in ks if k in out]
        f = out[comun[0]] / t[comun[0]] if comun else 1.0
        for k in ks:
            if not comun or k > comun[0]:
                out[k] = t[k] * f
    return out


def _mensualizar(s: dict[str, float], paso: int) -> dict[str, float]:
    """Serie trimestral o semestral -> mensual: cada dato vale para el último mes de su período (interpolando en el medio)."""
    pts = sorted((_mas(k, paso - 1), v) for k, v in s.items())
    out = {}
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        ms = _meses(a, b)
        for i, m in enumerate(ms):
            out[m] = va + (vb - va) * i / (len(ms) - 1)
    return out


def bajar() -> dict:
    import instrumentos as I
    S: dict[str, dict] = {}
    # inflación mensual (% m/m) con San Luis en los años intervenidos
    ipc = {}
    for a in range(1980, date.today().year + 1, 5):
        for d, v in I.serie_bcra(27, f"{a}-01-01", f"{a + 4}-12-31").items():
            ipc[d.isoformat()[:7]] = v
    sl = _dg("197.1_NIVEL_GENERAL_2014_0_13")
    ks = sorted(sl)
    for k0, k1 in zip(ks, ks[1:]):
        if "2007-01" <= k1 <= "2016-04":
            ipc[k1] = (sl[k1] / sl[k0] - 1) * 100
    S["ipc"] = ipc
    # actividad: índice mensual desestacionalizado empalmado; antes de 1993, PIB anual
    S["act"] = _empalmar(_dg("10.3_ISD_1993_M_31"), _dg("143.3_NO_PR_2004_A_31"))
    wb = json.loads(_get("https://api.worldbank.org/v2/country/AR/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=100"))[1]
    S["pib_anual"] = {x["date"]: x["value"] for x in wb if x["value"] is not None}
    # salarios nominales empalmados
    s1 = _dg("355.2_NOMINAL_AL_A__9")                     # 1989-1990 mensual (nominal)
    iso = _mensualizar(_dg("18.2_NG_1997_T_13"), 3)       # 1990-2015 trimestral
    priv = _dg("56.2_SPRMD_2012_M_29")                    # 2001-2016
    ind = _dg("149.1_TL_INDIIOS_OCTU_0_21")               # 2016-
    S["sal_nom"] = _empalmar(s1, iso, priv, ind)
    S["sal_real_85"] = _dg("355.1_REAL_BASE_986__14")     # 1985-1989 anual, salario real 1986=100
    # desempleo
    # anual hasta 2002 (promedio de las ondas de la EPH puntual) y trimestral desde 2003; en %
    anual = {k: v for k, v in _mensualizar(_dg("42.1_EPDT_0_A_30"), 12).items() if k < "2003-03"}
    S["des"] = {k: v * 100 for k, v in {**anual, **_mensualizar(_dg("42.3_EPH_PUNTUATAL_0_M_30"), 3)}.items()}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps({"actualizado": date.today().isoformat(), "series": S}, ensure_ascii=False), encoding="utf-8")
    for k, v in S.items():
        print(k, len(v), min(v), max(v))
    return S


def _nivel_precios(ipc: dict) -> dict[str, float]:
    p, out = 100.0, {}
    for k in sorted(ipc):
        p *= 1 + ipc[k] / 100
        out[k] = p
    return out


def medir(S: dict, fecha: str, inicio: str, hoy: bool = False) -> dict:
    """Las tres miradas de cada variable al momento de votar (con el último dato publicado)."""
    mes_e = fecha[:7]
    corte = {k: _mas(mes_e, -d) for k, d in DEMORA.items()}
    if hoy:                                            # "hoy": el último dato disponible de cada serie
        corte = {"ipc": max(S["ipc"]), "act": max(S["act"]), "sal": max(S["sal_nom"]), "des": max(S["des"])}
    ini = inicio[:7]
    P = _nivel_precios(S["ipc"])
    r = {"corte": corte}
    pct = lambda a, b: (a / b - 1) * 100
    # inflación
    c = corte["ipc"]
    if c in P and _mas(c, -12) in P:
        r["inf_12"] = pct(P[c], P[_mas(c, -12)])
        r["inf_mes"] = ((1 + S["ipc"][c] / 100) ** 12 - 1) * 100
        r["inf_3m"] = (math.prod(1 + S["ipc"][_mas(c, -i)] / 100 for i in range(3)) ** 4 - 1) * 100
        if ini in P:
            años = max(1, len(_meses(ini, c)) - 1) / 12
            r["inf_mandato"] = ((P[c] / P[ini]) ** (1 / años) - 1) * 100      # promedio anual desde que asumió
    # actividad
    c = corte["act"]
    A = S["act"]
    if c in A and _mas(c, -12) in A:
        r["act_12"] = pct(A[c], A[_mas(c, -12)])
        if ini in A:
            r["act_mandato"] = pct(A[c], A[ini])
    else:                                              # antes de 1993: PIB del último año completo publicado
        y = int(c[:4]) - (1 if int(c[5:7]) >= 4 else 2)
        if str(y) in S["pib_anual"]:
            r["act_12"] = S["pib_anual"][str(y)]
            r["act_anual"] = True
            ys = [str(a) for a in range(int(ini[:4]) + 1, y + 1)]
            if all(a in S["pib_anual"] for a in ys):
                r["act_mandato"] = (math.prod(1 + S["pib_anual"][a] / 100 for a in ys) - 1) * 100
    # salario real
    c = corte["sal"]
    W = S["sal_nom"]
    if c in W and _mas(c, -12) in W and c in P and _mas(c, -12) in P:
        r["sal_12"] = pct(W[c] / P[c], W[_mas(c, -12)] / P[_mas(c, -12)])
        if ini in W and ini in P and not ("1989-01" <= ini <= "1990-12"):   # en la hiperinflación el empalme no es confiable
            r["sal_mandato"] = pct(W[c] / P[c], W[ini] / P[ini])
    else:                                              # 1985-1989: salario real anual
        y = str(int(c[:4]) - 1)
        y0 = str(int(c[:4]) - 2)
        R = S["sal_real_85"]
        k = lambda a: next((kk for kk in R if kk.startswith(a)), None)
        if k(y) and k(y0):
            r["sal_12"] = pct(R[k(y)], R[k(y0)])
            r["sal_anual"] = True
    # desempleo
    c = corte["des"]
    D = S["des"]
    if c in D:
        r["des"] = D[c]
        if _mas(c, -12) in D:
            r["des_12"] = D[c] - D[_mas(c, -12)]
        if ini in D:
            r["des_mandato"] = D[c] - D[ini]
    return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()}


def calcular(S: dict | None = None) -> dict:
    if S is None:
        S = json.loads(DEST.read_text(encoding="utf-8"))["series"] if DEST.exists() else bajar()
    filas = []
    for f, tipo, gano, ini, gob, ganador, dudoso in ELECCIONES:
        filas.append({"fecha": f, "tipo": tipo, "gano": gano, "inicio": ini, "gobierno": gob, "ganador": ganador, "dudoso": dudoso, **medir(S, f, ini)})
    f, tipo, _, ini, gob, *_ = HOY
    hoy = {"fecha": f, "tipo": tipo, "gano": None, "inicio": ini, "gobierno": gob, **medir(S, f, ini, hoy=True)}
    return {"filas": filas, "hoy": hoy}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    if "--bajar" in sys.argv or not DEST.exists():
        bajar()
    R = calcular()
    cols = ["inf_12", "inf_3m", "act_12", "act_mandato", "sal_12", "sal_mandato", "des", "des_12", "des_mandato"]
    print(f"{'fecha':10s} {'tipo':5s} {'G':2s} " + " ".join(f"{c:>11s}" for c in cols))
    for r in R["filas"] + [R["hoy"]]:
        g = "?" if r["gano"] is None else ("SI" if r["gano"] else "no")
        print(f"{r['fecha']:10s} {r['tipo'][:5]:5s} {g:2s} " + " ".join(f"{r.get(c, ''):>11}" for c in cols))
