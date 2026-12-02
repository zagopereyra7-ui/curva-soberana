"""Stock de deuda AL DÍA, calendario de los próximos 90 días y rollover de cada licitación (Monitor de deuda pública,
pedido 02/12/2026 después de la crítica "como jefe del área de deuda": los datos trimestrales tenían 5 meses).

Cómo:
  - Parte del stock oficial instrumento por instrumento (Secretaría de Finanzas, último trimestre; deuda_datos.py).
  - Cada comunicado de resultado de licitación (fuentes/resultados, los baja resultados_licitacion.py) trae, por
    instrumento, el "VNO Total en Circulación" después de la licitación: se toma el último de cada uno. Así entran las
    LECAP, BONCAP, CER, TAMAR, dólar linked y duales emitidas después del cierre del trimestre.
  - Lo que ya venció se saca. Los montos en pesos se pasan a dólares al A3500 de hoy (los del trimestre, primero a pesos
    al A3500 de esa fecha).
  - Valor de hoy: valor nominal por el precio de mercado (data912) cuando cotiza; si no, el valor nominal.
  - Rollover de cada licitación: valor efectivo adjudicado contra lo que vencía en los 7 días siguientes (valor nominal
    en circulación por el valor al vencimiento: en LECAP y BONCAP, capitalizado a la TEM de emisión).
Correr: python stock_diario.py (imprime el resumen y las últimas licitaciones).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
DIR = BASE / "fuentes" / "resultados"
MESES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
MONEY = re.compile(r"^(\$|USD)\s*([\d.]+(?:,\d+)?)\s*\|?$")


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def _fecha_texto(t: str) -> date | None:
    m = re.search(r"(\d{1,2}) de (" + "|".join(MESES) + r") de (\d{4})", t.lower())
    return date(int(m.group(3)), MESES[m.group(2)], int(m.group(1))) if m else None


def leer_comunicados() -> list[dict]:
    """Una entrada por comunicado: fecha, totales y, por instrumento, VNO adjudicado, valor efectivo y VNO en circulación."""
    out = []
    for f in sorted(DIR.glob("*.txt")):
        t = f.read_text(encoding="utf-8", errors="ignore")
        lineas = [x.strip() for x in t.splitlines() if x.strip()]
        fecha = next((_fecha_texto(x) for x in lineas[:15] if _fecha_texto(x)), None)
        if not fecha:
            continue
        m = re.search(r"adjudic\w* un total de valor efectivo (?:de )?(?:\$|VN)\s*([\d.,]+)\s*(billones|millones)", t)
        total = (_num(m.group(1)) * (1e6 if m.group(2) == "billones" else 1)) if m else None    # millones de pesos
        mo = re.search(r"ofertas por un total de valor efectivo (?:de )?(?:\$|VN)\s*([\d.,]+)\s*(billones|millones)", t)
        ofertado = (_num(mo.group(1)) * (1e6 if mo.group(2) == "billones" else 1)) if mo else None
        ins, seccion, conv = [], "", False
        for i, x in enumerate(lineas):
            if re.match(r"^[a-z]\) Instrumento", x):
                seccion = x.lower()
            if re.match(r"^[A-Z]\) Licitaci[oó]n (por|de) (la )?conversi", x) or x.upper().startswith("CONVERSIÓN"):
                conv = True                         # lo que sigue es un canje, no la licitación por efectivo
            mt = re.search(r"\(([A-Z0-9]{4,6})\s*[–-]\s*(nueva|reapertura)", x)
            sin_tk = None
            if not mt:                              # instrumento nuevo todavía sin ticker: "(nuevo)" / "(nueva)"
                sin_tk = re.search(r"\((nuev[oa])\)", x)
                if not sin_tk or not _fecha_texto(x):
                    continue
            celdas = []
            for y in lineas[i + 1:i + 12]:
                if re.search(r"\([A-Z0-9]{4,6}\s*[–-]|\(nuev[oa]\)", y) or y.startswith("(*)"):
                    break
                mm = MONEY.match(y)
                if mm:
                    celdas.append((mm.group(1), _num(mm.group(2))))
                elif re.match(r"^[\d.,]+%\s*\|?$", y):
                    celdas.append(("%", _num(y.rstrip("|% ").strip())))
            plata = [c for c in celdas if c[0] != "%"]
            pct = [c[1] for c in celdas if c[0] == "%"]
            if len(plata) < 3:
                continue
            vto = _fecha_texto(x)
            dl_nombre = bool(re.search(r"VINCULAD|LINKED|DUAL", x.upper()))
            usd_puro = plata[2][0] == "USD" and not re.search(r"VINCULAD|LINKED|DUAL", x.upper())
            moneda = "usd" if usd_puro else "usd" if plata[-1][0] == "USD" and "linked" not in seccion and "dual" not in seccion and not dl_nombre else \
                     "dl" if plata[-1][0] == "USD" else "cer" if "cer" in seccion or "CER" in x else "tamar" if "tamar" in seccion or "TAMAR" in x else "fija"
            tk = mt.group(1) if mt else ("DUAL" if "DUAL" in x.upper() else "NUEVO") + " " + vto.strftime("%d/%m/%y")
            out_i = {"ticker": tk, "nueva": (mt.group(2) == "nueva") if mt else True, "sin_ticker": not mt, "canje": conv, "nombre": x.split("(")[0].strip(), "vto": vto.isoformat() if vto else None,
                     "moneda": moneda, "vno_adj": plata[1][1], "ve_adj": plata[2][1] if plata[2][0] == "$" else None, "vno_circ": plata[-1][1],
                     "tem": _tem(pct) if moneda == "fija" else None,
                     # para el informe de la licitación: lo ofertado, la TIREA de corte y si hubo prorrateo
                     "vno_of": plata[0][1], "tirea": pct[-1] if pct else None, "ve_mon": plata[2][0],
                     "prorrateo": "(***)" in x or "prorrat" in " ".join(lineas[i + 1:i + 9]).lower()}
            ins.append(out_i)
        if ins:
            mn = re.search(r"Cantidad de Ofertas Recibidas\s*\|\s*([\d.]+)\s*\|(?:\s*([\d.]+)\s*\|)?(?:\s*([\d.]+)\s*\|)?", t)
            n_of = int(_num([g for g in mn.groups() if g][-1])) if mn else None
            mtc = re.search(r"Pesos\s*/\s*USD\s*([\d.]+,\d+)", t)
            out.append({"fecha": fecha.isoformat(), "archivo": f.name, "total_ve": total, "ofertado_ve": ofertado, "instrumentos": ins,
                        "ofertas": n_of, "tc": _num(mtc.group(1)) if mtc else None, "titulo": lineas[3] if len(lineas) > 3 else ""})
    return sorted(out, key=lambda c: c["fecha"])


def _tem(pct: list) -> float | None:
    """TEM de la LECAP/BONCAP: si el comunicado la trae (< 6% mensual) se usa; si solo trae la TIREA, se deriva."""
    if not pct:
        return None
    tem = next((p for p in pct if p < 6), None)
    if tem is not None:
        return tem
    return ((1 + pct[0] / 100) ** (1 / 12) - 1) * 100


def _a3500(desde: str, hasta: str) -> dict:
    import instrumentos as I
    return {k.isoformat(): v for k, v in I.serie_bcra(5, desde, hasta).items()}


def armar(dd: dict, sim: dict | None) -> dict:
    hoy = date.today()
    com = leer_comunicados()
    tc = _a3500("2026-01-01", hoy.isoformat())
    tc_hoy = tc[max(tc)]
    corte = dd.get("periodo")                      # "2do. Trim. 2026" -> fin del trimestre
    mt = re.search(r"(\d)\w*\.? Trim\. (\d{4})", corte or "")
    fin_trim = date(int(mt.group(2)), int(mt.group(1)) * 3, 30 if int(mt.group(1)) in (2, 3) else 31) if mt else date(hoy.year, 6, 30)
    tc_trim = tc[max(k for k in tc if k <= fin_trim.isoformat())]
    act = {a["id"]: a for a in (sim or {}).get("activos", [])}
    # 1) último VNO en circulación de cada instrumento según las licitaciones posteriores al cierre del trimestre
    ultimo, emision = {}, {}
    for c in com:
        for x in c["instrumentos"]:
            if x.get("sin_ticker"):
                continue
            if x["nueva"] and x["ticker"] not in emision:
                emision[x["ticker"]] = (c["fecha"], x.get("tem"))
            if c["fecha"] > fin_trim.isoformat():
                ultimo[x["ticker"]] = {**x, "fecha_dato": c["fecha"]}
    # 2) stock: instrumentos del trimestre (con ticker) actualizados + los nuevos de las licitaciones
    stock, vistos = [], set()
    for x in dd["instrumentos"]:
        if not x.get("vencimiento") or x["vencimiento"] < hoy.isoformat():
            continue
        tk = x.get("ticker")
        if tk and tk in ultimo:
            continue                                # lo toma la parte de licitaciones
        usd = x["moneda"] in ("Dólares", "Euros", "Yenes", "Dólar linked")
        valor = x["vn_actualizado"] if usd else x["vn_actualizado"] * tc_trim / tc_hoy
        stock.append({"ticker": tk or "", "nombre": x["nombre"], "moneda": x["moneda"], "vto": x["vencimiento"], "usd_hoy": round(valor, 1),
                      "dentro_del_estado": x["dentro_del_estado"], "fuente": f"Secretaría de Finanzas ({dd.get('periodo')})"})
        if tk:
            vistos.add(tk)
    nombres = {"fija": "Pesos (tasa fija)", "tamar": "Pesos (tasa variable)", "cer": "CER", "dl": "Dólar linked", "usd": "Dólares"}
    for tk, x in ultimo.items():
        if not x["vto"] or x["vto"] < hoy.isoformat():
            continue
        a = act.get(tk)
        precio = (a or {}).get("precio")
        if x["moneda"] in ("usd", "dl"):
            valor = x["vno_circ"] * (precio / 100 if precio and x["moneda"] == "usd" and precio < 200 else 1)
        else:
            valor = x["vno_circ"] * (precio / 100 if precio else 1) / tc_hoy
        stock.append({"ticker": tk, "nombre": x["nombre"], "moneda": nombres[x["moneda"]], "vto": x["vto"], "usd_hoy": round(valor, 1),
                      "dentro_del_estado": False, "fuente": f"licitación del {x['fecha_dato'][8:10]}/{x['fecha_dato'][5:7]}", "vno": x["vno_circ"],
                      "emision": (emision.get(tk) or (None, None))[0], "tem": (emision.get(tk) or (None, None))[1], "tipo": x["moneda"]})
    for s in stock:                                # TIR de mercado de hoy (para saber cuánto se paga al vencer)
        a = act.get(s["ticker"])
        if a and a.get("tir") is not None:
            s["tir"] = a["tir"]
    stock.sort(key=lambda s: s["vto"])

    # 3) demanda de cada licitación (ofertado contra adjudicado). El rollover NO se calcula: los comunicados no traen
    #    todo lo que vencía (canjes, rescates, instrumentos de otras licitaciones) y la estimación daba números falsos
    #    (se probó contra el 105% informado para el 26/11/2026 y no cerraba).
    demanda = [{"fecha": c["fecha"], "ofertado": round(c["ofertado_ve"]), "adjudicado": round(c["total_ve"]),
                "cobertura": round(c["ofertado_ve"] / c["total_ve"], 2), "instrumentos": [x["ticker"] for x in c["instrumentos"]]}
               for c in com if c.get("total_ve") and c.get("ofertado_ve")]
    # 4) calendario de los próximos 90 días (sin la deuda dentro del Estado)
    hasta = (hoy + timedelta(days=90)).isoformat()
    cal = [{"fecha": s["vto"], "que": (s["ticker"] + " · " if s["ticker"] else "") + s["nombre"][:60], "moneda": s["moneda"], "usd": s["usd_hoy"], "tipo": "vencimiento"}
           for s in stock if hoy.isoformat() <= s["vto"] <= hasta and not s["dentro_del_estado"]]
    # pagos de los bonos en dólares (capital e intereses) en su fecha exacta, bono por bono
    if sim:
        try:
            import tesoro as TZ
            xl = sorted((BASE / "datos" / "fuentes").glob("deuda_publica_*.xlsx"), key=lambda q: q.stat().st_mtime)[-1]
            bonos, _, _ = TZ.leer(xl)
            fl = {a["id"]: a["flujos"] for a in sim["activos"] if a["tipo"] == "usd"}
            por_fecha: dict = {}
            for b in bonos:
                flj = fl.get(b["ticker"])
                if not flj:
                    continue
                resto = sum(x[2] for x in flj) or 100.0
                for f, i2, am in flj:
                    if hoy.isoformat() <= f <= hasta and b["grupo"] == "gb":
                        por_fecha[f] = por_fecha.get(f, 0) + b["residual"] * (i2 + am) / resto
            for f, v in por_fecha.items():
                cal.append({"fecha": f, "que": "Globales y Bonares: cupones y amortización", "moneda": "Dólares", "usd": round(v, 1), "tipo": "pago"})
        except Exception as e:  # noqa: BLE001
            print("calendario (bonos en dólares):", e)
    cal.sort(key=lambda c: c["fecha"])
    return {"hoy": hoy.isoformat(), "tc_hoy": tc_hoy, "fin_trimestre": fin_trim.isoformat(), "stock": stock, "demanda": demanda[-12:],
            "calendario": cal, "comunicados": len(com), "ultima_licitacion": com[-1]["fecha"] if com else None}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    dd = json.loads((BASE / "datos" / "deuda_publica.json").read_text(encoding="utf-8"))
    r = armar(dd, None)
    from collections import Counter
    c = Counter()
    for s in r["stock"]:
        if not s["dentro_del_estado"]:
            c[s["moneda"]] += s["usd_hoy"]
    print(r["comunicados"], "comunicados; última", r["ultima_licitacion"], "; TC", r["tc_hoy"])
    print({k: round(v) for k, v in c.items()})
    for x in r["demanda"][-6:]:
        print(x["fecha"], x["ofertado"], x["adjudicado"], x["cobertura"])
    print(len(r["calendario"]), "eventos en 90 días:", [(c["fecha"], c["que"][:25], c["usd"]) for c in r["calendario"]][:14])
