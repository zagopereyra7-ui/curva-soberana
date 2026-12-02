"""¿La deuda sube o baja? Simulador de sostenibilidad de la deuda pública (Administración Central).

Versión 2 (01/12/2026), después de la crítica "como ministro" y "como profesor de deuda pública":
  1. La deuda se separa por ACREEDOR: privados (se renueva a tasa de mercado), organismos multilaterales y bilaterales
     (FMI, BID, Banco Mundial...: siguen cobrando su tasa, ~5%, no el riesgo país) y agencias del propio sector público
     (BCRA, FGS, Banco Nación: deuda entre organismos del Estado, a la tasa que paga hoy).
  2. La renovación sigue el PERFIL REAL DE VENCIMIENTOS de títulos y letras (Secretaría de Finanzas, A.3.6), no 1/vida.
  3. Se puede ver la deuda bruta (la oficial) o solo la deuda con privados y organismos (sin la deuda entre organismos del
     Estado), y cuánto vence cada año (necesidades de financiamiento) en dólares y en % del PIB.
  4. El superávit se traduce a pesos (billones por año).

Datos de partida (oficiales, se actualizan solos):
  - Secretaría de Finanzas, Excel trimestral: historia de deuda/PIB (A.4.7), tasas promedio (A.1.5), vencimientos (A.3.6).
  - Secretaría de Finanzas, presentación trimestral (PDF): deuda por acreedor y moneda de privados y del sector público.
  - Resultado primario del Sector Público Nacional (IMIG, base caja) y PIB nominal (INDEC, trimestral anualizado).
  - Mercado de hoy: riesgo país + Treasury 10 años (deuda nueva en dólares); TIR de la tasa fija y de los CER (página).

Dinámica, año por año, en % del PIB y por grupo (acreedor × moneda):
  moneda extranjera:  d' = d · (1 + i) · (1 + Δq) / ((1 + π*) · (1 + g))
  CER y pesos:        d' = d · (1 + r) / (1 + g)                (r real)
  El superávit primario cancela deuda con privados. Tasa de los privados: pasa de la que paga hoy a la de mercado según la
  parte de títulos y letras que ya venció (perfil A.3.6). Simplificaciones en la nota de la página.
Correr: python sostenibilidad.py (imprime los datos de partida).
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
FUENTES = BASE / "datos" / "fuentes"
CACHE = BASE / "datos" / "sostenibilidad.json"
PAGINA_DEUDA = "https://www.argentina.gob.ar/economia/finanzas/datos-trimestrales-de-la-deuda"
UA = {"User-Agent": "Mozilla/5.0"}
# Respaldo si el PDF cambia de formato (presentación del 2do. trimestre 2026)
ACREEDORES_RESPALDO = {"agencias": [197213, 29.7], "privados": [177738, 26.8], "elegible": [2403, 0.4], "multi": [99247, 14.9], "total": [474198, 71.4]}
MONEDA_RESPALDO = {"privados": {"pesos": 20.0, "cer": 27.1, "dl": 4.2, "usd": 45.6, "eur": 3.0},
                   "agencias": {"pesos": 27.4, "cer": 40.0, "dl": 1.1, "usd": 31.5}}


def _links() -> dict[str, str]:
    html = urllib.request.urlopen(urllib.request.Request(PAGINA_DEUDA, headers=UA), timeout=40).read().decode("utf-8", "ignore")
    out = {}
    m = re.search(r'href="(https://www\.argentina\.gob\.ar/sites/default/files/deuda_publica_[\d-]+[^"]*\.xlsx)"', html)
    if m:
        out["xlsx"] = m.group(1)
    m = re.search(r'href="(https://www\.argentina\.gob\.ar/sites/default/files/presentacion_grafica[^"]*\.pdf)"', html)
    if m:
        out["pdf"] = m.group(1)
    return out


def _bajar(url: str, nombre: str) -> Path:
    FUENTES.mkdir(parents=True, exist_ok=True)
    destino = FUENTES / nombre
    if not destino.exists():
        destino.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read())
    return destino


def _ultimo(patron: str) -> Path | None:
    g = sorted(FUENTES.glob(patron), key=lambda p: p.stat().st_mtime)
    return g[-1] if g else None


def _fuentes() -> tuple[Path, Path | None]:
    """Excel y PDF más recientes de la Secretaría de Finanzas (si no se pueden bajar, los últimos guardados)."""
    try:
        ln = _links()
        x = _bajar(ln["xlsx"], "deuda_publica_" + re.search(r"deuda_publica_(\d\d-\d\d-\d{4})", ln["xlsx"]).group(1) + ".xlsx")
        p = _bajar(ln["pdf"], ln["pdf"].rsplit("/", 1)[1]) if ln.get("pdf") else _ultimo("presentacion*.pdf")
        return x, p
    except Exception as e:  # noqa: BLE001
        print("deuda (Secretaría de Finanzas):", e)
        x = _ultimo("deuda_publica_*.xlsx")
        if not x:
            raise
        return x, _ultimo("presentacion*.pdf")


def _serie(sid: str, desde: str = "2023-01-01") -> list:
    u = f"https://apis.datos.gob.ar/series/api/series/?ids={sid}&start_date={desde}&limit=1000&format=json"
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8.4.0"}), timeout=40))["data"]


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", ".").replace("%", ""))


def leer_pdf(pdf: Path | None) -> tuple[dict, dict, str]:
    """Deuda por acreedor (mill. US$ y % PIB) y moneda de la deuda con privados y con el sector público."""
    if not pdf:
        return ACREEDORES_RESPALDO, MONEDA_RESPALDO, "respaldo"
    try:
        from pypdf import PdfReader
        txt = [p.extract_text() or "" for p in PdfReader(str(pdf)).pages]
        # tabla "por acreedor": filas de 10 números (dos fechas); se toma la segunda fecha
        pag = next(t for t in txt if "por acreedor" in t and "Agencias del Sector" in t and "mill de U$S" in t)
        filas = re.findall(r"^(-?[\d.]+) [\d,]+% [\d,]+% [\d,]+% (-?[\d.]+) [\d,]+% ([\d,]+)% [\d,]+%", pag, re.M)
        if len(filas) < 5:
            raise ValueError("tabla por acreedor")
        claves = ["agencias", "privados", "elegible", "multi", "total"]
        acre = {k: [_num(f[1]), _num(f[2])] for k, f in zip(claves, filas[:5])}

        def monedas(clave: str) -> dict:
            t = next(t for t in txt if re.search(clave.replace("úblico", "[uú�]blico"), t) and "DEUDA POR TIPO DE MONEDA" in t)
            t = t[t.index("DEUDA POR TIPO DE MONEDA") - 400:] if "DEUDA POR TIPO DE MONEDA" in t else t
            plano = re.sub(r"\s+", " ", t)
            sacar = lambda rx: (lambda m: _num(m.group(1)) if m else 0.0)(re.search(rx + r" ([\d,]+)%", plano))
            return {"pesos": sacar(r"Pesos(?! ajust| D)"), "cer": sacar(r"Pesos ajustables por CER"), "dl": sacar(r"Pesos D[oó]lar Linked"),
                    "usd": sacar(r"D[oó]lares"), "eur": sacar(r"Euros")}
        mon = {"privados": monedas("en poder del Sector Privado"), "agencias": monedas("en poder del Sector Público")}
        for k, v in mon.items():
            if not 95 <= sum(v.values()) <= 101:
                raise ValueError(f"monedas {k}: {v}")
        return acre, mon, pdf.name
    except Exception as e:  # noqa: BLE001
        print("deuda (PDF por acreedor):", e)
        return ACREEDORES_RESPALDO, MONEDA_RESPALDO, "respaldo"


def leer_excel(xlsx: Path) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    out: dict = {"fuente": xlsx.name}
    filas = [r for r in wb["A.4.7"].iter_rows(values_only=True)]
    cab = next(r for r in filas if r and "INDICADORES " in r)
    i0 = cab.index("INDICADORES ") + 1
    etiquetas = [str(x).replace("(1)", "").strip() for x in cab[i0:] if x is not None]
    total = [r for r in filas if r and any(isinstance(x, str) and x.strip() == "Deuda Bruta de la Administración Central" for x in r[:3])]
    out["historia"] = [[e, round(float(v) * 100, 2)] for e, v in zip(etiquetas, total[0][i0:]) if isinstance(v, (int, float))]
    out["periodo"] = out["historia"][-1][0]
    ext = [r for r in filas if r and any(isinstance(x, str) and x.strip().startswith("Deuda Externa de la Administraci") for x in r[:3])]
    if len(ext) >= 2:
        vals = [float(x) for x in ext[1][i0:] if isinstance(x, (int, float))]
        out["perfil"] = {"externa": round(vals[-1] * 100, 1) if vals else None}
    # A.1.5: tasa promedio que paga hoy cada tipo (la primera cifra de cada fila)
    tasas = {}
    for r in wb["A.1.5"].iter_rows(values_only=True):
        lab = next((x for x in r if isinstance(x, str)), None) if r else None
        nums = [x for x in r if isinstance(x, (int, float))] if r else []
        if lab and nums:
            tasas.setdefault(lab.strip(), float(nums[0]))
    out["tasa_hoy"] = {"usd": tasas.get("Deuda en dólares estadounidenses"), "cer": tasas.get("Deuda en pesos ajustables por CER"),
                       "pesos_nominal": tasas.get("Deuda en pesos no ajustables por CER"), "multi": tasas.get("Deuda en Derechos especiales de giro")}
    # A.3.6: perfil anual de vencimientos (miles de US$)
    f36 = [r for r in wb["A.3.6"].iter_rows(values_only=True)]
    cab = next(r for r in f36 if r and any(isinstance(x, str) and "TIPO DE ACREEDOR" in x for x in r))
    j0 = next(i for i, x in enumerate(cab) if isinstance(x, str) and "TIPO DE ACREEDOR" in x) + 1
    anios = [str(x) for x in cab[j0:] if x is not None][:-1]           # sin la columna TOTAL
    bloques: dict[str, dict] = {}
    actual = None
    for r in f36:
        lab = next((x for x in r if isinstance(x, str)), None) if r else None
        if not lab:
            continue
        k = lab.strip()
        vals = [float(x) / 1e6 if isinstance(x, (int, float)) else 0.0 for x in r[j0:j0 + len(anios)]]
        if k in ("CAPITAL", "INTERÉS"):
            if actual:
                bloques[actual][k.lower()] = vals
        elif not k.startswith("Como"):
            actual = k if k in ("TÍTULOS PÚBLICOS", "LETRAS DEL TESORO", "ORGANISMOS INTERNACIONALES", "ORGANISMOS OFICIALES", "TOTAL", "PRÉSTAMOS") else None
            if actual:
                bloques[actual] = {"servicios": vals}
    out["vencimientos"] = {"anios": anios, "bloques": bloques}
    # A.3.7: capital que vence por año, en pesos y en moneda extranjera (millones de US$)
    f37 = [r for r in wb["A.3.7"].iter_rows(values_only=True)]
    cab = next(r for r in f37 if r and 2026 in r or (r and any(isinstance(x, int) and 2020 < x < 2100 for x in r)))
    j = next(i for i, x in enumerate(cab) if isinstance(x, int))
    anios37 = [str(x) for x in cab[j:] if isinstance(x, int)]
    for r in f37:
        lab = (next((x for x in r if isinstance(x, str)), "") or "").strip()
        if lab in ("TOTAL DEUDA DENOMINADA EN PESOS", "TOTAL DEUDA EN MONEDA EXTRANJERA"):
            clave = "pesos" if "PESOS" in lab else "fx"
            out["vencimientos"][clave] = [float(x) / 1000 if isinstance(x, (int, float)) else 0.0 for x in r[j:j + len(anios37)]]
    out["vencimientos"]["anios37"] = anios37
    return out


def superavit_12m() -> dict | None:
    """Resultado primario del SPN de los últimos 12 meses en % del PIB nominal (PIB de los últimos 4 trimestres, que el INDEC
    publica anualizado, llevado al mismo período con la inflación)."""
    try:
        prim = _serie("452.3_RESULTADO_RIO_0_M_18_54")[-12:]
        pib = _serie("166.2_PPIB_0_0_3")[-4:]
        import instrumentos as I
        ipc = I.serie_bcra(28, "2025-01-01", date.today().isoformat())       # inflación interanual
        inf = ipc[max(ipc)] / 100
        fp, fq = date.fromisoformat(prim[-1][0]), date.fromisoformat(pib[-1][0])
        # centro de la ventana del superávit (12 meses) contra centro de la del PIB (4 trimestres): meses de diferencia
        meses = (fp.year - fq.year) * 12 + fp.month - fq.month - 4.5
        pib_12m = sum(v for _, v in pib) / len(pib) * (1 + inf) ** (max(0.0, meses) / 12)
        return {"valor": sum(v for _, v in prim) / pib_12m * 100, "hasta": prim[-1][0][:7], "pib_pesos_millones": pib_12m}
    except Exception as e:  # noqa: BLE001
        print("superávit primario:", e)
        return None


def bcra_consolidado() -> dict | None:
    """Para la vista Tesoro + BCRA (Sargent y Wallace): deuda del Tesoro en el activo del BCRA (títulos públicos, incluidas
    las letras intransferibles, y adelantos transitorios; datos.gob.ar, último dato publicado) y pasivos remunerados del
    BCRA con el sector privado (pases pasivos y LELIQ; API del BCRA). Todo en millones de US$ al A3500 de cada fecha."""
    try:
        import instrumentos as I

        def dg(sid):
            u = f"https://apis.datos.gob.ar/series/api/series/?ids={sid}&start_date=2024-01-01&limit=1000&format=json"
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8.4.0"}), timeout=40))["data"]
            return d[-1]
        tit, ade, letr = dg("300.1_AP_ACT_TITPUB_0_M_14"), dg("300.1_AP_ACT_ADENAC_0_M_37"), dg("300.1_AP_ACT_TITNAC_0_M_47")
        f = date.fromisoformat(tit[0])
        fin_mes = date(f.year + (f.month == 12), f.month % 12 + 1, 1)
        a = I.serie_bcra(5, f.isoformat(), fin_mes.isoformat())
        tc = a[max(a)]
        hoy = date.today().isoformat()
        pas = 0.0
        for v in (152, 155):                                   # millones de pesos
            x = I.serie_bcra(v, (date.today() - timedelta(days=30)).isoformat(), hoy)
            pas += x[max(x)] if x else 0.0
        a2 = I.serie_bcra(5, (date.today() - timedelta(days=30)).isoformat(), hoy)
        return {"tenencias_musd": (tit[1] + ade[1]) / 1000 / tc, "letras_musd": letr[1] / 1000 / tc, "fecha_tenencias": tit[0][:7],
                "pasivos_musd": pas / a2[max(a2)], "fecha_pasivos": hoy}
    except Exception as e:  # noqa: BLE001
        print("BCRA consolidado:", e)
        return None


def exportar(sim: dict | None) -> dict | None:
    """Datos de partida + tasas de mercado de hoy (de los activos del simulador)."""
    try:
        xlsx, pdf = _fuentes()
        base = leer_excel(xlsx)
        base["acreedores"], base["monedas"], base["fuente_pdf"] = leer_pdf(pdf)
        base["superavit"] = superavit_12m()
        base["bcra"] = bcra_consolidado()
        try:
            import instrumentos as I
            res = I.serie_bcra(1, (date.today().replace(day=1)).replace(month=max(1, date.today().month - 1)).isoformat(), date.today().isoformat())
            base["reservas"] = {"valor": res[max(res)], "fecha": max(res).isoformat()}      # millones de US$
        except Exception as e:  # noqa: BLE001
            print("reservas:", e)
        CACHE.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("sostenibilidad: uso lo guardado,", e)
        try:
            base = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None
    mkt = {}
    if sim:
        def mediana(tipo, k):
            xs = sorted(a[k] for a in sim["activos"] if a["tipo"] == tipo and a.get(k) is not None)
            return xs[len(xs) // 2] if xs else None
        usd = None
        try:
            g = json.loads((BASE / "datos" / "mercados_globales.json").read_text(encoding="utf-8"))
            if sim.get("embi"):
                usd = sim["embi"] / 100 + g["ust10"]["puntos"][-1][1]
        except Exception:  # noqa: BLE001
            pass
        mkt = {"embi": sim.get("embi"), "usd": usd or mediana("usd", "tir_mep"), "usd_fuente": "riesgo país + Treasury 10 años" if usd else "mediana de los bonos en dólares",
               "pesos": mediana("pesos", "tir"), "cer": mediana("cer", "tir"), "infl_mensual": (sim.get("neutro") or {}).get("infl")}
    base["mercado"] = mkt
    return base


ESTILOS = """
#ds .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 12px}
#ds .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#ds .ctr output{font-size:15px;color:var(--fg);font-weight:700;font-variant-numeric:tabular-nums}
#ds .ctr input[type=range]{accent-color:var(--acento)}
#ds .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#ds .fila{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 12px}
#ds .chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
#ds .chips span,#ds .fila>span{font-size:12.5px;color:var(--mut)}
#ds .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#ds .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#ds .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:0 0 12px}
#ds .kpi{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}
#ds .kpi small{display:block;color:var(--mut);font-size:12px}
#ds .kpi b{display:block;font-size:24px;margin:3px 0 1px;font-variant-numeric:tabular-nums}
#ds .kpi span{font-size:12.5px;color:var(--mut)}
#ds .sube{color:var(--pierde)}#ds .baja{color:var(--gana)}
#ds details.mas{margin:-4px 0 12px}#ds details.mas summary{cursor:pointer;font-size:13px;color:var(--acento)}
#ds-graf svg,#ds-venc svg{display:block;width:100%}
#ds .ds-ref{font-size:12.5px;color:var(--mut);margin:6px 0 10px}
#ds .ab-ctl{border:1px solid var(--line);border-radius:12px;padding:12px 14px 2px;margin:0 0 12px}
#ds .ab-que{font-size:13.5px;line-height:1.55;margin:0 0 10px}
#ds-rg svg{display:block;width:100%}
#ds .ds-alerta{font-size:13.5px;line-height:1.5;border-left:3px solid var(--pierde);background:var(--hover);padding:10px 14px;border-radius:8px;margin:0 0 12px}
#ds h3{font-size:16px;margin:22px 0 4px}
#ds .ley{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--mut);margin:4px 0 6px}#ds .ley i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('ds-datos').textContent),T=M.tasa_hoy,K=M.mercado||{},A=M.acreedores,MO=M.monedas;
const $=id=>document.getElementById(id), nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const anio0=new Date().getFullYear(), N=10, PI=2.5, dTot=A.total[1], pibUSD=A.total[0]/A.total[1]*100/1000;   // PIB en miles de millones de US$
const infA=K.infl_mensual?(Math.pow(1+K.infl_mensual/100,12)-1)*100:25, real=n=>((1+n/100)/(1+infA/100)-1)*100;
const HOY={usd:(T.usd||.033)*100, cer:(T.cer||.005)*100, pesos:real((T.pesos_nominal||.3)*100), multi:(T.multi||.05)*100};
const MKT={usd:K.usd||10, cer:K.cer!=null?K.cer:HOY.cer, pesos:K.pesos!=null?real(K.pesos):HOY.pesos};
// grupos de partida en % del PIB: acreedor × moneda (dólar linked y euros cuentan como moneda extranjera)
const frac=(m)=>{const s=Object.values(m).reduce((a,b)=>a+b,0);return {fx:((m.usd||0)+(m.eur||0)+(m.dl||0))/s,cer:(m.cer||0)/s,pesos:(m.pesos||0)/s}};
// los % del PIB del PDF vienen redondeados a un decimal: se reescalan para que sumen el total oficial
const esc0=A.total[1]/(A.privados[1]+A.elegible[1]+A.multi[1]+A.agencias[1]);
// Tesoro + BCRA: parte de la deuda con organismos del Estado que está en el BCRA (se cancela al consolidar) y pasivos remunerados del BCRA con privados
const BC=M.bcra, pibM=A.total[0]/A.total[1]*100, sB=BC?Math.min(.95,BC.tenencias_musd/pibM*100/(A.agencias[1]||1)):0, pbc0=BC?BC.pasivos_musd/pibM*100:0;
const fp=frac(MO.privados), fa=frac(MO.agencias), dP=(A.privados[1]+A.elegible[1])*esc0, dM=A.multi[1]*esc0, dA=A.agencias[1]*esc0;
// parte de títulos y letras que ya venció (y se renovó a tasa de mercado) al final de cada año, según el perfil oficial
const V=M.vencimientos, B=V.bloques, cap=k=>((B[k]||{}).capital||[]);
// vencimientos de capital por moneda (miles de millones de US$): en moneda extranjera, sin los organismos (que no se renuevan a tasa de mercado)
const vPe=V.pesos||[], vFx=(V.fx||[]).map((x,i)=>Math.max(0,x-(cap('ORGANISMOS INTERNACIONALES')[i]||0)-(cap('ORGANISMOS OFICIALES')[i]||0)));
const pct=(o,k)=>(o[k]||0)/Object.values(o).reduce((a,b)=>a+b,0);
const stockPe=(A.privados[0]*(pct(MO.privados,'pesos')+pct(MO.privados,'cer'))+A.agencias[0]*(pct(MO.agencias,'pesos')+pct(MO.agencias,'cer')))/1000;
const stockFx=(A.privados[0]*(1-pct(MO.privados,'pesos')-pct(MO.privados,'cer'))+A.agencias[0]*(1-pct(MO.agencias,'pesos')-pct(MO.agencias,'cer')))/1000;
const acum=(v,st)=>{const o=[];let a=0;for(let t=0;t<=N;t++){a+=(v[t]||0);o.push(Math.min(1,a/st))}return o};
const renovPe=acum(vPe,stockPe), renovFx=acum(vFx,stockFx);
const sup0=M.superavit?M.superavit.valor:1.5, pibPesos=M.superavit?M.superavit.pib_pesos_millones:null;
const G_HIST=2.2;   // crecimiento real promedio 2004-2025 (EMAE)
const base={g:G_HIST,pb:+sup0.toFixed(1),iusd:+MKT.usd.toFixed(1),dq:0,rp:+MKT.pesos.toFixed(1),rcer:+MKT.cer.toFixed(1),imulti:+HOY.multi.toFixed(1),beta:5,umbral:55,ps:0,sorp:0,reac:0,efx:0};
const ESC={base:['Mercado de hoy',{}],crisis:['Salto del dólar',{dq:40,g:2}],fuerte:['Crecimiento fuerte',{g:5,iusd:Math.max(6,+MKT.usd.toFixed(1)-3)}],
  sin:['Sin superávit',{pb:0}],barata:['Vuelve a financiarse barato',{iusd:7,rp:2}],parada:['Parada súbita (2 años sin financiamiento en dólares)',{ps:2,dq:40}]};
let st={...base}, vista='bruta', abanico=false;
// sh (opcional): sacudones por año {g, dq, sp (puntos de tasa), pb} para el abanico
function proyectar(s,pbO,sh){
  let P={fx:dP*fp.fx,cer:dP*fp.cer,pe:dP*fp.pesos}, Mu=dM, Ag={fx:dA*fa.fx,cer:dA*fa.cer,pe:dA*fa.pesos};
  let PB=pbc0;   // pasivos remunerados del BCRA con privados (vista consolidada)
  const est=()=>vista==='bruta'?Ag.fx+Ag.cer+Ag.pe:vista==='consolidada'?(Ag.fx+Ag.cer+Ag.pe)*(1-sB)+PB:0;
  const tot=()=>P.fx+P.cer+P.pe+Mu+est(), mercado=()=>P.fx+P.cer+P.pe+Mu;
  const m0=mercado(), out=[[anio0,tot(),P.fx+P.cer+P.pe,Mu,est()]];
  for(let t=1;t<=N;t++){const w=renovFx[t-1]??1, wp=renovPe[t-1]??1, e=sh?sh[t-1]:null;
    const parada=s.ps>0&&t<=s.ps;   // parada súbita: nadie presta dólares; el PIB cae el primer año
    // reacción fiscal (Bohn): el superávit sube reac pp por cada 10 puntos de deuda con privados y organismos por encima de la de hoy;
    // por encima de la zona de riesgo ya no sube más (fatiga fiscal, Ghosh y otros 2013). Tope: ±3 pp.
    const reacF=s.reac?Math.max(-3,Math.min(3,s.reac*(Math.min(mercado(),s.umbral)-m0)/10)):0;
    // efecto balance (Eichengreen y Hausmann): una suba del dólar real achica el PIB efx pp por cada 10%
    const dq=(t===1?s.dq/100:0)+(e?e.dq/100:0), g=(s.g+(e?e.g:0)+(parada?(t===1?-5:-1):0)-(s.efx||0)*Math.max(0,dq*100)/10)/100, pb=(pbO??s.pb)+(e?e.pb:0)+reacF;
    // el riesgo país sube beta pb por cada punto de deuda (con privados y organismos) por encima de la de hoy (+4 pp si hubo parada súbita)
    const extra=s.beta*(mercado()-m0)/100+(e?e.sp:0)+(s.ps>0?4:0);
    const fxF=(i)=>(1+i/100)*(1+dq)/((1+PI/100)*(1+g)), rF=r=>(1+r/100)/(1+g);
    const d0t=tot();
    if(t===1&&s.sorp>0){P.pe/=1+s.sorp/100;Ag.pe/=1+s.sorp/100}
    if(e&&e.cont)P.pe+=e.cont;   // pasivos contingentes (ej.: rescate bancario): deuda nueva en pesos con privados
    const sumA=tot();
    P.fx*=fxF(HOY.usd+(s.iusd+extra-HOY.usd)*w);
    // sorpresa de inflación el primer año: licúa la deuda en pesos sin ajuste; después el mercado pide más tasa en pesos
    const erp=(e?e.rp:0)+(s.sorp>0?Math.min(5,s.sorp/10):0);
    P.cer*=rF(HOY.cer+(s.rcer+erp-HOY.cer)*wp); P.pe*=rF(HOY.pesos+(s.rp+erp-HOY.pesos)*wp);
    Mu*=fxF(s.imulti);                                           // organismos: siguen cobrando su tasa
    Ag.fx*=fxF(HOY.usd); Ag.cer*=rF(HOY.cer); Ag.pe*=rF(HOY.pesos); // deuda entre organismos del Estado: a la tasa de hoy
    PB*=rF(s.rp+erp);                                              // pasivos del BCRA: a la tasa real en pesos de mercado
    const dPre=tot();
    if(parada){const mov=P.fx*Math.min(1,(vFx[t-1]||0)/stockFx);P.fx-=mov;Ag.fx+=mov}
    const otrosPar=tot()-dPre;  // lo que vence en dólares con privados se paga con dólares del BCRA (letras intransferibles)
    // tasa real efectiva del año (incluye el efecto del dólar sobre la deuda en moneda extranjera): (1+r)/(1+g) = deuda después / antes
    const sumD=tot();
    const rEf=sumA>0?(sumD/sumA*(1+g)-1)*100:0;
    const pr=P.fx+P.cer+P.pe; if(pr>0){const k=Math.max(0,(pr-pb)/pr);P.fx*=k;P.cer*=k;P.pe*=k}   // el superávit cancela deuda con privados
    // descomposición (como la presenta el FMI): cambio = tasa + crecimiento + dólar + superávit + otros
    const fxD=P.fx+Mu+(vista==='bruta'?Ag.fx:vista==='consolidada'?Ag.fx*(1-sB):0);   // aprox.: deuda en moneda extranjera al cierre
    const crec=-(sumD-otrosPar)*g, dolar=fxD*dq/(1+dq), sup=tot()-sumD, otros=(sumA-d0t)+otrosPar;
    const tasa=(sumD-otrosPar-sumA)-crec-dolar;
    out.push([anio0+t,tot(),P.fx+P.cer+P.pe,Mu,est(),rEf,g*100,{tasa,crec,dolar,sup,otros,cambio:tot()-d0t}])}
  return out}
function estabiliza(s){const d0=proyectar(s)[0][1];let lo=-10,hi=15;for(let n=0;n<50;n++){const m=(lo+hi)/2;if(proyectar(s,m)[N][1]>d0)lo=m;else hi=m}return (lo+hi)/2}
const COL={p:'#c8321e',m:'#b45309',a:'#8a8a94'};
// Abanico: sacudones anuales calibrados con la historia argentina (crecimiento 2004-2025: desvío 5,5 pp; dólar real ~20%;
// riesgo país ~300 pb, persistente; superávit ±1 pp). Un factor común hace que los años malos vengan juntos:
// menos crecimiento, más dólar, más riesgo país y menos superávit.
const SD={g:5,dq:18,sp:3,rp:3,pb:1}, RHO_Q=.7, RHO_R=.6, CAMINOS=500;   // RHO_Q: el dólar real corrige ~la mitad del desvío en 2 años
function azar(seed){let a=seed>>>0;return ()=>{a=(a+0x6D2B79F5)>>>0;let t=a;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296}}
function normal(r){let u=0;while(!u)u=r();return Math.sqrt(-2*Math.log(u))*Math.cos(2*Math.PI*r())}
// números al azar fijos (semilla): los controles cambian cómo se combinan, no el azar
let CRUDO=null;
function crudos(){if(CRUDO)return CRUDO;const r=azar(20261201);CRUDO=[];
  for(let c=0;c<CAMINOS;c++){const p=[];for(let t=0;t<N;t++)p.push([normal(r),normal(r),normal(r),normal(r),normal(r),normal(r)]);CRUDO.push(p)}return CRUDO}
// AB: lo que elige el usuario. turb = tamaño de los sacudones (1 = como 2004-2025); junt = cuánto vienen juntos los años malos
const AB={turb:1,junt:.5,on:{g:1,dq:1,sp:1,rp:1,pb:1},ej:0,verEj:false};
function sacudones(){const a=Math.sqrt(AB.junt),b=Math.sqrt(1-AB.junt),m=AB.turb,o=AB.on;
  return crudos().map(path=>{let sp=0,rp=0,q=0;return path.map(([z,e1,e2,e3,e4,e5])=>{
    sp=RHO_R*sp+SD.sp*m*o.sp*(a*z+b*e1);
    rp=RHO_R*rp+SD.rp*m*o.rp*(a*z+b*e2);
    const q1=RHO_Q*q+SD.dq*m*o.dq*(a*z+b*e3), dq=(1+q1/100)/(1+q/100)*100-100; q=q1;   // dólar real que vuelve a su promedio
    return {g:SD.g*m*o.g*(-a*z+b*e4),dq,sp,rp,pb:SD.pb*m*o.pb*(-a*z+b*e5)}})})}
const r5=x=>{const v=Math.round(x*20)*5;return v===0&&x>0?'menos de 5':String(v)};
function percentiles(s){const tr=[],cruza=[];for(const sh of sacudones()){const r=proyectar(s,null,sh);tr.push(r.map(p=>p[1]));cruza.push(r.some(p=>p[2]+p[3]>s.umbral))}
  const ejemplos=[0,1,2].map(k=>{const i=(AB.ej*3+k)*37%CAMINOS;return {serie:tr[i],cruza:cruza[i],n:i+1}});
  const q=(arr,x)=>{const a=arr.slice().sort((u,v)=>u-v);return a[Math.min(a.length-1,Math.floor(x*a.length))]};
  const out=[];for(let t=0;t<=N;t++){const col=tr.map(c=>c[t]);out.push([q(col,.1),q(col,.25),q(col,.5),q(col,.75),q(col,.9)])}
  const fin=tr.map(c=>c[N]),d0=tr[0][0];
  return {bandas:out,ejemplos,pSube:fin.filter(v=>v>d0).length/fin.length,pUmbral:cruza.filter(Boolean).length/cruza.length}}
function graf(r,ab){const g=$('ds-graf'),W=Math.max(g.clientWidth,300),H=W<600?240:300,ml=40,mr=12,mt=14,mb=26;
  const hist=vista==='bruta'?M.historia.map(([e,v])=>{const y=+(String(e).match(/\d{4}/)||[0])[0];const q=/^1/.test(e)&&/trim/i.test(e)?.25:/^2/.test(e)&&/trim/i.test(e)?.5:/trim/i.test(e)?.75:0;return [y+q,v]}).filter(p=>p[0]>=2004):[];
  const x00=hist.length?hist[0][0]:anio0-1, pr=r.map(p=>[p[0]+.5,p]);
  const xs=hist.map(p=>p[0]).concat(pr.map(p=>p[0])),ys=hist.map(p=>p[1]).concat(r.map(p=>p[1])).concat(ab?ab.bandas.map(b=>Math.min(b[4],250)):[]);
  const x0=Math.min(x00,...xs),x1=Math.max(...xs),y1=Math.max(60,Math.ceil(Math.max(...ys)/20)*20),X=x=>ml+(x-x0)/(x1-x0||1)*(W-ml-mr),Y=v=>mt+(y1-v)/y1*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Deuda en % del PIB">`;
  for(let v=0;v<=y1;v+=20)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v}%</text>`;
  const paso=x1-x0>12?4:1;for(let a=Math.ceil(x0/paso)*paso;a<=x1;a+=paso)s+=`<text x="${X(a)}" y="${H-8}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${a}</text>`;
  if(hist.length){s+=`<rect x="${X(pr[0][0])}" y="${mt}" width="${W-mr-X(pr[0][0])}" height="${H-mt-mb}" fill="var(--hover)"/>`;
    s+=`<polyline fill="none" stroke="currentColor" opacity=".5" stroke-width="2" points="${hist.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`}
  if(ab){const banda=(lo,hi,op)=>`<polygon fill="var(--acento)" opacity="${op}" points="${pr.map((p,i)=>X(p[0])+','+Y(Math.min(y1,ab.bandas[i][hi]))).join(' ')} ${pr.slice().reverse().map((p,i)=>X(p[0])+','+Y(ab.bandas[r.length-1-i][lo])).join(' ')}"/>`;
    s+=banda(0,4,.14)+banda(1,3,.22);
    s+=`<polyline fill="none" stroke="var(--acento)" stroke-width="2.4" points="${pr.map((p,i)=>X(p[0])+','+Y(ab.bandas[i][2])).join(' ')}"/>`;
    if(AB.verEj)ab.ejemplos.forEach((e,k)=>{const c=['#c8321e','#2f8a4e','#7b3fa0'][k];
      s+=`<polyline fill="none" stroke="${c}" stroke-width="1.6" stroke-dasharray="4 3" points="${pr.map((p,i)=>X(p[0])+','+Y(Math.min(y1,e.serie[i]))).join(' ')}"/>`;
      s+=`<text x="${X(pr[N][0])+2}" y="${Y(Math.min(y1,e.serie[N]))+4}" font-size="10.5" fill="${c}">#${e.n}</text>`});
    s+=`<text x="${X(pr[N][0])-4}" y="${Y(ab.bandas[N][2])-8}" text-anchor="end" font-size="12" font-weight="700" fill="var(--acento)">${nf(ab.bandas[N][2],0)}%</text>`;
    g.innerHTML=s+'</svg>';
    $('ds-ley').innerHTML=`<span><i style="background:var(--acento);opacity:.45"></i>La mitad de los caminos</span><span><i style="background:var(--acento);opacity:.2"></i>8 de cada 10 caminos</span><span><i style="background:var(--acento)"></i>Camino del medio</span>`+(AB.verEj?`<span>· punteadas: 3 de las 500 historias (#${ab.ejemplos.map(e=>e.n).join(', #')})</span>`:'')+(hist.length?`<span><i style="background:currentColor;opacity:.5"></i>Historia (deuda bruta)</span>`:'');return}
  // proyección apilada por acreedor
  const capas=vista!=='neta'?[[2,COL.p],[3,COL.m],[4,COL.a]]:[[2,COL.p],[3,COL.m]];let base0=r.map(()=>0);
  for(const [k,c] of capas){const top=r.map((p,i)=>base0[i]+p[k]);
    s+=`<polygon fill="${c}" opacity=".22" points="${pr.map((p,i)=>X(p[0])+','+Y(top[i])).join(' ')} ${pr.slice().reverse().map((p,i)=>X(p[0])+','+Y(base0[r.length-1-i])).join(' ')}"/>`;base0=top}
  const fin=r[N][1],d0=r[0][1],col=fin>d0+.5?'var(--pierde)':fin<d0-.5?'var(--gana)':'var(--acento)';
  s+=`<polyline fill="none" stroke="${col}" stroke-width="2.6" points="${pr.map(p=>X(p[0])+','+Y(p[1][1])).join(' ')}"/>`;
  s+=`<text x="${X(pr[N][0])-4}" y="${Y(fin)-8}" text-anchor="end" font-size="12" font-weight="700" fill="${col}">${nf(fin,0)}%</text>`;
  g.innerHTML=s+'</svg>';
  $('ds-ley').innerHTML=`<span><i style="background:${COL.p};opacity:.5"></i>Privados</span><span><i style="background:${COL.m};opacity:.5"></i>Organismos (FMI, BID, Banco Mundial…)</span>`+(vista==='bruta'?`<span><i style="background:${COL.a};opacity:.5"></i>Organismos del propio Estado (BCRA, FGS…)</span><span><i style="background:currentColor;opacity:.5"></i>Historia (deuda bruta)</span>`:vista==='consolidada'?`<span><i style="background:${COL.a};opacity:.5"></i>Otros organismos del Estado (FGS, Banco Nación…) y pasivos del BCRA con privados</span>`:'')}
function vencimientos(){const g=$('ds-venc'),W=Math.max(g.clientWidth,300),H=210,ml=40,mr=8,mt=16,mb=24;
  const an=V.anios37.slice(0,10),org=an.map((_,i)=>(cap('ORGANISMOS INTERNACIONALES')[i]||0)+(cap('ORGANISMOS OFICIALES')[i]||0));
  const capas=[[vPe,'#6ea6e6'],[vFx,'#1f5fa8'],[org,COL.m]],tot=an.map((_,i)=>capas.reduce((s,[v])=>s+(v[i]||0),0));
  const y1=Math.ceil(Math.max(...tot)/20)*20,bw=(W-ml-mr)/an.length*.62,X=i=>ml+(i+.5)*(W-ml-mr)/an.length,Y=v=>mt+(y1-v)/y1*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Capital que vence por año, por moneda">`;
  for(let v=0;v<=y1;v+=20)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v}</text>`;
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  const sv=k=>((B[k]||{}).servicios||[]);
  an.forEach((a,i)=>{let y0=0;const j=(V.anios||[]).indexOf(a);
    const fila=(n,v)=>`<tr><td>${n}</td><td>US$ ${nf(v,1)} mil M</td></tr>`;
    const th=`<b>${a==='2026'?'2.º semestre de 2026':a}</b> · capital total US$ ${nf(tot[i],1)} mil M<table>`+
      `<tr><td colspan="2"><b>Capital, por moneda</b></td></tr>`+fila('En pesos (LECAP, BONCAP, CER, dólar linked)',vPe[i]||0)+fila('En moneda extranjera, bonos y otros',vFx[i]||0)+fila('En moneda extranjera, con organismos',org[i]||0)+
      (j>=0?`<tr><td colspan="2"><b>Capital e intereses, por acreedor</b></td></tr>`+fila('Títulos públicos (bonistas y organismos del Estado)',sv('TÍTULOS PÚBLICOS')[j]||0)+fila('Letras del Tesoro',sv('LETRAS DEL TESORO')[j]||0)+fila('Organismos internacionales (FMI, BID, Banco Mundial, CAF)',sv('ORGANISMOS INTERNACIONALES')[j]||0)+fila('Organismos oficiales (Club de París y otros países)',sv('ORGANISMOS OFICIALES')[j]||0):'')+
      `</table><span style="opacity:.7">Incluye la deuda dentro del Estado. Al tipo de cambio de la fecha de los datos.</span>`;
    s+=`<g data-tip="${at(th)}">`;
    capas.forEach(([v,c])=>{const x=v[i]||0;s+=`<rect x="${X(i)-bw/2}" y="${Y(y0+x)}" width="${bw}" height="${Y(y0)-Y(y0+x)}" fill="${c}" opacity=".85"/>`;y0+=x});s+='</g>';
    s+=`<text x="${X(i)}" y="${Y(y0)-4}" text-anchor="middle" font-size="11" font-weight="600" fill="currentColor">${nf(y0,0)}</text><text x="${X(i)}" y="${H-7}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${a==='2026'?"2.º sem. '26":a}</text>`});
  g.innerHTML=s+'</svg>';
  const k=1,fx=(vFx[k]||0)+(org[k]||0);
  $('ds-venc-txt').innerHTML=`En ${an[k]} vence capital por <b>US$ ${nf(tot[k],0)} mil millones</b> (${nf(tot[k]/pibUSD*100,1)}% del PIB). <b>En pesos: ${nf(vPe[k]||0,0)}</b> (LECAP, BONCAP, CER; se renuevan en el mercado local). <b>En moneda extranjera: ${nf(fx,0)}</b>, de los cuales ${nf(org[k]||0,0)} son con organismos. Todo está expresado en dólares al tipo de cambio del ${M.periodo}, aunque buena parte se pague en pesos; incluye lo que vence con organismos del propio Estado, que en la práctica se renueva.`}
function todo(){for(const k of Object.keys(st)){const el=$('ds-'+k);if(el){el.value=st[k];$('ds-'+k+'-o').textContent=k==='sorp'?(st[k]?'+'+nf(st[k],0)+'%':'no'):k==='beta'?nf(st[k],0)+' pb':k==='reac'||k==='efx'?(st[k]?nf(st[k],k==='efx'?2:1)+' pp':'no'):k==='ps'?(st[k]?st[k]+(st[k]>1?' años':' año'):'no'):k==='umbral'?nf(st[k],0)+'% del PIB':nf(st[k],1)+'%'}}
  const r=proyectar(st),d0=r[0][1],fin=r[N][1],est=estabiliza(st),cambio=fin-d0,c=Math.round(cambio);
  const lic=st.sorp>0?(dP*fp.pesos+(vista==='bruta'?dA*fa.pesos:0))*(1-1/(1+st.sorp/100)):0;
  const cruce=r.find(p=>p[2]+p[3]>st.umbral), zona=cruce?` · <b class="sube">entra en la zona de riesgo (${nf(st.umbral,0)}% con privados y organismos) en ${cruce[0]}</b>`:` · no entra en la zona de riesgo (${nf(st.umbral,0)}%)`;
  // parada súbita: dólares que hay que poner contra las reservas
  if(st.ps>0){const anios=V.anios37.slice(0,st.ps),u=vFx.slice(0,st.ps).reduce((a,b)=>a+(b||0),0),res=M.reservas?M.reservas.valor/1000:null;
    $('ds-parada').innerHTML=`<b>Parada súbita:</b> durante ${st.ps===1?'un año':st.ps+' años'} (${anios.map(a=>a===String(anio0)?'2.º semestre de '+a:a).join(' y ')}) nadie le presta dólares al Tesoro. Vence capital en moneda extranjera (sin organismos) por <b>US$ ${nf(u,0)} mil millones</b>, más intereses`+
      (res?`, contra reservas brutas del BCRA de <b>US$ ${nf(res,0)} mil millones</b> (${M.reservas.fecha.split('-').reverse().join('/')}): ${u>res*.5?'se lleva más de la mitad':'se lleva '+nf(u/res*100,0)+'%'}`:'')+
      `. El Tesoro le compra esos dólares al BCRA con letras (como se hizo desde 2010): baja la deuda con privados y sube la deuda con el BCRA. Además, el PIB cae 5% el primer año y el riesgo país queda 4 puntos más alto.`;$('ds-parada').hidden=false}
  else $('ds-parada').hidden=true;
  const pesos=v=>pibPesos?` ≈ $ ${nf(v/100*pibPesos/1e6,1)} billones por año`:'';
  const ab=abanico?percentiles(st):null;
  if(ab){const b=ab.bandas[N];
    $('ds-kpis').innerHTML=`<div class="kpi"><small>Deuda ${vista==='bruta'?'bruta':vista==='consolidada'?'Tesoro + BCRA':'con privados y organismos'} en ${anio0+N}, camino del medio</small><b>${nf(b[2],0)}% del PIB</b><span>hoy ${nf(d0,1)}%</span></div>`+
     `<div class="kpi"><small>8 de cada 10 caminos terminan entre</small><b>${nf(b[0],0)}% y ${nf(b[4],0)}%</b><span>del PIB en ${anio0+N}</span></div>`+
     `<div class="kpi"><small>Termina más alta que hoy</small><b class="${ab.pSube>.5?'sube':'baja'}">en ${r5(ab.pSube)} de cada 100 caminos</b><span>la deuda con privados y organismos entra en la zona de riesgo (${nf(st.umbral,0)}%) en ${r5(ab.pUmbral)} de cada 100</span></div>`}
  else $('ds-kpis').innerHTML=`<div class="kpi"><small>Deuda ${vista==='bruta'?'bruta':vista==='consolidada'?'Tesoro + BCRA':'con privados y organismos'} en ${anio0+N}, si nada cambia</small><b class="${cambio>.5?'sube':cambio<-.5?'baja':''}">${nf(fin,0)}% del PIB</b><span>hoy ${nf(d0,1)}% (${M.periodo})${zona}${lic?` · la sorpresa de inflación licúa ${nf(lic,1)} puntos del PIB`:''}</span></div>`+
   `<div class="kpi"><small>Cambio en ${N} años</small><b class="${cambio>.5?'sube':cambio<-.5?'baja':''}">${c>0?'+':''}${nf(c||0,0)} pp</b><span>${cambio>.5?'la deuda sube':cambio<-.5?'la deuda baja':'se mantiene'}</span></div>`+
   `<div class="kpi"><small>Superávit primario que la deja igual</small><b>${nf(est,1)}% del PIB</b><span>${pesos(est)}; supuesto ${nf(st.pb,1)}%</span></div>`;
  $('ds-tabla').innerHTML='<tr><th>Año</th><th class="n">Total</th><th class="n">Privados</th><th class="n">Organismos</th>'+(vista!=='neta'?'<th class="n">'+(vista==='bruta'?'Organismos del Estado':'Otros del Estado y BCRA')+'</th>':'')+'</tr>'+
    r.map(p=>`<tr><td>${p[0]}</td><td class="n"><b>${nf(p[1],1)}%</b></td><td class="n">${nf(p[2],1)}%</td><td class="n">${nf(p[3],1)}%</td>${vista!=='neta'?`<td class="n">${nf(p[4],1)}%</td>`:''}</tr>`).join('');
  graf(r,ab);rmenosg(r);
  window.DEUDA=window.DEUDA||{};DEUDA.proy={vista,abanico,st:{...st},filas:r.map(p=>p.slice(0,5)),kpis:$('ds-kpis').innerText,bandas:ab?ab.bandas:null}}
function rmenosg(r){const g=$('ds-rg'),W=Math.max(g.clientWidth,300),H=W<600?230:270,ml=40,mr=8,mt=14,mb=24,f=r.slice(1);
  const C=[['tasa','Intereses (tasa real)','#c8321e'],['dolar','Suba del dólar real','#7b3fa0'],['crec','Crecimiento del PIB','#2f8a4e'],['sup','Superávit primario','#1f5fa8'],['otros','Otros (contingentes, inflación sorpresa, parada súbita)','#8a8a94']];
  let lo=0,hi=0;f.forEach(p=>{let a=0,b=0;C.forEach(([k])=>{const v=p[7][k];if(v>0)a+=v;else b+=v});hi=Math.max(hi,a);lo=Math.min(lo,b)});
  hi=Math.max(2,Math.ceil(hi));lo=Math.min(-2,Math.floor(lo));
  const bw=(W-ml-mr)/f.length*.62,X=i=>ml+(i+.5)*(W-ml-mr)/f.length,Y=x=>mt+(hi-x)/(hi-lo)*(H-mt-mb);
  const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Por qué cambia la deuda cada año">`;
  const paso=hi-lo>20?5:hi-lo>8?2:1;
  for(let x=Math.ceil(lo/paso)*paso;x<=hi;x+=paso)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(x)}" y2="${Y(x)}" stroke="currentColor" opacity="${x===0?.45:.08}"/><text x="${ml-6}" y="${Y(x)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${x>0?'+':''}${x}</text>`;
  f.forEach((p,i)=>{const d=p[7];let a=0,b=0;
    const th=`<b>${p[0]}</b>: la deuda ${d.cambio>=0?'sube':'baja'} <b>${nf(Math.abs(d.cambio),1)} puntos del PIB</b> (queda en ${nf(p[1],1)}%)<table>`+C.map(([k,n])=>`<tr><td>${n}</td><td>${d[k]>0?'+':''}${nf(d[k],1)}</td></tr>`).join('')+`</table><span style="opacity:.7">Tasa real efectiva ${nf(p[5],1)}% · crecimiento ${nf(p[6],1)}%</span>`;
    s+=`<g data-tip="${at(th)}"><rect x="${X(i)-bw/2-3}" y="${mt}" width="${bw+6}" height="${H-mt-mb}" fill="transparent"/>`;
    C.forEach(([k,,c])=>{const v=d[k];if(Math.abs(v)<.01)return;const y0=v>0?a:b,y1=y0+v;s+=`<rect x="${X(i)-bw/2}" y="${Y(Math.max(y0,y1))}" width="${bw}" height="${Math.abs(Y(y1)-Y(y0))}" fill="${c}" opacity=".82"/>`;if(v>0)a=y1;else b=y1});
    s+=`<circle cx="${X(i)}" cy="${Y(d.cambio)}" r="4.5" fill="var(--card)" stroke="currentColor" stroke-width="2"/></g><text x="${X(i)}" y="${H-7}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${p[0]}</text>`});
  g.innerHTML=s+'</svg>';
  $('ds-rg-ley').innerHTML=C.map(([,n,c])=>`<span><i style="background:${c}"></i>${n}</span>`).join('')+'<span><i style="background:transparent;border:2px solid currentColor;border-radius:50%"></i>Cambio neto</span>';
  // lectura automática: qué pesa más en los 10 años
  const sum=k=>f.reduce((x,p)=>x+p[7][k],0),tot=f.reduce((x,p)=>x+p[7].cambio,0),rg=f.map(p=>p[5]-p[6]),
    pos=rg.findIndex((v,i)=>v>0&&rg.slice(i).filter(x=>x>0).length>=Math.min(3,rg.length-i));
  const mayor=C.slice().sort((x,y)=>Math.abs(sum(y[0]))-Math.abs(sum(x[0])))[0];
  $('ds-rg-txt').innerHTML=`Cada barra separa por qué la deuda (en % del PIB) cambia ese año: lo que la empuja hacia arriba va sobre el cero y lo que la baja, debajo; el círculo es el cambio neto. Pasá el mouse por un año para ver los números. `+
    `En los ${N} años la deuda ${tot>=0?'sube':'baja'} <b>${nf(Math.abs(tot),0)} puntos</b>: intereses ${nf(sum('tasa'),0)}, crecimiento ${nf(sum('crec'),0)}, dólar ${nf(sum('dolar'),0)}, superávit ${nf(sum('sup'),0)}${Math.abs(sum('otros'))>.5?`, otros ${nf(sum('otros'),0)}`:''}. Lo que más pesa: <b>${mayor[1].toLowerCase()}</b>. `+
    (rg[0]<0?(pos>=0?`Hoy los intereses reales son bajos (deuda barata del canje de 2020) y el crecimiento les gana; a medida que esa deuda se renueva a tasa de mercado, <b>desde ${f[pos][0]} los intereses le ganan al crecimiento</b> y hace falta superávit para que no suba.`:`Con estos supuestos el crecimiento les gana a los intereses los ${N} años.`)
     :`Con estos supuestos los intereses ya le ganan al crecimiento desde el primer año: sin superávit, la deuda sube.`);
  // tabla año por año con la descomposición
  $('ds-tabla-d').innerHTML='<tr><th>Año</th><th class="n">Deuda</th><th class="n">Cambio</th>'+C.map(([,n])=>`<th class="n">${n.split(' (')[0]}</th>`).join('')+'<th class="n">Tasa real efectiva</th><th class="n">Crecimiento</th></tr>'+
    f.map(p=>`<tr><td>${p[0]}</td><td class="n"><b>${nf(p[1],1)}%</b></td><td class="n">${p[7].cambio>0?'+':''}${nf(p[7].cambio,1)}</td>${C.map(([k])=>`<td class="n">${nf(p[7][k],1)}</td>`).join('')}<td class="n">${nf(p[5],1)}%</td><td class="n">${nf(p[6],1)}%</td></tr>`).join('')}
const raiz=$('ds');
const abTxt=()=>{$('ab-turb-o').textContent=AB.turb===1?'como la historia':'× '+nf(AB.turb,2);$('ab-junt-o').textContent=nf(AB.junt,2)};abTxt();
$('ab-turb').addEventListener('input',e=>{AB.turb=+e.target.value;abTxt();todo()});
$('ab-junt').addEventListener('input',e=>{AB.junt=+e.target.value;abTxt();todo()});
$('ab-on').addEventListener('click',e=>{const b=e.target.closest('[data-on]');if(!b)return;const k=b.dataset.on;AB.on[k]=AB.on[k]?0:1;b.classList.toggle('on',!!AB.on[k]);todo()});
$('ab-ej').addEventListener('click',()=>{AB.verEj=!AB.verEj;$('ab-ej').textContent=AB.verEj?'Ocultar las historias':'Ver 3 historias de ejemplo';$('ab-ej').classList.toggle('on',AB.verEj);$('ab-otras').hidden=!AB.verEj;todo()});
$('ab-otras').addEventListener('click',()=>{AB.ej++;todo()});
raiz.addEventListener('input',e=>{const k=(e.target.id||'').replace('ds-','');if(k in st){st[k]=+e.target.value;raiz.querySelectorAll('[data-e]').forEach(c=>c.classList.remove('on'));todo()}});
$('ds-esc').innerHTML='<span>Escenarios:</span>'+Object.entries(ESC).map(([k,[n]])=>`<button type="button" class="chip${k==='base'?' on':''}" data-e="${k}">${n}</button>`).join('');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-e],[data-v],[data-a]');if(!b)return;
  if(b.dataset.a){abanico=b.dataset.a==='si';raiz.querySelectorAll('[data-a]').forEach(c=>c.classList.toggle('on',c===b));$('ds-abctl').hidden=!abanico}
  else if(b.dataset.e){st={...base,...ESC[b.dataset.e][1]};raiz.querySelectorAll('[data-e]').forEach(c=>c.classList.toggle('on',c===b))}
  else{vista=b.dataset.v;raiz.querySelectorAll('[data-v]').forEach(c=>c.classList.toggle('on',c===b))}todo()});
$('ds-ref').innerHTML=`Tasa que paga hoy la deuda (promedio): dólares ${nf(HOY.usd,1)}% · organismos ${nf(HOY.multi,1)}% · CER ${nf(HOY.cer,1)}% real · pesos ${nf(HOY.pesos,1)}% real. Lo que pide hoy el mercado para deuda nueva: dólares ${nf(MKT.usd,1)}% (${K.usd_fuente||''}) · CER ${nf(MKT.cer,1)}% real · pesos ${nf(MKT.pesos,1)}% real. Ya renovado a tasa de mercado (según los vencimientos): en pesos ${nf(renovPe[0]*100,0)}% a fin de ${anio0}, ${nf(renovPe[1]*100,0)}% a fin de ${anio0+1}; en moneda extranjera ${nf(renovFx[0]*100,0)}% y ${nf(renovFx[1]*100,0)}%.`;
// ---------- Pruebas de estrés estandarizadas (marco del FMI para países con acceso al mercado, 2013) ----------
// Cada una se aplica sobre tus supuestos (el camino único): crecimiento −1 desvío (5 pp) 2 años; tasa +200 pb; superávit −1 pp
// 2 años; dólar real +30% el primer año; pasivos contingentes: 10% del PIB de deuda nueva y crecimiento −1 desvío 2 años; combinado.
const LIM={d:70,n:15};
const PRUEBAS=[['base','Tus supuestos',()=>null],
  ['g','Crecimiento',t=>t<2?{g:-5,dq:0,sp:0,rp:0,pb:0}:null],
  ['i','Tasa +200 pb',()=>({g:0,dq:0,sp:2,rp:2,pb:0})],
  ['pb','Superávit −1 pp',t=>t<2?{g:0,dq:0,sp:0,rp:0,pb:-1}:null],
  ['fx','Dólar real +30%',t=>t===0?{g:0,dq:30,sp:0,rp:0,pb:0}:null],
  ['cont','Pasivos contingentes',t=>t<2?{g:-5,dq:0,sp:0,rp:0,pb:0,cont:t===0?10:0}:null],
  ['comb','Combinado',t=>({g:t<2?-5:0,dq:t===0?30:0,sp:2,rp:2,pb:t<2?-1:0})]];
const V3=M.vencimientos||{},pe3=V3.pesos||[],fx3=V3.fx||[],int3=(((V3.bloques||{})['TOTAL']||{}).interés)||[];
function nbf(r,sh){ // necesidades brutas de financiamiento por año (1 a 3), % del PIB: capital que vence + intereses − superávit
  const out=[];let pibR=1,q=1;for(let t=1;t<=3;t++){const e=sh?sh[t-1]:null;pibR*=1+(st.g+(e?e.g:0))/100;q*=1+(e?e.dq:0)/100+(t===1?st.dq/100:0);
    const cap=((pe3[t]||0)+(fx3[t]||0)*q)*1000,inte=(int3[t]||0)*1000;out.push((cap+inte)/(pibM*pibR)*100-(st.pb+(e?e.pb:0)))}return Math.max(...out)}
function estres(){const filas=PRUEBAS.map(([id,n,f])=>{const sh=Array.from({length:N},(_,t)=>f(t));const usa=sh.some(Boolean)?sh.map(x=>x||{g:0,dq:0,sp:0,rp:0,pb:0}):null;
    const r=proyectar(st,null,usa);return {id,n,max:Math.max(...r.map(p=>p[1])),fin:r[N][1],nbf:nbf(r,usa)}});
  const UD=LIM.d,UN=LIM.n,celda=(v,u)=>`<td class="n" style="background:${v>u?'rgba(200,50,30,.18)':'rgba(47,138,78,.14)'}">${nf(v,0)}%</td>`;
  const EXP={base:'Tus supuestos, sin ningún golpe.',g:'El PIB crece 5 puntos menos de lo que supusiste durante 2 años (un mal año típico de Argentina).',i:'La deuda nueva paga 2 puntos más de tasa todos los años.',pb:'El superávit primario es 1 punto del PIB más bajo durante 2 años.',fx:'El dólar real sube 30% de golpe el primer año (como una devaluación).',cont:'Aparece deuda nueva por 10% del PIB (por ejemplo, un rescate a bancos o provincias) y el PIB crece 5 puntos menos 2 años.',comb:'Todos los golpes juntos, menos el rescate.'};
  $('ds-estres').innerHTML='<tr><th>Prueba</th>'+filas.map(f=>`<th class="n" data-tip="${EXP[f.id]}">${f.n} ⓘ</th>`).join('')+'</tr>'+
    `<tr><td>Hasta dónde llega la deuda, % del PIB (límite ${UD}%)</td>${filas.map(f=>celda(f.max,UD)).join('')}</tr>`+
    `<tr><td>Deuda en ${anio0+N}</td>${filas.map(f=>`<td class="n">${nf(f.fin,0)}%</td>`).join('')}</tr>`+
    `<tr><td>Cuánto hay que pedir por año, peor de los próximos 3, % del PIB (límite ${UN}%)</td>${filas.map(f=>celda(f.nbf,UN)).join('')}</tr>`;
  const K2=M.mercado||{},hist=M.historia||[],sh=(id)=>null;
  const ext=(M.perfil||{}).externa, fx=(dP*fp.fx+dA*fa.fx+dM)/(dP+dA+dM)*100;
  const perfil=[['Riesgo país (pb)',K2.embi,200,600,0],['Deuda en moneda extranjera (% de la deuda)',fx,20,60,0],['Deuda en manos de no residentes (% de la deuda)',ext,15,45,0]];
  $('ds-perfil').innerHTML='<tr><th>Perfil de la deuda</th><th class="n">Hoy</th><th class="n">Bajo riesgo hasta</th><th class="n">Alto riesgo desde</th></tr>'+
    (window.DEUDA=window.DEUDA||{},DEUDA.estres={filas,perfil:perfil.filter(x=>x[1]!=null)},'')+perfil.filter(x=>x[1]!=null).map(([n,v,a,b])=>`<tr><td>${n}</td><td class="n" style="background:${v>=b?'rgba(200,50,30,.18)':v>=a?'rgba(201,138,0,.18)':'rgba(47,138,78,.14)'}"><b>${nf(v,0)}</b></td><td class="n">${a}</td><td class="n">${b}</td></tr>`).join('')}
const _todo=todo;todo=function(){_todo();estres()};
document.addEventListener('click',e=>{const b=e.target.closest('[data-lim]');if(!b)return;const [d,n]=b.dataset.lim.split(',').map(Number);LIM.d=d;LIM.n=n;$('ds-limd').value=d;$('ds-limn').value=n;
  document.querySelectorAll('[data-lim]').forEach(c=>c.classList.toggle('on',c===b));estres()});
document.addEventListener('change',e=>{if(e.target.id==='ds-limd'||e.target.id==='ds-limn'){LIM.d=+$('ds-limd').value||70;LIM.n=+$('ds-limn').value||15;document.querySelectorAll('[data-lim]').forEach(c=>c.classList.toggle('on',c.dataset.lim===LIM.d+','+LIM.n));estres()}});
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{todo();vencimientos()},150)});todo();vencimientos();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    a = datos["acreedores"]
    sup = datos.get("superavit")
    rng = lambda k, n, mn, mx, st, ayuda: (f'<label>{n} <output id="ds-{k}-o"></output><input type="range" id="ds-{k}" min="{mn}" max="{mx}" step="{st}">'
                                           f'<small>{ayuda}</small></label>')
    n1 = lambda v: f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    bc = datos.get("bcra") or {}
    pib_m = a["total"][0] / a["total"][1] * 100
    cons = a["total"][1] - min(.95 * a["agencias"][1], bc.get("tenencias_musd", 0) / pib_m * 100) + bc.get("pasivos_musd", 0) / pib_m * 100
    return f"""<h2 id="sostenibilidad">¿La deuda sube o baja?</h2>
<p class="lead">Con tus supuestos, cómo queda la deuda pública en % del PIB en 10 años si nada más cambia, y cuánto vence cada año.</p>
<div id="ds">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí un escenario o mové crecimiento, superávit, tasa y dólar. Arriba elegís qué deuda mirar.</span></div><div><i>→</i><span><b>Qué ves</b>La deuda hasta {date.today().year + 10} por acreedor, qué superávit hace falta para que no suba y cuánto vence por año.</span></div></div>
<div class="fila"><span>Deuda:</span><div class="chips"><button type="button" class="chip on" data-v="bruta">Bruta (la oficial, {n1(a["total"][1])}% del PIB)</button><button type="button" class="chip" data-v="neta">Con privados y organismos internacionales ({n1(a["privados"][1] + a["elegible"][1] + a["multi"][1])}%, sin la deuda entre organismos del Estado)</button><button type="button" class="chip" data-v="consolidada">Tesoro + BCRA, sin la deuda con el BCRA ({n1(cons)}%)</button></div></div>
<div class="chips" id="ds-esc" style="margin:0 0 8px"></div>
<div class="fila"><span>Ver:</span><div class="chips"><button type="button" class="chip on" data-a="no">Un camino (tus supuestos)</button><button type="button" class="chip" data-a="si">Abanico: 500 caminos con sacudones como los de la historia argentina</button></div></div>
<div class="ctr">
{rng("g", "Crecimiento real por año", -4, 7, .1, "del PIB; por defecto el promedio 2004-2025 (2,2%)")}
{rng("pb", "Superávit primario por año", -3, 5, .1, (f"en % del PIB; hoy {sup['valor']:.1f}% (12 meses a {sup['hasta']})".replace(".", ",") if sup else "en % del PIB"))}
{rng("iusd", "Tasa en dólares para la deuda nueva con privados", 3, 20, .5, "la deuda que vence con privados se renueva a esta tasa")}
{rng("dq", "Suba del dólar real el primer año", -20, 60, 5, "devaluación por encima de la inflación (tipo de cambio real)")}
{rng("umbral", "Zona de riesgo", 30, 100, 5, "deuda con privados y organismos; para un país con historia de default el peligro empieza mucho antes del 100% (Reinhart y Rogoff)")}
</div>
<details class="mas"><summary>Más supuestos</summary><div class="ctr" style="margin-top:8px">
{rng("sorp", "Sorpresa de inflación el primer año", 0, 100, 5, "inflación por encima de lo esperado: licúa la deuda en pesos sin ajuste; después el mercado pide más tasa en pesos (Cochrane)")}
{rng("ps", "Parada súbita: años sin financiamiento en dólares", 0, 3, 1, "nadie presta dólares; se pagan con reservas del BCRA (Calvo)")}
{rng("beta", "Cuánto sube el riesgo país por cada punto de deuda", 0, 30, 1, "en pb por cada punto del PIB de deuda con privados y organismos por encima de la de hoy")}
{rng("reac", "¿El superávit sigue a la deuda?", 0, 2, .1, "puntos de superávit por cada 10 puntos de deuda arriba (o abajo) de la de hoy: si sube, ajusta; si baja, afloja. Deja de ajustar en la zona de riesgo (Bohn; fatiga fiscal)")}
{rng("efx", "¿Una devaluación achica la economía?", 0, 3, .25, "puntos de crecimiento menos por cada 10% de suba del dólar real (efecto balance: Eichengreen y Hausmann); 0 = no la afecta")}
{rng("imulti", "Tasa de los organismos (FMI, BID, Banco Mundial)", 2, 10, .25, "no dependen del riesgo país")}
{rng("rp", "Tasa real en pesos (deuda nueva)", -5, 10, .5, "por encima de la inflación")}
{rng("rcer", "Tasa real de la deuda CER nueva", -2, 10, .5, "lo que rinden hoy los bonos CER")}
</div></details>
<div class="ab-ctl" id="ds-abctl" hidden>
<p class="ab-que"><b>¿Qué es el abanico?</b> Como un pronóstico del tiempo: en vez de una sola historia, el simulador arma <b>500 historias posibles</b> de los próximos 10 años.
En cada una, los años traen sorpresas (crecimiento, dólar, riesgo país, tasa en pesos, superávit) del tamaño de las que tuvo Argentina entre 2004 y 2025. Después cuenta en cuántas de las 500 pasa algo:
"en 30 de cada 100" quiere decir que pasa en 150 de las 500 historias, o sea, ~30% de chance. Las franjas muestran por dónde pasan la mitad y 8 de cada 10 historias. <b>Vos elegís cómo son las sorpresas:</b></p>
<div class="ctr">
<label>Turbulencia <output id="ab-turb-o"></output><input type="range" id="ab-turb" min=".25" max="1.5" step=".05" value="1"><small>1 = como 2004-2025; menos, un país más tranquilo; más, peor que la historia</small></label>
<label>¿Los años malos vienen juntos? <output id="ab-junt-o"></output><input type="range" id="ab-junt" min="0" max=".9" step=".05" value=".5"><small>0 = cada sorpresa por su lado; alto = cuando cae el PIB también salta el dólar, sube el riesgo país y baja el superávit</small></label>
</div>
<div class="fila"><span>Sorpresas en:</span><div class="chips" id="ab-on"><button type="button" class="chip on" data-on="g">Crecimiento</button><button type="button" class="chip on" data-on="dq">Dólar</button><button type="button" class="chip on" data-on="sp">Riesgo país</button><button type="button" class="chip on" data-on="rp">Tasa en pesos</button><button type="button" class="chip on" data-on="pb">Superávit</button></div>
<button type="button" class="chip" id="ab-ej">Ver 3 historias de ejemplo</button><button type="button" class="chip" id="ab-otras" hidden>Otras 3</button></div>
</div>
<div class="kpis" id="ds-kpis"></div>
<p class="ds-alerta" id="ds-parada" hidden></p>
<div class="ley" id="ds-ley"></div>
<div id="ds-graf"></div>
<p class="ds-ref" id="ds-ref"></p>
<h3>¿Y si algo sale mal? Pruebas de estrés</h3>
<p class="ds-ref">Son los <b>mismos golpes que usa el FMI para todos los países</b>, así los resultados se pueden comparar. Cada columna toma tus supuestos y les agrega una sola cosa mala (la última, todas juntas): un mal año de crecimiento, tasas más altas, menos superávit, un salto del dólar o un rescate (por ejemplo, a los bancos). Te dice <b>hasta dónde llegaría la deuda</b> y <b>cuánto habría que salir a pedir por año</b>. Rojo: pasa el límite que el FMI considera riesgoso para emergentes. Pasá el mouse por cada prueba para ver el golpe exacto.</p>
<div class="fila"><span>Límites:</span><button type="button" class="chip on" data-lim="70,15">FMI para emergentes (deuda 70%, pedir 15% por año)</button><button type="button" class="chip" data-lim="50,10">Para un país con historia de default (50% y 10%)</button><label style="font-size:12.5px">propios: deuda <input type="number" id="ds-limd" value="70" step="5" style="width:56px">% · pedir <input type="number" id="ds-limn" value="15" step="1" style="width:50px">%</label></div>
<div class="tabla"><table id="ds-estres"></table></div>
<div class="tabla" style="margin-top:10px"><table id="ds-perfil"></table></div>
<h3>¿Por qué sube o baja la deuda cada año?</h3>
<p class="ds-ref" id="ds-rg-txt"></p>
<div class="ley" id="ds-rg-ley"></div>
<div id="ds-rg"></div>
<details class="detalle"><summary>Año por año: por qué cambia</summary><div class="tabla"><table id="ds-tabla-d"></table></div></details>
<details class="detalle"><summary>Año por año: con quién es la deuda</summary><div class="tabla"><table id="ds-tabla"></table></div></details>
<h3>Cuánto vence cada año, y en qué moneda</h3>
<p class="ds-ref" id="ds-venc-txt"></p>
<div class="ley"><span><i style="background:#6ea6e6"></i>En pesos (incluye CER y dólar linked)</span><span><i style="background:#1f5fa8"></i>En moneda extranjera (bonos y otros)</span><span><i style="background:#b45309"></i>En moneda extranjera con organismos (FMI, BID, Banco Mundial…)</span><span>· capital, miles de millones de US$ al tipo de cambio del {datos["periodo"]}</span></div>
<div id="ds-venc"></div>
<p class="mut">Fuentes: Secretaría de Finanzas, deuda bruta de la Administración Central ({datos["fuente"]}: historia en % del PIB, tasas promedio y perfil de vencimientos) y su presentación trimestral ({datos.get("fuente_pdf", "")}:
deuda por acreedor y moneda). Superávit primario: Sector Público Nacional, base caja (IMIG, datos.gob.ar) contra el PIB nominal del INDEC llevado al mismo período con la inflación.
Cada año, por grupo: d' = d × (1 + tasa) / (1 + crecimiento); en moneda extranjera además × (1 + suba del dólar real) / (1 + inflación de EE.UU., 2,5%). El superávit primario cancela deuda con privados.
Montos: la Secretaría de Finanzas expresa toda la deuda en dólares, también la que está en pesos (al tipo de cambio de fin de período). Tasas: la deuda con privados pasa de la tasa que paga hoy a la de mercado a medida que vence, por separado en pesos y en moneda extranjera (perfil oficial de vencimientos, A.3.7); los organismos (FMI, BID, Banco Mundial y bilaterales) siguen cobrando su tasa;
la deuda con organismos del propio Estado (BCRA, FGS, Banco Nación) se renueva a la tasa que paga hoy. Tasa de mercado en dólares: riesgo país + Treasury a 10 años; en pesos y CER, la mediana de las TIR de la página
(en pesos, menos la inflación que descuenta el mercado a 3 meses, anualizada: es solo una referencia para 10 años). Dólar linked y euros se tratan como moneda extranjera.
Pruebas de estrés: inspiradas en el marco de sostenibilidad de deuda del FMI para países con acceso al mercado de 2013 (reemplazado en 2021 por el marco de riesgo soberano: se usan como referencia).
Golpes: crecimiento un desvío menos (5 pp) 2 años; tasa +200 pb sobre la deuda nueva; superávit primario 1 pp menos 2 años; dólar real +30% el primer año; pasivos contingentes: 10% del PIB de deuda nueva y crecimiento un desvío menos 2 años; combinado: todos menos los contingentes.
Umbrales: deuda 70% del PIB y necesidades brutas de financiamiento 15% del PIB por año (FMI para emergentes); la opción para países con historia de default (50% y 10%) sigue a Reinhart, Rogoff y Savastano (2003), que muestran que esos países entran en crisis con mucha menos deuda: los números son una referencia elegida, no un estándar oficial; perfil: riesgo país 200/600 pb, deuda en moneda extranjera 20/60% y en manos de no residentes 15/45% de la deuda.
Necesidades de financiamiento: capital que vence (perfil oficial, incluye LECAP que se renuevan y deuda dentro del Estado) más intereses, menos el superávit; la parte en moneda extranjera sube con el dólar real.
Riesgo país: la tasa de la deuda nueva en dólares sube lo que elijas (pb) por cada punto del PIB que la deuda con privados y organismos quede por encima de la de hoy (por defecto 5 pb; las estimaciones para emergentes suelen ir de 2 a 10 pb, más en países con historia de default).
Abanico: 500 caminos con sacudones anuales calibrados con la historia (crecimiento 2004-2025: promedio 2,2% y desvío de 5,5 pp; dólar real: sacudones de ~18% que se corrigen a la mitad en unos 2 años; riesgo país ~300 pb y tasa real en pesos ±3 pp, ambos persistentes; superávit ±1 pp), con un factor común (correlación 0,5, elegida, no estimada) para que los años malos vengan juntos. Es una calibración simple, no un modelo estimado: los resultados se informan redondeados ("en X de cada 100 caminos") porque con 500 caminos el error de simulación es de 2 a 3 puntos. No incluye reestructuraciones: en los caminos más altos, antes habría una.
Tesoro + BCRA (Sargent y Wallace): a la deuda bruta se le resta la que tiene el BCRA (títulos públicos, incluidas las letras intransferibles, y adelantos transitorios: datos.gob.ar, último dato publicado {bc.get("fecha_tenencias", "–")}, al dólar oficial de esa fecha)
y se le suman los pasivos del BCRA que pagan interés al sector privado (pases pasivos y LELIQ, hoy casi cero). La deuda con el BCRA se proyecta como una parte fija de la deuda con organismos del Estado. No incluye la base monetaria.
Zona de riesgo: umbral para la deuda con privados y organismos, a elección (por defecto 55%); Reinhart y Rogoff muestran que los países con historia de default entran en problemas con niveles de deuda mucho más bajos que los desarrollados.
Parada súbita (Calvo): durante los años elegidos, el capital en moneda extranjera que vence con privados se paga con dólares que el Tesoro le compra al BCRA con letras intransferibles; el PIB cae 5% el primer año y 1% el segundo, y el riesgo país queda 4 puntos más alto en adelante. Se compara con las reservas brutas del BCRA (no con las netas, que son bastante menores).
Sorpresa de inflación (Cochrane): el primer año la deuda en pesos sin ajuste pierde valor real en la proporción de la sorpresa; la CER y la de moneda extranjera no; después la tasa real en pesos de la deuda nueva sube (una décima de la sorpresa, hasta 5 pp).
Por qué cambia la deuda (descomposición como la del marco del FMI): intereses = lo que suma la tasa real que paga la deuda; dólar = lo que suma la suba del dólar real sobre la deuda en moneda extranjera (aproximado con el stock al cierre); crecimiento = lo que achica la deuda como % del PIB que el PIB crezca; superávit = deuda que se cancela; otros = pasivos contingentes, licuación por sorpresa de inflación y el traspaso de la parada súbita. Si los intereses reales le ganan al crecimiento (r − g positivo, Blanchard), hace falta superávit para que la deuda no suba.
Reacción fiscal (Bohn 1998): el superávit primario sube lo que elijas por cada 10 puntos de deuda con privados y organismos por encima de la de hoy (y baja si la deuda baja), con un tope de ±3 puntos; deja de subir cuando la deuda llega a la zona de riesgo (fatiga fiscal: Ghosh, Kim, Mendoza, Ostry y Qureshi 2013). Por defecto 0, porque estimarla para Argentina es muy difícil (pocos datos y muchos cambios de régimen). Si es mayor que 0, el "superávit que la deja igual" es el de partida.
Devaluación y PIB (efecto balance, Eichengreen, Hausmann y Panizza): el crecimiento del año baja lo que elijas por cada 10% de suba del dólar real (solo subas; afecta también las pruebas de estrés y el abanico). Por defecto 0; en las crisis argentinas el efecto fue grande al principio y después hubo rebote, por eso es un supuesto a elegir.
Simplificaciones: en el camino único, crecimiento constante y suba del dólar real solo el primer año;
no hay deuda que aparezca por fuera del déficit (reconocimientos, valuación, letras al BCRA), que en Argentina fue importante. El 154% de 2023 es por medir la deuda en dólares al tipo de cambio de fin de año, justo después de la devaluación.</p>
</div>
<script type="application/json" id="ds-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    b = exportar(None)
    print({k: v for k, v in b.items() if k not in ("historia", "vencimientos")})
    print({k: {kk: [round(x, 1) for x in vv[:5]] for kk, vv in v.items()} for k, v in b["vencimientos"]["bloques"].items()})
