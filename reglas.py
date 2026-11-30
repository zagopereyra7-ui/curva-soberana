"""Lectura por reglas de los comunicados de licitación: alta de títulos nuevos sin depender de la IA.

Los comunicados de resultados de Finanzas tienen formato fijo: cada título nuevo aparece como
"LETRA DEL TESORO ... CON VENCIMIENTO 26 DE FEBRERO DE 2027 (S26F7 - nueva) | VNO ofertado | VNO adjudicado |
VE adjudicado | TEM de corte | TIREA | VNO en circulación". De ahí sale todo lo que hace falta para valuar los
títulos estándar (LECAP, BONCAP, LECER, BONCER cero cupón, dollar linked): vencimiento exacto, fecha de emisión
(liquidación de la licitación) y, para tasa fija, la TEM.

La IA sigue siendo la fuente principal cuando hay crédito: estas reglas cubren el caso sin IA, y `control()`
compara las dos sobre todo el historial (lo corre test_calculos.py).

Uso: python reglas.py   -> control contra las lecturas de la IA
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
FUENTES = BASE / "fuentes" / "resultados"
MESES = {m: i for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
LIQUIDACION_HABILES = 2   # la licitación se liquida T+2 hábiles (controlado contra las resoluciones: ver control())

# plantillas: lo que no cambia entre emisiones de un mismo tipo estándar
PLANTILLA = {
    "letra_capitalizable_pesos": {"moneda_denominacion": "ARS", "ajuste_capital": "ninguno", "intereses": "capitalizable_al_vencimiento",
                                  "base_calculo": "30/360"},
    "bono_capitalizable_pesos": {"moneda_denominacion": "ARS", "ajuste_capital": "ninguno", "intereses": "capitalizable_al_vencimiento",
                                 "base_calculo": "30/360"},
    "letra_cer": {"moneda_denominacion": "ARS", "ajuste_capital": "CER", "intereses": "cero_cupon", "dias_habiles_rezago_cer": 10},
    "bono_cer": {"moneda_denominacion": "ARS", "ajuste_capital": "CER", "intereses": "cero_cupon", "dias_habiles_rezago_cer": 10},
    "letra_dolar_linked": {"moneda_denominacion": "ARS", "ajuste_capital": "dolar_A3500", "intereses": "cero_cupon"},
    "bono_dolar_linked": {"moneda_denominacion": "ARS", "ajuste_capital": "dolar_A3500", "intereses": "cero_cupon"},
}
# palabra que tiene que estar en el nombre para aceptar el tipo (una misma fecha la comparten LECAP, TAMAR y DL)
PALABRA = {"letra_capitalizable_pesos": "capitalizable", "bono_capitalizable_pesos": "capitalizable", "letra_cer": "cer",
           "bono_cer": "cer", "letra_dolar_linked": "vinculad", "bono_dolar_linked": "vinculad"}

_RX_VTO = re.compile(r"vencimiento\s+(?:el\s+)?(\d{1,2})\s+de\s+([a-záéíóú]+)\s+(?:de\s+)?(\d{4})", re.I)
_RX_PCT = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d+\s*%")


def _num(s: str) -> float:
    return float(s.split("%")[0].strip().replace(".", "").replace(",", "."))


def _celdas(texto: str) -> list[str]:
    return [c.strip() for linea in texto.splitlines() for c in linea.split("|") if c.strip()]


def leer_comunicado(texto: str) -> list[dict]:
    """Títulos que el comunicado marca como nuevos, con vencimiento, TEM y TIREA si figuran."""
    cel = _celdas(texto)
    out = []
    for i, c in enumerate(cel):
        m = re.search(r"\(\s*([A-Z0-9]{4,6})\s*-\s*nuev[oa]s?\s*\)", c)
        if not m:
            continue
        nombre = c[:m.start()].strip()
        v = _RX_VTO.search(nombre)
        if not v or v.group(2).lower() not in MESES:
            continue
        vto = date(int(v.group(3)), MESES[v.group(2).lower()], int(v.group(1)))
        pcts = []
        for x in cel[i + 1:i + 8]:
            if "(" in x and re.search(r"\([A-Z0-9]{4,6}", x):   # empieza el título siguiente
                break
            if _RX_PCT.match(x):
                pcts.append(_num(x))
        out.append({"ticker": m.group(1), "nombre": nombre, "vencimiento": vto.isoformat(), "porcentajes": pcts})
    return out


def _fecha_texto(texto: str) -> date | None:
    m = re.search(r"(\d{1,2}) de ([a-záéíóú]+) de (\d{4})", texto[:1500])
    return date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1))) if m and m.group(2).lower() in MESES else None


def _sumar_habiles(d: date, n: int) -> date:
    from instrumentos import es_habil
    while n > 0:
        d += timedelta(days=1)
        if es_habil(d):
            n -= 1
    return d


def nuevos() -> dict[str, dict]:
    """Todos los títulos nuevos de los comunicados bajados: ticker -> datos de su primera licitación."""
    idx = json.loads((FUENTES / "indice.json").read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for meta in sorted(idx.values(), key=lambda m: m.get("fecha", "")):
        a = meta.get("archivo")
        if not a or not (FUENTES / a).exists():
            continue
        t = (FUENTES / a).read_text(encoding="utf-8")
        f = date.fromisoformat(meta["fecha"]) if meta.get("fecha") else _fecha_texto(t)
        if not f:
            continue
        for r in leer_comunicado(t):
            if r["ticker"] not in out:            # la primera vez que aparece como nuevo
                out[r["ticker"]] = {**r, "licitacion": f.isoformat(), "emision": _sumar_habiles(f, LIQUIDACION_HABILES).isoformat(),
                                    "comunicado": a}
    return out


def titulo(ticker: str, tipo: str, n: dict) -> dict | None:
    """Ficha del título en el mismo formato que las lecturas de la IA, armada por reglas."""
    if tipo not in PLANTILLA or PALABRA[tipo] not in n["nombre"].lower():
        return None
    return {"nombre": n["nombre"].capitalize(), "tipo": tipo, **PLANTILLA[tipo], "fecha_emision": n["emision"],
            "fecha_vencimiento": n["vencimiento"], "tasa_nominal_anual_pct": None, "fechas_pago_intereses": [n["vencimiento"]],
            "amortizacion": [{"fecha": n["vencimiento"], "porcentaje": 100}], "dias_habiles_rezago_cer": PLANTILLA[tipo].get("dias_habiles_rezago_cer"),
            "resolucion": "reglas:" + n["comunicado"], "fuente": "reglas", "notas": "Alta automática desde el comunicado de licitación (sin IA)."}


def tasa(n: dict) -> dict | None:
    """TEM y TIREA de la primera licitación de un título a tasa fija (los dos primeros % de su fila)."""
    if len(n["porcentajes"]) < 2:
        return None
    return {"nombre": n["nombre"], "ticker": n["ticker"], "fecha_vencimiento": n["vencimiento"], "es_nuevo": True,
            "tem_capitalizacion_pct": n["porcentajes"][0], "tasa_cupon_pct": None, "precio_corte": None,
            "tirea_pct": n["porcentajes"][1], "fuente": "reglas"}


def control() -> dict:
    """Compara reglas contra IA: TEM/TIREA guardadas y fechas de emisión/vencimiento de las resoluciones."""
    import tickers
    nv = nuevos()
    tasas_ia = json.loads((BASE / "datos" / "tasas_licitacion.json").read_text(encoding="utf-8"))
    ok_t, mal_t = 0, []
    for tk, t in tasas_ia.items():
        if t.get("fuente") == "reglas" or tk not in nv or t.get("tem_capitalizacion_pct") is None:
            continue
        r = tasa(nv[tk])
        if r and abs(r["tem_capitalizacion_pct"] - t["tem_capitalizacion_pct"]) < 1e-9 and abs(r["tirea_pct"] - (t["tirea_pct"] or 0)) < 1e-9:
            ok_t += 1
        else:
            mal_t.append(tk)
    ia = {(t["tipo"], t["fecha_vencimiento"]): t for t in tickers.titulos_ia() if t.get("fuente") != "reglas"}
    ok_f, mal_f = 0, []
    for tk, n in nv.items():
        d = tickers.decodificar(tk)
        if not d or d[0] not in PLANTILLA:
            continue
        t = ia.get((d[0], n["vencimiento"]))
        if not t:
            continue
        if t["fecha_emision"] == n["emision"]:
            ok_f += 1
        else:
            mal_f.append(f"{tk} {n['emision']}≠{t['fecha_emision']}")
    return {"tasas_ok": ok_t, "tasas_distintas": mal_t, "emision_ok": ok_f, "emision_distinta": mal_f}


if __name__ == "__main__":
    print(json.dumps(control(), ensure_ascii=False, indent=1))
