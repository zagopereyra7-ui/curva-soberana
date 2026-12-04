"""Curva de bonos soberanos en dólares: TIR contra duration modificada, una curva por legislación.

Formato pedido por el usuario (20/11/2026), como el gráfico habitual de los informes:
  - eje x = duration modificada (MD), eje y = TIR;
  - curva ley Nueva York (GD) y curva ley argentina (AL + AE38), cada una con su ajuste;
  - Bonares nuevos (AO/AN) como grupo aparte: no se excluyen por "lejos de su curva", se muestran;
  - marca de los bonos que cobran TODO antes del cambio de gobierno (10/12/2027): su TIR casi no tiene
    riesgo político, es la referencia de "riesgo país sin riesgo electoral". El AO27 vence el 29/10/2027, después
    de las elecciones (24/10) pero antes de que asuma el gobierno nuevo: lo paga el gobierno actual.
Ajuste: curva logarítmica TIR = a + b·ln(MD) por mínimos cuadrados (como la línea de tendencia logarítmica de Excel), solo con
bonos líquidos. Es una guía visual, no un modelo: no se extrapola fuera del rango de cada ley.

Correr: python dolares.py  -> docs/dolares.html (o docs/dolares_preliminar.html con la rueda abierta)
"""
from __future__ import annotations

import html
import math
from datetime import date, datetime
from pathlib import Path

import numpy as np

import actualizar as A

BASE = Path(__file__).parent
# Asunciones presidenciales (10/12 cada 4 años): se usa la próxima, así la sección no queda fija en 2027.
CAMBIOS_GOBIERNO = [date(2027, 12, 10), date(2031, 12, 10), date(2035, 12, 10), date(2039, 12, 10)]
CAMBIO_GOBIERNO = next(x for x in CAMBIOS_GOBIERNO if x > date.today())
CG_TXT, CG_CORTO = CAMBIO_GOBIERNO.strftime("%d/%m/%Y"), f"dic-{CAMBIO_GOBIERNO.year}"
GRUPOS = [  # (grupo de actualizar.py, nombre, clase css, se ajusta curva)
    ("GD (ley NY)", "Globales · ley Nueva York", "ny", True),
    ("AL/AE (ley arg.)", "Bonares del canje · ley argentina", "ar", True),
    ("AO/AN (ley arg.)", "Bonares nuevos (AO/AN) · ley argentina", "ao", False),
    ("BOPREAL (BCRA)", "BOPREAL · bonos del BCRA", "bc", False),
]
# BOPREAL: condiciones de las Com. "A" 7918 (Serie 1) y 8233 (Serie 4) del BCRA. Pagan en dólares, ley argentina.
# Serie 1: 5% anual, cupones 30/4 y 31/10, amortiza 50% el 30/04/2027 y 50% el 31/10/2027.
#   Strips A/B/C tienen rescate anticipado en pesos (A3500) a opción del tenedor; el D no, por eso se grafica el D.
# Serie 4: 3% anual, cupones 30/4 y 31/10, amortiza todo el 31/10/2028 (bullet).
BOPREAL = {
    "Serie 1": {"tasa": 5.0, "amort": {date(2027, 4, 30): 50.0, date(2027, 10, 31): 50.0},
                "grafico": "BPD7", "strips": ["BPA7", "BPB7", "BPC7", "BPD7"]},
    "Serie 4": {"tasa": 3.0, "amort": {date(2028, 10, 31): 100.0},
                "grafico": "BPB8", "strips": ["BPA8", "BPB8"]},
}


def flujos_bopreal(serie: dict) -> list[tuple[date, float]]:
    """Cupones semestrales 30/4 y 31/10 sobre el residual, más amortizaciones."""
    fin = max(serie["amort"])
    fechas, y = [], 2024
    while True:
        for d in (date(y, 4, 30), date(y, 10, 31)):
            if d <= fin:
                fechas.append(d)
        if y >= fin.year:
            break
        y += 1
    residual, out = 100.0, []
    for d in fechas:
        cupon = residual * serie["tasa"] / 100 / 2
        am = serie["amort"].get(d, 0.0)
        out.append((d, cupon + am))
        residual -= am
    return out


def filas_bopreal(d: dict) -> list[dict]:
    import instrumentos as I
    filas = []
    for nombre, serie in BOPREAL.items():
        fl = flujos_bopreal(serie)
        for strip in serie["strips"]:
            p = d["precios"].get(strip + "D")
            if not p or not p.get("c"):
                continue
            try:
                tir, md = I._tir(fl, p["c"] * d.get("canje", 1.0), d["liq"])
            except ValueError:
                continue
            f = {"ticker": strip + "D", "curva": "dolares", "grupo": "BOPREAL (BCRA)", "precio": p["c"] * d.get("canje", 1.0),
                 "tir": tir * 100, "md": md, "vto": max(serie["amort"]).isoformat(), "var": p.get("pct_change") or 0.0}
            f["spread"], f["ops"], _, _ = A.liquidez(p)
            # En el gráfico va un solo strip por serie (el resto rinde casi igual y se superpondría); todos van en la tabla.
            f["revisar"] = strip != serie["grafico"]
            f["motivo"] = None if not f["revisar"] else ("mismo bono con rescate anticipado en pesos" if nombre == "Serie 1" else "otro strip de la misma serie")
            f["solo_tabla"] = f["revisar"]
            filas.append(f)
    return filas
PARES = [("GD29", "AL29"), ("GD30", "AL30"), ("GD35", "AL35"), ("GD38", "AE38"), ("GD41", "AL41")]


def pct(v, dec=2) -> str:
    return "–" if v is None else f"{v:.{dec}f}%".replace(".", ",")


def num(v, dec=2) -> str:
    return "–" if v is None else f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def ultimo_pago(f: dict) -> date:
    return date.fromisoformat(f["vto"])


def ajuste(puntos: list[tuple[float, float]]):
    """Curva TIR = a + b·ln(MD), como la que usa el mercado: sube (o baja) y se aplana con el plazo, sin la joroba
    de la parábola, que en la punta larga se doblaba hacia abajo sin que ningún bono lo justificara."""
    puntos = [p for p in puntos if p[0] > 0]
    if len(puntos) < 2:
        return None
    x = np.array([p[0] for p in puntos])
    y = np.array([p[1] for p in puntos])
    coef = np.polyfit(np.log(x), y, 1)
    return {"coef": coef, "desde": float(x.min()), "hasta": float(x.max()),
            "rmse": float(np.sqrt(np.mean((np.polyval(coef, np.log(x)) - y) ** 2)))}


def _ns_base(x, lam):
    x = np.asarray(x, dtype=float) / lam
    f1 = (1 - np.exp(-x)) / x
    return f1, f1 - np.exp(-x)


def ajuste_ns(grupos: dict[str, list[tuple[float, float]]]) -> dict[str, dict]:
    """Nelson-Siegel conjunto para las dos leyes: la MISMA forma (pendiente y curvatura) y un nivel distinto por ley.
    TIR = b0_ley + b1·f1(MD/λ) + b2·f2(MD/λ). Con 5-6 bonos por ley, un NS separado (4 parámetros) pasaría casi por
    todos los puntos y no serviría para ver caros y baratos; juntando las leyes son 11 bonos para 4 parámetros + λ.
    λ se elige por grilla (mínimo error cuadrático). La diferencia de nivel entre leyes es la prima por legislación del modelo."""
    nombres = [g for g, pts in grupos.items() if len(pts) >= 2]
    if not nombres:
        return {}
    xs, ys, filas = [], [], []  # noqa
    for i, g in enumerate(nombres):
        for x, y in grupos[g]:
            if x > 0:
                xs.append(x); ys.append(y); filas.append(i)
    xs, ys = np.array(xs), np.array(ys)
    mejor = None
    # Con MD entre 1 y 5 años λ casi no está identificado: λ libre da niveles de largo plazo negativos o de 10x.
    # Restricción económica: λ entre 1 y 6 años y nivel de largo plazo (b0) positivo en todas las leyes.
    for lam in np.arange(1.0, 6.01, 0.1):
        f1, f2 = _ns_base(xs, lam)
        M = np.column_stack([np.eye(len(nombres))[filas], f1, f2])
        coef, *_ = np.linalg.lstsq(M, ys, rcond=None)
        sse = float(np.sum((M @ coef - ys) ** 2))
        if min(coef[:len(nombres)]) <= 0:
            continue
        if mejor is None or sse < mejor[0]:
            mejor = (sse, lam, coef)
    if mejor is None:
        return {}
    _, lam, coef = mejor
    out = {}
    for i, g in enumerate(nombres):
        pts = [p for p in grupos[g] if p[0] > 0]
        a = {"ns": (float(coef[i]), float(coef[-2]), float(coef[-1]), float(lam)),
             "desde": min(p[0] for p in pts), "hasta": max(p[0] for p in pts)}
        a["rmse"] = float(np.sqrt(np.mean([(en_curva(a, x) - y) ** 2 for x, y in pts])))
        out[g] = a
    return out


def en_curva(a: dict, md: float) -> float:
    """TIR de la curva ajustada a esa duration."""
    if "ns" in a:
        b0, b1, b2, lam = a["ns"]
        f1, f2 = _ns_base([md], lam)
        return float(b0 + b1 * f1[0] + b2 * f2[0])
    return float(np.polyval(a["coef"], np.log(md)))


def svg(series: list[dict], eje_x: str = "duration modificada (años)") -> str:
    W, H, ml, mr, mt, mb = 700, 380, 52, 18, 16, 44
    pts = [(f["md"], f["tir"]) for s in series for f in s["bonos"] if not f.get("solo_tabla")]
    if not pts:
        return ""
    xmax = math.ceil(max(p[0] for p in pts) + 0.4)
    ymin = math.floor(min(min(p[1] for p in pts) - 1, 0))
    ymax = math.ceil(max(p[1] for p in pts) + 1)
    X = lambda v: ml + v / xmax * (W - ml - mr)
    Y = lambda v: mt + (ymax - v) / (ymax - ymin) * (H - mt - mb)
    g = [f'<svg viewBox="0 0 {W} {H}" class="graf" role="img" aria-label="TIR contra duration modificada">']
    paso = 2 if ymax - ymin > 10 else 1
    v = ymin
    while v <= ymax:
        g.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>'
                 f'<text x="{ml - 6}" y="{Y(v) + 4:.1f}" class="eje" text-anchor="end">{v:g}%</text>')
        v += paso
    for d in range(0, xmax + 1):
        g.append(f'<text x="{X(d):.1f}" y="{H - mb + 16}" class="eje" text-anchor="middle">{d}</text>')
    g.append(f'<text x="{(ml + W - mr) / 2}" y="{H - 8}" class="eje" text-anchor="middle">{eje_x}</text>')
    for s in series:
        a = s.get("ajuste")
        if a:
            xs = np.linspace(a["desde"], a["hasta"], 40)
            g.append(f'<polyline class="linea {s["clase"]}" points="' +
                     " ".join(f"{X(x):.1f},{Y(en_curva(a, x)):.1f}" for x in xs) + '"/>')
    puestas: list[tuple[float, float]] = []

    def lugar(x: float, y: float) -> tuple[float, float, str]:
        """Etiqueta al costado del punto, en la primera posición que no pisa a otra."""
        for dx, dy, anc in ((7, -7, "start"), (7, 13, "start"), (-7, -7, "end"), (-7, 13, "end"), (7, 25, "start"), (-7, 25, "end")):
            cx = x + dx + (18 if anc == "start" else -18)
            if all(abs(cx - px) > 34 or abs(y + dy - py) > 11 for px, py in puestas):
                puestas.append((cx, y + dy))
                return x + dx, y + dy, anc
        return x + 7, y - 7, "start"

    for s in series:
        for f in s["bonos"]:
            if f.get("solo_tabla"):
                continue
            fuera = " fuera" if f["revisar"] else ""
            elec = f'<circle cx="{X(f["md"]):.1f}" cy="{Y(f["tir"]):.1f}" r="9" class="elec"/>' if f["antes_elecciones"] else ""
            lx, ly, anc = lugar(X(f["md"]), Y(f["tir"]))
            g.append(f'{elec}<circle cx="{X(f["md"]):.1f}" cy="{Y(f["tir"]):.1f}" r="5" class="pt {s["clase"]}{fuera}">'
                     f'<title>{f["ticker"]}: TIR {f["tir"]:.2f}%, MD {f["md"]:.2f}{" (poca liquidez)" if f["revisar"] else ""}</title></circle>'
                     f'<text x="{lx:.1f}" y="{ly:.1f}" class="lbl" text-anchor="{anc}">{f["ticker"]}</text>')
    g.append("</svg>")
    return "".join(g)


HISTORIAL = BASE / "datos" / "dolares_historial.csv"


def guardar_historial(cierre: str, filas: list[dict]) -> None:
    """Una fila por bono y día de cierre (reemplaza la del mismo día). Es la base de las variaciones de TIR."""
    import csv
    viejas = []
    if HISTORIAL.exists():
        with open(HISTORIAL, encoding="utf-8") as fh:
            viejas = [r for r in csv.DictReader(fh) if r["fecha"] != cierre]
    nuevas = [{"fecha": cierre, "ticker": f["ticker"], "grupo": f["grupo"], "precio": f"{f['precio']:.4f}",
               "tir": f"{f['tir']:.4f}", "md": f"{f['md']:.4f}", "ops": "" if f.get("ops") is None else f["ops"],
               "spread": "" if f.get("spread") is None else f"{f['spread']:.3f}"} for f in filas]
    with open(HISTORIAL, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "ticker", "grupo", "precio", "tir", "md", "ops", "spread"], restval="")
        w.writeheader()
        w.writerows(viejas + nuevas)


def movimientos(filas: list[dict]) -> str:
    """Variación de precio (data912, especie D) a 1 rueda, 1 semana y 1 mes, y de TIR con el historial propio."""
    import csv
    import json as _json
    import urllib.request
    tir_vieja: dict[str, dict[str, float]] = {}
    if HISTORIAL.exists():
        with open(HISTORIAL, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                tir_vieja.setdefault(r["ticker"], {})[r["fecha"]] = float(r["tir"])
    out = []
    for f in sorted([f for f in filas if not f.get("solo_tabla")], key=lambda f: (f["grupo"], f["md"])):
        try:
            h = _json.load(urllib.request.urlopen(urllib.request.Request(f"https://data912.com/historical/bonds/{f['ticker'] if f['ticker'].endswith('D') else f['ticker'] + 'D'}",
                                                                          headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
            c = [x["c"] for x in h if x.get("c")] if isinstance(h, list) else []
        except Exception:  # noqa: BLE001
            c = []
        var = lambda n: (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n else None
        tv = tir_vieja.get(f["ticker"], {})
        fechas = sorted(k for k in tv if k < max(tv, default=""))
        dtir = (f["tir"] - tv[fechas[-1]]) * 100 if fechas else None
        out.append((f, var(1), var(5), var(21), dtir))
    if not out:
        return ""
    cel = lambda v, suf="%": '<td class="n">–</td>' if v is None else f'<td class="n {"pos" if v > 0 else "neg" if v < 0 else ""}">{v:+.1f}{suf}</td>'.replace(".", ",")
    celp = lambda v: '<td class="n">–</td>' if v is None else f'<td class="n">{v:+.0f} pb</td>'
    filas_html = "".join(f'<tr><td><b>{f["ticker"]}</b></td><td class="n">{pct(f["tir"])}</td>{celp(dt)}{cel(a)}{cel(b)}{cel(m)}</tr>' for f, a, b, m, dt in out)
    return ('<details class="detalle"><summary>Movimientos: 1 rueda, 1 semana, 1 mes</summary><div class="tabla"><table><tr><th>Bono</th><th class="n">TIR</th>'
            '<th class="n">Δ TIR (rueda)</th><th class="n">Precio 1 rueda</th><th class="n">1 semana</th><th class="n">1 mes</th></tr>'
            f'{filas_html}</table></div><p class="mut">Precio en dólares MEP (especie D, data912). Δ TIR contra el último cierre guardado en el historial propio (desde el 30/11/2026).</p></details>')


def seccion_salto(filas: list[dict]) -> str:
    """El salto de diciembre de 2027: bonos que cobran todo con el gobierno actual contra los que dependen del siguiente.
    Tasa forward entre dos bonos (aprox. con duration de Macaulay ≈ MD × (1 + TIR)): ((1+y2)^D2 / (1+y1)^D1)^(1/(D2−D1)) − 1."""
    liq = [f for f in filas if not f.get("solo_tabla") and not (f["revisar"] and not f["grupo"].startswith("AO"))]
    # Mismo emisor (Tesoro), misma ley y bullet: AO27 contra AO28/AO29/AN29. BOPREAL (BCRA) y Bonares que amortizan
    # (AL29/AL30) mezclan otros riesgos y con duration tan parecida el forward se dispara: quedan como referencia.
    antes = sorted([f for f in liq if f["antes_elecciones"] and f["grupo"].startswith("AO")], key=lambda f: f["md"])
    despues = sorted([f for f in liq if not f["antes_elecciones"] and f["grupo"].startswith("AO")], key=lambda f: f["md"])
    ref = [f for f in liq if f["grupo"].startswith("BOPREAL")]
    if not antes or not despues:
        return ""
    dur = lambda f: f["md"] * (1 + f["tir"] / 100)
    filas_html, fwds = "", []
    for a in antes:
        for b in despues:
            if dur(b) - dur(a) < 0.15:
                continue
            fw = (((1 + b["tir"] / 100) ** dur(b) / (1 + a["tir"] / 100) ** dur(a)) ** (1 / (dur(b) - dur(a))) - 1) * 100
            fwds.append(fw)
            filas_html += (f'<tr><td>{a["ticker"]} → {b["ticker"]}</td><td class="n">{pct(a["tir"])}</td><td class="n">{pct(b["tir"])}</td>'
                           f'<td class="n">{(b["tir"] - a["tir"]) * 100:+.0f} pb</td><td class="n"><b>{pct(fw)}</b></td></tr>')
    pa = sum(f["tir"] for f in antes) / len(antes)
    pd = sum(f["tir"] for f in despues) / len(despues)
    fw_med = sorted(fwds)[len(fwds) // 2] if fwds else None
    n_antes, n_desp = "/".join(f["ticker"] for f in antes), "/".join(f["ticker"] for f in despues)
    return f"""<h2 id="salto">Riesgo político: el salto de diciembre de {CAMBIO_GOBIERNO.year}</h2>
<p class="lead">TIR en dólar cable. Los bonos que cobran todo antes del cambio de gobierno ({CG_TXT}) ({n_antes}) rinden <b>{pct(pa)}</b>; los Bonares que
vencen después ({n_desp}), <b>{pct(pd)}</b> en promedio. La tasa implícita para el tramo posterior a {CAMBIO_GOBIERNO.year} (forward) es
<b>{pct(fw_med)}</b> (mediana de los pares): eso es lo que el mercado cobra por el riesgo de continuidad, no por la duration.</p>
<div class="tabla"><table><tr><th>Par (antes → después)</th><th class="n">TIR antes</th><th class="n">TIR después</th><th class="n">Diferencia</th><th class="n">Forward del tramo</th></tr>{filas_html}</table></div>
<p class="mut">Solo Bonares bullet del Tesoro (mismo emisor y ley). Referencia BCRA: {", ".join(f'{f["ticker"]} {pct(f["tir"])}' for f in ref) or "–"}. Duration de Macaulay aproximada = MD × (1 + TIR).
El forward supone reinversión a la TIR de cada bono; con amortizaciones parciales es una aproximación. Seguir su evolución: si baja, el mercado le asigna menos riesgo al cambio de gobierno.</p>"""


def armar(d: dict, preliminar: bool) -> str:
    filas = [f for f in d["filas"] if f["curva"] == "dolares" and f.get("tir") is not None and f.get("md")]
    try:
        filas += filas_bopreal(d)
    except Exception as e:  # noqa: BLE001  (sin BOPREAL la página sale igual)
        print("BOPREAL:", e)
    for f in filas:
        f["antes_elecciones"] = ultimo_pago(f) < CAMBIO_GOBIERNO
        # AO/AN: grupo propio, no se los saca por "lejos de su curva" (es justamente lo que se quiere mostrar)
        if f["grupo"].startswith("AO") and (f.get("motivo") or "").startswith("Lejos"):
            f["revisar"], f["motivo"] = False, None
    series = []
    ns = ajuste_ns({g: [(f["md"], f["tir"]) for f in filas if f["grupo"] == g and not f["revisar"]] for g, _, _, aj in GRUPOS if aj})
    for grupo, nombre, clase, ajusta in GRUPOS:
        bonos = sorted([f for f in filas if f["grupo"] == grupo], key=lambda f: f["md"])
        series.append({"grupo": grupo, "nombre": nombre, "clase": clase, "bonos": bonos, "ajuste": ns.get(grupo)})
    if not preliminar and A.rueda_cerrada():   # con 'publicar ahora' (rueda abierta) no se guarda
        guardar_historial(d["cierre"], filas)
    movs = movimientos(filas)
    salto = seccion_salto(filas)
    tir = {f["ticker"]: f for f in filas}

    def fila(f, s):
        estado = ("No se grafica: " + html.escape(f["motivo"])) if f.get("solo_tabla") else "Fuera del ajuste: " + html.escape(f.get("motivo") or "") if f["revisar"] else (f"Cobra todo antes del cambio de gobierno ({CG_TXT})" if f["antes_elecciones"] else "")
        a = s.get("ajuste")
        dist = "" if not a or f["revisar"] else f'{(f["tir"] - en_curva(a, f["md"])) * 100:+.0f} pb'
        return (f'<tr class="{"gris" if f["revisar"] else ""}"><td><b>{f["ticker"]}</b></td><td>{date.fromisoformat(f["vto"]):%d/%m/%Y}</td>'
                f'<td class="n">{num(f["precio"])}</td><td class="n">{pct(f["tir"])}</td><td class="n">{pct(f.get("tir_mep"))}</td><td class="n">{num(f["md"])}</td>'
                f'<td class="n">{dist}</td><td class="n">{f.get("ops") or 0}</td><td class="n">{pct(f.get("spread"))}</td><td>{estado}</td></tr>')

    tablas = ""
    for s in series:
        if not s["bonos"]:
            continue
        r = f' · ajuste con error medio de {s["ajuste"]["rmse"] * 100:.0f} pb' if s.get("ajuste") else " · sin curva ajustada: pocos bonos y vencimientos muy distintos"
        tablas += (f'<h3><span class="dot {s["clase"]}"></span>{s["nombre"]}<span class="mut">{r}</span></h3>'
                   '<div class="tabla"><table><tr><th>Bono</th><th>Vence</th><th class="n">Precio (US$ cable)</th><th class="n">TIR cable</th><th class="n">TIR MEP</th>'
                   '<th class="n">MD</th><th class="n">vs. su curva</th><th class="n">Operaciones</th><th class="n">Entre puntas</th><th></th></tr>'
                   + "".join(fila(f, s) for f in s["bonos"]) + "</table></div>")

    pares = ""
    for ny, ar in PARES:
        if ny in tir and ar in tir:
            dif = (tir[ar]["tir"] - tir[ny]["tir"]) * 100
            pares += f'<tr><td>{ny} / {ar}</td><td class="n">{pct(tir[ny]["tir"])}</td><td class="n">{pct(tir[ar]["tir"])}</td><td class="n">{dif:+.0f} pb</td></tr>'

    prima_ns = (f'{(ns["AL/AE (ley arg.)"]["ns"][0] - ns["GD (ley NY)"]["ns"][0]) * 100:+.0f} pb'
                if "AL/AE (ley arg.)" in ns and "GD (ley NY)" in ns else "–")
    lam_txt = next((f'{a["ns"][3]:.1f}'.replace(".", ",") for a in ns.values()), "–")
    leyenda = "".join(f'<span class="ley"><span class="dot {s["clase"]}"></span>{s["nombre"]}</span>' for s in series if s["bonos"])
    cierre = date.fromisoformat(d["cierre"]).strftime("%d/%m/%Y")
    aviso = '<div class="aviso">Vista preliminar con precios de una rueda abierta: no es la versión publicada.</div>' if preliminar else ""
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Curva soberana en dólares</title>
<style>
:root{{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a66;--line:#e4e1da;--card:#fff;--ny:#c8321e;--ar:#1f5fa8;--ao:#7b3fa0;--bc:#0e8fa3;--warn:#b45309}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#151514;--fg:#ecebe7;--mut:#9d9b95;--line:#2f2e2b;--card:#1d1c1a;--ny:#ef6a55;--ar:#6ea6e6;--ao:#b98ae0;--bc:#4cc3d4}}}}
:root[data-theme="dark"]{{--bg:#151514;--fg:#ecebe7;--mut:#9d9b95;--line:#2f2e2b;--card:#1d1c1a;--ny:#ef6a55;--ar:#6ea6e6;--ao:#b98ae0;--bc:#4cc3d4}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:960px;margin:0 auto;padding:24px 16px 60px}}
h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:19px;margin:36px 0 6px;padding-top:8px;border-top:1px solid var(--line)}} h3{{font-size:16px;margin:22px 0 4px}}
h3 .mut{{font-weight:400;margin-left:6px}} .mut{{color:var(--mut);font-size:13px}}
.tabla{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0}}
th,td{{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}} th{{font-size:12px;color:var(--mut);font-weight:600}}
td.n,th.n{{text-align:right;white-space:nowrap}} tr.gris td{{color:var(--mut)}}
.graf{{width:100%;height:auto;background:var(--card);border:1px solid var(--line);border-radius:10px;margin:8px 0}}
.grid{{stroke:var(--line)}} .eje{{fill:var(--mut);font-size:11px}} .lbl{{fill:var(--fg);font-size:10px}}
.linea{{fill:none;stroke-width:2.2}} .linea.ny{{stroke:var(--ny)}} .linea.ar{{stroke:var(--ar)}}
.pt.ny,.dot.ny{{fill:var(--ny);background:var(--ny)}} .pt.ar,.dot.ar{{fill:var(--ar);background:var(--ar)}} .pt.ao,.dot.ao{{fill:var(--ao);background:var(--ao)}} .pt.bc,.dot.bc{{fill:var(--bc);background:var(--bc)}}
.pt.fuera{{fill:var(--bg);stroke:var(--mut);stroke-width:1.5}} .elec{{fill:none;stroke:var(--warn);stroke-width:1.5;stroke-dasharray:3 2}}
.dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:middle}}
.ley{{margin-right:16px;font-size:13px;white-space:nowrap}} .ley .anillo{{display:inline-block;width:12px;height:12px;border-radius:50%;border:1.5px dashed var(--warn);margin-right:6px;vertical-align:middle}}
.aviso{{background:var(--warn);color:#fff;padding:8px 16px;font-weight:600}}
.detalle{{margin:36px 0 0;border-top:1px solid var(--line);padding-top:16px}}
.detalle summary{{display:inline-block;cursor:pointer;list-style:none;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:9px 16px;font-weight:600}}
.detalle summary::-webkit-details-marker{{display:none}} .detalle summary::before{{content:"▸ ";color:var(--mut)}}
.detalle[open] summary::before{{content:"▾ "}} .detalle summary:hover{{border-color:var(--mut)}}
.toggle{{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:10px 0 0}} .toggle button{{font:inherit;font-size:13px;padding:6px 12px;border:0;background:var(--card);color:var(--fg);cursor:pointer}} .toggle button.on{{background:var(--fg);color:var(--bg)}}
.nota{{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--warn);border-radius:8px;padding:10px 14px;margin:12px 0}}
td.pos{{color:var(--gana,#2f8a4e)}} td.neg{{color:var(--pierde,#c8321e)}}
</style></head><body>{aviso}<main>
<h1>Curva de bonos soberanos en dólares</h1>
<div class="mut">Precios de cierre del {cierre} (data912; precio cable implícito: especie en dólar MEP × AL30C/AL30D, como Bloomberg) · generado {datetime.now():%d/%m/%Y %H:%M}</div>

<h2>Rendimiento contra duration</h2>
<div>{leyenda}<span class="ley"><span class="anillo"></span>cobra todo antes del cambio de gobierno ({CG_CORTO})</span></div>
{svg(series)}
<p class="mut">TIR efectiva anual a precio cable (D × AL30C/AL30D); Bloomberg la publica semestral (~50 pb menos). Eje x: duration modificada.
Curvas: Nelson-Siegel conjunto (misma forma, nivel propio por ley; λ = {lam_txt}), solo bonos líquidos. Residuo = TIR − curva: positivo = barato contra sus vecinos.
Círculo vacío = fuera del ajuste por liquidez; anillo = cobra todo antes del {CG_TXT}.</p>
{movs}

<h2>Ley Nueva York contra ley argentina</h2>
<p class="mut">Mismo flujo, distinta ley: la prima del Bonar paga la menor protección en una reestructuración (sin cláusulas de jurisdicción
extranjera). El AL30 tiene además demanda por su uso para operar MEP/CCL, que le baja la TIR. Prima del modelo (diferencia de nivel NS): {prima_ns}.</p>
<div class="tabla"><table><tr><th>Par</th><th class="n">TIR ley NY</th><th class="n">TIR ley arg.</th><th class="n">Prima ley arg.</th></tr>{pares}</table></div>

{salto}
<details class="detalle"><summary>Ver el detalle bono por bono</summary>
<p class="mut">Precio, TIR, duration, distancia a su curva y liquidez de cada bono, agrupados por ley. <b>TIR cable</b>: precio de la especie D
pasado a dólar cable con AL30C/AL30D (convención Bloomberg; es la que se usa en curvas, spreads y comparaciones con el EMBI). <b>TIR MEP</b>: lo que gana
quien compra con dólares MEP y cobra en el país; difiere de la cable por la brecha MEP/CCL, y la diferencia pesa más cuanto más corto es el bono.</p>
{tablas}
</details>
</main></body></html>"""


def main() -> None:
    preliminar = not A.rueda_cerrada()
    d = A.cargar()
    destino = BASE / "docs" / ("dolares_preliminar.html" if preliminar else "dolares.html")
    destino.write_text(armar(d, preliminar), encoding="utf-8")
    print("página:", destino.name)


if __name__ == "__main__":
    main()
