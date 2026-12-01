"""¿La deuda sube o baja? Simulador de sostenibilidad de la deuda pública (Administración Central).

Datos de partida (oficiales, se actualizan solos):
  - Secretaría de Finanzas, "Datos trimestrales de la deuda" (Excel): deuda bruta en % del PIB y su historia (A.4.7),
    composición por moneda (A.1.4), tasa promedio que paga hoy cada tipo de deuda (A.1.5) y vida promedio.
  - Resultado primario del Sector Público Nacional (IMIG, base caja, datos.gob.ar) y PIB nominal (INDEC): superávit
    primario de los últimos 12 meses en % del PIB.
  - Lo que pide el mercado hoy: TIR promedio de los bonos en dólares, de la tasa fija en pesos y de los CER (página).

Dinámica, año por año y en % del PIB, separada por tipo de deuda:
  moneda extranjera:  d' = d · (1 + i$) · (1 + Δq) / ((1 + π*) · (1 + g))
  CER:                d' = d · (1 + r_cer) / (1 + g)
  pesos sin CER:      d' = d · (1 + r_pesos) / (1 + g)
  total:              D' = suma − superávit primario
  g = crecimiento real, Δq = suba del dólar real (tipo de cambio real), π* = inflación de EE.UU.
Tasas: cada año vence una parte de la deuda (1 / vida promedio) y se renueva a la tasa de mercado; la tasa de cada tipo
pasa de la que paga hoy a la de mercado a ese ritmo. Simplificaciones: no hay deuda nueva por fuera del déficit, el
superávit primario es el del Sector Público Nacional (la deuda es de la Administración Central) y la inflación de EE.UU.
es fija. Correr: python sostenibilidad.py (imprime los datos de partida).
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent
FUENTES = BASE / "datos" / "fuentes"
CACHE = BASE / "datos" / "sostenibilidad.json"
PAGINA_DEUDA = "https://www.argentina.gob.ar/economia/finanzas/datos-trimestrales-de-la-deuda"
UA = {"User-Agent": "Mozilla/5.0"}


def _bajar_excel() -> Path:
    """El Excel más reciente de la Secretaría de Finanzas (si no se puede bajar, el último guardado)."""
    FUENTES.mkdir(parents=True, exist_ok=True)
    try:
        html = urllib.request.urlopen(urllib.request.Request(PAGINA_DEUDA, headers=UA), timeout=40).read().decode("utf-8", "ignore")
        link = re.search(r'href="(https://www\.argentina\.gob\.ar/sites/default/files/deuda_publica_[\d-]+[^"]*\.xlsx)"', html).group(1)
        nombre = re.search(r"deuda_publica_(\d\d-\d\d-\d{4})", link).group(1)
        destino = FUENTES / f"deuda_publica_{nombre}.xlsx"
        if not destino.exists():
            destino.write_bytes(urllib.request.urlopen(urllib.request.Request(link, headers=UA), timeout=120).read())
        return destino
    except Exception as e:  # noqa: BLE001
        print("deuda (Excel):", e)
        guardados = sorted(FUENTES.glob("deuda_publica_*.xlsx"), key=lambda p: p.stat().st_mtime)
        if not guardados:
            raise
        return guardados[-1]


def _serie(sid: str, desde: str = "2023-01-01") -> list:
    u = f"https://apis.datos.gob.ar/series/api/series/?ids={sid}&start_date={desde}&limit=1000&format=json"
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8.4.0"}), timeout=40))["data"]


def leer_deuda(xlsx: Path) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    out: dict = {"fuente": xlsx.name}
    # A.4.7: historia en % del PIB y vida promedio
    filas = [r for r in wb["A.4.7"].iter_rows(values_only=True)]
    cab = next(r for r in filas if r and "INDICADORES " in r)
    i0 = cab.index("INDICADORES ") + 1
    etiquetas = [str(x).replace("(1)", "").strip() for x in cab[i0:] if x is not None]

    def fila(texto: str, n: int = 0):
        hallados = [r for r in filas if r and any(isinstance(x, str) and x.strip().startswith(texto) for x in r[:3])]
        r = hallados[n]
        vals = [x for x in r[i0:]][:len(etiquetas)]
        return [float(x) if isinstance(x, (int, float)) else None for x in vals]

    deuda_pib = fila("Deuda Bruta de la Administraci")      # el primero es "Excluida la elegible..."; el segundo, el total
    total = [r for r in filas if r and any(isinstance(x, str) and x.strip() == "Deuda Bruta de la Administración Central" for x in r[:3])]
    if total:
        deuda_pib = [float(x) if isinstance(x, (int, float)) else None for x in total[0][i0:]][:len(etiquetas)]
    out["historia"] = [[e, round(v * 100, 2)] for e, v in zip(etiquetas, deuda_pib) if v is not None]
    vida = fila("Vida Promedio")
    out["vida"] = next(v for v in reversed(vida) if v)
    out["periodo"] = out["historia"][-1][0]
    # A.1.4: composición por moneda (sobre el total)
    comp = {}
    for r in wb["A.1.4"].iter_rows(values_only=True):
        lab = next((x for x in r if isinstance(x, str)), None) if r else None
        if lab:
            k = lab.strip()
            nums = [x for x in r if isinstance(x, (int, float))]
            if k in ("TOTAL", "Moneda extranjera", "Deuda ajustable por CER", "Deuda no ajustable por CER") and len(nums) >= 6:
                comp[k] = nums[4]
    out["participacion"] = {"usd": comp["Moneda extranjera"] / comp["TOTAL"], "cer": comp["Deuda ajustable por CER"] / comp["TOTAL"],
                            "pesos": comp["Deuda no ajustable por CER"] / comp["TOTAL"]}
    # A.1.5: tasa promedio que paga hoy cada tipo
    tasas = {}
    for r in wb["A.1.5"].iter_rows(values_only=True):
        lab = next((x for x in r if isinstance(x, str)), None) if r else None
        nums = [x for x in r if isinstance(x, (int, float))] if r else []
        if lab and nums:
            tasas.setdefault(lab.strip(), float(nums[0]))
    out["tasa_hoy"] = {"usd": tasas.get("Deuda en dólares estadounidenses"), "cer": tasas.get("Deuda en pesos ajustables por CER"),
                       "pesos_nominal": tasas.get("Deuda en pesos no ajustables por CER")}
    return out


def superavit_12m() -> dict | None:
    """Resultado primario del SPN de los últimos 12 meses en % del PIB nominal (PIB de los últimos 4 trimestres llevado al
    mismo período con la inflación)."""
    try:
        prim = _serie("452.3_RESULTADO_RIO_0_M_18_54")[-12:]
        pib = _serie("166.2_PPIB_0_0_3")[-4:]                   # trimestral, en valores anualizados
        import instrumentos as I
        ipc = I.serie_bcra(28, "2025-01-01", date.today().isoformat())       # inflación interanual
        inf = ipc[max(ipc)] / 100
        meses = (date.fromisoformat(prim[-1][0]).year - date.fromisoformat(pib[-1][0]).year) * 12 + \
                date.fromisoformat(prim[-1][0]).month - date.fromisoformat(pib[-1][0]).month - 1
        pib_12m = sum(v for _, v in pib) / len(pib) * (1 + inf)   # la serie del INDEC viene anualizada: promedio, no suma ** (max(0, meses) / 12)
        return {"valor": sum(v for _, v in prim) / pib_12m * 100, "hasta": prim[-1][0][:7]}
    except Exception as e:  # noqa: BLE001
        print("superávit primario:", e)
        return None


def exportar(sim: dict | None) -> dict | None:
    """Datos de partida + tasas de mercado de hoy (de los activos del simulador)."""
    try:
        base = leer_deuda(_bajar_excel())
        base["superavit"] = superavit_12m()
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
        # deuda nueva en dólares: costo de financiarse = riesgo país + Treasury 10 años (si no hay, la mediana de los bonos)
        usd = None
        try:
            g = json.loads((BASE / "datos" / "mercados_globales.json").read_text(encoding="utf-8"))
            if sim.get("embi"):
                usd = sim["embi"] / 100 + g["ust10"]["puntos"][-1][1]
        except Exception:  # noqa: BLE001
            pass
        mkt = {"usd": usd or mediana("usd", "tir_mep"), "usd_fuente": "riesgo país + Treasury 10 años" if usd else "mediana de los bonos en dólares",
               "pesos": mediana("pesos", "tir"), "cer": mediana("cer", "tir"), "infl_mensual": (sim.get("neutro") or {}).get("infl")}
    base["mercado"] = mkt
    return base


ESTILOS = """
#ds .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 12px}
#ds .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#ds .ctr output{font-size:15px;color:var(--fg);font-weight:700;font-variant-numeric:tabular-nums}
#ds .ctr input[type=range]{accent-color:var(--acento)}
#ds .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#ds .chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 12px}
#ds .chips span{font-size:12.5px;color:var(--mut)}
#ds .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#ds .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#ds .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:0 0 12px}
#ds .kpi{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}
#ds .kpi small{display:block;color:var(--mut);font-size:12px}
#ds .kpi b{display:block;font-size:24px;margin:3px 0 1px;font-variant-numeric:tabular-nums}
#ds .kpi span{font-size:12.5px;color:var(--mut)}
#ds .sube{color:var(--pierde)}#ds .baja{color:var(--gana)}
#ds details.mas{margin:-4px 0 12px}#ds details.mas summary{cursor:pointer;font-size:13px;color:var(--acento)}
#ds-graf svg{display:block;width:100%}
#ds .ds-ref{font-size:12.5px;color:var(--mut);margin:6px 0 10px}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('ds-datos').textContent),P=M.participacion,T=M.tasa_hoy,K=M.mercado||{};
const $=id=>document.getElementById(id), nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const d0=M.historia[M.historia.length-1][1], anio0=new Date().getFullYear(), N=10, PI=2.5;
// inflación esperada anual (breakeven de la página) para pasar a real la tasa en pesos
const infA=K.infl_mensual?(Math.pow(1+K.infl_mensual/100,12)-1)*100:25;
const real=(nom)=>((1+nom/100)/(1+infA/100)-1)*100;
const HOY={usd:(T.usd||.03)*100, cer:(T.cer||.005)*100, pesos:real((T.pesos_nominal||.3)*100)};
const MKT={usd:K.usd||10, cer:K.cer!=null?K.cer:HOY.cer, pesos:K.pesos!=null?real(K.pesos):HOY.pesos};
const sup0=M.superavit?M.superavit.valor:1.5;
const base={g:3,pb:+sup0.toFixed(1),iusd:+MKT.usd.toFixed(1),dq:0,rp:+MKT.pesos.toFixed(1),rcer:+MKT.cer.toFixed(1)};
const ESC={base:['Mercado de hoy',{}],crisis:['Salto del dólar',{dq:40,g:2}],
  fuerte:['Crecimiento fuerte',{g:5,iusd:Math.max(6,+MKT.usd.toFixed(1)-3)}],sin:['Sin superávit',{pb:0}],
  barata:['Vuelve a financiarse barato',{iusd:7,rp:2}]};
let st={...base};
function proyectar(s,pbOverride){const v=1/(M.vida||5);let fx=d0*P.usd,ce=d0*P.cer,pe=d0*P.pesos;const out=[[anio0,fx+ce+pe,fx,ce,pe]];
  for(let t=1;t<=N;t++){const w=Math.min(1,t*v);   // parte de la deuda ya renovada a tasa de mercado
    const i$=(HOY.usd+(s.iusd-HOY.usd)*w)/100, rc=(HOY.cer+(s.rcer-HOY.cer)*w)/100, rp=(HOY.pesos+(s.rp-HOY.pesos)*w)/100;
    const dq=t===1?s.dq/100:0, g=s.g/100, pb=(pbOverride??s.pb);
    fx=fx*(1+i$)*(1+dq)/((1+PI/100)*(1+g)); ce=ce*(1+rc)/(1+g); pe=pe*(1+rp)/(1+g);
    const tot=fx+ce+pe; // el superávit cancela deuda en proporción a cada tipo
    const k=Math.max(0,(tot-pb)/tot); fx*=k;ce*=k;pe*=k; out.push([anio0+t,fx+ce+pe,fx,ce,pe])}
  return out}
function estabiliza(s){let lo=-10,hi=15;for(let n=0;n<50;n++){const m=(lo+hi)/2;const r=proyectar(s,m);if(r[N][1]>d0)lo=m;else hi=m}return (lo+hi)/2}
function graf(r){const g=$('ds-graf'),W=Math.max(g.clientWidth,300),H=W<600?240:300,ml=40,mr=12,mt=14,mb=26;
  const hist=M.historia.map(([e,v])=>{const y=parseInt(e);const tri=/trim/i.test(e)?(/^1/.test(e)?.25:/^2/.test(e)?.5:/^3/.test(e)?.75:1):0;return [ (isNaN(y)?+(e.match(/\d{4}/)||[0])[0]:y)+tri-(tri?1:0)+(tri?0:0),v]}).filter(p=>p[0]>=2004);
  const pr=r.map(p=>[p[0]+.5,p[1]]);pr[0][0]=hist[hist.length-1][0];
  const xs=hist.map(p=>p[0]).concat(pr.map(p=>p[0])),ys=hist.map(p=>p[1]).concat(pr.map(p=>p[1]));
  const x0=Math.min(...xs),x1=Math.max(...xs),y1=Math.max(100,Math.ceil(Math.max(...ys)/20)*20),X=x=>ml+(x-x0)/(x1-x0)*(W-ml-mr),Y=v=>mt+(y1-v)/y1*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Deuda en % del PIB: historia y proyección">`;
  for(let v=0;v<=y1;v+=20)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v}%</text>`;
  for(let a=Math.ceil(x0/4)*4;a<=x1;a+=4)s+=`<text x="${X(a)}" y="${H-8}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${a}</text>`;
  s+=`<rect x="${X(pr[0][0])}" y="${mt}" width="${W-mr-X(pr[0][0])}" height="${H-mt-mb}" fill="var(--hover)"/><text x="${X(pr[0][0])+6}" y="${mt+12}" font-size="11" fill="currentColor" opacity=".6">proyección</text>`;
  s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(d0)}" y2="${Y(d0)}" stroke="currentColor" opacity=".35" stroke-dasharray="3 3"/>`;
  s+=`<polyline fill="none" stroke="currentColor" opacity=".55" stroke-width="2" points="${hist.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  const fin=r[N][1],col=fin>d0+.5?'var(--pierde)':fin<d0-.5?'var(--gana)':'var(--acento)';
  s+=`<polyline fill="none" stroke="${col}" stroke-width="2.6" points="${pr.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  s+=`<text x="${X(pr[N][0])-4}" y="${Y(fin)-8}" text-anchor="end" font-size="12" font-weight="700" fill="${col}">${nf(fin,0)}%</text>`;
  g.innerHTML=s+'</svg>'}
function todo(){for(const k of Object.keys(st)){const el=$('ds-'+k);if(el){el.value=st[k];$('ds-'+k+'-o').textContent=(st[k]>0&&k!=='iusd'&&k!=='pb'?'':'')+nf(st[k],1)+'%'}}
  const r=proyectar(st),fin=r[N][1],est=estabiliza(st),cambio=fin-d0;
  $('ds-kpis').innerHTML=`<div class="kpi"><small>Deuda en ${anio0+N}</small><b class="${cambio>0.5?'sube':cambio<-0.5?'baja':''}">${nf(fin,0)}% del PIB</b><span>hoy ${nf(d0,1)}% (${M.periodo})</span></div>`+
   `<div class="kpi"><small>Cambio en ${N} años</small><b class="${cambio>0.5?'sube':cambio<-0.5?'baja':''}">${Math.round(cambio)>0?'+':''}${nf(Math.round(cambio)||0,0)} pp</b><span>${cambio>0.5?'la deuda sube':cambio<-0.5?'la deuda baja':'se mantiene'}</span></div>`+
   `<div class="kpi"><small>Superávit primario que la deja igual</small><b>${nf(est,1)}% del PIB</b><span>por año, contra ${nf(st.pb,1)}% supuesto</span></div>`;
  $('ds-tabla').innerHTML='<tr><th>Año</th><th class="n">Total</th><th class="n">En dólares</th><th class="n">CER</th><th class="n">Pesos</th></tr>'+r.map(p=>`<tr><td>${p[0]}</td>${p.slice(1).map((v,i)=>`<td class="n">${i?'':'<b>'}${nf(v,1)}%${i?'':'</b>'}</td>`).join('')}</tr>`).join('');
  graf(r)}
const raiz=$('ds');
raiz.addEventListener('input',e=>{const k=(e.target.id||'').replace('ds-','');if(k in st){st[k]=+e.target.value;raiz.querySelectorAll('.chip').forEach(c=>c.classList.remove('on'));todo()}});
$('ds-esc').innerHTML='<span>Escenarios:</span>'+Object.entries(ESC).map(([k,[n]])=>`<button type="button" class="chip${k==='base'?' on':''}" data-e="${k}">${n}</button>`).join('');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-e]');if(!b)return;st={...base,...ESC[b.dataset.e][1]};raiz.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c===b));todo()});
$('ds-ref').innerHTML=`Tasas que paga hoy la deuda (promedio): dólares ${nf(HOY.usd,1)}% · CER ${nf(HOY.cer,1)}% real · pesos ${nf(HOY.pesos,1)}% real. Lo que pide el mercado hoy: dólares ${nf(MKT.usd,1)}% (${K.usd_fuente||''}) · CER ${nf(MKT.cer,1)}% real · pesos ${nf(MKT.pesos,1)}% real.`;
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(todo,150)});todo();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    p = datos["participacion"]
    sup = datos.get("superavit")
    rng = lambda k, n, mn, mx, st, ayuda: (f'<label>{n} <output id="ds-{k}-o"></output><input type="range" id="ds-{k}" min="{mn}" max="{mx}" step="{st}">'
                                           f'<small>{ayuda}</small></label>')
    return f"""<h2 id="sostenibilidad">¿La deuda sube o baja?</h2>
<p class="lead">Simulador de sostenibilidad de la deuda pública: con tus supuestos, cómo queda la deuda en % del PIB en los próximos 10 años.</p>
<div id="ds">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí un escenario o mové crecimiento, superávit primario, tasa y dólar.</span></div><div><i>→</i><span><b>Qué ves</b>La deuda en % del PIB hasta {date.today().year + 10} y qué superávit hace falta para que no suba.</span></div></div>
<div class="chips" id="ds-esc"></div>
<div class="ctr">
{rng("g", "Crecimiento real por año", -4, 7, .5, "del PIB")}
{rng("pb", "Superávit primario por año", -3, 5, .1, f"en % del PIB; hoy {sup['valor']:.1f}% (12 meses a {sup['hasta']})".replace(".", ",") if sup else "en % del PIB")}
{rng("iusd", "Tasa en dólares para la deuda nueva", 3, 20, .5, "la que pide el mercado; la deuda vieja va renovándose a esta tasa")}
{rng("dq", "Suba del dólar real el primer año", -20, 60, 5, "devaluación por encima de la inflación (tipo de cambio real)")}
</div>
<details class="mas"><summary>Más supuestos</summary><div class="ctr" style="margin-top:8px">
{rng("rp", "Tasa real en pesos (deuda nueva)", -5, 10, .5, "por encima de la inflación")}
{rng("rcer", "Tasa real de la deuda CER nueva", -2, 10, .5, "lo que rinden hoy los bonos CER")}
</div></details>
<div class="kpis" id="ds-kpis"></div>
<div id="ds-graf"></div>
<p class="ds-ref" id="ds-ref"></p>
<details class="detalle"><summary>Año por año, por tipo de deuda</summary><div class="tabla"><table id="ds-tabla"></table></div></details>
<p class="mut">Datos de partida: Secretaría de Finanzas, deuda bruta de la Administración Central ({datos["fuente"]}): {datos["historia"][-1][1]:.1f}% del PIB, {p["usd"] * 100:.0f}% en moneda extranjera,
{p["cer"] * 100:.0f}% ajustable por CER y {p["pesos"] * 100:.0f}% en pesos; vida promedio {datos["vida"]:.1f} años. Superávit primario: Sector Público Nacional, base caja (IMIG, datos.gob.ar), contra el PIB nominal del INDEC llevado al mismo período con la inflación.
Cada año, por tipo de deuda: d' = d × (1 + tasa) / (1 + crecimiento), y en la deuda en moneda extranjera además × (1 + suba del dólar real) / (1 + inflación de EE.UU., 2,5%); después se resta el superávit primario.
La tasa de cada tipo pasa de la que paga hoy (promedio, tabla A.1.5) a la de mercado al ritmo en que vence la deuda (1 / vida promedio por año): la deuda vieja es barata, la nueva se paga a precio de hoy.
Tasa de mercado: en dólares, riesgo país + Treasury a 10 años (lo que le costaría al país emitir hoy); en pesos y CER, la mediana de las TIR de la página (en pesos, menos la inflación que descuenta el mercado). Simplificaciones: es la deuda bruta (incluye la que está en manos del BCRA y otros organismos públicos),
no hay otras fuentes de deuda (deuda con proveedores, préstamos a provincias) y la suba del dólar real se supone solo el primer año.</p>
</div>
<script type="application/json" id="ds-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(exportar(None), ensure_ascii=False, indent=1)[:1500])
