"""Semanal de renta fija y macro: datos de la semana -> informe escrito por IA -> verificación -> página y PDF.

Uso (lo corre correr_semanal.ps1 los viernes en la compu del usuario, con Claude Code y su suscripción):
    python semanal.py hechos            # arma datos/semanal/hechos_<fecha>.json
    (Claude escribe datos/semanal/informe_<fecha>.md siguiendo semanal_prompt.txt)
    python semanal.py verificar         # cada número del informe tiene que estar en los hechos
    python semanal.py pagina            # docs/semanal.html + docs/semanal/informe_<fecha>.html/.pdf

La IA no calcula nada: solo redacta con los números ya calculados acá (vienen formateados en los hechos).
Si un número del texto no aparece en los hechos, el informe no se publica.
"""
import datetime as dt
import html
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
SEM = DATOS / "semanal"
DOCS = RAIZ / "docs"
DOCS_SEM = DOCS / "semanal"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES_L = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"]

# ---------------------------------------------------------------- formato argentino

def fnum(x: float, dec: int = 2) -> str:
    s = f"{abs(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if x < 0 else "") + s


def fsig(x: float, dec: int = 2, suf: str = "") -> str:
    """Con signo explícito: +1,23% / −0,40 pp."""
    if round(x, dec) == 0:
        return fnum(0, dec) + suf
    return ("+" if x > 0 else "−") + fnum(abs(x), dec) + suf


def ffecha(d: str | dt.date, anio: bool = False) -> str:
    d = pd.Timestamp(d)
    return f"{d.day}/{d.month}" + (f"/{d.year}" if anio else "")


def fmes(d: str) -> str:
    d = pd.Timestamp(d)
    return f"{MESES[d.month - 1]}-{str(d.year)[2:]}"


# ---------------------------------------------------------------- series

def _serie_vars(col: str) -> pd.Series:
    v = pd.read_csv(DATOS / "variables_historial.csv", parse_dates=["fecha"]).set_index("fecha")
    return v[col].dropna()


YAHOO = {"ust10": "^TNX", "dxy": "DX-Y.NYB", "soja": "ZS=F", "brent": "BZ=F"}


def _serie_yahoo(clave: str) -> pd.Series | None:
    """Datos de afuera DIARIOS (series_extra los tiene semanales), para comparar la misma fecha que el resto.
    Se guardan en datos/semanal/mundo_diario.json; si Yahoo no responde se usa lo guardado."""
    import urllib.parse
    import urllib.request
    cache = SEM / "mundo_diario.json"
    guardado = json.load(open(cache, encoding="utf-8")) if cache.exists() else {}
    try:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(YAHOO[clave])}?range=2y&interval=1d"
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            res = json.loads(r.read())["chart"]["result"][0]
        pts = {dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat(): c
               for ts, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c is not None}
        guardado[clave] = pts
        SEM.mkdir(parents=True, exist_ok=True)
        json.dump(guardado, open(cache, "w", encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    if clave not in guardado:
        return None
    return pd.Series({pd.Timestamp(k): float(v) for k, v in guardado[clave].items()}).sort_index()


def _serie_extra(clave: str) -> pd.Series:
    d = json.load(open(DATOS / "series_extra.json", encoding="utf-8"))[clave]
    s = pd.Series({pd.Timestamp(f): float(x) for f, x in d}).sort_index()
    return s.dropna()


# (id, nombre, grupo, origen, clave, unidad, decimales, tipo de cambio, ¿mensual?, nota)
VARIABLES = [
    ("a3500", "Dólar oficial (A3500)", "Dólar", "vars", "a3500", "$", 2, "pct", False, "Mayorista, BCRA"),
    ("mep", "Dólar MEP", "Dólar", "vars", "mep", "$", 2, "pct", False, "AL30 / AL30D"),
    ("ccl", "Dólar contado con liqui", "Dólar", "vars", "ccl", "$", 2, "pct", False, "AL30 / AL30C"),
    ("brecha", "Brecha CCL vs. oficial", "Dólar", "vars", "brecha", "%", 1, "pp", False, "CCL / A3500 − 1"),
    ("embi", "Riesgo país (EMBI)", "Bonos y riesgo", "vars", "embi", "pb", 0, "pb_abs", False, "JP Morgan"),
    ("reservas", "Reservas brutas del BCRA", "Bonos y riesgo", "extra", "reservas", "US$ M", 0, "abs", False, "BCRA"),
    ("caucion", "Caución a 1 día (TNA)", "Tasas en pesos", "vars", "caucion", "%", 2, "pb", False, "BYMA"),
    ("tamar", "TAMAR bancos privados (TNA)", "Tasas en pesos", "extra", "tamar", "%", 2, "pb", False, "BCRA"),
    ("badlar", "BADLAR bancos privados (TNA)", "Tasas en pesos", "extra", "badlar", "%", 2, "pb", False, "BCRA"),
    ("inf_mes", "Inflación del último mes (INDEC)", "Inflación", "extra", "inf_mes", "%", 1, "pp", True, "IPC nacional"),
    ("inf_esp12", "Inflación esperada 12 meses (REM)", "Inflación", "extra", "inf_esp12", "%", 1, "pp", True, "Relevamiento del BCRA"),
    ("ust10", "Tesoro de EE.UU. a 10 años", "Mundo", "extra", "ust10", "%", 2, "pb", False, "Rendimiento"),
    ("dxy", "Índice dólar (DXY)", "Mundo", "extra", "dxy", "", 1, "pct", False, "Índice"),
    ("soja", "Soja (Chicago)", "Mundo", "extra", "soja", "US$/tn", 0, "pct", False, "Contrato cercano"),
    ("brent", "Petróleo Brent", "Mundo", "extra", "brent", "US$/barril", 1, "pct", False, "Contrato cercano"),
]


def serie(var) -> pd.Series:
    _, _, _, origen, clave, *_ = var
    s = _serie_vars(clave) if origen == "vars" else ((clave in YAHOO and _serie_yahoo(clave)) if clave in YAHOO else None)
    if s is None or s is False or len(s) == 0:
        s = _serie_extra(clave)
    if clave == "soja":                      # US¢/bushel -> US$/tonelada
        s = s * 0.367437
    return s


def valor_en(s: pd.Series, fecha: pd.Timestamp):
    s = s[s.index <= fecha]
    return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, None)


def fecha_base() -> pd.Timestamp:
    """Último día con precios de la curva (rueda cerrada)."""
    h = pd.read_csv(DATOS / "historial.csv")
    return pd.Timestamp(h.fecha_precio.max())


# ---------------------------------------------------------------- hechos

def _cambio(tipo: str, v: float, v0: float, dec: int, unidad: str) -> dict:
    if tipo == "pct":
        c = (v / v0 - 1) * 100
        return {"cambio": round(c, 2), "cambio_txt": fsig(c, 1, "%")}
    if tipo == "pp":
        c = v - v0
        return {"cambio": round(c, 2), "cambio_txt": fsig(c, dec, " pp")}
    if tipo == "pb":                        # tasas en %: cambio en puntos básicos
        c = (v - v0) * 100
        return {"cambio": round(c), "cambio_txt": fsig(c, 0, " pb")}
    if tipo == "pb_abs":                    # ya está en pb (EMBI)
        c = v - v0
        return {"cambio": round(c), "cambio_txt": fsig(c, 0, " pb"),
                "cambio_pct": round((v / v0 - 1) * 100, 1), "cambio_pct_txt": fsig((v / v0 - 1) * 100, 1, "%")}
    c = v - v0                              # absoluto (reservas, en US$ M)
    return {"cambio": round(c), "cambio_txt": ("+" if c > 0 else "−") + "US$ " + fnum(abs(c), 0) + " M"}


def _txt_valor(v: float, unidad: str, dec: int) -> str:
    if unidad == "$":
        return "$ " + fnum(v, dec)
    if unidad == "%":
        return fnum(v, dec) + "%"
    if unidad == "pb":
        return fnum(v, 0) + " pb"
    if unidad == "US$ M":
        return "US$ " + fnum(v, dec) + " M"
    if unidad.startswith("US$/"):
        return "US$ " + fnum(v, dec) + unidad[3:]
    return fnum(v, dec)


def hechos_variables(f: pd.Timestamp) -> list[dict]:
    out = []
    for var in VARIABLES:
        vid, nombre, grupo, _, _, unidad, dec, tipo, mensual, nota = var
        s = serie(var)
        fe, v = valor_en(s, f)
        if v is None:
            continue
        if mensual:
            prev = s[s.index < fe]
            fe0, v0 = (prev.index[-1], float(prev.iloc[-1])) if len(prev) else (None, None)
            ref = f"{MESES_L[fe.month - 1]} vs. {MESES_L[fe0.month - 1]}" if fe0 is not None else ""
        else:
            # el dato más cercano a exactamente una semana antes (si empata, el más viejo)
            cand = s[(s.index <= fe - pd.Timedelta(days=7 - TOLERANCIA_DIAS)) & (s.index >= fe - pd.Timedelta(days=7 + TOLERANCIA_DIAS))]
            if len(cand):
                fe0 = min(cand.index, key=lambda d: (abs((fe - d).days - 7), d))
                v0 = float(cand[fe0])
            else:
                fe0, v0 = None, None
            # misma ventana para todas: si el dato de hace una semana es demasiado viejo, no se compara
            tol = TOLERANCIA_DIAS
            if fe0 is not None and (fe - fe0).days > 7 + tol:   # sin dato cercano a una semana antes: no se compara
                fe0, v0 = None, None
            ref = f"{ffecha(fe)} vs. {ffecha(fe0)}" if fe0 is not None else ""
        d = {"id": vid, "nombre": nombre, "grupo": grupo, "unidad": unidad, "nota": nota,
             "fecha": fe.date().isoformat(), "valor": round(v, 4), "valor_txt": _txt_valor(v, unidad, dec),
             "comparacion": ref, "mensual": mensual}
        if v0 is not None:
            d.update({"valor_anterior": round(v0, 4), "valor_anterior_txt": _txt_valor(v0, unidad, dec)})
            d.update(_cambio(tipo, v, v0, dec, unidad))
        hist = s[s.index > f - pd.Timedelta(days=400 if mensual else 120)]
        hist = hist[hist.index <= f]
        d["serie"] = [[i.date().isoformat(), round(float(x), 4)] for i, x in hist.items()]
        # año (para contexto): máximo y mínimo de 12 meses
        s12 = s[(s.index > f - pd.Timedelta(days=365)) & (s.index <= f)]
        if len(s12) > 3:
            d["max_12m_txt"], d["min_12m_txt"] = _txt_valor(s12.max(), unidad, dec), _txt_valor(s12.min(), unidad, dec)
            d["max_12m_fecha"], d["min_12m_fecha"] = ffecha(s12.idxmax(), True), ffecha(s12.idxmin(), True)
            d["es_max_12m"] = bool(s12.idxmax() == fe)
            d["es_min_12m"] = bool(s12.idxmin() == fe)
        # pico y piso de la semana (entre la fecha de comparación y hoy), con su fecha
        if not mensual and v0 is not None:
            sw = s[(s.index > fe0) & (s.index <= fe)]          # los días de la semana, sin el de comparación
            if len(sw) > 2:
                d["max_sem_txt"], d["max_sem_fecha"] = _txt_valor(sw.max(), unidad, dec), ffecha(sw.idxmax())
                d["min_sem_txt"], d["min_sem_fecha"] = _txt_valor(sw.min(), unidad, dec), ffecha(sw.idxmin())
        out.append(d)
    return out


TOLERANCIA_DIAS = 4   # si no hay dato exactamente una semana antes (feriado), se acepta hasta 4 días antes


def _fecha_semana_antes(fechas: list[str], f: pd.Timestamp, tol: int = TOLERANCIA_DIAS) -> str | None:
    """Misma fecha de la semana anterior (viernes contra viernes). Si ese día no hubo rueda, el último dato
    hasta `tol` días antes. Si no hay, None: mejor no comparar que comparar contra otra ventana."""
    obj = f - pd.Timedelta(days=7)
    ant = [x for x in fechas if obj - pd.Timedelta(days=tol) <= pd.Timestamp(x) <= obj]
    return max(ant) if ant else None


NOMBRE_CURVA = {"pesos_fija": "Tasa fija (LECAP/BONCAP)", "cer": "CER (ajustan por inflación)",
                "dolar_linked": "Dólar linked"}


def hechos_curvas_pesos(f: pd.Timestamp) -> dict:
    h = pd.read_csv(DATOS / "historial.csv")
    h = h[h.curva.isin(NOMBRE_CURVA)]
    hoy = f.date().isoformat()
    f0 = _fecha_semana_antes(sorted(h.fecha_precio.unique()), f)
    out = {"fecha": hoy, "fecha_anterior": f0, "comparacion": f"{ffecha(hoy)} vs. {ffecha(f0)}" if f0 else "", "curvas": []}
    for c, nombre in NOMBRE_CURVA.items():
        a = h[(h.curva == c) & (h.fecha_precio == hoy)].sort_values("md")
        b = h[(h.curva == c) & (h.fecha_precio == f0)].set_index("ticker")
        pts = []
        for _, r in a.iterrows():
            p = {"ticker": r.ticker, "md": round(r.md, 3), "tir": round(r.tir, 2), "tir_txt": fnum(r.tir, 2) + "%"}
            if c == "pesos_fija":
                tem = ((1 + r.tir / 100) ** (1 / 12) - 1) * 100
                p.update({"tem": round(tem, 2), "tem_txt": fnum(tem, 2) + "%"})
            if r.ticker in b.index:
                d = (r.tir - b.loc[r.ticker, "tir"]) * 100
                p.update({"cambio_pb": round(d), "cambio_txt": fsig(d, 0, " pb"), "tir_anterior": round(b.loc[r.ticker, "tir"], 2)})
            pts.append(p)
        cambios = [p["cambio_pb"] for p in pts if "cambio_pb" in p]
        res = {"id": c, "nombre": nombre, "puntos": pts}
        if cambios:
            med = float(pd.Series(cambios).median())
            res.update({"cambio_mediano_pb": round(med), "cambio_mediano_txt": fsig(med, 0, " pb")})
            corto = [p["cambio_pb"] for p in pts if "cambio_pb" in p and p["md"] < 0.5]
            largo = [p["cambio_pb"] for p in pts if "cambio_pb" in p and p["md"] >= 0.5]
            if corto:
                m = float(pd.Series(corto).median()); res.update({"cambio_corto_pb": round(m), "cambio_corto_txt": fsig(m, 0, " pb")})
            if len(largo) >= MIN_BONOS_TRAMO:
                m = float(pd.Series(largo).median()); res.update({"cambio_largo_pb": round(m), "cambio_largo_txt": fsig(m, 0, " pb")})
            elif largo:   # uno o dos bonos no son un "tramo": se nombran
                lp = [p for p in pts if "cambio_pb" in p and p["md"] >= 0.5]
                res["largo_pocos_txt"] = " y ".join(f"{p['ticker']} {p['cambio_txt']}" for p in lp)
        out["curvas"].append(res)
    return out


def hechos_curva_usd(f: pd.Timestamp) -> dict:
    d = pd.read_csv(DATOS / "dolares_historial.csv")
    fechas = sorted(d.fecha.unique())
    hoy = max([x for x in fechas if x <= f.date().isoformat()])
    f0 = _fecha_semana_antes(fechas, pd.Timestamp(hoy))
    a = d[d.fecha == hoy]
    b = d[d.fecha == f0].set_index("ticker") if f0 else pd.DataFrame()
    pts = []
    for _, r in a.sort_values("md").iterrows():
        p = {"ticker": r.ticker, "grupo": r.grupo, "md": round(r.md, 3), "tir": round(r.tir, 2),
             "tir_txt": fnum(r.tir, 2) + "%", "precio": round(r.precio, 2), "precio_txt": "US$ " + fnum(r.precio, 2)}
        if f0 and r.ticker in b.index:
            p.update({"cambio_pb": round((r.tir - b.loc[r.ticker, "tir"]) * 100),
                      "cambio_txt": fsig((r.tir - b.loc[r.ticker, "tir"]) * 100, 0, " pb"),
                      "precio_cambio_pct": round((r.precio / b.loc[r.ticker, "precio"] - 1) * 100, 2),
                      "precio_cambio_txt": fsig((r.precio / b.loc[r.ticker, "precio"] - 1) * 100, 1, "%")})
        pts.append(p)
    grupos = {}
    for g in a.grupo.unique():
        c = [p["cambio_pb"] for p in pts if p["grupo"] == g and "cambio_pb" in p]
        ts = [p["tir"] for p in pts if p["grupo"] == g]
        grupos[g] = {"tir_promedio_txt": fnum(sum(ts) / len(ts), 1) + "%",
                     **({"cambio_mediano_txt": fsig(float(pd.Series(c).median()), 0, " pb"),
                         "cambio_mediano_pb": round(float(pd.Series(c).median()))} if c else {})}
    # historia: TIR mediana de cada grupo en los últimos 12 meses (GD y AL tienen historia reconstruida)
    for g in grupos:
        dg = d[(d.grupo == g) & (d.fecha <= hoy) & (d.fecha > (pd.Timestamp(hoy) - pd.Timedelta(days=365)).date().isoformat())]
        med = dg.groupby("fecha").tir.median()
        if len(med) > 60:
            grupos[g].update({"tir_mediana_txt": fnum(med.iloc[-1], 1) + "%",
                              "max_12m_txt": fnum(med.max(), 1) + "%", "max_12m_fecha": ffecha(med.idxmax(), True),
                              "min_12m_txt": fnum(med.min(), 1) + "%", "min_12m_fecha": ffecha(med.idxmin(), True),
                              "serie": [[k, round(float(v), 2)] for k, v in med.items()]})
    return {"fecha": hoy, "fecha_anterior": f0, "comparacion": f"{ffecha(hoy)} vs. {ffecha(f0)}" if f0 else "",
            "puntos": pts, "grupos": grupos,
            "nota": "TIR efectiva anual a precio cable (D × AL30C/AL30D); para pasarla a semestral, como Bloomberg: 2 × (√(1 + TIR) − 1). " +
                    ("" if f0 else "Todavía no hay una semana de historia para comparar.")}


def hechos_inflacion(f: pd.Timestamp) -> dict:
    b = pd.read_csv(DATOS / "inflacion_bloques_historial.csv")
    fechas = sorted(b.fecha_precio.unique())
    hoy = max([x for x in fechas if x <= f.date().isoformat()])
    f0 = _fecha_semana_antes(fechas, pd.Timestamp(hoy))
    a = b[b.fecha_precio == hoy]
    ant = b[b.fecha_precio == f0] if f0 else pd.DataFrame()
    filas = []
    for _, r in a.sort_values("desde").iterrows():
        meses = json.loads(r.meses)
        mes_ppal = max(meses, key=lambda m: m[1])[0]
        mp = pd.Timestamp(mes_ppal + "-01")
        p = {"desde": r.desde, "hasta": r.hasta, "periodo_txt": f"{ffecha(r.desde)} al {ffecha(r.hasta)}",
             "mes_principal": fmes(mes_ppal + "-01"),
             # los bonos CER ajustan con la inflación de unos dos meses antes: la ventana mide la de ESTE mes
             "mes_inflacion_txt": f"{MESES_L[mp.month - 1]} de {mp.year}", "mes_inflacion_corto": MESES_L[mp.month - 1],
             "mercado": round(r.mercado, 2), "mercado_txt": fnum(r.mercado, 1) + "%",
             "rem": round(r.rem, 2), "rem_txt": fnum(r.rem, 1) + "%",
             "diferencia_pp": round(r.mercado - r.rem, 2), "diferencia_txt": fsig(r.mercado - r.rem, 1, " pp"),
             "banda_txt": f"{fnum(r.banda_min, 1)}% a {fnum(r.banda_max, 1)}%"}
        if len(ant):
            # cambio en la semana: el mismo MES de inflación (las fechas de la ventana se corren de una semana a otra)
            m = ant[ant.meses.apply(lambda x: max(json.loads(x), key=lambda q: q[1])[0]) == mes_ppal]
            if len(m):
                c = r.mercado - float(m.mercado.iloc[0])
                p.update({"cambio_pp": round(c, 2), "cambio_txt": fsig(c, 2, " pp")})   # 2 decimales: los cambios son chicos
        filas.append(p)
    # inflación acumulada que descuenta el mercado en el horizonte cubierto
    return {"fecha": hoy, "fecha_anterior": f0, "comparacion": f"{ffecha(hoy)} vs. {ffecha(f0)}" if f0 else "", "rem_edicion": a.rem_edicion.iloc[0] if len(a) else None, "meses": filas,
            "nota": "Inflación mensual que descuenta el mercado al comparar bonos a tasa fija contra bonos CER (breakeven), "
                    "contra la mediana del REM del BCRA. La banda es el rango según qué par de bonos se use."}


def hechos_dolar(f: pd.Timestamp) -> dict:
    e = pd.read_csv(DATOS / "expectativas_historial.csv")
    fechas = sorted(e.fecha_precio.unique())
    hoy = max([x for x in fechas if x <= f.date().isoformat()])
    f0 = _fecha_semana_antes(fechas, pd.Timestamp(hoy))
    a = e[(e.fecha_precio == hoy) & e.tc_mercado.notna()]
    ant = e[(e.fecha_precio == f0) & e.tc_mercado.notna()].set_index("ticker") if f0 else pd.DataFrame()
    filas = []
    a3500 = float(a.a3500_hoy.iloc[0]) if len(a) else None
    for _, r in a.sort_values("vto").iterrows():
        dev = (r.tc_mercado / r.a3500_hoy - 1) * 100
        p = {"ticker": r.ticker, "vto": r.vto, "vto_txt": ffecha(r.vto, True), "mes": fmes(r.vto),
             "tc_mercado": round(r.tc_mercado, 2), "tc_mercado_txt": "$ " + fnum(r.tc_mercado, 0),
             "tc_rem": round(r.tc_rem, 2), "tc_rem_txt": "$ " + fnum(r.tc_rem, 0),
             "devaluacion_pct": round(dev, 1), "devaluacion_txt": fnum(dev, 1) + "%",
             "diferencia_rem_pct": round((r.tc_mercado / r.tc_rem - 1) * 100, 1),
             "diferencia_rem_txt": fsig((r.tc_mercado / r.tc_rem - 1) * 100, 1, "%")}
        if len(ant) and r.ticker in ant.index:
            c = (r.tc_mercado / ant.loc[r.ticker, "tc_mercado"] - 1) * 100
            p.update({"cambio_pct": round(c, 2), "cambio_txt": fsig(c, 1, "%"),
                      "tc_anterior_txt": "$ " + fnum(ant.loc[r.ticker, "tc_mercado"], 0)})
        filas.append(p)
    return {"fecha": hoy, "fecha_anterior": f0, "comparacion": f"{ffecha(hoy)} vs. {ffecha(f0)}" if f0 else "", "a3500": a3500, "a3500_txt": "$ " + fnum(a3500, 2) if a3500 else None,
            "vencimientos": filas,
            "nota": "Dólar oficial (A3500) que descuenta el mercado al comparar LECAP/BONCAP contra dólar linked del mismo plazo, "
                    "contra el que surge del REM."}


def controlar(h: dict, f: pd.Timestamp) -> list[dict]:
    """Controles de calidad ANTES de que la IA vea los datos. Lo dudoso se saca de los hechos."""
    import semanal_controles as C
    ctr, fuera_var = [], set()
    for var in VARIABLES:
        vid, nombre = var[0], var[1]
        r = C.controlar_variable(vid, nombre, serie(var), f)
        ctr += r
        if any(x["estado"] != "ok" for x in r):
            fuera_var.add(vid)
    vals = {v["id"]: v["valor"] for v in h["variables"]}
    for vid in C.SEGUNDA_FUENTE:
        v = next((x for x in h["variables"] if x["id"] == vid), None)
        if v:
            r = C.segunda_fuente(vid, v["nombre"], v["valor"], v["fecha"])
            ctr.append(r)
            if r["estado"] != "ok" and "argentinadatos" in r["detalle"] and "no se pudo" not in r["detalle"]:
                fuera_var.add(vid)
    vh = pd.read_csv(DATOS / "variables_historial.csv", parse_dates=["fecha"]).set_index("fecha")
    sp = vh["spread_propio"].dropna()
    r = C.coherencia(vals, {"spread_propio": float(sp.iloc[-1]) if len(sp) else None})
    ctr += r
    if any(x["estado"] != "ok" and x["que"].startswith("Brecha") for x in r):
        fuera_var.add("brecha")
    # curvas
    for c in h["curvas_pesos"]["curvas"]:
        r, malos, grandes = C.controlar_curva(c["nombre"], c["id"], c["puntos"])
        ctr += r
        c["puntos"] = [p for p in c["puntos"] if p["ticker"] not in malos]
        for p in c["puntos"]:
            if p["ticker"] in grandes:
                for k in ("cambio_pb", "cambio_txt", "tir_anterior"):
                    p.pop(k, None)
        c["excluidos"] = sorted(malos)
    cu = h["curva_usd"]
    malos, grandes = set(), set()
    for g in sorted({p["grupo"] for p in cu["puntos"]}):        # cada grupo contra sus propios vecinos
        r, m, gr = C.controlar_curva(f"Bonos en dólares {g}", "usd", [p for p in cu["puntos"] if p["grupo"] == g])
        ctr += [x for x in r if x["estado"] != "falla"]           # un grupo chico (BOPREAL) no frena el informe
        malos |= m; grandes |= gr
    cu["puntos"] = [p for p in cu["puntos"] if p["ticker"] not in malos]
    for p in cu["puntos"]:
        if p["ticker"] in grandes:
            for k in ("cambio_pb", "cambio_txt", "precio_cambio_pct", "precio_cambio_txt"):
                p.pop(k, None)
    r, malos = C.controlar_dolar(h["dolar_descontado"]["vencimientos"])
    ctr += r
    h["dolar_descontado"]["vencimientos"] = [x for x in h["dolar_descontado"]["vencimientos"] if x["vto"] not in malos and x["ticker"] not in malos]
    r, malos = C.controlar_inflacion(h["inflacion_descontada"]["meses"])
    ctr += r
    h["inflacion_descontada"]["meses"] = [x for x in h["inflacion_descontada"]["meses"] if x["desde"] not in malos]
    for v in h["variables"]:
        if v["id"] in fuera_var:
            v["en_revision"] = True
    h["variables_en_revision"] = [v["nombre"] for v in h["variables"] if v.get("en_revision")]
    return ctr


def armar_hechos(f: pd.Timestamp | None = None) -> Path:
    import semanal_fichas as FI
    f = f or fecha_base()
    h = {"fecha": f.date().isoformat(), "fecha_txt": f"{f.day} de {MESES_L[f.month - 1]} de {f.year}",
         "semana_txt": f"semana al {f.day} de {MESES_L[f.month - 1]}",
         "variables": hechos_variables(f), "curvas_pesos": hechos_curvas_pesos(f), "curva_usd": hechos_curva_usd(f),
         "inflacion_descontada": hechos_inflacion(f), "dolar_descontado": hechos_dolar(f)}
    h["controles"] = controlar(h, f)
    SEM.mkdir(parents=True, exist_ok=True)
    p = SEM / f"hechos_{h['fecha']}.json"
    json.dump(h, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # la IA solo ve las fichas de los datos que pasaron los controles
    sin_revision = dict(h, variables=[v for v in h["variables"] if not v.get("en_revision")])
    (SEM / f"fichas_{h['fecha']}.txt").write_text(FI.lista_para_ia(FI.fichas(sin_revision)), encoding="utf-8")
    n = {e: sum(1 for c in h["controles"] if c["estado"] == e) for e in ("ok", "aviso", "falla")}
    print("hechos:", p, "| controles:", n)
    for c in h["controles"]:
        if c["estado"] != "ok":
            print(f"  [{c['estado']}] {c['grupo']} · {c['que']}: {c['detalle']}")
    if n["falla"]:
        print("FALLA un control crítico: no se arma el informe.")
        sys.exit(3)
    return p


# ---------------------------------------------------------------- verificación

def verificar(fecha: str | None = None) -> dict:
    import semanal_fichas as FI
    fecha = fecha or fecha_base().date().isoformat()
    h = json.load(open(SEM / f"hechos_{fecha}.json", encoding="utf-8"))
    sin_revision = dict(h, variables=[v for v in h["variables"] if not v.get("en_revision")])
    F = FI.fichas(sin_revision)
    texto = (SEM / f"informe_{fecha}.md").read_text(encoding="utf-8")
    r = FI.verificar_texto(texto, F)
    res = {"fecha": fecha, "total": r["referencias"], "verificados": r["referencias"] - sum(1 for x in r["fallas"] if x["tipo"] != "número escrito a mano"),
           "fallas": r["fallas"], "ok": r["ok"],
           "controles_ok": sum(1 for c in h["controles"] if c["estado"] == "ok"), "controles_total": len(h["controles"])}
    json.dump(res, open(SEM / f"verificacion_{fecha}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"verificación {fecha}: {r['referencias']} datos citados,", "OK" if r["ok"] else f"{len(r['fallas'])} FALLAS")
    for x in r["fallas"]:
        print("  ✗", x["tipo"], "·", x["detalle"], "→", x["oracion"][:140])
    return res


# ---------------------------------------------------------------- gráficos SVG (sin librerías)

PAL = {"tinta": "#14213d", "suave": "#5c6b80", "linea": "#e3e8ef", "azul": "#1d4ed8", "verde": "#0f9d76",
       "rojo": "#d1435b", "naranja": "#e07b12", "violeta": "#7c3aed", "gris": "#9aa5b4", "fondo": "#f6f8fb"}


def _escala(v0, v1, p0, p1):
    if v1 == v0:
        v1 = v0 + 1
    return lambda v: p0 + (v - v0) / (v1 - v0) * (p1 - p0)


def _ticks(a, b, n=5):
    if b <= a:
        b = a + 1
    paso = (b - a) / n
    mag = 10 ** math.floor(math.log10(paso))
    paso = min([1, 2, 2.5, 5, 10], key=lambda k: abs(k * mag - paso)) * mag
    t = math.ceil(a / paso) * paso
    out = []
    while t <= b + 1e-9:
        out.append(round(t, 10))
        t += paso
    return out


def sparkline(serie: list, color: str, w=150, h=40) -> str:
    ys = [y for _, y in serie]
    if len(ys) < 2:
        return ""
    sx, sy = _escala(0, len(ys) - 1, 2, w - 2), _escala(min(ys), max(ys), h - 4, 4)
    pts = " ".join(f"{sx(i):.1f},{sy(y):.1f}" for i, y in enumerate(ys))
    area = f"2,{h} " + pts + f" {w - 2},{h}"
    return (f'<svg viewBox="0 0 {w} {h}" class="spark" preserveAspectRatio="none">'
            f'<polygon points="{area}" fill="{color}" opacity=".08"/>'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<circle cx="{sx(len(ys) - 1):.1f}" cy="{sy(ys[-1]):.1f}" r="2.4" fill="{color}"/></svg>')


def grafico(series: list[dict], titulo_x: str, titulo_y: str, w=640, h=330, fmt_x=None, fmt_y=None,
            x_min=None, y_min=None, barras=False) -> str:
    """series: [{nombre, color, puntos:[(x,y,etiqueta)], tipo:'linea'|'puntos'|'hueco'|'barra'}]."""
    fmt_x = fmt_x or (lambda v: fnum(v, 1))
    fmt_y = fmt_y or (lambda v: fnum(v, 0))
    xs = [p[0] for s in series for p in s["puntos"]]
    ys = [p[1] for s in series for p in s["puntos"]]
    if not xs:
        return ""
    x0, x1 = (x_min if x_min is not None else min(xs)), max(xs)
    y0, y1 = (y_min if y_min is not None else min(ys)), max(ys)
    pad = (y1 - y0) * 0.12 or 1
    y0, y1 = y0 - (pad if y_min is None else 0), y1 + pad
    px = (x1 - x0) * 0.04 or 0.5
    x0, x1 = x0 - (px if x_min is None else 0), x1 + px
    L, R, T, B = 56, 16, 14, 44
    sx, sy = _escala(x0, x1, L, w - R), _escala(y0, y1, h - B, T)
    o = [f'<svg viewBox="0 0 {w} {h}" class="graf" role="img">']
    for t in _ticks(y0, y1):
        o.append(f'<line x1="{L}" x2="{w - R}" y1="{sy(t):.1f}" y2="{sy(t):.1f}" stroke="{PAL["linea"]}"/>'
                 f'<text x="{L - 8}" y="{sy(t) + 4:.1f}" text-anchor="end" class="eje">{fmt_y(t)}</text>')
    if not barras:
        for t in _ticks(x0, x1, 6):
            o.append(f'<text x="{sx(t):.1f}" y="{h - B + 18}" text-anchor="middle" class="eje">{fmt_x(t)}</text>')
    o.append(f'<text x="{(L + w - R) / 2}" y="{h - 6}" text-anchor="middle" class="eje-t">{titulo_x}</text>')
    o.append(f'<text x="14" y="{(T + h - B) / 2}" text-anchor="middle" class="eje-t" '
             f'transform="rotate(-90 14 {(T + h - B) / 2})">{titulo_y}</text>')
    nb = sum(1 for s in series if s.get("tipo") == "barra")
    ib = 0
    for s in series:
        c, tipo = s["color"], s.get("tipo", "linea")
        pts = sorted(s["puntos"])
        if tipo == "barra":
            ancho = (sx(x0 + 1) - sx(x0)) * 0.7 / max(nb, 1)
            for x, y, et in pts:
                xx = sx(x) - ancho * nb / 2 + ancho * ib
                o.append(f'<rect x="{xx:.1f}" y="{min(sy(y), sy(0)):.1f}" width="{ancho:.1f}" '
                         f'height="{abs(sy(0) - sy(y)):.1f}" rx="3" fill="{c}"><title>{html.escape(et)}</title></rect>')
            ib += 1
            continue
        if tipo in ("linea", "linea_punteada") and len(pts) > 1:
            d = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y, _ in pts)
            dash = ' stroke-dasharray="5 4"' if tipo == "linea_punteada" else ""
            o.append(f'<polyline points="{d}" fill="none" stroke="{c}" stroke-width="2.2"{dash} stroke-linejoin="round"/>')
        for x, y, et in pts:
            if tipo == "hueco":
                o.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="4" fill="#fff" stroke="{c}" stroke-width="1.5" opacity=".75">'
                         f'<title>{html.escape(et)}</title></circle>')
            else:
                r = 4.6 if tipo == "puntos" else 3.2
                o.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="{r}" fill="{c}"><title>{html.escape(et)}</title></circle>')
            if s.get("rotulos"):
                o.append(f'<text x="{sx(x):.1f}" y="{sy(y) - 8:.1f}" text-anchor="middle" class="rot">{html.escape(et.split(":")[0])}</text>')
    if barras:
        etiquetas = series[0].get("etiquetas_x", {})
        for x, t in etiquetas.items():
            o.append(f'<text x="{sx(x):.1f}" y="{h - B + 18}" text-anchor="middle" class="eje">{t}</text>')
    o.append("</svg>")
    ley = "".join(f'<span><i style="background:{s["color"]}{";border-radius:50%" if s.get("tipo") in ("puntos", "hueco") else ""}'
                  f'{";background:#fff;border:1.5px solid " + s["color"] if s.get("tipo") == "hueco" else ""}"></i>{s["nombre"]}</span>'
                  for s in {s["nombre"]: s for s in series if s.get("nombre")}.values())
    return f'<div class="leyenda">{ley}</div>' + "".join(o)


UMBRAL_CUPON = 4.0  # % de diferencia entre el retorno en precio y lo que explica la tasa
CORTO_TIPO = {"Tasa fija (LECAP/BONCAP)": "Tasa fija", "CER (ajustan por inflación)": "CER", "AL/AE (ley arg.)": "AL/AE (ley arg.)",
              "AO/AN (ley arg.)": "AO/AN (ley arg.)", "BOPREAL (BCRA)": "BOPREAL"}


MIN_OPS_SEMANAL = 10    # igual que la página diaria (actualizar.MIN_OPERACIONES)


def _liquidez(r: dict) -> str | None:
    """'' si el bono tuvo liquidez ese día, el motivo si no, None si no hay dato (cierres anteriores al 04/12/2026)."""
    ops, mot = r.get("ops"), r.get("motivo")   # el spread ya viene juzgado en "motivo" (puntas durante la rueda)
    if isinstance(mot, str) and mot.startswith("Poca liquidez"):
        return mot
    if ops is None or (isinstance(ops, float) and math.isnan(ops)):
        return None
    if ops < MIN_OPS_SEMANAL:
        return f"poca liquidez: {int(ops)} operaciones el {r.get('fecha_precio') or r.get('fecha')}"
    return ""


MIN_BONOS_TRAMO = 3   # menos bonos que esto no son un tramo de la curva


def retornos_tipos(h: dict) -> list[dict]:
    """Retorno en precio de cada bono en la semana, agrupado por tipo, en su moneda y en dólares (CCL).
    Controles: precio repetido (no operó) y precio que no coincide con el movimiento de la tasa
    (pago de cupón/amortización o dato raro) quedan fuera, con el motivo."""
    v = {x["id"]: x for x in h["variables"]}
    ccl = v.get("ccl", {}).get("cambio")
    cp, cu = h["curvas_pesos"], h["curva_usd"]

    def armar(tipo, moneda, a, b):
        t = {"tipo": tipo, "moneda": moneda, "bonos": [], "excluidos": [], "total": len(a), "sin_liquidez": 0}
        for tk, r1 in a.items():
            if tk not in b:
                continue
            r0 = b[tk]
            ret = (r1["precio"] / r0["precio"] - 1) * 100
            efecto = -r0["md"] * (r1["tir"] - r0["tir"])
            liq = [_liquidez(r) for r in (r0, r1)]
            if all(x is None for x in liq):
                t["sin_liquidez"] += 1
            poca = next((x for x in liq if x), None)
            if r1["precio"] == r0["precio"]:
                t["excluidos"].append((tk, "precio repetido: no operó en una de las dos fechas"))
            elif poca:
                t["excluidos"].append((tk, poca))
            elif abs(ret - efecto) > UMBRAL_CUPON:
                t["excluidos"].append((tk, f"el precio cambió {fsig(ret, 1, '%')} pero la tasa explica {fsig(efecto, 1, '%')}: "
                                           "posible pago de cupón o amortización"))
            else:
                usd = ret if moneda == "US$" or ccl is None else ((1 + ret / 100) / (1 + ccl / 100) - 1) * 100
                t["bonos"].append((tk, round(ret, 2), round(usd, 2)))
        if t["bonos"]:
            t["mediana"] = float(pd.Series([x[1] for x in t["bonos"]]).median())
            t["mediana_usd"] = float(pd.Series([x[2] for x in t["bonos"]]).median())
        return t

    out = []
    if cp["fecha_anterior"]:
        hp = pd.read_csv(DATOS / "historial.csv")
        for c in cp["curvas"]:
            sel = lambda f: {r.ticker: r._asdict() for r in hp[(hp.curva == c["id"]) & (hp.fecha_precio == f)].itertuples()}
            out.append(armar(c["nombre"], "$", sel(cp["fecha"]), sel(cp["fecha_anterior"])))
    if cu["fecha_anterior"]:
        hd = pd.read_csv(DATOS / "dolares_historial.csv")
        orden = ["GD (ley NY)", "AL/AE (ley arg.)", "AO/AN (ley arg.)", "BOPREAL (BCRA)"]
        for g in sorted(cu["grupos"], key=lambda g: orden.index(g) if g in orden else 99):
            sel = lambda f: {r.ticker: r._asdict() for r in hd[(hd.grupo == g) & (hd.fecha == f)].itertuples()}
            out.append(armar(g, "US$", sel(cu["fecha"]), sel(cu["fecha_anterior"])))
    return out


def grafico_tipos(tipos: list[dict], w=640) -> str:
    """Una fila por tipo; un punto por bono (retorno semanal en dólares CCL) y una raya con la mediana."""
    con = [t for t in tipos if t["bonos"]]
    sin = [t for t in tipos if not t["bonos"]]
    if not con:
        return ""
    vals = [x[2] for t in con for x in t["bonos"]]
    lim = max(abs(min(vals)), abs(max(vals)), 1)
    tk = _ticks(-lim * 1.08, lim * 1.08, 6)
    lim = max(abs(tk[0]), abs(tk[-1]), lim * 1.08)
    L, R, T, fila = 150, 92, 10, 34
    hgt = T + fila * len(con) + 40
    sx = _escala(-lim, lim, L, w - R)
    dec = 0 if all(abs(t - round(t)) < 1e-9 for t in tk) else 1
    o = [f'<svg viewBox="0 0 {w} {hgt}" class="graf" role="img">']
    for t in tk:
        cero = abs(t) < 1e-9
        o.append(f'<line x1="{sx(t):.1f}" x2="{sx(t):.1f}" y1="{T}" y2="{T + fila * len(con)}" '
                 f'stroke="{PAL["gris"] if cero else PAL["linea"]}" stroke-width="{1.6 if cero else 1}"/>'
                 f'<text x="{sx(t):.1f}" y="{T + fila * len(con) + 18}" text-anchor="middle" class="eje">{"0" if cero else fsig(t, dec, "%")}</text>')
    o.append(f'<text x="{(L + w - R) / 2}" y="{hgt - 4}" text-anchor="middle" class="eje-t">'
             f'Retorno en la semana, en dólares (CCL) · ◀ perdió · ganó ▶</text>')
    for i, t in enumerate(con):
        y = T + fila * i + fila / 2
        if i % 2 == 0:
            o.append(f'<rect x="0" y="{T + fila * i}" width="{w}" height="{fila}" fill="{PAL["fondo"]}" opacity=".7"/>')
        o.append(f'<text x="{L - 10}" y="{y + 4:.1f}" text-anchor="end" class="eje" style="fill:{PAL["tinta"]}">{html.escape(CORTO_TIPO.get(t["tipo"], t["tipo"]))}</text>')
        for tkr, r, u in t["bonos"]:
            o.append(f'<circle cx="{sx(max(-lim, min(lim, u))):.1f}" cy="{y:.1f}" r="4.6" fill="{PAL["azul"]}" opacity=".55">'
                     f'<title>{html.escape(tkr)}: {fsig(u, 1, "%")} en dólares'
                     + (f" ({fsig(r, 1, '%')} en pesos)" if t["moneda"] == "$" else "") + '</title></circle>')
        m = t["mediana_usd"]
        o.append(f'<line x1="{sx(m):.1f}" x2="{sx(m):.1f}" y1="{y - 11:.1f}" y2="{y + 11:.1f}" stroke="{PAL["tinta"]}" stroke-width="2.6">'
                 f'<title>Mediana {html.escape(t["tipo"])}: {fsig(m, 1, "%")} en dólares</title></line>')
        o.append(f'<text x="{w - R + 8}" y="{y + 4:.1f}" class="eje" style="fill:{PAL["tinta"]};font-weight:600">{fsig(m, 1, "%")}</text>')
    o.append("</svg>")
    ley = (f'<div class="leyenda"><span><i style="background:{PAL["azul"]};opacity:.55;border-radius:50%"></i>Cada bono</span>'
           f'<span><i style="background:{PAL["tinta"]};width:3px"></i>Mediana del tipo (número a la derecha)</span></div>')
    notas = []
    if sin:
        notas.append("Sin semana anterior para comparar: " + ", ".join(t["tipo"] for t in sin) + ".")
    exc = [f"{tkr} ({m})" for t in tipos for tkr, m in t["excluidos"]]
    if exc:
        notas.append("Fuera del cálculo: " + "; ".join(exc) + ".")
    nota = "".join(f'<p class="sub" style="margin-top:6px">{html.escape(n)}</p>' for n in notas)
    return ley + "".join(o) + nota


def tabla_tipos(tipos: list[dict]) -> str:
    filas = ""
    for t in tipos:
        exc = len(t["excluidos"])
        if not t["bonos"]:
            filas += (f'<tr><td>{html.escape(t["tipo"])}</td><td class="num">{t["total"]}</td>'
                      f'<td class="num" colspan="4">sin semana anterior</td><td class="num">{exc or "–"}</td></tr>')
            continue
        hi, lo = max(t["bonos"], key=lambda b: b[2]), min(t["bonos"], key=lambda b: b[2])
        filas += (f'<tr><td>{html.escape(t["tipo"])}</td><td class="num">{len(t["bonos"])}</td>'
                  f'<td class="num">{fsig(t["mediana"], 1, "%")} en {t["moneda"]}</td><td class="num">{fsig(t["mediana_usd"], 1, "%")}</td>'
                  f'<td class="num">{hi[0]} {fsig(hi[2], 1, "%")}</td><td class="num">{lo[0]} {fsig(lo[2], 1, "%")}</td>'
                  f'<td class="num">{exc or "–"}</td></tr>')
    return ('<table class="t"><tr><th>Tipo</th><th class="num">Bonos</th><th class="num">Mediana en su moneda</th>'
            '<th class="num">Mediana en US$ (CCL)</th><th class="num">Mejor</th><th class="num">Peor</th>'
            f'<th class="num">Excluidos</th></tr>{filas}</table>' + nota_liquidez(tipos))


def nota_liquidez(tipos: list[dict]) -> str:
    usados = sum(len(t["bonos"]) for t in tipos)
    sin = sum(t.get("sin_liquidez", 0) for t in tipos)
    pocos = sum(1 for t in tipos for _, m in t["excluidos"] if m.startswith(("poca liquidez", "Poca liquidez")))
    txt = (f"Filtro de liquidez: queda afuera el bono con menos de {MIN_OPS_SEMANAL} operaciones en el día o con mucha diferencia "
           f"entre comprador y vendedor durante la rueda, en cualquiera de las dos fechas")
    txt += f" ({pocos} esta semana). " if pocos else ". "
    if sin:
        txt += (f"{sin} de {usados + sum(len(t["excluidos"]) for t in tipos)} bonos comparados todavía no tienen el dato de liquidez guardado para estas fechas "
                f"(se guarda desde el 4/12/2026); para esos solo rigen los controles de precio.")
    return f'<p class="sub" style="margin-top:6px">{txt}</p>'


def carry_pesos(h: dict) -> dict:
    """Carry de la tasa fija: dólar oficial (A3500) al vencimiento que iguala el rendimiento de cada LECAP/BONCAP
    (dólar de equilibrio = A3500 hoy x (1 + TIR) ^ (días/365)), contra el techo de la banda y el REM.
    Si el dólar termina por debajo del de equilibrio, la LECAP le ganó al dólar."""
    import pesos as P
    import rem as R
    dd = h["dolar_descontado"]
    if not dd["vencimientos"] or not dd["a3500"]:
        return {"filas": []}
    hp = pd.read_csv(DATOS / "historial.csv")
    hp = hp[(hp.curva == "pesos_fija") & (hp.fecha_precio == dd["fecha"])].set_index("ticker")
    venc = [f for f in dd["vencimientos"] if f["ticker"] in hp.index]
    if not venc:
        return {"filas": []}
    r = R.cargar()
    techo = P.techo_banda((r or {}).get("total"), dt.date.fromisoformat(venc[-1]["vto"]))
    filas = []
    for f in venc:
        x = hp.loc[f["ticker"]]
        dias = (dt.date.fromisoformat(f["vto"]) - dt.date.fromisoformat(x.liquidacion)).days
        if dias <= 0:
            continue
        rend = ((1 + x.tir / 100) ** (dias / 365) - 1) * 100
        eq = dd["a3500"] * (1 + rend / 100)
        t = P.valor_techo(techo, dt.date.fromisoformat(f["vto"]))
        fila = {"ticker": f["ticker"], "vto": f["vto"], "vto_txt": f["vto_txt"], "dias": dias, "meses": dias / 30.4,
                "tir": float(x.tir), "rend": rend, "equilibrio": eq, "rem": f["tc_rem"], "mercado": f["tc_mercado"],
                "colchon_rem": (eq / f["tc_rem"] - 1) * 100}
        if t:
            fila.update({"techo": t, "colchon_techo": (eq / t - 1) * 100})
        filas.append(fila)
    return {"a3500": dd["a3500"], "fecha": dd["fecha"], "filas": filas,
            "techo_publicado_hasta": ffecha(max(P.TECHO_PUBLICADO).isoformat(), True)}


def grafico_carry(c: dict) -> str:
    fs = c["filas"]
    if not fs:
        return ""
    ser = [{"nombre": "Dólar de equilibrio (LECAP/BONCAP)", "color": PAL["azul"], "tipo": "linea",
            "puntos": [(f["meses"], f["equilibrio"], f"{f['ticker']} ({f['vto_txt']}): rinde {fnum(f['rend'], 1)}% hasta el vencimiento; "
                        f"le gana al dólar si el A3500 queda por debajo de $ {fnum(f['equilibrio'], 0)}") for f in fs]},
           {"nombre": "REM", "color": PAL["gris"], "tipo": "linea_punteada",
            "puntos": [(f["meses"], f["rem"], f"{f['vto_txt']}: REM $ {fnum(f['rem'], 0)}") for f in fs]}]
    con_t = [f for f in fs if "techo" in f]
    if con_t:
        ser.append({"nombre": "Techo de la banda", "color": PAL["tinta"], "tipo": "linea_punteada",
                    "puntos": [(f["meses"], f["techo"], f"{f['vto_txt']}: techo $ {fnum(f['techo'], 0)}") for f in con_t]})
    ser.append({"nombre": f"A3500 hoy ($ {fnum(c['a3500'], 0)})", "color": PAL["tinta"], "tipo": "puntos",
                "puntos": [(0, c["a3500"], f"Hoy: $ {fnum(c['a3500'], 2)}")]})
    return grafico(ser, "Meses hasta el vencimiento", "Pesos por dólar", x_min=0,
                   fmt_x=lambda v: fnum(v, 0), fmt_y=lambda v: "$" + fnum(v, 0))


def tabla_carry(c: dict) -> str:
    filas = "".join(
        f'<tr><td>{f["ticker"]}</td><td>{f["vto_txt"]}</td><td class="num">{fnum(f["rend"], 1)}%</td>'
        f'<td class="num">$ {fnum(f["equilibrio"], 0)}</td><td class="num">$ {fnum(f["rem"], 0)}</td>'
        f'<td class="num">{fsig(f["colchon_rem"], 1, "%")}</td>'
        f'<td class="num">{("$ " + fnum(f["techo"], 0)) if "techo" in f else "–"}</td>'
        f'<td class="num">{fsig(f["colchon_techo"], 1, "%") if "techo" in f else "–"}</td></tr>' for f in c["filas"])
    return ('<table class="t"><tr><th>Bono</th><th>Vence</th><th class="num">Rinde hasta el vto.</th><th class="num">Dólar de equilibrio</th>'
            '<th class="num">REM</th><th class="num">Margen vs. REM</th><th class="num">Techo banda</th><th class="num">Margen vs. techo</th></tr>'
            f'{filas}</table><p class="sub" style="margin-top:6px">Margen positivo: la LECAP le gana al dólar aunque el A3500 llegue a ese valor. '
            f'Techo publicado por el BCRA hasta el {c.get("techo_publicado_hasta", "")}; después, proyectado con la inflación del REM.</p>')


def sub_carry(c: dict) -> str:
    fs = c["filas"]
    if not fs:
        return "Sin datos suficientes esta semana."
    gana_techo = [f for f in fs if f.get("colchon_techo", -1) > 0]
    con_t = [f for f in fs if "techo" in f]
    txt = (f"Dólar oficial al vencimiento con el que cada LECAP/BONCAP empata contra el dólar (A3500 hoy × rendimiento hasta el vencimiento). "
           f"Por debajo de la línea azul, el bono en pesos le gana al dólar. ")
    if con_t:
        txt += (f"{len(gana_techo)} de {len(con_t)} le ganan aunque el dólar llegue al techo de la banda.")
    return txt


def datos_calculadoras(h: dict) -> dict:
    """Datos para las calculadoras del navegador: bonos en dólares con sus flujos (GD/AL) y tasas de LECAP."""
    import calculos as C
    cu = h["curva_usd"]
    liq = C.liquidacion_t1(dt.date.fromisoformat(cu["fecha"]))   # T+1 hábil, igual que la valuación diaria
    fam = json.loads((RAIZ / "bonos.json").read_text(encoding="utf-8"))["familias"]
    flujos = {}
    for f in fam.values():
        fl = [[round((x.fecha_pago - liq).days / 365, 5), round(x.interes + x.amortizacion, 6)] for x in C.flujos(f) if x.fecha_pago > liq]
        for tk in f["bonos"]:
            flujos[tk] = fl
    bonos = [{"tk": p["ticker"], "g": p["grupo"], "tir": p["tir"], "md": p["md"], "precio": p["precio"], "fl": flujos.get(p["ticker"])}
             for p in cu["puntos"]]
    v = {x["id"]: x for x in h["variables"]}
    c = carry_pesos(h)
    return {"fecha": h["fecha"], "embi": v.get("embi", {}).get("valor"), "bonos": bonos,
            "dolares": {k: v[k]["valor"] for k in ("a3500", "mep", "ccl") if k in v},
            "lecap": [{"tk": f["ticker"], "vto": f["vto"], "tir": f["tir"]} for f in c["filas"]]}


def seccion_calculadoras(h: dict) -> str:
    d = datos_calculadoras(h)
    return """<section id="calculadoras" class="no-print"><div class="seccion-t"><h2>Calculadoras</h2>
<p>Hacé tus propios números con los precios de esta semana. Todo se calcula en el navegador.</p></div>
<div class="calc-grid">
<div class="card calc"><h3>¿A cuánto tiene que estar el dólar?</h3>
<p class="sub">Con una tasa en pesos hasta una fecha: el dólar máximo para que ganes en dólares (o lo que pidas).</p>
<div class="campos"><label>Tasa <input id="ca-tasa" type="number" value="30" step="0.5"></label>
<label>tipo <select id="ca-tipo"><option value="tna">TNA</option><option value="tem">TEM</option><option value="tea">TIR efectiva anual</option></select></label>
<label>Hasta <input id="ca-fecha" type="date"></label>
<label>Dólar <select id="ca-dolar"></select></label>
<label>Ganar en US$ <input id="ca-gan" type="number" value="0" step="0.5"> %</label></div>
<p><button id="ca-lecap" type="button">Usar la tasa de la LECAP que vence más cerca de esa fecha</button></p>
<p class="resumen" id="ca-res"></p></div>
<div class="card calc"><h3>Si el riesgo país se mueve…</h3>
<p class="sub">Cuánto gana o pierde en precio cada bono en dólares si su TIR se mueve lo mismo que el riesgo país.
Riesgo país hoy: <b id="rp-hoy"></b>.</p>
<div class="campos"><label>Movimiento <input id="rp-val" type="number" value="100" step="10"></label>
<label>en <select id="rp-modo"><option value="pb">puntos básicos</option><option value="pct">% del riesgo país</option></select></label></div>
<p class="resumen" id="rp-res"></p>
<table class="t" id="rp-tabla"></table>
<p class="sub">GD y AL: precio recalculado con todos sus flujos. Resto: aproximado con la duración.
Supuesto: la TIR de cada bono se mueve igual que el riesgo país; en la práctica los bonos cortos suelen moverse más.</p></div>
</div>
<script>
(()=>{const D=""" + json.dumps(d, ensure_ascii=False) + r""";
const nf=(v,d=1)=>v.toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const sg=(v,d=1)=>(v>0?'+':v<0?'−':'')+nf(Math.abs(v),d);
const $=id=>document.getElementById(id);
const P=(fl,y)=>fl.reduce((s,[t,c])=>s+c/Math.pow(1+y,t),0);
$('rp-hoy').textContent=D.embi?nf(D.embi,0)+' pb':'s/d';
function rp(){const v=+$('rp-val').value||0;const pb=$('rp-modo').value==='pct'?(D.embi||0)*v/100:v;const dy=pb/10000;
 const filas=D.bonos.map(b=>{const y=b.tir/100;let r;
  if(b.fl&&b.fl.length){r=(P(b.fl,y+dy)/P(b.fl,y)-1)*100}else{r=(-b.md*dy+0.5*b.md*b.md*dy*dy)*100}
  return {...b,r,tir2:b.tir+pb/100}});
 const ts=filas.map(f=>f.r).sort((a,b)=>a-b),med=ts[Math.floor(ts.length/2)];
 $('rp-res').innerHTML=`Riesgo país ${sg(pb,0)} pb (a ${nf((D.embi||0)+pb,0)} pb): la mitad de los bonos ${med<0?'pierde':'gana'} más de <b>${nf(Math.abs(med))}%</b>; el que más se mueve, ${nf(Math.max(...ts.map(Math.abs)))}%.`;
 $('rp-tabla').innerHTML='<tr><th>Bono</th><th>Tipo</th><th class="num">TIR hoy</th><th class="num" title="Equivalente semestral, como la muestran Bloomberg y las mesas">TIR hoy (semestral)</th><th class="num">TIR nueva</th><th class="num">Precio hoy</th><th class="num">Ganás / perdés</th></tr>'+
  filas.map(f=>`<tr><td>${f.tk}</td><td>${f.g}</td><td class="num">${nf(f.tir)}%</td><td class="num">${nf(200*(Math.sqrt(1+f.tir/100)-1))}%</td><td class="num">${nf(f.tir2)}%</td><td class="num">US$ ${nf(f.precio,2)}</td><td class="num"><b>${sg(f.r)}%</b>${f.fl?'':' <span title="aproximado con la duración">≈</span>'}</td></tr>`).join('')}
['rp-val','rp-modo'].forEach(i=>$(i).addEventListener('input',rp));rp();
const nombres={a3500:'Oficial (A3500)',mep:'MEP',ccl:'Contado con liqui'};
$('ca-dolar').innerHTML=Object.entries(D.dolares).map(([k,v])=>`<option value="${k}">${nombres[k]} ($ ${nf(v,0)})</option>`).join('');
const hoy=new Date(D.fecha+'T12:00:00');const f0=new Date(hoy);f0.setMonth(f0.getMonth()+6);$('ca-fecha').value=f0.toISOString().slice(0,10);
function ca(){const t=(+$('ca-tasa').value||0)/100,tipo=$('ca-tipo').value,fe=new Date($('ca-fecha').value+'T12:00:00');const dias=Math.round((fe-hoy)/864e5);
 if(!(dias>0)){$('ca-res').textContent='Elegí una fecha posterior al '+hoy.toLocaleDateString('es-AR')+'.';return}
 const r=tipo==='tna'?t*dias/365:tipo==='tem'?Math.pow(1+t,dias/30)-1:Math.pow(1+t,dias/365)-1;
 const k=$('ca-dolar').value,d0=D.dolares[k],g=(+$('ca-gan').value||0)/100,eq=d0*(1+r)/(1+g);
 $('ca-res').innerHTML=`En ${dias} días ganás <b>${nf(r*100)}%</b> en pesos. Para ${g?`ganar ${nf(g*100)}% en dólares`:'no perder contra el dólar'}, el ${nombres[k]} tiene que estar <b>por debajo de $ ${nf(eq,0)}</b> el ${fe.toLocaleDateString('es-AR')} (hoy $ ${nf(d0,0)}: ${eq>=d0?'puede subir hasta':'tiene que bajar'} ${nf(Math.abs(eq/d0-1)*100)}%).`}
['ca-tasa','ca-tipo','ca-fecha','ca-dolar','ca-gan'].forEach(i=>$(i).addEventListener('input',ca));ca();
$('ca-lecap').addEventListener('click',()=>{if(!D.lecap.length)return;const fe=new Date($('ca-fecha').value+'T12:00:00');
 const l=D.lecap.reduce((a,b)=>Math.abs(new Date(b.vto)-fe)<Math.abs(new Date(a.vto)-fe)?b:a);
 $('ca-tasa').value=l.tir.toFixed(2);$('ca-tipo').value='tea';$('ca-fecha').value=l.vto;ca();
 $('ca-res').innerHTML+=` <span class="sub">(${l.tk}, vence el ${new Date(l.vto+'T12:00:00').toLocaleDateString('es-AR')})</span>`});
})();
</script></section>
"""


def tasas_cortas(h: dict) -> dict:
    """Tasas cortas en pesos en una misma convención (TNA a 30 días y TEA), y la TAMAR que esperan los bonos TAMAR."""
    v = {x["id"]: x for x in h["variables"]}
    tea_de_tna = lambda tna, d: ((1 + tna / 100 * d / 365) ** (365 / d) - 1) * 100
    tna30_de_tea = lambda tea: ((1 + tea / 100) ** (30 / 365) - 1) * 365 / 30 * 100
    filas = []
    for k, nombre, plazo, d in (("caucion", "Caución", "1 día", 1), ("badlar", "BADLAR bancos privados", "30-35 días", 30),
                                ("tamar", "TAMAR bancos privados", "30-44 días", 30)):
        x = v.get(k)
        if not x or x.get("valor") is None:
            continue
        tea = tea_de_tna(x["valor"], d)
        filas.append({"nombre": nombre, "plazo": plazo, "publicada": f"{fnum(x['valor'], 2)}% TNA", "fecha": x["fecha"],
                      "tna30": tna30_de_tea(tea), "tea": tea, "cambio": x.get("cambio_txt", "–") + " (TNA)"})
    c = carry_pesos(h)
    corta = next((f for f in c["filas"] if f["dias"] >= 20), None)
    if corta:
        cambio = "–"
        cp = h["curvas_pesos"]
        if cp.get("fecha_anterior"):
            hp = pd.read_csv(DATOS / "historial.csv")
            ant = hp[(hp.ticker == corta["ticker"]) & (hp.fecha_precio == cp["fecha_anterior"])]
            if len(ant):
                cambio = fsig((corta["tir"] - float(ant.tir.iloc[0])) * 100, 0, " pb") + " (TEA)"
        filas.append({"nombre": f"LECAP más corta ({corta['ticker']})", "plazo": f"{corta['dias']} días",
                      "publicada": f"{fnum(corta['tir'], 2)}% TEA", "fecha": c["fecha"], "tna30": tna30_de_tea(corta["tir"]),
                      "tea": corta["tir"], "cambio": cambio})
    tamar = []
    arch = DATOS / "tamar_historial.csv"
    if arch.exists():
        t = pd.read_csv(arch)
        f0 = pd.Timestamp(h["curvas_pesos"]["fecha"])
        fechas = [f for f in sorted(t.fecha.unique()) if f0 - pd.Timedelta(days=4) <= pd.Timestamp(f) <= f0]
        if fechas:
            tamar = t[t.fecha == fechas[-1]].to_dict("records")
    return {"filas": filas, "tamar": tamar}


def tarjeta_tasas_cortas(h: dict) -> str:
    t = tasas_cortas(h)
    if not t["filas"]:
        return ""
    fs = {f["nombre"].split(" (")[0]: f for f in t["filas"]}
    sub = "Cada tasa se publica en su propia convención; acá están todas pasadas a TNA a 30 días y a TEA para poder compararlas."
    if "Caución" in fs and "LECAP más corta" in fs:
        sub += f" La LECAP más corta rinde {fsig((fs['LECAP más corta']['tea'] - fs['Caución']['tea']) * 100, 0, ' pb')} de TEA contra la caución."
    filas = "".join(f'<tr><td>{html.escape(f["nombre"])}</td><td>{f["plazo"]}</td><td class="num">{f["publicada"]}</td>'
                    f'<td class="num"><b>{fnum(f["tna30"], 2)}%</b></td><td class="num">{fnum(f["tea"], 2)}%</td>'
                    f'<td class="num">{f["cambio"]}</td><td>{ffecha(f["fecha"])}</td></tr>' for f in t["filas"])
    tabla = ('<table class="t"><tr><th>Tasa</th><th>Plazo</th><th class="num">Como se publica</th><th class="num">TNA 30 días</th>'
             f'<th class="num">TEA</th><th class="num">Cambio en la semana</th><th>Dato del</th></tr>{filas}</table>')
    if t["tamar"]:
        tf = "".join(f'<tr><td>{r["ticker"]}</td><td>{ffecha(r["vto"], True)}</td><td class="num">{fnum(r["margen"], 1)}%</td>'
                     f'<td class="num">{fnum(r["tamar_futura"], 1)}%</td><td>{html.escape(str(r["tasa_fija_de"]))}'
                     f'{" · <b>indicativo</b>" if int(r["indicativo"]) else ""}</td></tr>' for r in t["tamar"])
        tabla += ('<h4 style="margin:16px 0 6px">TAMAR que esperan los bonos TAMAR</h4>'
                  f'<p class="sub">TAMAR promedio (TNA) que el precio de cada bono descuenta para lo que falta hasta su vencimiento; '
                  f'TAMAR de hoy: {fnum(t["tamar"][0]["tamar_hoy"], 2)}%. Los "indicativo" vencen después de la última LECAP y '
                  f'comparan contra una tasa fija extrapolada: tomarlos con cuidado.</p>'
                  '<table class="t"><tr><th>Bono</th><th>Vence</th><th class="num">Margen</th><th class="num">TAMAR esperada</th>'
                  f'<th>Tasa fija de comparación</th></tr>{tf}</table>')
    else:
        tabla += '<p class="sub" style="margin-top:8px">TAMAR que esperan los bonos TAMAR: se guarda por bono desde el 4/12/2026; aparece desde el próximo informe.</p>'
    tabla += '<p class="sub" style="margin-top:8px">Bonos duales (tasa fija / TAMAR): todavía no están cargados en el sistema.</p>'
    return f'<div class="card" style="margin-top:18px"><h3>Tasas cortas en pesos, en la misma convención</h3><p class="sub">{sub}</p>{tabla}</div>'


def _tramos(pts: list, minimo=0.5, veces=4.0) -> list[list]:
    """Corta la curva donde hay un salto de duración sin bonos (más de `minimo` años y `veces` el salto típico):
    unir con una línea continua sugiere tasas donde no hay ningún bono."""
    if len(pts) < 3:
        return [pts]
    saltos = sorted(b[0] - a[0] for a, b in zip(pts, pts[1:]))
    tipico = saltos[len(saltos) // 2]
    out = [[pts[0]]]
    for a, b in zip(pts, pts[1:]):
        if b[0] - a[0] > max(minimo, veces * tipico):
            out.append([])
        out[-1].append(b)
    return out


def graficos(h: dict) -> dict:
    g = {"tipos": grafico_tipos(retornos_tipos(h)), "carry": grafico_carry(carry_pesos(h))}
    cp = h["curvas_pesos"]
    colores = {"pesos_fija": PAL["azul"], "cer": PAL["verde"], "dolar_linked": PAL["naranja"]}
    for c in cp["curvas"]:
        pts = sorted([(p["md"], p["tir"], f"{p['ticker']}: TIR {p['tir_txt']}" + (f" ({p['cambio_txt']} en la semana)" if "cambio_txt" in p else ""))
                      for p in c["puntos"]])
        tramos = _tramos(pts)
        ser = [{"nombre": f"Hoy ({ffecha(cp['fecha'])})" if i == 0 else "", "color": colores[c["id"]], "tipo": "linea", "puntos": t}
               for i, t in enumerate(tramos)]
        for a, b in zip(tramos, tramos[1:]):
            ser.append({"nombre": "Sin bonos en ese plazo", "color": colores[c["id"]], "tipo": "linea_punteada", "puntos": [a[-1], b[0]]})
        if cp["fecha_anterior"]:
            ser.append({"nombre": f"Semana anterior ({ffecha(cp['fecha_anterior'])})", "color": PAL["gris"], "tipo": "hueco",
                        "puntos": [(p["md"], p["tir_anterior"], f"{p['ticker']}: {fnum(p['tir_anterior'], 2)}%")
                                   for p in c["puntos"] if "tir_anterior" in p]})
        g["curva_" + c["id"]] = grafico(ser, "Duración modificada (años)", "TIR (%)", fmt_y=lambda v: fnum(v, 0) + "%")
    inf = h["inflacion_descontada"]["meses"]
    et = {i: f["mes_inflacion_corto"].capitalize() for i, f in enumerate(inf)}
    g["inflacion"] = grafico([
        {"nombre": "Mercado (breakeven)", "color": PAL["azul"], "tipo": "barra", "etiquetas_x": et,
         "puntos": [(i, f["mercado"], f"Inflación de {f['mes_inflacion_txt']} (bonos {f['periodo_txt']}): breakeven {f['mercado_txt']}") for i, f in enumerate(inf)]},
        {"nombre": "REM del BCRA", "color": PAL["gris"], "tipo": "barra",
         "puntos": [(i, f["rem"], f"Inflación de {f['mes_inflacion_txt']}: REM {f['rem_txt']}") for i, f in enumerate(inf)]},
    ], "Mes de inflación que mide", "Inflación mensual (%)", fmt_y=lambda v: fnum(v, 1) + "%", y_min=0, barras=True)
    dd = h["dolar_descontado"]
    base = pd.Timestamp(h["fecha"])
    meses = lambda v: (pd.Timestamp(v) - base).days / 30.4
    ser = [{"nombre": "Mercado", "color": PAL["azul"], "tipo": "linea",
            "puntos": [(meses(f["vto"]), f["tc_mercado"], f"{f['vto_txt']}: {f['tc_mercado_txt']} ({f['devaluacion_txt']} vs. hoy)") for f in dd["vencimientos"]]},
           {"nombre": "REM", "color": PAL["gris"], "tipo": "linea_punteada",
            "puntos": [(meses(f["vto"]), f["tc_rem"], f"{f['vto_txt']}: REM {f['tc_rem_txt']}") for f in dd["vencimientos"]]}]
    if dd["a3500"]:
        ser.append({"nombre": f"A3500 hoy ({dd['a3500_txt']})", "color": PAL["tinta"], "tipo": "puntos",
                    "puntos": [(0, dd["a3500"], f"Hoy: {dd['a3500_txt']}")]})
    g["dolar"] = grafico(ser, "Meses hasta el vencimiento", "Pesos por dólar", x_min=0,
                         fmt_x=lambda v: fnum(v, 0), fmt_y=lambda v: "$" + fnum(v, 0))
    cu = h["curva_usd"]
    col_g = {"GD (ley NY)": PAL["rojo"], "AL/AE (ley arg.)": PAL["azul"], "AO/AN (ley arg.)": PAL["violeta"], "BOPREAL (BCRA)": PAL["verde"]}
    ser = []
    for gname, col in col_g.items():
        pts = [(p["md"], p["tir"], f"{p['ticker']}: TIR {p['tir_txt']}, precio {p['precio_txt']}" + (f" ({p['cambio_txt']})" if "cambio_txt" in p else ""))
               for p in cu["puntos"] if p["grupo"] == gname]
        if pts:
            ser.append({"nombre": gname, "color": col, "tipo": "linea", "puntos": pts, "rotulos": True})
    g["usd"] = grafico(ser, "Duración modificada (años)", "TIR en dólares (%)", fmt_y=lambda v: fnum(v, 0) + "%")
    return g


# ---------------------------------------------------------------- texto del informe (markdown simple -> html)

def md_a_html(md: str) -> tuple[str, str, str]:
    """Devuelve (título, bajada, cuerpo html)."""
    lineas = md.strip().splitlines()
    titulo = bajada = ""
    if lineas and lineas[0].startswith("# "):
        titulo = lineas.pop(0)[2:].strip()
    while lineas and not lineas[0].strip():
        lineas.pop(0)
    if lineas and lineas[0].startswith("> "):
        bajada = lineas.pop(0)[2:].strip()

    def inline(t):
        t = html.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return re.sub(r"(?<!\*)\*(?!\*)(.+?)\*", r"<i>\1</i>", t)
    out, lista = [], False
    for ln in lineas:
        s = ln.strip()
        if s.startswith("- "):
            if not lista:
                out.append("<ul>"); lista = True
            out.append(f"<li>{inline(s[2:])}</li>")
            continue
        if lista:
            out.append("</ul>"); lista = False
        if s.startswith("## "):
            out.append(f"<h3>{inline(s[3:])}</h3>")
        elif s:
            out.append(f"<p>{inline(s)}</p>")
    if lista:
        out.append("</ul>")
    return titulo, inline(bajada), "\n".join(out)


# ---------------------------------------------------------------- página

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap');
:root{--tinta:#14213d;--suave:#5c6b80;--linea:#e3e8ef;--fondo:#f6f8fb;--azul:#1d4ed8;--verde:#0f9d76;--rojo:#d1435b;--card:#fff}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:Inter,system-ui,sans-serif;color:var(--tinta);background:var(--fondo);font-size:15px;line-height:1.55}
a{color:var(--azul);text-decoration:none}a:hover{text-decoration:underline}
.barra{position:sticky;top:0;z-index:9;background:rgba(255,255,255,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--linea)}
.barra .in{max-width:1120px;margin:auto;display:flex;align-items:center;gap:26px;padding:12px 22px}
.marca{font-weight:800;letter-spacing:-.02em;font-size:16px}.marca span{color:var(--azul)}
.barra nav{display:flex;gap:18px;font-size:13.5px;font-weight:500}.barra nav a{color:var(--suave)}
.barra .pdf{margin-left:auto;background:var(--tinta);color:#fff;padding:7px 14px;border-radius:8px;font-size:13px;font-weight:600}
.envoltura{max-width:1120px;margin:auto;padding:0 22px 60px}
.hero{padding:44px 0 26px}
.etiqueta{display:inline-flex;gap:8px;align-items:center;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.08em;color:var(--azul)}
.hero h1{font-family:'Source Serif 4',Georgia,serif;font-weight:600;font-size:40px;line-height:1.15;letter-spacing:-.01em;margin:12px 0 12px;max-width:900px}
.hero .bajada{font-size:18px;color:var(--suave);max-width:820px;margin:0}
.sellos{display:flex;flex-wrap:wrap;gap:10px;margin-top:20px}
.sello{display:inline-flex;align-items:center;gap:7px;background:#fff;border:1px solid var(--linea);border-radius:999px;padding:6px 13px;font-size:12.5px;color:var(--suave)}
.sello b{color:var(--tinta)}.sello.ok{border-color:#bfe8da;background:#effaf6;color:#0b6b51}
.grid2{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(0,1fr);gap:26px;align-items:start}
.card{background:var(--card);border:1px solid var(--linea);border-radius:14px;padding:24px 26px;box-shadow:0 1px 2px rgba(20,33,61,.04)}
.informe{font-family:'Source Serif 4',Georgia,serif;font-size:17px;line-height:1.7}
.informe h3{font-family:Inter,sans-serif;font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:var(--azul);margin:26px 0 6px}
.informe h3:first-child{margin-top:0}.informe p{margin:0 0 12px}.informe ul{padding-left:20px;margin:0 0 12px}.informe li{margin-bottom:6px}
.lateral h4{margin:0 0 14px;font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:var(--suave)}
.clave{display:flex;justify-content:space-between;align-items:baseline;padding:11px 0;border-bottom:1px solid var(--linea);gap:10px}
.clave:last-child{border-bottom:0}.clave .n{font-size:13.5px;color:var(--suave)}.clave .v{font-weight:700;font-size:16px;white-space:nowrap}
.clave .c{font-size:12.5px;font-weight:600;white-space:nowrap}
.dato{border-bottom:1px dotted #9db4e8;cursor:help}
.ctr td.e{white-space:nowrap;font-weight:600}.ctr .ok{color:#0b6b51}.ctr .aviso{color:#b45309}.ctr .falla{color:var(--rojo)}
.pico{font-size:11.5px;color:var(--suave);margin-top:3px}.marca12{color:var(--azul);font-weight:600}
.revision{font-size:12px;color:#b45309;font-weight:600}
.sube,.baja{color:var(--azul)}.igual{color:var(--suave)}.sube::before{content:'▲ ';font-size:.8em}.baja::before{content:'▼ ';font-size:.8em}
section{scroll-margin-top:70px}
.seccion-t{display:flex;align-items:baseline;justify-content:space-between;margin:46px 0 14px;gap:20px}
.seccion-t h2{font-size:24px;letter-spacing:-.02em;margin:0}.seccion-t p{margin:0;color:var(--suave);font-size:14px;max-width:560px;text-align:right}
.grupo-t{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--suave);font-weight:600;margin:22px 0 10px}
.tarjetas{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
.tar{background:#fff;border:1px solid var(--linea);border-radius:12px;padding:16px 16px 10px}
.tar .n{font-size:13px;color:var(--suave);font-weight:500;min-height:20px}
.tar .v{font-size:24px;font-weight:700;letter-spacing:-.02em;margin:4px 0 0}
.tar .c{font-size:12.5px;font-weight:600}.tar .r{font-size:11.5px;color:var(--gris,#9aa5b4);font-weight:400}
.spark{width:100%;height:40px;margin-top:6px}
.tar .pie{font-size:11px;color:#9aa5b4;display:flex;justify-content:space-between}
.graf-grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.graf-card h3{margin:0 0 2px;font-size:16px}.graf-card .sub{margin:0 0 10px;color:var(--suave);font-size:13.5px}
.graf{width:100%;height:auto;display:block}
.graf .eje{font-size:13px;fill:#7a889c}.graf .eje-t{font-size:12.5px;fill:#7a889c;font-weight:500}.graf .rot{font-size:11px;fill:#5c6b80}
.graf circle,.graf rect{cursor:default}
.calc .campos{display:flex;flex-wrap:wrap;gap:10px 18px;margin:10px 0;font-size:13.5px;color:var(--suave)}.calc input,.calc select{font:inherit;padding:5px 8px;border:1px solid #d5dbe4;border-radius:7px;margin-left:6px;background:#fff;color:var(--tinta)}.calc input[type=number]{width:80px}.calc button{font:inherit;font-size:13px;padding:6px 12px;border-radius:8px;border:1px solid #1d4ed8;background:#fff;color:#1d4ed8;cursor:pointer}.calc-grid{display:grid;grid-template-columns:1fr;gap:18px}.calc td.num{white-space:nowrap}.calc .resumen{font-size:15px;line-height:1.5;margin:10px 0;color:var(--tinta)}
.leyenda{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--suave);margin-bottom:4px}
.leyenda i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
table.t{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:8px}
table.t th{text-align:left;font-weight:600;color:var(--suave);font-size:12px;border-bottom:1px solid var(--linea);padding:7px 6px}
table.t td{padding:7px 6px;border-bottom:1px solid var(--linea)}table.t td.num,table.t th.num{text-align:right;font-variant-numeric:tabular-nums}
details.mas{margin-top:10px}details.mas summary{cursor:pointer;color:var(--azul);font-size:13px;font-weight:600}
.pasos{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.paso{background:#fff;border:1px solid var(--linea);border-radius:12px;padding:18px}
.paso .k{display:inline-grid;place-items:center;width:26px;height:26px;border-radius:50%;background:#e8efff;color:var(--azul);font-weight:700;font-size:13px}
.paso h4{margin:10px 0 6px;font-size:15px}.paso p{margin:0;color:var(--suave);font-size:13.5px}
.archivo a{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--linea);color:var(--tinta)}
footer{color:var(--suave);font-size:12.5px;margin-top:40px;border-top:1px solid var(--linea);padding-top:18px}
@media(max-width:900px){.grid2,.graf-grid,.pasos{grid-template-columns:1fr}.hero h1{font-size:30px}.barra nav{display:none}.seccion-t{display:block}.seccion-t p{text-align:left;margin-top:6px}}
@media print{.barra,.no-print{display:none!important}body{background:#fff}.card,.tar{box-shadow:none}.graf-grid{grid-template-columns:1fr 1fr}
 section{break-inside:avoid}.hero{padding-top:0}}
"""


def _clase(c: float | None, mejor_si_baja: bool = False) -> str:
    if c is None or round(c, 2) == 0:
        return "igual"
    return "sube" if c > 0 else "baja"


MEJOR_SI_BAJA: set[str] = set()   # colores neutros (pedido del usuario): no se juzga si subir es bueno o malo


def _clase_var(v: dict) -> str:
    k = _clase(v.get("cambio"))
    if v["id"] in MEJOR_SI_BAJA and k != "igual":
        return "baja" if k == "sube" else "sube"
    return k


def tarjeta(v: dict) -> str:
    c = v.get("cambio")
    k = _clase_var(v)
    color = PAL["azul"]
    cambio = (f'<span class="c {k}">{v["cambio_txt"]}</span> <span class="r">{html.escape(v["comparacion"])}</span>'
              if "cambio_txt" in v else '<span class="r">sin dato anterior</span>')
    if v.get("en_revision"):
        cambio = '<span class="revision">⚠ Dato en revisión: no se usa en el informe</span>'
    rango = f'<span>12 m: {v.get("min_12m_txt", "")} – {v.get("max_12m_txt", "")}</span>' if v.get("max_12m_txt") else "<span></span>"
    pico = ""
    if v.get("max_sem_txt"):
        pico = (f'<div class="pico">Semana: pico {v["max_sem_txt"]} ({v["max_sem_fecha"]}) · piso {v["min_sem_txt"]} ({v["min_sem_fecha"]})</div>')
    if v.get("es_max_12m"):
        pico += '<div class="pico marca12">▲ Máximo de 12 meses</div>'
    elif v.get("es_min_12m"):
        pico += '<div class="pico marca12">▼ Mínimo de 12 meses</div>'
    return (f'<div class="tar"><div class="n">{html.escape(v["nombre"])}</div><div class="v">{v["valor_txt"]}</div>'
            f'<div>{cambio}</div>{pico}{sparkline(v["serie"], color)}<div class="pie">{rango}<span>{html.escape(v["nota"])}</span></div></div>')


def tabla_inflacion(h):
    filas = "".join(f'<tr><td><b>{f["mes_inflacion_txt"].capitalize()}</b></td><td style="color:var(--suave)">{f["periodo_txt"]}</td><td class="num">{f["mercado_txt"]}</td>'
                    f'<td class="num">{f["rem_txt"]}</td><td class="num">{f["diferencia_txt"]}</td>'
                    f'<td class="num">{f.get("cambio_txt", "–")}</td></tr>' for f in h["inflacion_descontada"]["meses"])
    return ('<table class="t"><tr><th>Inflación de</th><th>Ventana de los bonos</th><th class="num">Breakeven</th><th class="num">REM</th>'
            f'<th class="num">Prima implícita</th><th class="num">Cambio en la semana</th></tr>{filas}</table>')


def tabla_dolar(h):
    filas = "".join(f'<tr><td>{f["vto_txt"]}</td><td>{f["ticker"]}</td><td class="num">{f["tc_mercado_txt"]}</td>'
                    f'<td class="num">{f["devaluacion_txt"]}</td><td class="num">{f["tc_rem_txt"]}</td>'
                    f'<td class="num">{f.get("cambio_txt", "–")}</td></tr>' for f in h["dolar_descontado"]["vencimientos"])
    return ('<table class="t"><tr><th>Vencimiento</th><th>LECAP</th><th class="num">Mercado</th><th class="num">Devaluación vs. hoy</th>'
            f'<th class="num">REM</th><th class="num">Cambio en la semana</th></tr>{filas}</table>')


def tabla_curva(c):
    extra = "<th class='num'>TEM</th>" if c["id"] == "pesos_fija" else ""
    filas = "".join(f'<tr><td>{p["ticker"]}</td><td class="num">{fnum(p["md"], 2)}</td><td class="num">{p["tir_txt"]}</td>'
                    + (f'<td class="num">{p["tem_txt"]}</td>' if c["id"] == "pesos_fija" else "")
                    + f'<td class="num">{p.get("cambio_txt", "–")}</td></tr>' for p in c["puntos"])
    return (f'<table class="t"><tr><th>Bono</th><th class="num">Duración</th><th class="num">TIR</th>{extra}'
            f'<th class="num">Cambio en la semana</th></tr>{filas}</table>')


def tabla_controles(h: dict) -> str:
    ic = {"ok": "✓ OK", "aviso": "⚠ Excluido", "falla": "✗ Falla"}
    orden = sorted(h.get("controles", []), key=lambda c: {"falla": 0, "aviso": 1, "ok": 2}[c["estado"]])
    filas = "".join(f'<tr><td class="e {c["estado"]}">{ic[c["estado"]]}</td><td>{html.escape(c["grupo"])}</td>'
                    f'<td>{html.escape(c["que"])}</td><td style="color:var(--suave)">{html.escape(c["detalle"])}</td></tr>' for c in orden)
    return f'<details class="mas"><summary>Ver los {len(orden)} controles</summary><table class="t ctr">{filas}</table></details>'


def lateral(h: dict) -> str:
    v = {x["id"]: x for x in h["variables"]}
    items = []
    for k in ["a3500", "ccl", "brecha", "embi", "caucion", "inf_mes"]:
        if k in v:
            x = v[k]
            items.append(f'<div class="clave"><span class="n">{html.escape(x["nombre"])}</span><span class="v">{x["valor_txt"]}</span>'
                         f'<span class="c {_clase_var(x)}">{x.get("cambio_txt", "")}</span></div>')
    inf = h["inflacion_descontada"]["meses"]
    if inf:
        f = inf[0]
        items.append(f'<div class="clave"><span class="n">Inflación de breakeven ({f["mes_inflacion_corto"]})</span>'
                     f'<span class="v">{f["mercado_txt"]}</span><span class="c igual">REM {f["rem_txt"]}</span></div>')
    dd = h["dolar_descontado"]["vencimientos"]
    if dd:
        f = dd[-1]
        items.append(f'<div class="clave"><span class="n">Dólar que descuenta el mercado ({f["mes"]})</span>'
                     f'<span class="v">{f["tc_mercado_txt"]}</span><span class="c igual">REM {f["tc_rem_txt"]}</span></div>')
    return f'<div class="card lateral"><h4>Los números de la semana</h4>{"".join(items)}</div>'


def armar_pagina(fecha: str | None = None, para_pdf: bool = False) -> str:
    fecha = fecha or fecha_base().date().isoformat()
    h = json.load(open(SEM / f"hechos_{fecha}.json", encoding="utf-8"))
    ver = json.load(open(SEM / f"verificacion_{fecha}.json", encoding="utf-8"))
    import semanal_fichas as FI
    F = FI.fichas(dict(h, variables=[v for v in h["variables"] if not v.get("en_revision")]))
    titulo, bajada, cuerpo = md_a_html((SEM / f"informe_{fecha}.md").read_text(encoding="utf-8"))
    bajada, cuerpo = FI.completar(bajada, F), FI.completar(cuerpo, F)
    g = graficos(h)
    grupos = []
    for gr in ["Dólar", "Tasas en pesos", "Inflación", "Bonos y riesgo", "Mundo"]:
        ts = "".join(tarjeta(x) for x in h["variables"] if x["grupo"] == gr)
        if ts:
            grupos.append(f'<div class="grupo-t">{gr}</div><div class="tarjetas">{ts}</div>')
    curvas = h["curvas_pesos"]
    cc = {c["id"]: c for c in curvas["curvas"]}

    def gcard(clave, tit, sub, tabla=""):
        mas = f'<details class="mas no-print"><summary>Ver la tabla</summary>{tabla}</details>' if tabla else ""
        return f'<div class="card graf-card"><h3>{tit}</h3><p class="sub">{sub}</p>{g[clave]}{mas}</div>'

    def sub_curva(c):
        if "cambio_mediano_txt" not in c:
            return "Tasa interna de retorno de cada bono según su duración."
        n_largo = sum(1 for p in c["puntos"] if "cambio_pb" in p and p["md"] >= 0.5)
        if n_largo >= MIN_BONOS_TRAMO:
            largo = f"tramo largo {c.get('cambio_largo_txt', '–')}"
        elif n_largo:
            lp = [p for p in c["puntos"] if "cambio_pb" in p and p["md"] >= 0.5]
            largo = ("único bono largo: " if len(lp) == 1 else "bonos largos: ") + " y ".join(f"{p['ticker']} {p['cambio_txt']}" for p in lp)
        else:
            largo = "sin bonos largos"
        return (f"En la semana la curva se movió {c['cambio_mediano_txt']} (mediana): "
                f"tramo corto {c.get('cambio_corto_txt', '–')}; {largo}.")
    archivo = sorted([p.stem.replace("informe_", "") for p in DOCS_SEM.glob("informe_*.html")] + [fecha], reverse=True)
    archivo = "".join(f'<a href="semanal/informe_{f}.html"><span>Informe semanal al {ffecha(f, True)}</span><span>Ver →</span></a>'
                      for f in dict.fromkeys(archivo))
    sello_ver = (f'<span class="sello ok">✓ <b>{ver["total"]} datos citados</b>, todos verificados en su contexto</span>'
                 f'<a class="sello" href="#controles">✓ <b>{ver["controles_ok"]} de {ver["controles_total"]}</b> controles de datos en orden</a>')
    pdf = f"semanal/informe_{fecha}.pdf" if not para_pdf else "#"
    pre = "../" if para_pdf else ""
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Semanal de renta fija · {h['fecha_txt']}</title><meta name="description" content="{html.escape(titulo)}">
<style>{CSS}</style></head><body>
<header class="barra"><div class="in"><div class="marca">Semanal <span>Renta Fija</span> · Argentina</div>
<nav><a href="#informe">Informe</a><a href="#tablero">Tablero</a><a href="#tipos">Por tipo</a><a href="#pesos">Curva en pesos</a><a href="#expectativas">Inflación y dólar</a>
<a href="#dolares">Bonos en dólares</a><a href="#calculadoras">Calculadoras</a><a href="#como">Cómo se hace</a></nav><a class="pdf" href="{pdf}">Descargar PDF</a></div></header>
<main class="envoltura">
<section class="hero" id="informe"><div class="etiqueta">Informe semanal · {h['semana_txt']}</div>
<h1>{html.escape(titulo)}</h1><p class="bajada">{bajada}</p>
<div class="sellos"><span class="sello">✎ Redactado por IA (Claude) a partir de los datos</span>{sello_ver}
<span class="sello">Datos al <b>{h['fecha_txt']}</b></span>
<span class="sello" title="Cada dato se compara con la misma fecha de la semana anterior. Los que se publican con rezago (reservas, TAMAR, BADLAR) comparan su último dato con el de una semana antes.">Variaciones: <b>{h['curvas_pesos']['comparacion'] or 'sin semana anterior'}</b></span></div></section>
<div class="grid2"><article class="card informe">{cuerpo}</article>{lateral(h)}</div>

<section id="tablero"><div class="seccion-t"><h2>Tablero</h2><p>Último dato, cambio contra la semana anterior (o el mes anterior en los datos mensuales) y los últimos 4 meses.</p></div>
{''.join(grupos)}</section>

<section id="tipos"><div class="seccion-t"><h2>Bonos por tipo</h2><p>Ganancia o pérdida de cada bono en la semana, agrupado por tipo. Pasá el mouse por un punto para ver el bono.</p></div>
{gcard('tipos', 'Cuánto ganó cada tipo de bono en la semana', 'Retorno en precio de cada bono, pasado a dólares con el contado con liqui para poder comparar pesos y dólares. Un punto por bono; la raya es la mediana del tipo. Quedan fuera, con el motivo, los bonos que no operaron o cuyo precio no coincide con el movimiento de la tasa (por ejemplo, porque pagaron cupón).', tabla_tipos(retornos_tipos(h)))}
</section>

<section id="pesos"><div class="seccion-t"><h2>Curva en pesos</h2><p>Tasa de cada bono del Tesoro según su plazo. Los círculos vacíos son la semana anterior.</p></div>
<div class="graf-grid">
{gcard('curva_pesos_fija', 'Tasa fija (LECAP y BONCAP)', sub_curva(cc['pesos_fija']), tabla_curva(cc['pesos_fija']))}
{gcard('curva_cer', 'Bonos CER (ajustan por inflación)', sub_curva(cc['cer']) + ' TIR real.', tabla_curva(cc['cer']))}
</div>
{tarjeta_tasas_cortas(h)}</section>

<section id="expectativas"><div class="seccion-t"><h2>Qué descuenta el mercado</h2><p>Inflación y dólar implícitos en los precios de los bonos, comparados con el Relevamiento de Expectativas (REM) del BCRA.</p></div>
<div class="graf-grid">
{gcard('inflacion', 'Inflación de breakeven vs. REM', 'Inflación mensual que surge de comparar bonos a tasa fija contra CER. Los bonos CER ajustan con la inflación de dos meses antes: por eso la ventana de mediados de diciembre a mediados de enero mide la inflación de noviembre. Incluye una prima de riesgo: la diferencia con el REM no es solo expectativa.', tabla_inflacion(h))}
{gcard('dolar', 'Dólar oficial que descuenta el mercado', 'Comparando LECAP/BONCAP contra dólar linked del mismo vencimiento.', tabla_dolar(h))}
{gcard('carry', '¿Le gana la tasa fija al dólar? (carry)', sub_carry(carry_pesos(h)), tabla_carry(carry_pesos(h)))}
</div></section>

<section id="dolares"><div class="seccion-t"><h2>Bonos en dólares</h2><p>Rendimiento de los bonos soberanos y del BCRA según su duración, a precio cable.</p></div>
<div class="graf-grid">{gcard('usd', 'Curva soberana en dólares', html.escape(h['curva_usd']['nota']))}
{gcard('curva_dolar_linked', 'Dólar linked', sub_curva(cc['dolar_linked']) + ' TIR por encima de la devaluación.', tabla_curva(cc['dolar_linked']))}</div></section>

{seccion_calculadoras(h)}

<section id="como" class="no-print"><div class="seccion-t"><h2>Cómo se hace</h2><p>Automático, de punta a punta. La IA redacta; los números los calcula el programa y se controlan uno por uno.</p></div>
<div class="pasos">
<div class="paso"><span class="k">1</span><h4>Datos</h4><p>Todos los días, después del cierre, un programa baja precios de bonos, dólar, tasas, reservas y datos del BCRA, INDEC y mercados internacionales.</p></div>
<div class="paso"><span class="k">2</span><h4>Cálculos</h4><p>Arma las curvas, la inflación y el dólar que descuenta el mercado (breakevens) y los compara con el REM y con la semana anterior.</p></div>
<div class="paso"><span class="k">3</span><h4>Redacción con IA</h4><p>Cada viernes, Claude lee esos resultados y escribe el informe. Tiene prohibido calcular u opinar: solo describe lo que dicen los datos.</p></div>
<div class="paso"><span class="k">4</span><h4>Verificación</h4><p>Un control automático busca cada número del texto en los datos. Si uno no coincide, el informe no se publica.</p></div>
</div>
<div class="grupo-t" id="convenciones">Convenciones de cálculo</div>
<div class="card"><table class="t">
<tr><th>Qué</th><th>Cómo se calcula acá</th><th>Para comparar con otras fuentes</th></tr>
<tr><td>TIR</td><td>Efectiva anual, todos los bonos: descuenta cada pago con (1 + TIR)<sup>días/365</sup>, días corridos.</td>
<td>Bloomberg y las mesas muestran los bonos en dólares con TIR <b>semestral</b>: 2 × (√(1 + TIR) − 1). Un 15,35% efectivo es 14,8% semestral (unos 55 pb menos).</td></tr>
<tr><td>LECAP / BONCAP</td><td>TIR efectiva anual sobre el valor al vencimiento.</td><td>TEM = (1 + TIR)<sup>30/365</sup> − 1; TNA = TEM × 12. Un 30% efectivo anual es 2,18% mensual y 26,2% TNA.</td></tr>
<tr><td>CER</td><td>TIR real efectiva anual: capital ajustado por el CER de 10 días hábiles antes del pago.</td><td>Igual que las mesas.</td></tr>
<tr><td>Dólar linked</td><td>TIR efectiva anual sobre el A3500 de 3 días hábiles antes del pago.</td><td>Igual que las mesas.</td></tr>
<tr><td>Precio</td><td>Cierre de BYMA (vía data912), con intereses corridos (como se opera en Argentina), por 100 de valor nominal original.</td>
<td>Bloomberg muestra el precio <b>limpio</b> (sin corridos): la diferencia son los intereses corridos.</td></tr>
<tr><td>Bonos en dólares</td><td>Precio cable: especie D × (AL30C / AL30D). La TIR "MEP" de las calculadoras usa la especie D.</td><td>Las mesas del exterior usan precio cable.</td></tr>
<tr><td>Liquidación</td><td>T+1 hábil (plazo estándar de BYMA desde 2024), sin feriados nacionales.</td><td>Contado inmediato (T+0) cambia levemente la TIR de las letras cortas.</td></tr>
<tr><td>Duración</td><td>Modificada: Macaulay / (1 + TIR).</td><td>Bloomberg la divide por (1 + TIR semestral / 2): da más (con 15% de TIR, una duración de 4,6 acá es 4,9 en Bloomberg).</td></tr>
</table></div>
<div class="grupo-t" id="controles">Controles de los datos de esta semana</div>
<div class="card"><p style="margin:0 0 8px;color:var(--suave);font-size:13.5px">Antes de que la IA lea los datos se controla que estén al día,
que no tengan saltos raros, que el dólar coincida con otra fuente (argentinadatos.com) y que los datos sean coherentes entre sí.
Lo que no pasa un control queda fuera del informe.</p>{tabla_controles(h)}</div>
<div class="grupo-t">Informes anteriores</div><div class="card archivo">{archivo}</div></section>
<footer>Elaborado por <b>Zago Pereyra</b> · Economista (UCEMA) · Idóneo en Mercado de Capitales (CNV).
Fuentes: BYMA y data912 (precios), BCRA (A3500, tasas, reservas, REM), INDEC, JP Morgan (EMBI), Departamento del Tesoro de EE.UU. y Yahoo Finance.
Contenido informativo; no es una recomendación de inversión.</footer>
</main></body></html>""".replace('href="semanal/', f'href="{pre}semanal/') if not para_pdf else _version_pdf(h, ver, titulo, bajada, cuerpo, g)


def _version_pdf(h, ver, titulo, bajada, cuerpo, g) -> str:
    """Versión para imprimir: 2-3 páginas A4, sin navegación."""
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><style>{CSS}
@page{{size:A4;margin:14mm 13mm}} body{{background:#fff;font-size:12.5px}} .informe{{font-size:13.5px;line-height:1.55}}
.hero{{padding:0 0 10px}} .hero h1{{font-size:25px;margin:6px 0}} .hero .bajada{{font-size:14px}}
.card{{padding:14px 16px;border-radius:10px}} .grid2{{grid-template-columns:1.6fr 1fr;gap:14px}} .graf-grid{{gap:12px;margin-top:12px}}
.graf-card h3{{font-size:13px}} .graf-card .sub{{font-size:11px}} .leyenda{{font-size:10px}} .clave .v{{font-size:13px}} .clave{{padding:7px 0}}
.encab{{display:flex;justify-content:space-between;border-bottom:2px solid var(--tinta);padding-bottom:6px;margin-bottom:14px;font-size:11px;color:var(--suave)}}
.encab b{{color:var(--tinta);font-size:13px}} .sellos{{margin-top:8px}} .sello{{font-size:10.5px;padding:3px 9px}}
.salto{{break-before:page}} .card{{break-inside:avoid}}</style></head><body><div class="envoltura" style="padding:0">
<div class="encab"><b>Semanal de Renta Fija · Argentina</b><span>{h['fecha_txt']} · Zago Pereyra</span></div>
<div class="hero"><h1>{html.escape(titulo)}</h1><p class="bajada">{bajada}</p>
<div class="sellos"><span class="sello">Redactado por IA (Claude) a partir de los datos</span>
<span class="sello ok">✓ {ver['total']} datos citados, verificados en su contexto · {ver['controles_ok']} de {ver['controles_total']} controles de datos en orden</span></div></div>
<div class="grid2"><article class="card informe">{cuerpo}</article>{lateral(h)}</div>
<div class="salto"></div>
<div class="card graf-card"><h3>Cuánto ganó cada tipo de bono en la semana</h3><p class="sub">Retorno en precio, en dólares (CCL). Un punto por bono; la raya es la mediana.</p>{g['tipos']}</div>
<div class="graf-grid">
<div class="card graf-card"><h3>Curva a tasa fija</h3><p class="sub">TIR por duración; círculos vacíos: semana anterior.</p>{g['curva_pesos_fija']}</div>
<div class="card graf-card"><h3>Curva CER</h3><p class="sub">TIR real por duración.</p>{g['curva_cer']}</div>
<div class="card graf-card"><h3>Inflación de breakeven</h3><p class="sub">Mensual, bonos vs. REM (incluye prima de riesgo).</p>{g['inflacion']}</div>
<div class="card graf-card"><h3>Dólar que descuenta el mercado</h3><p class="sub">Por vencimiento, mercado vs. REM.</p>{g['dolar']}</div>
<div class="card graf-card"><h3>¿Le gana la tasa fija al dólar?</h3><p class="sub">Dólar de equilibrio de cada LECAP vs. REM y techo de la banda.</p>{g['carry']}</div>
<div class="card graf-card"><h3>Bonos en dólares</h3><p class="sub">TIR a precio cable.</p>{g['usd']}</div>
<div class="card graf-card"><h3>Dólar linked</h3><p class="sub">TIR por duración.</p>{g['curva_dolar_linked']}</div>
</div>
{tarjeta_tasas_cortas(h)}
<footer>Fuentes: BYMA, data912, BCRA, INDEC, JP Morgan, Tesoro de EE.UU., Yahoo Finance. Contenido informativo; no es recomendación de inversión.</footer>
</div></body></html>"""


def publicar_pagina(fecha: str | None = None) -> None:
    fecha = fecha or fecha_base().date().isoformat()
    ver = json.load(open(SEM / f"verificacion_{fecha}.json", encoding="utf-8"))
    if not ver["ok"]:
        print("No se publica: el informe tiene números que no están en los datos.")
        sys.exit(2)
    DOCS_SEM.mkdir(parents=True, exist_ok=True)
    (DOCS / "semanal.html").write_text(armar_pagina(fecha), encoding="utf-8")
    copia = armar_pagina(fecha).replace('href="semanal/', 'href="').replace('href="#', 'href="../semanal.html#')
    (DOCS_SEM / f"informe_{fecha}.html").write_text(copia, encoding="utf-8")
    imp = DOCS_SEM / f"_imprimir_{fecha}.html"
    imp.write_text(armar_pagina(fecha, para_pdf=True), encoding="utf-8")
    pdf = DOCS_SEM / f"informe_{fecha}.pdf"
    if os.path.exists(EDGE):
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", imp.resolve().as_uri()], check=False, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    imp.unlink(missing_ok=True)
    print("página:", DOCS / "semanal.html", "| pdf:", pdf if pdf.exists() else "NO (falta Edge)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    paso = sys.argv[1] if len(sys.argv) > 1 else "hechos"
    fecha = sys.argv[2] if len(sys.argv) > 2 else None
    if paso == "hechos":
        armar_hechos(pd.Timestamp(fecha) if fecha else None)
    elif paso == "verificar":
        sys.exit(0 if verificar(fecha)["ok"] else 1)
    elif paso == "pagina":
        publicar_pagina(fecha)
