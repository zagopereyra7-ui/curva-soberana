"""Fichas: cada número del informe es una referencia a un dato, no un número escrito por la IA.

La IA escribe, por ejemplo: "El riesgo país cerró en {embi.valor}, {embi.cambio} en la semana."
El programa reemplaza {embi.valor} por "969 pb". Así la IA no puede copiar mal un número.

La verificación controla tres cosas:
  1. Que cada referencia exista.
  2. Que no queden números escritos a mano (salvo tickers, años y "12 meses"/"10 años").
  3. CONTEXTO: que la oración donde va la referencia hable de ese dato. Cada ficha tiene palabras clave
     (riesgo país / EMBI; el ticker del bono; el período del breakeven...) y al menos una tiene que estar en
     la misma oración. Así no puede poner el número de la brecha en una frase sobre el riesgo país.
"""
from __future__ import annotations

import re

# palabras que tienen que aparecer en la oración de cada variable (minúsculas, sin importar acentos)
ALIAS = {
    "a3500": ["oficial", "a3500", "mayorista"], "mep": ["mep"], "ccl": ["contado con liqui", "ccl"],
    "brecha": ["brecha"], "embi": ["riesgo país", "embi"], "reservas": ["reservas"],
    "caucion": ["caución"], "tamar": ["tamar"], "badlar": ["badlar"],
    "inf_mes": ["inflación", "ipc", "indec"], "inf_esp12": ["rem", "esperada", "expectativa"],
    "ust10": ["tesoro", "treasury", "10 años", "diez años"], "dxy": ["dxy", "índice dólar"],
    "soja": ["soja"], "brent": ["brent", "petróleo"],
}
ALIAS_CURVA = {"pesos_fija": ["tasa fija", "lecap", "boncap"], "cer": ["cer"], "dolar_linked": ["dólar linked", "linked"]}
# las claves en MAYÚSCULAS se buscan respetando mayúsculas ("AL" no confunde con "al")
ALIAS_GRUPO = {"GD (ley NY)": ["GD", "ley NY", "ley extranjera", "globales"], "AL/AE (ley arg.)": ["AL", "AE", "ley local", "bonares"],
               "AO/AN (ley arg.)": ["AO", "AN"], "BOPREAL (BCRA)": ["BOPREAL"]}
CLAVE_GRUPO = {"GD (ley NY)": "GD", "AL/AE (ley arg.)": "AL", "AO/AN (ley arg.)": "AO", "BOPREAL (BCRA)": "BOPREAL"}

REF = re.compile(r"\{([A-Za-z0-9_\-.]+)\}")


def _norm(t: str) -> str:
    t = t.lower()
    for a, b in zip("áéíóú", "aeiou"):
        t = t.replace(a, b)
    return t


def fichas(h: dict) -> dict[str, dict]:
    """id -> {txt, que, claves:[palabras], extra:[ids que también sirven de contexto]}."""
    F: dict[str, dict] = {}

    def add(i, txt, que, claves, extra=()):
        if txt not in (None, ""):
            F[i] = {"txt": txt, "que": que, "claves": list(claves), "extra": list(extra)}

    add("fecha", h["fecha_txt"], "Fecha de los datos", [], ())
    for v in h["variables"]:
        k, n, al = v["id"], v["nombre"], ALIAS.get(v["id"], [])
        add(f"{k}.valor", v["valor_txt"], f"{n}: último dato ({v['fecha']})", al)
        add(f"{k}.anterior", v.get("valor_anterior_txt"), f"{n}: dato anterior ({v['comparacion']})", al)
        add(f"{k}.cambio", v.get("cambio_txt"), f"{n}: cambio ({v['comparacion']})", al)
        add(f"{k}.cambio_pct", v.get("cambio_pct_txt"), f"{n}: cambio % ({v['comparacion']})", al)
        add(f"{k}.max12", v.get("max_12m_txt"), f"{n}: máximo de 12 meses"
            + (" (es el dato de hoy: está en su máximo de 12 meses)" if v.get("es_max_12m") else ""), al)
        add(f"{k}.max12_fecha", v.get("max_12m_fecha"), f"{n}: fecha del máximo de 12 meses", al)
        add(f"{k}.min12", v.get("min_12m_txt"), f"{n}: mínimo de 12 meses"
            + (" (es el dato de hoy: está en su mínimo de 12 meses)" if v.get("es_min_12m") else ""), al)
        add(f"{k}.min12_fecha", v.get("min_12m_fecha"), f"{n}: fecha del mínimo de 12 meses", al)
        add(f"{k}.pico_sem", v.get("max_sem_txt"), f"{n}: pico (máximo) de la semana", al)
        add(f"{k}.pico_sem_fecha", v.get("max_sem_fecha"), f"{n}: día del pico de la semana", al)
        add(f"{k}.piso_sem", v.get("min_sem_txt"), f"{n}: piso (mínimo) de la semana", al)
        add(f"{k}.piso_sem_fecha", v.get("min_sem_fecha"), f"{n}: día del piso de la semana", al)
        add(f"{k}.comparacion", v.get("comparacion"), f"{n}: fechas que se comparan", al)
    cp = h["curvas_pesos"]
    add("pesos.comparacion", cp.get("comparacion"), "Curvas en pesos: fechas que se comparan", [])
    for c in cp["curvas"]:
        k, al = c["id"], ALIAS_CURVA[c["id"]]
        add(f"{k}.mediana", c.get("cambio_mediano_txt"), f"{c['nombre']}: cambio mediano de TIR en la semana", al)
        add(f"{k}.corto", c.get("cambio_corto_txt"), f"{c['nombre']}: cambio mediano del tramo corto (<6 meses de duración)", al)
        add(f"{k}.largo", c.get("cambio_largo_txt"), f"{c['nombre']}: cambio mediano del tramo largo", al)
        for p in c["puntos"]:
            t, ok = p["ticker"], [p["ticker"]]
            add(f"{t}.tir", p["tir_txt"], f"{t} ({c['nombre']}): TIR", ok)
            add(f"{t}.tem", p.get("tem_txt"), f"{t}: TEM", ok)
            add(f"{t}.cambio", p.get("cambio_txt"), f"{t}: cambio de TIR en la semana", ok)
    cu = h["curva_usd"]
    add("usd.comparacion", cu.get("comparacion"), "Bonos en dólares: fechas que se comparan", [])
    for g, d in cu["grupos"].items():
        k, al = CLAVE_GRUPO.get(g, g), ALIAS_GRUPO.get(g, [g])
        add(f"{k}.tir_prom", d.get("tir_promedio_txt"), f"{g}: TIR promedio", al)
        add(f"{k}.cambio", d.get("cambio_mediano_txt"), f"{g}: cambio mediano de TIR", al)
        add(f"{k}.tir_mediana", d.get("tir_mediana_txt"), f"{g}: TIR mediana de hoy", al)
        add(f"{k}.max12", d.get("max_12m_txt"), f"{g}: TIR mediana máxima de 12 meses", al)
        add(f"{k}.max12_fecha", d.get("max_12m_fecha"), f"{g}: fecha de la TIR mediana máxima de 12 meses", al)
        add(f"{k}.min12", d.get("min_12m_txt"), f"{g}: TIR mediana mínima de 12 meses", al)
        add(f"{k}.min12_fecha", d.get("min_12m_fecha"), f"{g}: fecha de la TIR mediana mínima de 12 meses", al)
    for p in cu["puntos"]:
        t, ok = p["ticker"], [p["ticker"]]
        add(f"{t}.tir", p["tir_txt"], f"{t}: TIR en dólares", ok)
        add(f"{t}.precio", p["precio_txt"], f"{t}: precio", ok)
        add(f"{t}.cambio", p.get("cambio_txt"), f"{t}: cambio de TIR", ok)
        add(f"{t}.precio_cambio", p.get("precio_cambio_txt"), f"{t}: cambio de precio", ok)
    inf = h["inflacion_descontada"]
    add("be.comparacion", inf.get("comparacion"), "Breakeven: fechas que se comparan", [])
    for f in inf["meses"]:
        k = "be." + f["mes_principal"].replace("-", "")
        per, mes = f"{k}.periodo", f"{k}.mes"
        add(per, f["periodo_txt"], f"Ventana de los bonos que miden la inflación de {f['mes_inflacion_txt']}", [])
        add(mes, f["mes_inflacion_txt"], "Mes de inflación que mide esta ventana (los CER ajustan con dos meses de rezago)", [])
        al = ["inflación", "breakeven", "rem", "prima"]
        # contexto: tiene que hablar de inflación Y nombrar el mes (o la ventana) con su referencia
        q = f["mes_inflacion_txt"]
        add(f"{k}.mercado", f["mercado_txt"], f"Breakeven: inflación de {q}", al, [mes])
        add(f"{k}.rem", f["rem_txt"], f"REM: inflación de {q}", al, [mes])
        add(f"{k}.prima", f["diferencia_txt"], f"Breakeven − REM (prima implícita), inflación de {q}", al, [mes])
        add(f"{k}.cambio", f.get("cambio_txt"), f"Cambio en la semana del breakeven de {q}", al, [mes])
        add(f"{k}.banda", f.get("banda_txt"), f"Banda del breakeven de {q}", al, [mes])
    dd = h["dolar_descontado"]
    add("dd.comparacion", dd.get("comparacion"), "Dólar descontado: fechas que se comparan", [])
    for f in dd["vencimientos"]:
        k = "dd." + f["ticker"]
        vto = f"{k}.vto"
        add(vto, f["vto_txt"], f"Vencimiento {f['ticker']}", [])
        al = ["dólar", "devaluación", "rem"]
        add(f"{k}.tc", f["tc_mercado_txt"], f"Dólar descontado al {f['vto_txt']}", al, [vto])
        add(f"{k}.rem", f["tc_rem_txt"], f"Dólar REM al {f['vto_txt']}", al, [vto])
        add(f"{k}.deval", f["devaluacion_txt"], f"Devaluación implícita al {f['vto_txt']}", al, [vto])
        add(f"{k}.prima", f["diferencia_rem_txt"], f"Dólar descontado vs. REM al {f['vto_txt']}", al, [vto])
        add(f"{k}.cambio", f.get("cambio_txt"), f"Cambio en la semana del dólar descontado al {f['vto_txt']}", al, [vto])
    # versión sin signo de cada cambio, para escribir "bajó {embi.cambio_abs}" -> "bajó 98 pb"
    for i, d in list(F.items()):
        if d["txt"][:1] in "+−" and not i.endswith(("_fecha", ".comparacion")):
            F[i + "_abs"] = {**d, "txt": d["txt"][1:].lstrip(), "signo": -1 if d["txt"][0] == "−" else 1,
                             "que": d["que"] + " — SIN SIGNO: usar con un verbo que diga la dirección (subió/bajó)"}
    return F


def lista_para_ia(F: dict) -> str:
    return "\n".join(f"{{{i}}} = {d['txt']}   ← {d['que']}" for i, d in F.items())


# ---------------------------------------------------------------- verificación

ORACION = re.compile(r"[^.\n]+(?:[.\n]|$)")   # solo punto y salto de línea: ":" y ";" no cortan la oración
TICKER = re.compile(r"\b[A-Z]{1,5}\d+[A-Z\d]*\b")
NUM_SUELTO = re.compile(r"\d")
PERMITIDO = re.compile(r"\b(?:20\d\d|12 meses|10 años|un día|1 día)\b")


def _oraciones(texto: str) -> list[str]:
    # protege las referencias (tienen puntos adentro) antes de cortar en oraciones
    t = REF.sub(lambda m: "{" + m.group(1).replace(".", "§") + "}", texto)
    t = re.sub(r"(\d)\.(\d)", r"\1¤\2", t)               # 1.067 no corta
    t = t.replace("EE.UU.", "EEUU").replace("vs.", "vs")
    t = re.sub(r"\.(?=\s*[a-záéíóúñ(),;])", "¤", t)   # "ley arg.)" o "arg., " no cortan la oración
    out = []
    for o in ORACION.findall(t):
        out.append(o.replace("§", ".").replace("¤", "."))
    return out


def _tiene(o: str, on: str, c: str) -> bool:
    if c.isupper() or re.fullmatch(r"[A-Z0-9]+", c):
        return re.search(r"(?<![A-Za-z])" + re.escape(c) + r"(?![a-z])", o) is not None
    return re.search(r"(?<![a-z])" + re.escape(_norm(c)) + r"(?![a-z])", on) is not None


def _mas_cercano(pos: int, menciones: list[tuple[int, str]]) -> str | None:
    """El nombrado justo ANTES del dato ("la T15E7, con 2,08%"); si no hay ninguno antes, el primero después."""
    antes = [m for m in menciones if m[0] < pos]
    if antes:
        return max(antes)[1]
    return min(menciones)[1] if menciones else None


def verificar_texto(texto: str, F: dict) -> dict:
    fallas, usadas = [], 0
    for o in _oraciones(texto):
        refs = [(m.start(), m.group(1)) for m in REF.finditer(o)]
        # la oración sin referencias (con espacios del mismo largo, para conservar las posiciones)
        sin = REF.sub(lambda m: " " * len(m.group(0)), o)
        if NUM_SUELTO.search(TICKER.sub(" ", PERMITIDO.sub(" ", sin))):
            fallas.append({"tipo": "número escrito a mano", "oracion": o.strip(),
                           "detalle": "todo número tiene que ir como referencia {…}"})
        sin_n = _norm(sin)
        tickers = [(m.start(), m.group()) for m in TICKER.finditer(sin)]
        anclas = [(pos, r[:-8] + ".mes" if r.startswith("be.") and r.endswith(".periodo") else r)
                  for pos, r in refs if r.endswith((".periodo", ".vto", ".mes"))]
        for pos, r in refs:
            usadas += 1
            if r not in F:
                fallas.append({"tipo": "referencia inexistente", "oracion": o.strip(), "detalle": "{" + r + "}"})
                continue
            d, falta = F[r], []
            if d["claves"] and not any(_tiene(sin, sin_n, c) for c in d["claves"]):
                falta.append("nombrar " + " / ".join(d["claves"]))
            # dato de un bono: el ticker más cercano en la oración tiene que ser el suyo
            if d["claves"] and TICKER.fullmatch(d["claves"][0]) and len(d["claves"]) == 1:
                if _mas_cercano(pos, tickers) not in (None, d["claves"][0]):
                    falta.append(f"tener a {d['claves'][0]} como el último bono nombrado antes del dato (el último es {_mas_cercano(pos, tickers)})")
            # breakeven / dólar descontado: la referencia de período más cercana tiene que ser la suya
            for x in d["extra"]:
                if x not in [a for _, a in anclas]:
                    falta.append("incluir {" + x + "}")
                elif _mas_cercano(pos, anclas) != x:
                    falta.append("tener {" + x + "} como el último período nombrado antes del dato")
            if falta:
                fallas.append({"tipo": "fuera de contexto", "oracion": o.strip(),
                               "detalle": f"{{{r}}} es «{d['que']}»: la oración tiene que " + " y ".join(falta)})
        fallas += _afirmaciones(o, refs, F)
        for m in DOBLE_SIGNO.finditer(o):
            r = m.group(2)
            if r in F and "signo" in F[r]:
                sube = not BAJA.fullmatch(m.group(1).lower())
                if (F[r]["signo"] > 0) != sube:
                    fallas.append({"tipo": "dirección equivocada", "oracion": o.strip(),
                                   "detalle": f"«{m.group(1)}» pero el dato {'subió' if F[r]['signo'] > 0 else 'bajó'} ({F[r]['txt']} con signo {'+' if F[r]['signo'] > 0 else '−'})"})
            elif r in F and F[r]["txt"][:1] in "+−-":
                fallas.append({"tipo": "doble signo", "oracion": o.strip(),
                               "detalle": f"«{m.group(1)} {{{r}}}» queda «{m.group(1)} {F[r]['txt']}»: usá {{{r}_abs}} (sin signo) o «tuvo un cambio de»"})
    return {"referencias": usadas, "fallas": fallas, "ok": usadas > 0 and not fallas}


VERBOS = r"(?:cay[óo]|baj[óo]|subi[óo]|descendi[óo]|retrocedi[óo]|perdi[óo]|gan[óo]|aument[óo]|avanz[óo]|comprimi[óo]|se redujo|se ampli[óo]|cedi[óo]|repunt[óo]|trep[óo]|se elev[óo])"
BAJA = re.compile(r"cay[óo]|baj[óo]|descendi[óo]|retrocedi[óo]|perdi[óo]|comprimi[óo]|se redujo|cedi[óo]")
DOBLE_SIGNO = re.compile(r"\b(" + VERBOS + r")(?:\s+(?:un|en|a|hasta))?\s+\{([A-Za-z0-9_\-.]+)\}", re.IGNORECASE)


# "máximo de 12 meses", "pico de la semana"...: el dato al que se refiere tiene que ser ese máximo o ese pico
AFIRMACIONES = [
    (re.compile(r"m[aá]ximo (?:de|en|de los [uú]ltimos) (?:12|doce) meses|m[aá]ximo del a[nñ]o"), "max12", "el máximo de 12 meses"),
    (re.compile(r"m[ií]nimo (?:de|en|de los [uú]ltimos) (?:12|doce) meses|m[ií]nimo del a[nñ]o"), "min12", "el mínimo de 12 meses"),
    (re.compile(r"pico (?:de|en) la semana|m[aá]ximo (?:de|en) la semana"), "pico_sem", "el pico de la semana"),
    (re.compile(r"piso (?:de|en) la semana|m[ií]nimo (?:de|en) la semana"), "piso_sem", "el piso de la semana"),
]


def _afirmaciones(o: str, refs: list[tuple[int, str]], F: dict) -> list[dict]:
    out = []
    on = o.lower()
    for rx, campo, nombre in AFIRMACIONES:
        for m in rx.finditer(on):
            # "su máximo de 12 meses de {embi.max12}": cita el máximo, no dice que el dato de hoy lo sea
            if any(0 <= pos - m.end() <= 25 and r.endswith("." + campo) for pos, r in refs):
                continue
            # el dato al que se refiere: el último número citado antes de la frase (no fechas ni comparaciones)
            antes = [r for pos, r in refs if pos < m.start() and r in F and not r.endswith(("_fecha", ".comparacion", ".periodo", ".vto", ".mes"))]
            if not antes:
                out.append({"tipo": "afirmación sin dato", "oracion": o.strip(), "detalle": f"dice «{m.group()}» sin un dato antes"})
                continue
            r = antes[-1]
            k = r.split(".")[0]
            obj = F.get(f"{k}.{campo}")
            if obj is None or F[r]["txt"] != obj["txt"]:
                real = f" ({nombre} es {obj['txt']})" if obj else ""
                out.append({"tipo": "afirmación falsa", "oracion": o.strip(),
                            "detalle": f"dice que {{{r}}} = {F[r]['txt']} es {nombre}, y no lo es{real}"})
    return out


def completar(texto_html: str, F: dict) -> str:
    """Reemplaza {id} por el número, con un globo que dice de qué dato sale."""
    import html as H
    return REF.sub(lambda m: (f'<span class="dato" title="{H.escape(F[m.group(1)]["que"])}">{H.escape(F[m.group(1)]["txt"])}</span>'
                              if m.group(1) in F else m.group(0)), texto_html)
