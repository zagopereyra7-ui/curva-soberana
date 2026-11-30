"""Control de que los datos estén al día, para que la herramienta no falle en silencio.

Dos usos:
  python salud.py          (lo corre diario.py al final) revisa la fecha de cada fuente contra la última rueda,
                           guarda datos/salud.json y marca la página con el estado. Si algo está atrasado más de lo
                           tolerado, termina con error: la corrida queda en rojo y GitHub manda un mail.
  python salud.py --vigia  (workflow vigia.yml, a la mañana) revisa que la corrida de la noche anterior haya
                           existido y terminado bien. Cubre el caso en que el proceso ni siquiera arranca
                           (como el YAML inválido del 27/11/2026, que dejó la página tres días sin actualizar).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
SALUD = BASE / "datos" / "salud.json"


def hoy_ar() -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=3)


def _habil(d: date) -> bool:
    import feriados as F
    return F.es_habil(d)


def ultima_rueda(ref: datetime) -> date:
    """Última rueda cerrada a la hora ref (cierre 17:00; desde las 17:30 cuenta la de hoy)."""
    d = ref.date()
    if not (_habil(d) and (ref.hour, ref.minute) >= (17, 30)):
        d -= timedelta(days=1)
        while not _habil(d):
            d -= timedelta(days=1)
    return d


def atraso(dato: date, ref: date) -> int:
    """Ruedas hábiles entre la fecha del dato y la de referencia (0 = al día)."""
    n, d = 0, dato
    while d < ref:
        d += timedelta(days=1)
        if _habil(d):
            n += 1
    return n


def _ultima_fecha_csv(p: Path, col: str = "fecha") -> date | None:
    if not p.exists():
        return None
    with p.open(encoding="utf-8-sig") as fh:
        fs = [r[col] for r in csv.DictReader(fh) if r.get(col)]
    return date.fromisoformat(max(fs)) if fs else None


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def fechas() -> dict[str, tuple[date | None, int, str]]:
    """fuente -> (fecha del último dato, ruedas de atraso toleradas, qué es)."""
    out: dict[str, tuple] = {}
    out["Precios de bonos (data912)"] = (_ultima_fecha_csv(BASE / "datos" / "historial.csv", "fecha_precio"), 1, "historial de cierres")
    rp = _json(BASE / "datos" / "riesgo_pais.json")
    out["Riesgo país (EMBI)"] = (date.fromisoformat(rp[-1][0]) if rp else None, 3, "argentinadatos.com")
    g = _json(BASE / "datos" / "mercados_globales.json")
    ust = (g or {}).get("ust10")
    ult = (ust.get("puntos") or [[None]])[-1][0] if isinstance(ust, dict) else None
    out["Mercados globales (Yahoo)"] = (date.fromisoformat(ult[:10]) if ult else None, 7, "tasa 10 años EE.UU., soja, Brent")
    mo = _json(BASE / "datos" / "mas_operados.json")
    out["30 más operados"] = (date.fromisoformat(mo["fecha"]) if mo else None, 1, "comparador")
    out["Histórico de variables"] = (_ultima_fecha_csv(BASE / "datos" / "variables_historial.csv"), 1, "datos/variables_historial.csv")
    try:
        import instrumentos as I
        a = I.serie_bcra(5, (date.today() - timedelta(days=20)).isoformat(), date.today().isoformat())
        out["A3500 (BCRA)"] = (max(a) if a else None, 2, "API del BCRA")
    except Exception:  # noqa: BLE001
        out["A3500 (BCRA)"] = (None, 2, "API del BCRA")
    rems = sorted((BASE / "datos" / "rem").glob("*.json"))
    if rems:   # la edición del mes M sale a principios de M+1: se tolera hasta ~2 meses
        y, m = map(int, rems[-1].stem.split("-"))
        out["REM (BCRA)"] = (date(y, m, 1), 45, "encuesta mensual")
    return out


def revisar(ref: datetime | None = None) -> dict:
    ref = ref or hoy_ar()
    rueda = ultima_rueda(ref)
    filas, mal = [], []
    for nombre, (f, tol, que) in fechas().items():
        at = atraso(f, rueda) if f else None
        ok = at is not None and at <= tol
        filas.append({"fuente": nombre, "dato": f.isoformat() if f else None, "atraso_ruedas": at, "tolerancia": tol, "que": que, "ok": ok})
        if not ok:
            mal.append(nombre)
    # títulos que cotizan y no se pudieron dar de alta (ni IA ni reglas): no frena la corrida, se muestra
    sin = []
    tk = BASE / "datos" / "tickers.csv"
    if tk.exists():
        with tk.open(encoding="utf-8-sig") as fh:
            sin = [r["ticker"] for r in csv.DictReader(fh, delimiter=";") if r["estado"] != "ok" and r["tipo"] != "bono_dolares"]
    cm = _json(BASE / "datos" / "controles_modelos.json") or {}
    if cm.get("simulador_tir"):     # el simulador no reproduce la TIR de mercado: error de datos, frena
        mal.append("Simulador")
        filas.append({"fuente": "Simulador (TIR sin default = TIR de mercado)", "dato": cm.get("fecha"), "atraso_ruedas": None,
                      "tolerancia": 0, "que": ", ".join(cm["simulador_tir"]), "ok": False})
    avisos = [f"ajuste de default lejos del precio: {', '.join(cm['default_ajuste'])}"] if cm.get("default_ajuste") else []
    return {"fecha": ref.date().isoformat(), "hora": ref.strftime("%H:%M"), "rueda": rueda.isoformat(), "controles": filas, "avisos": avisos,
            "atrasadas": mal, "sin_alta": sin, "ok": not mal}


def marcar_pagina(r: dict) -> None:
    """Línea de estado arriba de la portada (reemplaza el marcador <!--SALUD-->)."""
    p = BASE / "docs" / "index.html"
    if not p.exists():
        return
    s = p.read_text(encoding="utf-8")
    fmt = lambda x: f"{x[8:10]}/{x[5:7]}" if x else "sin dato"
    if r["ok"] and not r["sin_alta"] and not r.get("avisos"):
        html = f'<div class="salud ok" title="Control automático de frescura de cada fuente">✓ Todas las fuentes al día (control automático {fmt(r["fecha"])} {r["hora"]})</div>'
    else:
        partes = [f'{c["fuente"]}: dato del {fmt(c["dato"])}' for c in r["controles"] if not c["ok"]]
        if r["sin_alta"]:
            partes.append("sin alta automática: " + ", ".join(r["sin_alta"]))
        partes += r.get("avisos", [])
        html = f'<div class="salud atraso">⚠ Revisar: {"; ".join(partes)}. El resto de la página está al día.</div>'
    estilo = ('<style>.salud{font-size:12.5px;margin:8px 0 2px;padding:6px 10px;border-radius:8px;display:inline-block}'
              '.salud.ok{color:#2f7a45;background:rgba(47,138,78,.09)}.salud.atraso{color:#8a5a00;background:rgba(214,150,0,.14)}</style>')
    s = re.sub(r"<!--SALUD-->(?:<style>\.salud.*?</style><div class=\"salud.*?</div>)?", lambda _: "<!--SALUD-->" + estilo + html, s, count=1, flags=re.S)
    p.write_text(s, encoding="utf-8")


def main() -> None:
    import actualizar as A
    r = revisar()
    if not A.rueda_cerrada():      # corrida de la mañana o manual: solo informa (no pisa el control de la noche que mira vigia)
        if A.publicar_ahora():
            marcar_pagina(r)
        print("salud (rueda abierta, solo informa):", "ok" if r["ok"] else r["atrasadas"])
        return
    SALUD.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    marcar_pagina(r)
    if not r["ok"]:
        raise RuntimeError("datos atrasados: " + ", ".join(f'{c["fuente"]} ({c["dato"]})' for c in r["controles"] if not c["ok"]))


def vigia() -> None:
    """A la mañana: la corrida de la noche de la última rueda tuvo que dejar salud.json de esa fecha y en verde."""
    ahora = hoy_ar()
    esperada = ultima_rueda(ahora.replace(hour=23, minute=0) - timedelta(days=1))
    s = _json(SALUD)
    if not s or s["fecha"] < esperada.isoformat():
        raise SystemExit(f"La corrida diaria no se ejecutó: último control {s and s['fecha']}, se esperaba el de la rueda del {esperada}.")
    if not s["ok"]:
        raise SystemExit("La última corrida dejó datos atrasados: " + ", ".join(s["atrasadas"]))
    print(f"ok: corrida del {s['fecha']} {s['hora']} en verde")


if __name__ == "__main__":
    vigia() if "--vigia" in sys.argv else main()
