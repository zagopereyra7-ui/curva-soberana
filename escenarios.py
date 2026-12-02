"""Modelo de escenarios macro: ecuaciones estimadas con la historia argentina, errores correlacionados y Monte Carlo.

Estructura (mensual; orden recursivo: lo de arriba afecta en el mismo mes a lo de abajo):
  externas   VIX, tasa a 10 años de EE.UU., soja: se mueven solas (con su volatilidad y correlación histórica)
  embi       riesgo país:  Δlog = c + a·Δlog VIX + b·Δ UST10 + d·Δlog reservas(t-1) + e·Δlog soja
  dev        dólar oficial: dev = c + ρ·dev(t-1) + φ·π(t-1) + λ·Δlog embi            (o lo fija el analista: crawling / salto)
  brecha     brecha:       br = c + ρ·br(t-1) + a·dev + b·Δlog embi
  pi         inflación (Phillips con traslado): π = c + a1·π(t-1) + a2·π(t-2) + b0·dev + b1·dev(t-1) + k·Δbr + h·g(t-1)
  i          tasa (BADLAR, TNA): i = c + ρ·i(t-1) + φ·π + ψ·dev
  g          actividad (EMAE): g = c + ρ·g(t-1) + β·tasa real(t-1) + γ·Δlog soja + δ·Δlog embi
  w          salarios: w = c + a·π + b·π(t-1)
  reservas   variación: supuesto del analista (media y volatilidad del régimen por defecto)

Cada ecuación se estima por MCO en cada régimen. Con pocos meses, los coeficientes se "encogen" hacia los de toda la
historia (prior con 24 meses de peso: estimador bayesiano con g-prior). Los errores de las ecuaciones, mes a mes,
dan la matriz de correlaciones: un shock de riesgo país viene con más dólar, más inflación, etc.
2007-2015 no se usa: el IPC de esos años no es confiable.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

BASE = Path(__file__).parent
REGIMENES = {
    "todo": ("Toda la historia confiable (2004-06 y 2016-26)", [("2004-02", "2006-12"), ("2016-06", "2026-12")]),
    "r0406": ("Crecimiento con superávits (2004-06)", [("2004-02", "2006-12")]),
    "r1619": ("Metas de inflación y crisis (2016-19)", [("2016-06", "2019-12")]),
    "r2023": ("Cepo (2020-23)", [("2020-01", "2023-11")]),
    "r2426": ("Programa actual (2024-26)", [("2024-01", "2026-12")]),
}
PRIOR_MESES = 24
SALTO = 12.0          # devaluación mensual (%) por encima de la cual se considera un salto discreto

ECUACIONES = {
    "embi": ["c", "dvix", "dust", "dres_1", "dsoja"],
    "dev": ["c", "dev_1", "pi_1", "dembi", "rr_1"],
    "br": ["c", "br_1", "dev", "dembi", "rr_1"],
    "pi": ["c", "pi_1", "pi_2", "dev", "dev_1", "dbr", "g_1"],
    "i": ["c", "i_1", "pi", "dev"],
    "g": ["c", "g_1", "rr_1", "dsoja", "dembi", "dev"],
    "w": ["c", "pi", "pi_1"],
}
DEP = {"embi": "dembi", "dev": "dev", "br": "br", "pi": "pi", "i": "i", "g": "g", "w": "w"}
NOMBRES = {"c": "constante", "dvix": "VIX (var. %)", "dust": "tasa EE.UU. 10a (var. pp)", "dres_1": "reservas mes anterior (var. %)",
           "dsoja": "soja (var. %)", "dev_1": "devaluación mes anterior", "pi_1": "inflación mes anterior", "pi_2": "inflación hace 2 meses",
           "dembi": "riesgo país (var. %)", "br_1": "brecha mes anterior", "dev": "devaluación del mes", "dbr": "cambio de la brecha",
           "g_1": "actividad mes anterior", "i_1": "tasa mes anterior", "pi": "inflación del mes", "rr_1": "tasa real mes anterior"}


def _meses(a: str, b: str) -> list[str]:
    y, m = map(int, a.split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def panel(S: dict) -> dict[str, dict]:
    """Variables transformadas por mes."""
    ln = lambda s, m, p: 100 * math.log(s[m] / s[p]) if m in s and p in s and s[m] > 0 and s[p] > 0 else None
    todos = _meses("2003-01", max(S["tc"]))
    P: dict[str, dict] = {}
    for k, m in enumerate(todos[1:], 1):
        p = todos[k - 1]
        x = {
            "pi": S["ipc"].get(m), "dev": ln(S["tc"], m, p), "i": S["badlar"].get(m), "g": ln(S["emae"], m, p),
            "dembi": ln(S["embi"], m, p), "dres": ln(S["reservas"], m, p), "dvix": ln(S["vix"], m, p),
            "dust": (S["ust10"][m] - S["ust10"][p]) if m in S["ust10"] and p in S["ust10"] else None,
            "dsoja": ln(S["soja"], m, p), "w": ln(S["salario"], m, p),
            "br": 100 * (S["blue"][m] / S["tc"][m] - 1) if m in S["blue"] and m in S["tc"] else None,
        }
        P[m] = x
    ms = sorted(P)
    for k, m in enumerate(ms):
        x, a, b = P[m], P.get(ms[k - 1]) if k else None, P.get(ms[k - 2]) if k > 1 else None
        for v in ("pi", "dev", "g", "dres", "br", "i"):
            x[v + "_1"] = a.get(v) if a else None
        x["pi_2"] = b.get("pi") if b else None
        x["dbr"] = x["br"] - x["br_1"] if x["br"] is not None and x["br_1"] is not None else (0.0 if x["br"] is None else None)
        if x["br"] is None:                         # sin dato de blue (antes de 2011): brecha 0
            x["br"] = x["br_1"] = 0.0
        x["rr_1"] = (a["i"] / 12 - a["pi"]) if a and a.get("i") is not None and a.get("pi") is not None else None
        x["c"] = 1.0
    return P


def _ols(y, X):
    XtX, Xty = X.T @ X, X.T @ y
    b = np.linalg.lstsq(X, y, rcond=None)[0]       # tolera columnas constantes (ej.: brecha 0 antes de 2011)
    return b, XtX, Xty


def estimar(P: dict, reg: str, pool: dict | None = None, hasta: str = "9999") -> dict:
    meses = [m for a, b in REGIMENES[reg][1] for m in _meses(a, b) if m in P and m <= hasta and not ("2020-03" <= m <= "2020-08")]   # sin los meses de la pandemia
    out, resid = {}, {}
    for eq, xs in ECUACIONES.items():
        dep = DEP[eq]
        filas = [m for m in meses if P[m].get(dep) is not None and all(P[m].get(v) is not None for v in xs)]
        if eq == "w":                                # salarios: solo desde 2016
            filas = [m for m in filas if m >= "2016-11"]
        if eq == "br":                               # brecha: solo cuando hubo dólar paralelo
            filas = [m for m in filas if m >= "2011-01"]
        if eq == "dev":                              # los saltos (devaluaciones discretas) son decisiones, no dinámica:
            filas = [m for m in filas if abs(P[m]["dev"]) <= SALTO]   # quedan como evento que elige el analista
        y = np.array([P[m][dep] for m in filas])
        X = np.array([[P[m][v] for v in xs] for m in filas])
        k, n = len(xs), len(filas)
        if n < k + 6:
            if pool:
                out[eq] = {**pool["eq"][eq], "n": n, "prestada": True}
            continue
        # regresión robusta (Huber, mínimos cuadrados reponderados): los meses extremos pesan menos
        S0 = np.array(pool["eq"][eq]["xtx_n"]) * PRIOR_MESES if pool and eq in pool["eq"] else np.zeros((k, k))
        b0 = np.array(pool["eq"][eq]["b"]) if pool and eq in pool["eq"] else np.zeros(k)
        W = np.ones(n)
        for _ in range(15):
            XtX = X.T @ (X * W[:, None])
            Xty = X.T @ (y * W)
            b = np.linalg.solve(XtX + S0, Xty + S0 @ b0) if S0.any() else np.linalg.lstsq(X * np.sqrt(W)[:, None], y * np.sqrt(W), rcond=None)[0]
            e = y - X @ b
            sc = 1.4826 * float(np.median(np.abs(e - np.median(e)))) or 1.0
            u = np.abs(e) / (1.345 * sc)
            W = np.where(u <= 1, 1.0, 1 / np.maximum(u, 1e-9))
        XtX = XtX + S0
        s2 = float((W * e) @ e) / max(1, W.sum() - k)      # varianza del error con los pesos robustos
        V = s2 * np.linalg.pinv(XtX)
        r2 = 1 - float(e @ e) / float(((y - y.mean()) ** 2).sum()) if n > 1 else 0
        out[eq] = {"x": xs, "b": b.round(5).tolist(), "se": np.sqrt(np.diag(V)).round(5).tolist(), "V": V.round(7).tolist(),
                   "s": round(math.sqrt(s2), 4), "n": n, "r2": round(r2, 3), "xtx_n": (X.T @ X / n).round(6).tolist(),
                   "desde": filas[0], "hasta": filas[-1]}
        resid[eq] = dict(zip(filas, e.tolist()))
    # externas: VIX (en nivel, vuelve a su media), tasa EE.UU. y soja, y las reservas, como "ecuaciones" sin regresores
    ext = {}
    for v in ("dvix", "dust", "dsoja", "dres"):
        filas = [m for m in meses if P[m].get(v) is not None]
        x = np.array([P[m][v] for m in filas])
        ext[v] = {"media": round(float(x.mean()), 4), "s": round(float(x.std(ddof=1)), 4), "n": len(filas)}
        resid[v] = {m: P[m][v] - x.mean() for m in filas}
    # correlación de los errores (meses con todos los datos; brecha y salarios por pares)
    orden = ["dvix", "dust", "dsoja", "dres"] + [e for e in ECUACIONES if e in resid]
    C = np.eye(len(orden))
    for a in range(len(orden)):
        for c in range(a + 1, len(orden)):
            com = sorted(set(resid[orden[a]]) & set(resid[orden[c]]))
            if len(com) > 12:
                r = float(np.corrcoef([resid[orden[a]][m] for m in com], [resid[orden[c]][m] for m in com])[0, 1])
                C[a, c] = C[c, a] = r
    # la matriz armada por pares puede no ser definida positiva: se corrige (autovalores >= 0,01)
    w, Q = np.linalg.eigh(C)
    C = Q @ np.diag(np.maximum(w, 0.01)) @ Q.T
    d = np.sqrt(np.diag(C))
    C = C / np.outer(d, d)
    return {"eq": out, "ext": ext, "orden": orden, "corr": C.round(3).tolist(), "nombre": REGIMENES[reg][0]}


# Valores de la teoría / literatura para los parámetros clave (el analista elige: historia, teoría o propio)
CALIBRACION = {
    "traslado": {"nombre": "Traslado del dólar a precios (en el mes)", "eq": "pi", "x": "dev",
                 "teoria": [("Régimen creíble, inflación baja", 0.10), ("Inflación alta (indexación)", 0.35)],
                 "nota": "El traslado cae cuando la inflación es baja y la política es creíble (Taylor 2000); en Argentina, con inflación alta, fue de 0,2 a 0,4 en el mes."},
    "inercia": {"nombre": "Inercia de la inflación", "eq": "pi", "x": "pi_1",
                "teoria": [("Baja (expectativas ancladas)", 0.40), ("Alta (contratos indexados)", 0.80)],
                "nota": "Cuánto de la inflación de un mes pasa al siguiente. Con contratos indexados (alquileres, salarios) es alta."},
    "tasa_act": {"nombre": "Tasa real → actividad", "eq": "g", "x": "rr_1", "defecto": "t0",
                 "teoria": [("Modelo de proyección del FMI (QPM)", -0.25)],
                 "nota": "Por defecto, la teoría. En la historia argentina sale positiva (tasas reales muy negativas coincidieron con crisis): es endogeneidad, no causalidad. La teoría (curva IS; Berg, Karam y Laxton 2006, FMI) dice que una tasa real más alta enfría la actividad."},
    "tasa_dolar": {"nombre": "Tasa real → dólar oficial", "eq": "dev", "x": "rr_1", "defecto": "t0",
                   "teoria": [("Paridad de tasas (moderada)", -0.30), ("Paridad de tasas (fuerte)", -0.60)],
                   "nota": "Por cada punto de tasa real mensual (unos 12 puntos anuales), cuánto baja la devaluación del mes. En la historia sale positivo porque el BCRA sube la tasa cuando el dólar ya se está yendo (causalidad inversa); la teoría (paridad de tasas: pesos que rinden más frenan la demanda de dólares) dice que es negativo."},
    "tasa_brecha": {"nombre": "Tasa real → brecha", "eq": "br", "x": "rr_1", "defecto": "t0",
                    "teoria": [("Carry en pesos", -0.50)],
                    "nota": "Por cada punto de tasa real mensual, cuántos puntos baja la brecha por mes. Mismo problema que el dólar: en la historia la tasa sube cuando la brecha ya está alta."},
    "ust_embi": {"nombre": "Tasa de EE.UU. → riesgo país", "eq": "embi", "x": "dust", "defecto": "t0",
                 "teoria": [("Uribe y Yue (2006)", 12.0)],
                 "nota": "Cuánto sube el riesgo país (%) por cada punto que sube la tasa a 10 años de EE.UU. En la historia sale negativo: la tasa de EE.UU. sube cuando el mundo crece y hay apetito por riesgo. La evidencia para emergentes (Uribe y Yue 2006) dice que una suba de tasas de EE.UU. sube los spreads."},
    "soja_act": {"nombre": "Soja → actividad", "eq": "g", "x": "dsoja", "defecto": "t0",
                 "teoria": [("Términos de intercambio", 0.02)],
                 "nota": "Puntos de crecimiento mensual por cada 1% que sube la soja (10% de suba: +0,2 puntos ese mes). Con datos mensuales el efecto casi no se ve (llega con la cosecha)."},
    "embi_act": {"nombre": "Riesgo país → actividad", "eq": "g", "x": "dembi", "defecto": "t0",
                 "teoria": [("Condiciones financieras", -0.02)],
                 "nota": "Puntos de crecimiento mensual por cada 1% que sube el riesgo país (una suba de 30%: −0,6 puntos). El crédito se encarece y se corta (Neumeyer y Perri 2005)."},
    "dev_act": {"nombre": "Devaluación → actividad", "eq": "g", "x": "dev",
                "teoria": [("Devaluación recesiva (Díaz Alejandro 1963)", -0.05)],
                "nota": "Puntos de crecimiento mensual por cada 1% de devaluación (un salto de 30%: −1,5 puntos ese mes). En Argentina las devaluaciones bajan el salario real y el consumo (Díaz Alejandro 1963; Krugman y Taylor 1978)."},
    "sal_inf": {"nombre": "Salarios: indexación a la inflación del mes anterior", "eq": "w", "x": "pi_1",
                "teoria": [("Indexación plena con rezago", 0.90), ("Paritarias anuales, sin cláusula", 0.40)],
                "nota": "Cuánto de la inflación pasada recuperan los salarios al mes siguiente."},
}


def pronostico(R: dict, est: dict, H: int = 12) -> list[float]:
    """Camino medio (sin shocks, externas quietas) de la inflación mensual: para el backtest."""
    b = {eq: dict(zip(e["x"], e["b"])) for eq, e in R["eq"].items()}
    x = {"pi_1": est["pi_1"], "pi_2": est["pi_2"], "dev_1": est["dev_1"], "br_1": est["br_1"], "i_1": est["i_1"], "g_1": est["g_1"], "dres_1": 0.0}
    out = []
    f = lambda eq, v: sum(c * v.get(k, 1.0 if k == "c" else 0.0) for k, c in b[eq].items())
    for _ in range(H):
        v = {**x, "dvix": 0.0, "dust": 0.0, "dsoja": 0.0, "rr_1": x["i_1"] / 12 - x["pi_1"]}
        v["dembi"] = f("embi", v)
        v["dev"] = f("dev", v)
        v["br"] = f("br", v) if "br" in b else 0.0
        v["dbr"] = v["br"] - x["br_1"]
        v["pi"] = f("pi", v)
        v["i"] = f("i", v)
        v["g"] = f("g", v)
        out.append(v["pi"])
        x = {"pi_1": v["pi"], "pi_2": x["pi_1"], "dev_1": v["dev"], "br_1": v["br"], "i_1": v["i"], "g_1": v["g"], "dres_1": 0.0}
    return out


def backtest(P: dict) -> dict:
    """Desde cada mes entre 2017 y hoy-12: se estima con los datos hasta ese mes (sin mirar el futuro) y se pronostica
    la inflación de los 12 meses siguientes. Se compara con lo que pasó y con un pronóstico ingenuo (los últimos 12 meses)."""
    ms = sorted(m for m in P if P[m].get("pi") is not None)
    filas = []
    for k, t in enumerate(ms):
        if t < "2017-06" or k + 12 >= len(ms) or k < 13:
            continue
        R = estimar(P, "todo", hasta=t)
        est = {"pi_1": P[t]["pi"], "pi_2": P[ms[k - 1]]["pi"], "dev_1": P[t]["dev"] or 0, "br_1": P[t]["br"] or 0, "i_1": P[t]["i"] or 0, "g_1": P[t].get("g") or 0}
        f = (math.prod(1 + v / 100 for v in pronostico(R, est)) - 1) * 100
        real = (math.prod(1 + P[m]["pi"] / 100 for m in ms[k + 1:k + 13]) - 1) * 100
        ing = (math.prod(1 + P[m]["pi"] / 100 for m in ms[k - 11:k + 1]) - 1) * 100
        filas.append([t, round(f, 1), round(real, 1), round(ing, 1)])
    def err(i, desde="0", hasta="9"):
        e = [r[i] - r[2] for r in filas if desde <= r[0] <= hasta]
        return {"medio": round(sum(e) / len(e), 1), "absoluto": round(sum(abs(x) for x in e) / len(e), 1), "n": len(e)} if e else None
    tramos = {"todo": ("0", "9"), "2017-19": ("2017", "2019-12"), "2020-23": ("2020", "2023-12"), "2024-26": ("2024", "9")}
    return {"filas": filas, "modelo": {k: err(1, *v) for k, v in tramos.items()}, "ingenuo": {k: err(3, *v) for k, v in tramos.items()}}


def estado(S: dict, P: dict) -> dict:
    """Último dato de cada variable (punto de partida de la simulación)."""
    ult = lambda s: (max(s), s[max(s)])
    ms = sorted(m for m in P if P[m].get("pi") is not None)
    m1, m2 = ms[-1], ms[-2]
    return {"mes": m1, "pi_1": P[m1]["pi"], "pi_2": P[m2]["pi"], "dev_1": P[m1]["dev"], "g_1": P[max(m for m in P if P[m].get("g") is not None)]["g"],
            "i_1": ult(S["badlar"])[1], "br_1": P[max(P)]["br"], "tc": ult(S["tc"]), "embi": ult(S["embi"]), "reservas": ult(S["reservas"]),
            "vix": ult(S["vix"]), "ust10": ult(S["ust10"]), "soja": ult(S["soja"]), "blue": ult(S["blue"]), "emae": ult(S["emae"]),
            "ipc_12": round((math.prod(1 + P[m]["pi"] / 100 for m in ms[-12:]) - 1) * 100, 2)}


def calcular() -> dict:
    import macro_datos as MD
    S = MD.cargar()
    P = panel(S)
    pool = estimar(P, "todo")
    regs = {"todo": pool}
    for r in REGIMENES:
        if r != "todo":
            regs[r] = estimar(P, r, pool)
    hist = {m: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in P[m].items() if k in ("pi", "dev", "i", "g", "dembi", "br", "w")} for m in sorted(P) if m >= "2016-01"}
    for m in hist:                                    # niveles para los gráficos
        for k, src in (("tc", "tc"), ("embi", "embi"), ("res", "reservas"), ("blue", "blue"), ("sal", "salario"), ("emae", "emae")):
            if m in S[src]:
                hist[m][k] = round(S[src][m], 2)
    rem = None
    try:
        import rem as RM
        r = RM.cargar()
        rem = {"edicion": r["edicion"], "ipc": r["total"]["ipc"], "tc": r["total"]["tc"]}
    except Exception as e:  # noqa: BLE001
        print("REM:", e)
    cal = {k: {kk: vv for kk, vv in v.items()} for k, v in CALIBRACION.items()}
    return {"regimenes": regs, "estado": estado(S, P), "nombres": NOMBRES, "historia": hist, "calibracion": cal,
            "backtest": backtest(P), "rem": rem, "actualizado": __import__("datetime").date.today().isoformat()}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    R = calcular()
    print("estado:", {k: v for k, v in R["estado"].items()})
    print("backtest modelo:", R["backtest"]["modelo"])
    print("backtest ingenuo:", R["backtest"]["ingenuo"])
    print("últimos:", R["backtest"]["filas"][-6:])
    for r, d in R["regimenes"].items():
        print("\n=====", r, d["nombre"])
        for eq, e in d["eq"].items():
            coefs = ", ".join(f"{x}={b:+.3f}({s:.3f})" for x, b, s in zip(e["x"], e["b"], e["se"]))
            print(f"  {eq:5s} n={e['n']:3d} R2={e.get('r2', 0):.2f} s={e['s']:.3f} | {coefs}")
        print("  ext:", d["ext"])
        o = d["orden"]
        C = np.array(d["corr"])
        fuertes = [(o[a], o[c], round(C[a, c], 2)) for a in range(len(o)) for c in range(a + 1, len(o)) if abs(C[a, c]) > .2]
        print("  correlaciones fuertes:", fuertes)
