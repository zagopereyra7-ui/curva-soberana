"""Base de datos de deuda pública (Administración Central), armada solo con datos públicos y actualizada sola.

Etapa 1 del "Monitor de deuda pública" (pedido 02/12/2026: pensado para el área de deuda del Ministerio de Economía).
Junta en datos/deuda_publica.json (y docs/datos/deuda_instrumentos.csv, para bajar a Excel):
  - Instrumento por instrumento (Secretaría de Finanzas, cuadros A.1.7 pesos, A.1.8 CER, A.1.9 moneda extranjera):
    nombre, tipo, moneda, vencimiento, valor nominal residual y actualizado en millones de US$, si es deuda dentro del Estado.
  - Historia de los indicadores de la Secretaría desde 2000 (A.4.7): deuda/PIB, % moneda extranjera, % CER, % tasa
    variable, vida promedio, vencimientos a 2 años, intereses/PIB, intereses/recursos tributarios, deuda/reservas...
  - Lo que ya arma sostenibilidad.py: deuda por acreedor y moneda (PDF), tasas promedio, perfil de vencimientos,
    superávit primario, reservas y tenencias del BCRA. Y los pagos en dólares de 12 meses de tesoro.py.
Correr: python deuda_datos.py (imprime un resumen).
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path

import sostenibilidad as SO

BASE = Path(__file__).parent
SALIDA = BASE / "datos" / "deuda_publica.json"
CSV = BASE / "docs" / "datos" / "deuda_instrumentos.csv"
INTRA = re.compile(r"BCRA|INTRA-SP", re.I)


def _tipo(nombre: str) -> str:
    n = nombre.upper()
    for clave, tipo in (("LECAP", "LECAP"), ("BONCAP DUAL", "BONCAP dual"), ("BONCAP", "BONCAP"), ("BONCER", "BONCER"),
                        ("BONTE DUAL", "BONTE dual"), ("BONTE", "BONTE"), ("BONAR", "BONAR"), ("BONO GLOBAL", "Global"),
                        ("BONO R.A.", "Bonar (canje 2020)"), ("LETRA/U$S/BCRA", "Letra intransferible BCRA"),
                        ("LETRAS EN GARANT", "Letras en garantía"), ("LETRA", "Letra"), ("BOCON", "Bono de consolidación"),
                        ("PAR/", "Par (canje 2005/10)"), ("DISCOUNT", "Discount (canje 2005/10)"), ("CUASIPAR", "Cuasipar")):
        if clave in n:
            return tipo
    return "Otro"


def _moneda(nombre: str, cuadro: str) -> str:
    n = nombre.upper()
    if cuadro == "A.1.8":
        return "CER"
    if "DLK" in n or "D.LINKED" in n:
        return "Dólar linked"
    if cuadro == "A.1.9":
        return "Euros" if "EUR" in n else "Yenes" if "JPY" in n else "Dólares"
    if "TAMAR" in n or "BADLAR" in n:
        return "Pesos (tasa variable)"
    return "Pesos (tasa fija)"


def instrumentos(xlsx: Path) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    out = []
    for cuadro in ("A.1.7", "A.1.8", "A.1.9"):
        for r in wb[cuadro].iter_rows(values_only=True):
            if not r:
                continue
            nombre = next((x for x in r if isinstance(x, str) and "/" in x), None)
            nums = [x for x in r if isinstance(x, (int, float)) and not isinstance(x, bool)]
            emision = next((x for x in r if hasattr(x, "year") and hasattr(x, "month")), None)
            if not nombre or not emision or len(nums) < 3 or nombre.strip().upper().startswith(("BONOS DE LA", "TOTAL")):
                continue
            nombre = re.sub(r"\s*\(\d\)\s*$", "", nombre.strip())
            m = re.search(r"(\d{1,2})-(\d{1,2})-(\d{2,4})", nombre)
            vto = None
            if m:
                a = int(m.group(3))
                a = a + 2000 if a < 100 else a
                try:
                    vto = date(a, int(m.group(2)), int(m.group(1))).isoformat()
                except ValueError:
                    vto = None
            anio = next((x for x in r if isinstance(x, int) and 2000 < x < 2100), None)
            tasa = r[r.index(nombre) + 1] if False else None   # la tasa viene en formatos mixtos: se deja en el nombre
            out.append({"nombre": nombre, "tipo": _tipo(nombre), "moneda": _moneda(nombre, cuadro), "cuadro": cuadro,
                        "emision": emision.date().isoformat() if hasattr(emision, "date") else str(emision),
                        "vencimiento": vto or (f"{anio}-12-31" if anio else None),
                        "vn_residual": round(float(nums[-2]) / 1000, 2), "vn_actualizado": round(float(nums[-1]) / 1000, 2),
                        "dentro_del_estado": bool(INTRA.search(nombre))})
    return out


def historia(xlsx: Path) -> dict:
    """Indicadores del cuadro A.4.7, cada uno con su serie (años 2000 en adelante y trimestres recientes)."""
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    filas = [r for r in wb["A.4.7"].iter_rows(values_only=True)]
    cab = next(r for r in filas if r and "INDICADORES " in r)
    i0 = cab.index("INDICADORES ") + 1
    periodos = [str(x).replace("(1)", "").strip() for x in cab[i0:] if x is not None]
    grupo, out = None, {}
    for r in filas:
        if not r:
            continue
        textos = [x.strip() for x in r[:i0] if isinstance(x, str) and x.strip()]
        if not textos:
            continue
        if len(textos) == 2:
            grupo, nombre = textos
        elif grupo:
            nombre = textos[-1]
        else:
            continue
        vals = [float(x) if isinstance(x, (int, float)) else None for x in r[i0:i0 + len(periodos)]]
        if sum(v is not None for v in vals) < 5:
            continue
        clave = f"{grupo.replace('(*)', '').strip()} | {nombre}"
        out[clave] = vals
    return {"periodos": periodos, "series": out}


def _meses_hasta(f: str) -> int:
    d, h = date.fromisoformat(f), date.today()
    return (d.year - h.year) * 12 + d.month - h.month


def poner_tickers(ins: list[dict], sim: dict) -> None:
    """Ticker de mercado, precio y TIR de hoy de cada instrumento que cotiza (mismo tipo y misma fecha de vencimiento;
    los bonos en dólares por su nombre)."""
    import tesoro as TZ
    act = sim["activos"]
    por = {(a["tipo"], a.get("vto")): a for a in act}
    por_id = {a["id"]: a for a in act}
    tipo = {"Pesos (tasa fija)": "pesos", "Pesos (tasa variable)": "pesos", "CER": "cer", "Dólar linked": "dl"}
    for x in ins:
        a = None
        if x["moneda"] in ("Dólares", "Euros", "Yenes"):
            if x["moneda"] == "Dólares":
                tk = next((t for rx, t, _ in TZ.MAPA if re.search(rx, x["nombre"])), None)
                a = por_id.get(tk) if tk else None
        elif x["moneda"] in tipo:
            a = por.get((tipo[x["moneda"]], x.get("vencimiento")))
        if a:
            x["ticker"], x["precio"] = a["id"], a.get("precio")
            x["tir"] = a.get("tir_mep") if a["tipo"] == "usd" else a.get("tir")


def fx_por_plazo(sim: dict, xlsx: Path, so: dict | None) -> dict:
    """Pagos en moneda extranjera (capital e intereses, sin la deuda dentro del Estado) acumulados a 1, 2, 3 y 5 años.
    Bonos: bono por bono con su cronograma. Organismos: perfil anual oficial (A.3.6), repartido por mes."""
    import tesoro as TZ
    bonos, _, _ = TZ.leer(xlsx)
    flujos = {a["id"]: a["flujos"] for a in sim["activos"] if a["tipo"] == "usd"}
    plazos = (12, 24, 36, 60)
    acum = {h: 0.0 for h in plazos}
    for b in bonos:
        fl = flujos.get(b["ticker"])
        if not fl:
            continue
        resto = sum(x[2] for x in fl) or 100.0
        for f, i, am in fl:
            m = _meses_hasta(f)
            for h in plazos:
                if 0 <= m < h:
                    acum[h] += b["residual"] * (i + am) / resto
    v = (so or {}).get("vencimientos") or {}
    bl = v.get("bloques") or {}
    serv = [(a or 0) + (o or 0) for a, o in zip((bl.get("ORGANISMOS INTERNACIONALES") or {}).get("servicios", []),
                                               (bl.get("ORGANISMOS OFICIALES") or {}).get("servicios", []))]
    anios = v.get("anios", [])
    hoy = date.today()
    for k in range(60):
        y, mes = hoy.year + (hoy.month - 1 + k) // 12, (hoy.month - 1 + k) % 12 + 1
        if str(y) not in anios:
            continue
        j = anios.index(str(y))
        meses_en = 6 if j == 0 else 12                       # el primer año del perfil es el 2.º semestre
        if j == 0 and mes < 7:
            continue
        mensual = serv[j] * 1000 / meses_en if j < len(serv) else 0.0   # miles de millones -> millones
        for h in plazos:
            if k < h:
                acum[h] += mensual
    return {str(h): round(x) for h, x in acum.items()}


def armar(sim: dict | None = None, so: dict | None = None) -> dict | None:
    try:
        xlsx, _ = SO._fuentes()
    except Exception as e:  # noqa: BLE001
        print("deuda_datos:", e)
        return None
    so = so or SO.exportar(sim)
    datos = {"generado": date.today().isoformat(), "fuente": xlsx.name, "instrumentos": instrumentos(xlsx), "historia": historia(xlsx)}
    for k in ("acreedores", "monedas", "tasa_hoy", "vencimientos", "superavit", "reservas", "bcra", "periodo", "historia", "mercado"):
        if so and k in so:
            datos["so_" + k if k == "historia" else k] = so[k]
    # vencimientos mensuales oficiales de 12 meses (A.3.1), capital e interés, todas las monedas
    try:
        import openpyxl
        wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
        for r in wb["A.3.1"].iter_rows(values_only=True):
            lab = (next((x for x in r if isinstance(x, str)), "") or "").strip()
            if lab == "TOTAL":
                tot = [float(x) for x in r if isinstance(x, (int, float))]
                datos["a31_total_12m"] = tot[-1] / 1000            # millones de US$ (julio a junio)
            if lab == "CAPITAL" and "a31_total_12m" in datos and "a31_capital_12m" not in datos:
                datos["a31_capital_12m"] = [float(x) for x in r if isinstance(x, (int, float))][-1] / 1000
    except Exception as e:  # noqa: BLE001
        print("A.3.1:", e)
    if sim:
        try:
            poner_tickers(datos["instrumentos"], sim)
            datos["fx_plazo"] = fx_por_plazo(sim, xlsx, so)
        except Exception as e:  # noqa: BLE001
            print("tickers / moneda extranjera por plazo:", e)
        try:
            import tesoro as TZ
            datos["pagos_usd"] = TZ.calcular(sim, xlsx, datos.get("reservas"))
        except Exception as e:  # noqa: BLE001
            print("pagos en dólares:", e)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", newline="", encoding="utf-8-sig") as fh:          # con BOM para que Excel lea bien los acentos
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Instrumento", "Ticker", "Tipo", "Moneda", "Vencimiento", "Emisión", "VN residual (mill. US$)", "VN actualizado (mill. US$)", "Precio hoy", "TIR hoy (%)", "Deuda dentro del Estado"])
        for x in sorted(datos["instrumentos"], key=lambda x: x["vencimiento"] or "9"):
            w.writerow([x["nombre"], x.get("ticker", ""), x["tipo"], x["moneda"], x["vencimiento"], x["emision"],
                        str(x["vn_residual"]).replace(".", ","), str(x["vn_actualizado"]).replace(".", ","),
                        str(round(x["precio"], 2)).replace(".", ",") if x.get("precio") else "", str(round(x["tir"], 2)).replace(".", ",") if x.get("tir") is not None else "",
                        "sí" if x["dentro_del_estado"] else "no"])
    return datos


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    d = armar()
    ins = d["instrumentos"]
    print(len(ins), "instrumentos;", round(sum(x["vn_actualizado"] for x in ins)), "mill. US$ actualizados")
    from collections import Counter
    c = Counter()
    for x in ins:
        c[x["moneda"]] += x["vn_actualizado"]
    print({k: round(v) for k, v in c.items()})
    print(list(d["historia"]["series"])[:30])
    print(d["historia"]["periodos"][-5:], d.get("a31_total_12m"), d.get("a31_capital_12m"))
