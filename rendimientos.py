"""¿Quién le ganó a la inflación? Rendimiento en pesos de varias inversiones contra la inflación del mismo período.

Ventanas alineadas con el último dato de inflación publicado (INDEC vía BCRA, variable 27): si el último dato es
octubre, los "últimos 12 meses" van del cierre de octubre del año anterior al cierre de octubre, y "en el año" del
31/12 al cierre de octubre. Así la barra de la inflación y las inversiones miden exactamente lo mismo.

Qué se compara: dólar oficial, MEP y cable, plazo fijo (tradicional y UVA), caución, LECAP, bono CER, el panel líder, los CEDEAR
más conocidos y las 50 acciones y CEDEAR con más operaciones del día (data912 /live, se renueva en cada corrida diaria y queda en datos/mas_operados.json). En la página cada uno se
elige con un botón y el gráfico se arma en el navegador con los datos que van adentro de la página.

Todo en pesos y sin dividendos:
  - acciones y CEDEARs: precio de cierre (data912), ajustado por splits/cambios de ratio (saltos de un día de más
    de 40% que coinciden con una proporción entera, p. ej. SPY 3:1 en may-26, YPFD 10:1 en ago-26);
  - dólar oficial: A3500 (BCRA, variable 5); dólar MEP: AL30 / AL30D; dólar cable: AL30 / AL30C;
  - plazo fijo: tasa a 30 días (BCRA, variable 1207) renovando cada 30 días;
  - bono CER: TX28 con lo que pagó en el período (cupón y cuotas ajustados por CER), reinvertido sin interés.
Correr: python rendimientos.py  (genera la sección; la usa pagina.py)
"""
from __future__ import annotations

import html
import json
import math
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import instrumentos as I

UA = {"User-Agent": "Mozilla/5.0"}


def _bajar(url: str):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))


def historia(clase: str, ticker: str) -> tuple[dict[date, float], list[tuple[date, str]]]:
    """Cierres por fecha, ajustados por splits. Devuelve también la lista de ajustes hechos."""
    s = _bajar(f"https://data912.com/historical/{clase}/{ticker}")
    if not isinstance(s, list):
        return {}, []
    pts = [(date.fromisoformat(x["date"]), float(x["c"])) for x in s if x.get("c")]
    factor, ajustes, out = 1.0, [], {}
    for (d0, c0), (d1, c1) in reversed(list(zip(pts, pts[1:]))):
        out[d1] = c1 * factor
        r = c0 / c1
        for n, inv in ((round(r), False), (round(1 / r), True)):
            if n >= 2 and abs((1 / r if inv else r) / n - 1) < 0.08:
                factor *= n if inv else 1 / n
                ajustes.append((d1, f"{'agrupamiento' if inv else 'split'} {n}:1 el {d1:%d/%m/%Y}"))
                break
    if pts:
        out[pts[0][0]] = pts[0][1] * factor
    return out, ajustes


def en(serie: dict[date, float], d: date) -> float | None:
    previos = [k for k in serie if k <= d and k > d - timedelta(days=10)]
    return serie[max(previos)] if previos else None


def _fin_mes(y: int, m: int) -> date:
    return date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)


def ventanas() -> tuple[dict[date, float], list[dict]]:
    hoy = date.today()
    inf = I.serie_bcra(27, f"{hoy.year - 2}-01-01", hoy.isoformat())
    fin = max(inf)                                    # último mes con inflación publicada (fecha = fin de mes)
    fin = _fin_mes(fin.year, fin.month)
    ini12 = _fin_mes(fin.year - 1, fin.month)
    out = [{"id": "12m", "nombre": "Últimos 12 meses", "desde": ini12, "hasta": fin}]
    if fin.month != 12:
        out.append({"id": "anio", "nombre": f"En {fin.year}", "desde": date(fin.year - 1, 12, 31), "hasta": fin})
    for v in out:
        meses = [k for k in inf if v["desde"] < k <= v["hasta"] + timedelta(days=1)]
        v["inflacion"] = (math.prod(1 + inf[k] / 100 for k in meses) - 1) * 100
        v["meses"] = len(meses)
    return inf, out


def plazo_fijo(desde: date, hasta: date) -> float:
    tna = I.serie_bcra(1207, (desde - timedelta(days=15)).isoformat(), hasta.isoformat())
    d, acum = desde, 1.0
    while d < hasta:
        prox = min(d + timedelta(days=30), hasta)
        t = I.valor_en(tna, d)
        acum *= 1 + t / 100 * (prox - d).days / 365
        d = prox
    return (acum - 1) * 100


def caucion(desde: date, hasta: date) -> float:
    """Colocación a 1 día renovada todos los días a la tasa de pases entre terceros (BCRA, variable 150), que es la
    referencia de la caución bursátil. Interés simple diario sobre el capital acumulado (fines de semana a la tasa del viernes)."""
    tna = I.serie_bcra(150, (desde - timedelta(days=10)).isoformat(), hasta.isoformat())
    d, acum = desde, 1.0
    while d < hasta:
        acum *= 1 + I.valor_en(tna, d) / 100 / 365
        d += timedelta(days=1)
    return (acum - 1) * 100


MESES_TICKER = dict(zip("EFMAYJLGSOND", range(1, 13)))


def vto_ticker(t: str) -> date | None:
    """S29E7 / T15E7 -> 29/01/2027 / 15/01/2027 (LECAP y BONCAP: día, letra del mes, último dígito del año)."""
    import re
    m = re.fullmatch(r"[ST](\d{2})([EFMAYJLGSOND])(\d)", t)
    if not m:
        return None
    try:
        return date(2020 + int(m.group(3)), MESES_TICKER[m.group(2)], int(m.group(1)))
    except ValueError:
        return None


def tasa_fija(desde: date, hasta: date, _cache={}) -> tuple[float, str] | None:
    """LECAP/BONCAP comprada al inicio y mantenida: la más corta que ya existía al inicio y sigue viva al final.
    Capitalizan (no pagan cupón), así que la variación del precio es el rendimiento completo."""
    if "lista" not in _cache:
        tickers = set()
        for ep in ("arg_notes", "arg_bonds"):
            try:
                tickers |= {x["symbol"] for x in _bajar(f"https://data912.com/live/{ep}")}
            except Exception:  # noqa: BLE001
                pass
        _cache["lista"] = sorted((v, t) for t in tickers if (v := vto_ticker(t)))
    for vto, t in _cache["lista"]:
        if vto <= hasta + timedelta(days=20):
            continue
        if t not in _cache:
            # data912 no guarda historia de LECAP/BONCAP: se usan los precios propios de datos/historial.csv
            # (se guardan desde el 06/11/2026). Con eso, la LECAP aparece sola cuando el historial cubre el período.
            if "propios" not in _cache:
                import csv
                prop: dict = {}
                with open(Path(__file__).parent / "datos" / "historial.csv", encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        if r["curva"] == "pesos_fija" and r["precio"]:
                            prop.setdefault(r["ticker"], {})[date.fromisoformat(r["fecha_precio"])] = float(r["precio"])
                _cache["propios"] = prop
            _cache[t] = _cache["propios"].get(t, {})
        p0, p1 = en(_cache[t], desde), en(_cache[t], hasta)
        if p0 and p1:
            return (p1 / p0 - 1) * 100, f"{t} (vence {vto:%d/%m/%Y}), comprada el {desde:%d/%m/%Y} y mantenida"
    return None


def dividendos(ticker: str) -> list[tuple[date, float]]:
    """Dividendos en pesos por acción o CEDEAR de Yahoo Finance ({ticker}.BA) como proporción del precio del día
    anterior a la fecha de corte (los dos con la misma base de Yahoo, así un split no distorsiona la proporción)."""
    try:
        r = _bajar(f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker}.BA?range=5y&interval=1d&events=div")["chart"]["result"][0]
    except Exception:  # noqa: BLE001
        return []
    divs = (r.get("events") or {}).get("dividends") or {}
    if not divs:
        return []
    from datetime import datetime, timezone
    cierres = sorted((datetime.fromtimestamp(t, tz=timezone.utc).date(), c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c)
    out = []
    for v in divs.values():
        corte = datetime.fromtimestamp(v["date"], tz=timezone.utc).date()
        antes = [c for f, c in cierres if f < corte]
        if antes and v.get("amount"):
            out.append((corte, v["amount"] / antes[-1]))
    return out


def boncer_vigente() -> tuple[str, dict]:
    """El BONCER con cupón (TX28, TX31…) más corto que todavía no venció: cuando vence uno, pasa solo al siguiente."""
    ts = [x for x in json.loads(open(Path(__file__).parent / "datos" / "titulos_manuales.json", encoding="utf-8").read())["titulos"]
          if x["tipo"] == "bono_cer" and x.get("tasa_nominal_anual_pct") and x["fecha_vencimiento"] > date.today().isoformat()]
    t = min(ts, key=lambda x: x["fecha_vencimiento"])
    return "TX" + t["fecha_vencimiento"][2:4], t


def bono_cer(desde: date, hasta: date) -> tuple[float, str]:
    """BONCER vigente: precio final + pagos del período (en pesos, ajustados por CER) contra precio inicial."""
    tk, t = boncer_vigente()
    precios, _ = historia("bonds", tk)
    cer = I.serie_bcra(30, "2020-08-01", hasta.isoformat())
    rez = t["dias_habiles_rezago_cer"] or 10
    base = I.valor_en(cer, I.restar_habiles(date.fromisoformat(t["fecha_emision"]), rez))
    pagos = sum(m * I.valor_en(cer, I.restar_habiles(f, rez)) / base
                for f, m in I.flujos_cupon(t, t["tasa_nominal_anual_pct"]) if desde < f <= hasta)
    p0, p1 = en(precios, desde), en(precios, hasta)
    return ((p1 + pagos) / p0 - 1) * 100, f"precio + {pagos:,.1f} pesos cobrados por cada 100 (cupón y cuotas)".replace(",", "X").replace(".", ",").replace("X", ".")




TOP_N = 50
# 01/12/2026: además de los más operados del día, siempre estos (panel líder y los CEDEAR más conocidos)
SIEMPRE = [(t, "accion") for t in ("YPFD", "GGAL", "PAMP", "TXAR", "CEPU", "TGSU2", "ALUA", "SUPV", "BMA", "EDN", "BBAR", "LOMA",
                                    "TRAN", "CRES", "IRSA", "TECO2", "BYMA", "COME", "VALO", "METR", "TGNO4", "CVH", "MIRG", "HARG")] +           [(t, "cedear") for t in ("SPY", "QQQ", "DIA", "GLD", "IBIT", "ETHA", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
                                    "MELI", "KO", "BRKB", "VIST", "EWZ", "XLE", "XLF", "JPM", "WMT", "NFLX", "PBR", "VALE", "BABA")]
TOP_ARCHIVO = Path(__file__).parent / "datos" / "mas_operados.json"
NOMBRES = {
    "YPFD": "YPF", "GGAL": "Galicia", "BYMA": "BYMA", "PAMP": "Pampa Energía", "TXAR": "Ternium Argentina", "CEPU": "Central Puerto",
    "TGSU2": "TGS", "ALUA": "Aluar", "SUPV": "Supervielle", "BMA": "Banco Macro", "EDN": "Edenor", "BBAR": "BBVA Argentina",
    "LOMA": "Loma Negra", "TRAN": "Transener", "ECOG": "Ecogas", "VALO": "Grupo Valores", "TGNO4": "TGN", "METR": "Metrogas",
    "CRES": "Cresud", "COME": "Comercial del Plata", "IRSA": "IRSA", "TECO2": "Telecom", "AGRO": "Agrometal", "BHIP": "Banco Hipotecario",
    "CVH": "Cablevisión Holding", "MIRG": "Mirgor", "HARG": "Holcim Argentina", "A3": "A3 Mercados",
    "NVDA": "Nvidia", "SPY": "S&P 500", "GOOGL": "Alphabet (Google)", "IBIT": "Bitcoin (ETF IBIT)", "SNDK": "SanDisk", "NU": "Nubank",
    "QQQ": "Nasdaq 100", "MELI": "Mercado Libre", "MU": "Micron", "VIST": "Vista Energy", "EWZ": "Brasil (ETF EWZ)", "AMZN": "Amazon",
    "GLD": "Oro (ETF GLD)", "BBD": "Banco Bradesco", "MSTR": "Strategy (MicroStrategy)", "XP": "XP Inc.", "KO": "Coca-Cola",
    "META": "Meta", "TQQQ": "Nasdaq 100 x3 (TQQQ)", "AAPL": "Apple", "MSFT": "Microsoft", "ETHA": "Ethereum (ETF ETHA)",
    "BRKB": "Berkshire Hathaway", "MCD": "McDonald's", "VALE": "Vale", "XLV": "Salud EE.UU. (ETF XLV)", "SATL": "Satellogic",
    "TSLA": "Tesla", "AMD": "AMD", "IREN": "IREN", "JPM": "JPMorgan", "NFLX": "Netflix", "PBR": "Petrobras", "BABA": "Alibaba",
    "INTC": "Intel", "WMT": "Walmart", "DISN": "Disney", "XLE": "Energía EE.UU. (ETF XLE)", "XLF": "Bancos EE.UU. (ETF XLF)",
    "DIA": "Dow Jones (ETF DIA)", "ANT": "Anterix", "SPCX": "SPAC & New Issue ETF", "ARKK": "ARK Innovation", "UBER": "Uber",
    "PLTR": "Palantir", "COIN": "Coinbase", "GOGLD": "Barrick (GOGLD)", "V": "Visa", "PYPL": "PayPal", "SHOP": "Shopify",
}
GRUPOS = [
    {"id": "base", "nombre": "Dólar, tasas en pesos y CER"},
    {"id": "accion", "nombre": "Acciones argentinas"},
    {"id": "cedear", "nombre": "CEDEAR"},
]


def mas_operados() -> list[dict]:
    """Las TOP_N acciones y CEDEAR con más operaciones del día (data912 /live). Se guardan en datos/mas_operados.json:
    si data912 no responde se usa la última lista guardada. Se descartan las especies en dólares (sufijo D o C) cuando
    existe la misma especie en pesos: son el mismo papel."""
    try:
        filas = []
        for clase, grupo in (("arg_stocks", "accion"), ("arg_cedears", "cedear")):
            datos = _bajar(f"https://data912.com/live/{clase}")
            simbolos = {x["symbol"] for x in datos}
            for x in datos:
                s = x["symbol"]
                if s[-1] in "DC" and s[:-1] in simbolos:
                    continue
                if x.get("q_op"):
                    filas.append({"ticker": s, "grupo": grupo, "operaciones": int(x["q_op"])})
        if len(filas) < TOP_N:
            raise ValueError(f"solo {len(filas)} especies con operaciones")
        top = sorted(filas, key=lambda f: -f["operaciones"])[:TOP_N]
        ya = {f["ticker"] for f in top}
        ops = {f["ticker"]: f["operaciones"] for f in filas}
        top += [{"ticker": t, "grupo": g, "operaciones": ops.get(t, 0)} for t, g in SIEMPRE if t not in ya]
        TOP_ARCHIVO.write_text(json.dumps({"fecha": date.today().isoformat(), "especies": top}, ensure_ascii=False, indent=1), encoding="utf-8")
        return top
    except Exception as e:  # noqa: BLE001
        print("más operados: uso la lista guardada,", e)
        return json.loads(TOP_ARCHIVO.read_text(encoding="utf-8"))["especies"]


def oro_usd() -> dict[date, float]:
    """Onza de oro en dólares (futuro GC=F, Yahoo), cierre diario."""
    r = _bajar("https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?range=10y&interval=1d")["chart"]["result"][0]
    return {date.fromtimestamp(t): c for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c}


def _seguro(f) -> dict:
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        print('oro:', e)
        return {}


def uva(desde: date, hasta: date) -> float:
    s = I.serie_bcra(31, (desde - timedelta(days=10)).isoformat(), hasta.isoformat())
    return (I.valor_en(s, hasta) / I.valor_en(s, desde) * (1.01 ** ((hasta - desde).days / 365)) - 1) * 100


def calcular() -> dict:
    inf, vs = ventanas()
    hasta_max = max(v["hasta"] for v in vs)
    desde_min = min(v["desde"] for v in vs)
    a3500 = I.serie_bcra(5, (desde_min - timedelta(days=15)).isoformat(), hasta_max.isoformat())
    al30, _ = historia("bonds", "AL30")
    al30d, _ = historia("bonds", "AL30D")
    al30c, _ = historia("bonds", "AL30C")

    def cociente(num, den):
        return lambda a, b: ((en(num, b) / en(den, b)) / (en(num, a) / en(den, a)) - 1) * 100

    items = [
        {"id": "a3500", "nombre": "Dólar oficial", "grupo": "base", "nota": "A3500 del BCRA", "f": lambda a, b: (I.valor_en(a3500, b) / I.valor_en(a3500, a) - 1) * 100},
        {"id": "mep", "nombre": "Dólar MEP", "grupo": "base", "nota": "AL30 en pesos ÷ AL30 en dólares", "f": cociente(al30, al30d)},
        {"id": "ccl", "nombre": "Dólar cable (CCL)", "grupo": "base", "nota": "AL30 en pesos ÷ AL30 en dólares cable", "f": cociente(al30, al30c)},
        {"id": "pf", "nombre": "Plazo fijo 30 días", "grupo": "base", "nota": "tasa del BCRA a 30 días, renovando cada 30 días", "f": plazo_fijo},
        {"id": "caucion", "nombre": "Caución a 1 día", "grupo": "base", "nota": "tasa de pases entre terceros a 1 día (BCRA), renovando todos los días", "f": caucion},
        {"id": "lecap", "nombre": "LECAP/BONCAP", "grupo": "base", "nota": "tasa fija, la más corta que cubre todo el período; sin historia pública de precios: se usan los propios, guardados desde el 06/11/2026", "f": tasa_fija},
        {"id": "tx28", "nombre": f"Bono CER ({boncer_vigente()[0]})", "grupo": "base", "nota": "", "f": bono_cer},
        {"id": "oro", "nombre": "Oro", "grupo": "base", "nota": "onza de oro en dólares (futuro GC=F, Yahoo) pasada a pesos al dólar cable (AL30/AL30C)",
         "f": (lambda g: lambda a, b: ((en(g, b) * en(al30, b) / en(al30c, b)) / (en(g, a) * en(al30, a) / en(al30c, a)) - 1) * 100)(_seguro(oro_usd))},
        {"id": "uva", "nombre": "Plazo fijo UVA (aprox.)", "grupo": "base", "nota": "evolución de la UVA (BCRA, variable 31) + 1% anual, lo que suele pagar un plazo fijo UVA", "f": uva},
    ]
    top = mas_operados()
    for t in top:
        try:
            serie, aj = historia("stocks" if t["grupo"] == "accion" else "cedears", t["ticker"])
        except Exception:  # noqa: BLE001
            serie, aj = {}, []

        divs = dividendos(t["ticker"])

        def f(a, b, serie=serie, aj=aj, divs=divs):
            p0, p1 = en(serie, a), en(serie, b)
            if not (p0 and p1):
                return None
            dentro = [x for d, x in aj if a < d <= b]
            cobrados = [x for d, x in divs if a < d <= b]
            factor = math.prod(1 + x for x in cobrados)              # dividendos reinvertidos en la misma especie
            extra = [f"{len(cobrados)} dividendo{'s' if len(cobrados) > 1 else ''} reinvertido{'s' if len(cobrados) > 1 else ''} (+{(factor - 1) * 100:.1f}%)".replace(".", ",")] if cobrados else []
            extra += ["ajustado por " + ", ".join(dentro)] if dentro else []
            return (p1 / p0 * factor - 1) * 100, "; ".join(extra)

        items.append({"id": t["ticker"], "nombre": NOMBRES.get(t["ticker"], t["ticker"]), "ticker": t["ticker"], "grupo": t["grupo"],
                      "operaciones": t["operaciones"], "nota": "precio en pesos con dividendos reinvertidos" + (" (incluye la suba del dólar)" if t["grupo"] == "cedear" else ""), "f": f})

    for it in items:
        it["r"], it["extra"] = {}, {}
        for v in vs:
            try:
                x = it["f"](v["desde"], v["hasta"])
            except Exception as e:  # noqa: BLE001
                print(it["nombre"], v["id"], e)
                x = None
            if isinstance(x, tuple):
                x, extra = x
                if extra:
                    it["extra"][v["id"]] = extra
            it["r"][v["id"]] = None if x is None or not math.isfinite(x) else round(x, 2)
        del it["f"]
    con_datos = [it for it in items if all(x is not None for x in it["r"].values())]   # "Lo básico" solo con especies que tienen todos los períodos
    acciones = [it["id"] for it in con_datos if it["grupo"] == "accion"][:3]
    cedears = [it["id"] for it in con_datos if it["grupo"] == "cedear"][:3]
    basico = [it["id"] for it in items if it["grupo"] == "base"] + acciones + cedears
    fecha_top = json.loads(TOP_ARCHIVO.read_text(encoding="utf-8"))["fecha"] if TOP_ARCHIVO.exists() else None
    return {"ventanas": [{k: (x.isoformat() if isinstance(x, date) else x) for k, x in v.items()} for v in vs],
            "items": items, "grupos": GRUPOS, "basico": basico, "fecha_top": fecha_top}


def pct(v, dec=1) -> str:
    return "–" if v is None else f"{v:+.{dec}f}%".replace(".", ",")


SCRIPT = r"""<script>(()=>{
const D=JSON.parse(document.getElementById('rn-datos').textContent);
const $=s=>document.querySelector(s), raiz=$('#rn');
let per=D.ventanas[0].id, modo='nom', refId='inf';
// 01/12/2026: la referencia se elige (inflación, dólar oficial, CCL, oro, plazo fijo, cualquier inversión de la lista)
const ART={a3500:'al dólar oficial',mep:'al dólar MEP',ccl:'al dólar cable',oro:'al oro',pf:'al plazo fijo',uva:'al plazo fijo UVA',caucion:'a la caución',lecap:'a la LECAP',tx28:'al bono CER'};
const bench=v=>{const i=refId==='inf'?null:D.items.find(x=>x.id===refId);if(!i)return {nombre:'la inflación',frase:'a la inflación',corto:'Inflación',r:v.inflacion};return {nombre:i.nombre,frase:ART[i.id]||('a '+i.nombre),corto:i.ticker||i.nombre,r:i.r[per]}};
const elegidos=new Set(D.basico);
const fmt=(v,d=1)=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(d).replace('.',',')+'%';
const esc=s=>s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function filtros(){
  const v=D.ventanas.find(x=>x.id===per);
  $('#rn-filtros').innerHTML=D.grupos.map(g=>{
    const its=D.items.filter(i=>i.grupo===g.id);
    return `<fieldset><legend>${g.nombre}<button type="button" class="rn-link" data-gr="${g.id}">${its.every(i=>elegidos.has(i.id))?'ninguno':'todos'}</button></legend><div class="chips">`+
      its.map(i=>{const sin=i.r[per]==null;return `<label class="chip${sin?' sin':''}" title="${esc(i.nombre)}${i.ticker?' ('+i.ticker+')':''}${sin?': sin precio al inicio del período':''}">`+
        `<input type="checkbox" value="${i.id}"${elegidos.has(i.id)?' checked':''}${sin?' disabled':''}><span>${esc(i.ticker||i.nombre)}</span></label>`}).join('')+'</div></fieldset>'}).join('');
}
function dibujar(){
  const v=D.ventanas.find(x=>x.id===per), B=bench(v), inf=B.r;
  document.querySelectorAll('.rn-quien').forEach(x=>x.textContent=B.frase);
  if(inf==null){$('#rn-resumen').innerHTML='';$('#rn-barras').innerHTML=`<p class="mut">${esc(B.nombre)} no tiene precio al inicio de este período: elegí otro período u otra referencia.</p>`;return}
  const val=i=>modo==='nom'?i.r[per]:((1+i.r[per]/100)/(1+inf/100)-1)*100, ref=modo==='nom'?inf:0;
  const its=D.items.filter(i=>elegidos.has(i.id)&&i.r[per]!=null&&i.id!==refId).sort((a,b)=>val(b)-val(a));
  const ganan=its.filter(i=>i.r[per]>inf).length;
  const f=s=>s.split('-').reverse().join('/');
  $('#rn-resumen').innerHTML=its.length?`<div class="rn-kpi"><span>${esc(B.corto)}</span><b>${fmt(inf)}</b><small>${f(v.desde)} al ${f(v.hasta)}</small></div>`+
    `<div class="rn-kpi"><span>Le ganaron</span><b class="ok">${ganan} de ${its.length}</b><small>de las inversiones elegidas</small></div>`+
    `<div class="rn-kpi"><span>La mejor</span><b>${esc(its[0].ticker||its[0].nombre)}</b><small>${fmt(its[0].r[per])} en pesos</small></div>`:'';
  if(!its.length){$('#rn-barras').innerHTML='<p class="mut">Elegí al menos una inversión.</p>';return}
  const vals=its.map(val).concat([ref,0]), lo=Math.min(...vals), hi=Math.max(...vals), pad=(hi-lo)*.04;
  const x0=lo-(lo<0?pad:0), x1=hi+pad, X=x=>((x-x0)/(x1-x0)*100).toFixed(2)+'%';
  $('#rn-barras').innerHTML=`<div class="rn-eje"><span></span><div class="rn-pista"><span class="rn-ref" style="left:${X(ref)}">${modo==='nom'?esc(B.corto)+' '+fmt(inf):'empata con '+esc(B.nombre)}</span></div></div>`+
    its.map(i=>{const x=val(i), a=Math.min(x,0), b=Math.max(x,0), ok=i.r[per]>inf;
    const nota=i.nota+(i.extra[per]?'; '+i.extra[per]:'')+(i.operaciones?'; '+i.operaciones.toLocaleString('es-AR')+' operaciones el '+f(D.fecha_top||''):'');
    return `<div class="rn-fila" title="${esc(i.nombre+': '+fmt(i.r[per])+' en pesos, '+fmt(((1+i.r[per]/100)/(1+inf/100)-1)*100)+' contra '+B.nombre+'. '+nota)}">`+
      `<span class="rn-nom"><b>${esc(i.ticker||i.nombre)}</b>${i.ticker?'<small>'+esc(i.nombre)+'</small>':''}</span>`+
      `<div class="rn-pista"><i class="rn-linea" style="left:${X(ref)}"></i><i class="rn-cero" style="left:${X(0)}"></i>`+
      `<span class="rn-bar ${ok?'ok':'no'}" style="left:${X(a)};width:calc(${X(b)} - ${X(a)})"></span>`+
      `<span class="rn-val" style="left:calc(${X(x>=0?b:a)} ${x>=0?'+ 6px':'- 6px'});${x>=0?'':'transform:translateX(-100%)'}">${fmt(x)}</span></div></div>`}).join('');
}
function todo(){filtros();dibujar()}
raiz.addEventListener('change',e=>{if(e.target.id==='rn-ref'){refId=e.target.value;dibujar();return}if(e.target.type==='checkbox'){e.target.checked?elegidos.add(e.target.value):elegidos.delete(e.target.value);todo()}});
raiz.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.gr){const its=D.items.filter(i=>i.grupo===b.dataset.gr&&i.r[per]!=null), todos=its.every(i=>elegidos.has(i.id));its.forEach(i=>todos?elegidos.delete(i.id):elegidos.add(i.id))}
  else if(b.dataset.set){elegidos.clear();(b.dataset.set==='basico'?D.basico:b.dataset.set==='todo'?D.items.map(i=>i.id):[]).forEach(x=>elegidos.add(x))}
  else if(b.dataset.per){per=b.dataset.per}
  else if(b.dataset.modo){modo=b.dataset.modo}
  else return;
  raiz.querySelectorAll('[data-per],[data-modo]').forEach(x=>x.classList.toggle('on',x.dataset.per===per||x.dataset.modo===modo));
  todo()});
const sel=$('#rn-ref');sel.innerHTML='<option value="inf">La inflación</option>'+D.grupos.map(g=>`<optgroup label="${esc(g.nombre)}">`+D.items.filter(i=>i.grupo===g.id).map(i=>`<option value="${i.id}">${esc(i.nombre)}${i.ticker&&i.ticker!==i.nombre?' ('+i.ticker+')':''}</option>`).join('')+'</optgroup>').join('');
todo();
})()</script>"""


def seccion(datos: dict | None = None) -> str:
    try:
        datos = datos or calcular()
    except Exception as e:  # noqa: BLE001  (sin esta sección la página sale igual)
        print("rendimientos:", e)
        return ""
    vs = datos["ventanas"]
    per = "".join(f'<button type="button" data-per="{v["id"]}"{" class=on" if i == 0 else ""}>{v["nombre"]}</button>' for i, v in enumerate(vs))
    js = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    fecha_top = date.fromisoformat(datos["fecha_top"]).strftime("%d/%m/%Y") if datos.get("fecha_top") else "–"
    filas = []
    for it in datos["items"]:
        celdas = "".join(f'<td class="n">{pct(it["r"][v["id"]])}</td>' for v in vs)
        filas.append(f'<tr><td><b>{html.escape(it.get("ticker") or it["nombre"])}</b> <span class="mut">{html.escape(it["nombre"] if it.get("ticker") else "")}</span></td>'
                     f'{celdas}<td class="n">{it.get("operaciones", "") and f"{it["operaciones"]:,}".replace(",", ".")}</td><td class="mut">{html.escape(it["nota"])}</td></tr>')
    cab = "".join(f'<th class="n">{v["nombre"]}</th>' for v in vs)
    return f"""<h2 id="inflacion-vs">¿Quién le ganó <span class="rn-quien">a la inflación</span>?</h2>
<p class="lead">Retorno total en pesos contra el IPC del mismo período (ventanas cerradas en el último IPC publicado). Universo: dólar oficial/MEP/CCL,
plazo fijo, caución, LECAP, el BONCER vigente y las {TOP_N} acciones y CEDEAR con más operaciones del día (se renueva cada rueda). Dividendos reinvertidos.</p>
<div id="rn">
<div class="rn-barra">
<div class="toggle" role="group" aria-label="Período">{per}</div>
<label class="rn-refsel">Comparar contra <select id="rn-ref" aria-label="Referencia"></select></label>
<div class="toggle" role="group" aria-label="Medida"><button type="button" data-modo="nom" class="on">En pesos</button><button type="button" data-modo="real">Contra la referencia</button></div>
<div class="rn-sets"><button type="button" data-set="basico">Lo básico</button><button type="button" data-set="todo">Todo</button><button type="button" data-set="nada">Nada</button></div>
</div>
<div id="rn-resumen" class="rn-kpis"></div>
<div class="rn-cuerpo"><div id="rn-barras"></div><div id="rn-filtros"></div></div>
</div>
<script type="application/json" id="rn-datos">{js}</script>
{SCRIPT}
<details class="detalle"><summary>Ver la tabla completa y cómo se calcula</summary>
<div class="tabla"><table><tr><th>Inversión</th>{cab}<th class="n">Operaciones</th><th>De dónde sale</th></tr>{"".join(filas)}</table></div>
<p class="mut">Las fechas terminan en el último mes con inflación publicada por el INDEC, para comparar exactamente lo mismo. "Contra la referencia" = (1 + rendimiento) ÷ (1 + rendimiento de la referencia) − 1; la referencia puede ser la inflación o cualquier inversión de la lista (dólar oficial, CCL, oro, plazo fijo…).
Acciones y CEDEAR: precio en pesos ajustado por splits y cambios de ratio, con los dividendos en pesos (Yahoo Finance, especie .BA) reinvertidos en la fecha de corte. Caución: tasa de pases entre terceros a 1 día del BCRA, la referencia de la caución bursátil. Los CEDEAR están en pesos, así que incluyen lo que subió el dólar.
Más operados: cantidad de operaciones del {fecha_top} en BYMA (data912); no se cuentan los bonos porque su precio solo no mide lo que rindieron (pagan cupones y amortizan).
Una especie sin precio al inicio del período aparece gris y no se puede elegir. LECAP/BONCAP: ninguna fuente pública guarda sus precios históricos, así que se usan los propios (desde el 06/11/2026); aparece cuando cubren el período.</p>
</details>"""


ESTILOS = """
#rn .rn-refsel{display:flex;align-items:center;gap:6px;font-size:13.5px;color:var(--mut)}
#rn .rn-refsel select{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 8px;max-width:230px}
#rn{margin-top:14px}
.rn-barra{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.rn-sets{display:flex;gap:6px;margin-left:auto}
.rn-sets button,.rn-link{font:inherit;font-size:13px;cursor:pointer;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:999px;padding:5px 12px}
.rn-sets button:hover{border-color:var(--mut)}
.rn-link{border:0;background:none;color:var(--c1);padding:0 0 0 8px;font-size:12px}
.rn-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:16px 0}
.rn-kpi{background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:10px 14px;display:flex;flex-direction:column}
.rn-kpi span{font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}.rn-kpi b{font-size:22px;font-weight:650}.rn-kpi b.ok{color:var(--gana)}
.rn-kpi small{color:var(--mut);font-size:12px}
.rn-cuerpo{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;align-items:start}
@media (max-width:820px){.rn-cuerpo{grid-template-columns:1fr}#rn-filtros{order:-1}.rn-sets{margin-left:0}}
#rn-filtros fieldset{border:0;padding:0;margin:0 0 14px}
#rn-filtros legend{font-size:12px;font-weight:600;color:var(--mut);text-transform:uppercase;letter-spacing:.04em;margin-bottom:6px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{position:relative;cursor:pointer}.chip input{position:absolute;opacity:0;pointer-events:none}
.chip span{display:inline-block;font-size:12.5px;padding:4px 10px;border-radius:999px;border:1px solid var(--line);background:var(--card);user-select:none}
.chip input:checked+span{background:var(--fg);color:var(--bg);border-color:var(--fg)}
.chip input:focus-visible+span{outline:2px solid var(--c1);outline-offset:2px}
.chip.sin{cursor:not-allowed}.chip.sin span{opacity:.4;text-decoration:line-through}
.rn-fila,.rn-eje{display:grid;grid-template-columns:minmax(84px,150px) 1fr;gap:10px;align-items:center}
.rn-fila{min-height:34px;border-bottom:1px solid var(--line)}.rn-fila:hover{background:var(--hover)}
.rn-nom{display:flex;flex-direction:column;line-height:1.15;font-size:13px;overflow:hidden}.rn-nom small{color:var(--mut);font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rn-pista{position:relative;height:30px;margin-right:62px}
.rn-eje .rn-pista{height:22px}
.rn-bar{position:absolute;top:8px;height:14px;border-radius:3px}.rn-bar.ok{background:var(--gana)}.rn-bar.no{background:var(--pierde)}
.rn-val{position:absolute;top:6px;font-size:12px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums;background:var(--card);padding:0 3px;border-radius:3px;z-index:1}
.rn-linea{position:absolute;top:0;bottom:0;border-left:2px dashed var(--fg);opacity:.7}
.rn-cero{position:absolute;top:0;bottom:0;border-left:1px solid var(--mut);opacity:.5}
.rn-ref{position:absolute;bottom:2px;transform:translateX(-50%);font-size:12px;font-weight:600;white-space:nowrap;background:var(--card);padding:0 4px}
"""


if __name__ == "__main__":
    d = calcular()
    for v in d["ventanas"]:
        print(v["nombre"], v["desde"], v["hasta"], f"inflación {v['inflacion']:.1f}%")
        for it in sorted(d["items"], key=lambda i: -(i["r"][v["id"]] if i["r"][v["id"]] is not None else -999)):
            print(f"   {pct(it['r'][v['id']]):>8}  {it['nombre']} {it['extra'].get(v['id'], '')}")
