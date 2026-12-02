"""Estrategia de financiamiento: ¿con qué refinancio lo que vence? Costo y riesgo de cada estrategia (etapa 3 del
Monitor de deuda pública, 02/12/2026). Inspirado en la herramienta de estrategia de deuda de mediano plazo (MTDS) del
FMI y el Banco Mundial, en versión simple.

Qué hace (en el navegador, mes a mes, 5 años, todo en términos reales y en % del PIB):
  - Parte de la deuda con privados y organismos, instrumento por instrumento (deuda_datos.py), sin la deuda dentro del
    Estado. Cada instrumento vence en su fecha; los bonos en dólares amortizan según su cronograma.
  - Lo que vence (menos el superávit primario) se refinancia con la mezcla de instrumentos que elige el usuario, a las
    tasas de la curva de hoy para cada plazo: LECAP 1 año, BONCAP 2 años, CER 2 y 5 años, dólar linked 1 año,
    dólares 5 años (ley local) y 10 años (ley Nueva York: riesgo país + Treasury).
  - Costo: lo que crece la deuda en términos reales por intereses y por el dólar (en % del PIB por año).
    Riesgo: cuánto más cuesta si viene el escenario de estrés (más inflación, salto del dólar, tasas más altas).
  - Escenario base, a elección: REM (lo que esperan los economistas) o mercado (lo que descuentan los bonos).
Correr: python estrategia.py (imprime los datos de partida).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

BASE = Path(__file__).parent


def _meses_hasta(f: str) -> int:
    d = date.fromisoformat(f)
    h = date.today()
    return max(0, (d.year - h.year) * 12 + d.month - h.month)


def _curva(activos, tipo, campo="tir"):
    pts = sorted(((date.fromisoformat(a["vto"]) - date.today()).days / 365, a[campo]) for a in activos
                 if a["tipo"] == tipo and a.get(campo) is not None and a.get("vto"))
    return [[round(t, 3), round(v, 3)] for t, v in pts if t > 0.05]


def exportar(sim: dict, dd: dict) -> dict | None:
    """Tramos de deuda de partida, curvas de mercado y escenarios macro."""
    if not sim or not dd:
        return None
    hoy = date.today()
    tramos = []
    th = dd.get("tasa_hoy") or {}
    # pesos, CER y dólar linked: cada instrumento es un tramo que vence en su fecha
    for x in dd["instrumentos"]:
        if x["dentro_del_estado"] or not x.get("vencimiento"):
            continue
        m = x["moneda"]
        if m in ("Dólares", "Euros", "Yenes"):
            continue
        tipo = "cer" if m == "CER" else "dl" if m == "Dólar linked" else "fija"
        tasa = {"cer": (th.get("cer") or .005) * 100, "dl": 1.0, "fija": (th.get("pesos_nominal") or .3) * 100}[tipo]
        tramos.append({"t": tipo, "m": round(x["vn_actualizado"], 1), "v": _meses_hasta(x["vencimiento"]), "r": round(tasa, 2), "n": x["nombre"]})
    # bonos en dólares: un tramo por cada amortización, con el cupón actual del bono
    import tesoro as TZ
    try:
        xl = sorted((BASE / "datos" / "fuentes").glob("deuda_publica_*.xlsx"), key=lambda q: q.stat().st_mtime)[-1]
        bonos, _, _ = TZ.leer(xl)
    except Exception as e:  # noqa: BLE001
        print("estrategia (bonos en dólares):", e)
        bonos = []
    flujos = {a["id"]: a["flujos"] for a in sim["activos"] if a["tipo"] == "usd"}
    for b in bonos:
        fl = flujos.get(b["ticker"])
        if not fl:
            continue
        resto = sum(x[2] for x in fl) or 100.0
        cupon12 = sum(i for f, i, _ in fl if _meses_hasta(f) < 12)
        tasa = cupon12 / resto * 100                         # cupón anual sobre el capital que queda
        for f, i, am in fl:
            if am > 0:
                tramos.append({"t": "usd", "m": round(b["residual"] * am / resto, 1), "v": _meses_hasta(f), "r": round(tasa, 2), "n": b["ticker"]})
    a = dd["acreedores"]
    multi = a["multi"][0]
    # curvas de hoy (TIR anual): tasa fija nominal, CER real, dólar linked (sobre la devaluación), dólares
    curvas = {"fija": _curva(sim["activos"], "pesos"), "cer": _curva(sim["activos"], "cer"), "dl": _curva(sim["activos"], "dl"),
              "usd": _curva(sim["activos"], "usd", "tir_mep")}
    usd_ny = (dd.get("mercado") or {}).get("usd")
    # dólares a 5 años: mediana de las TIR de los bonos de 3 a 8 años (la curva tiene bonos que rinden muy distinto)
    med = sorted(v for t, v in curvas["usd"] if 3 <= t <= 8)
    usd5 = med[len(med) // 2] if med else None
    # escenario REM: inflación anual y devaluación anual (dic a dic)
    rem = None
    try:
        import rem as R
        r = R.cargar()["total"]
        ipc, tc = r["ipc"], r["tc"]
        anios = sorted(k for k in ipc if k.isdigit())
        inf = {k: ipc[k] for k in anios}
        dev = {}
        if "2026" in tc and "2027" in tc:
            dev["2027"] = (tc["2027"] / tc["2026"] - 1) * 100
        rem = {"inf": inf, "dev": dev, "edicion": R.cargar().get("edicion")}
    except Exception as e:  # noqa: BLE001
        print("estrategia (REM):", e)
    return {"tramos": tramos, "usd5": usd5, "multi": multi, "multi_tasa": (th.get("multi") or .05) * 100, "curvas": curvas, "usd_ny": usd_ny,
            "pib_usd": a["total"][0] / a["total"][1] * 100, "superavit": (dd.get("superavit") or {}).get("valor"),
            "rem": rem, "neutro": sim.get("neutro"), "periodo": dd.get("periodo"), "hoy": hoy.isoformat()}


ESTILOS = """
#es .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 12px}
#es .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#es .ctr output{font-size:15px;color:var(--fg);font-weight:700}
#es .ctr input[type=range]{accent-color:var(--acento)}
#es .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#es .fila{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;margin:0 0 10px}
#es .fila>span{font-size:12.5px;color:var(--mut)}
#es .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#es .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#es .suma{font-size:13px;margin:-4px 0 10px}#es .suma.mal{color:var(--pierde);font-weight:600}
#es .dos{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media (max-width:760px){#es .dos{grid-template-columns:1fr}}
#es .graf svg{display:block;width:100%}
#es table td,#es table th{padding:7px 9px}
#es .tuya td{font-weight:700;background:var(--hover)}
#es .ds-ref{font-size:12.5px;color:var(--mut);margin:6px 0 10px}
"""

SCRIPT = r"""<script>(()=>{
const E=JSON.parse(document.getElementById('es-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const MES=60, PI_US=2.5, PIB0=E.pib_usd;
const interp=(c,t)=>{if(!c||!c.length)return null;if(t<=c[0][0])return c[0][1];for(let i=1;i<c.length;i++)if(t<=c[i][0])return c[i-1][1]+(c[i][1]-c[i-1][1])*(t-c[i-1][0])/(c[i][0]-c[i-1][0]);return c[c.length-1][1]};
// instrumentos para emitir: plazo (meses), tipo, tasa de hoy (anual; fija nominal, CER real, DL sobre devaluación, USD en dólares)
const C=E.curvas, ny=E.usd_ny||interp(C.usd,10);
const INS=[['lecap','LECAP 1 año','fija',12,interp(C.fija,1)],['boncap','BONCAP 2 años','fija',24,interp(C.fija,2)],['cer2','CER 2 años','cer',24,interp(C.cer,2)],
  ['cer5','CER 5 años','cer',60,interp(C.cer,5)],['dl','Dólar linked 1 año','dl',12,interp(C.dl,1)],['usd5','Dólares 5 años (ley local)','usd',60,E.usd5??interp(C.usd,5)],['usd10','Dólares 10 años (ley NY)','usd',120,ny]]
  .filter(x=>x[4]!=null);
const PRESETS={hoy:['Como se emite hoy',{lecap:45,boncap:20,cer2:25,dl:10}],corto:['Todo corto en pesos',{lecap:100}],cer:['Alargar en CER',{lecap:20,cer2:30,cer5:50}],
  usd:['Volver a los dólares',{lecap:30,cer2:20,usd5:20,usd10:30}],largo:['Lo más largo posible',{boncap:20,cer5:50,usd10:30}]};
let mix={...PRESETS.hoy[1]}, base='mercado', eje='costo', pb=E.superavit!=null?+E.superavit.toFixed(1):1, g=2.2;
// escenarios macro: inflación y devaluación anuales por año (0..4)
function macro(tipo){const inf=[],dev=[];
  if(tipo==='rem'&&E.rem){const r=E.rem.inf,y0=new Date().getFullYear();for(let k=0;k<5;k++){const y=String(y0+k),ult=r[y]??r[Object.keys(r).sort().pop()];inf.push(ult);dev.push(E.rem.dev[y]??ult)}}
  else{for(let k=0;k<5;k++){const t=Math.min(k+1,2),fi=interp(C.fija,t),cr=interp(C.cer,t),dl=interp(C.dl,t);
    const pi=(fi!=null&&cr!=null)?((1+fi/100)/(1+cr/100)-1)*100:25,de=(fi!=null&&dl!=null)?((1+fi/100)/(1+dl/100)-1)*100:pi;inf.push(pi);dev.push(de)}}
  return {inf,dev}}
// motor: devuelve costo anual promedio (% PIB), composición e indicadores al final
function correr(mx,esc,estres){const M=macro(esc),sh=estres||{inf:0,dq:0,tasa:0};
  let tr=E.tramos.map(x=>({...x})), multi=E.multi, costo=0, pib=PIB0, emitido=0;
  const tot=mx?Object.values(mx).reduce((a,b)=>a+b,0):0;
  for(let m=0;m<MES;m++){const k=Math.floor(m/12),pi=(M.inf[k]+sh.inf)/100,de=(M.dev[k]+sh.inf)/100+(m<12?sh.dq/100/12:0),gm=Math.pow(1+g/100,1/12);
    const fR=(t,r)=>t==='cer'?Math.pow(1+r/100,1/12):t==='fija'?Math.pow(1+r/100,1/12)/Math.pow(1+pi,1/12):Math.pow(1+r/100,1/12)*Math.pow(1+de,1/12)/Math.pow(1+pi,1/12)/(t==='usd'?Math.pow(1+PI_US/100,1/12)*0+1:1);
    // valor real de cada tramo: crece con su tasa y (si es en dólares o dl) con el dólar real
    let vence=0;
    for(const x of tr){if(x.m<=0)continue;const f=fR(x.t,x.r);costo+=x.m*(f-1);x.m*=f;if(x.v===m){vence+=x.m;x.m=0}}
    const fm=Math.pow(1+E.multi_tasa/100,1/12)*Math.pow(1+de,1/12)/Math.pow(1+pi,1/12);costo+=multi*(fm-1);multi*=fm;
    pib*=gm; const necesidad=Math.max(0,vence-pb/100*pib/12);
    if(necesidad>0&&tot>0)for(const [id,,t,pl,r0] of INS){const w=(mx[id]||0)/tot;if(w>0){tr.push({t,m:necesidad*w,v:m+pl,r:r0+(m<24?sh.tasa:0)+(t==='fija'?sh.inf:0)});emitido+=necesidad*w}}
    tr=tr.filter(x=>x.m>0.01)}
  const st=tr.reduce((s,x)=>s+x.m,0)+multi, fx=tr.filter(x=>x.t==='usd'||x.t==='dl').reduce((s,x)=>s+x.m,0)+multi, cer=tr.filter(x=>x.t==='cer').reduce((s,x)=>s+x.m,0);
  const v12=tr.filter(x=>x.v<MES+12).reduce((s,x)=>s+x.m,0), vida=tr.reduce((s,x)=>s+x.m*Math.max(0,x.v-MES),0)/Math.max(1,st-multi)/12;
  return {costo:costo/5/((PIB0+pib)/2)*100, deuda:st/pib*100, fx:fx/st*100, cer:cer/st*100, v12:v12/st*100, vida}}
const ESTRES={inf:10,dq:30,tasa:5};
function evaluar(mx){const b=correr(mx,base),s=correr(mx,base,ESTRES);return {...b,riesgo:s.costo-b.costo,estres:s.costo}}
function todo(){const tot=Object.values(mix).reduce((a,b)=>a+b,0);
  INS.forEach(([id])=>{$('es-'+id).value=mix[id]||0;$('es-'+id+'-o').textContent=(mix[id]||0)+'%'});
  $('es-suma').textContent=tot===100?'La mezcla suma 100%.':`La mezcla suma ${tot}%: se reparte en proporción.`;$('es-suma').className='suma'+(tot===100?'':' mal');
  $('es-pb-o').textContent=nf(pb,1)+'% del PIB';$('es-g-o').textContent=nf(g,1)+'%';
  const filas=[['Tu estrategia',mix,true]].concat(Object.entries(PRESETS).map(([k,[n,m]])=>[n,m,false])).map(([n,m,tu])=>({n,tu,...evaluar(m)}));
  $('es-tabla').innerHTML='<tr><th>Estrategia</th><th class="n">Costo (% PIB por año)</th><th class="n">Riesgo (costo extra en estrés)</th><th class="n">Deuda a 5 años (% PIB)</th><th class="n">% moneda extranjera</th><th class="n">% CER</th><th class="n">Vence en 12 meses</th><th class="n">Vida promedio</th></tr>'+
    filas.map(r=>`<tr class="${r.tu?'tuya':''}"><td>${r.n}</td><td class="n">${nf(r.costo,2)}</td><td class="n">${nf(r.riesgo,2)}</td><td class="n">${nf(r.deuda,1)}</td><td class="n">${nf(r.fx,0)}%</td><td class="n">${nf(r.cer,0)}%</td><td class="n">${nf(r.v12,0)}%</td><td class="n">${nf(r.vida,1)} años</td></tr>`).join('');
  // gráfico costo-riesgo
  const R=r=>eje==='costo'?r.riesgo:r.v12;
  const g2=$('es-graf'),W=Math.max(g2.clientWidth,300),H=280,ml=48,mr=14,mt=14,mb=40,xs=filas.map(r=>r.costo),ys=filas.map(R);
  const x0=Math.min(...xs),x1=Math.max(...xs),y0=eje==='costo'?Math.min(0,...ys):Math.min(...ys),y1=Math.max(...ys),px=(x1-x0)*.15||.2,py=(y1-y0)*.15||.2;
  const X=v=>ml+(v-(x0-px))/((x1+px)-(x0-px))*(W-ml-mr),Y=v=>mt+((y1+py)-v)/((y1+py)-(y0-py))*(H-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Costo contra riesgo de cada estrategia">`;
  for(let i=0;i<=4;i++){const v=(y0-py)+((y1+py)-(y0-py))*i/4,u=(x0-px)+((x1+px)-(x0-px))*i/4;
    s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity=".08"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${nf(v,1)}</text><text x="${X(u)}" y="${H-22}" text-anchor="middle" font-size="11" fill="currentColor" opacity=".6">${nf(u,1)}</text>`}
  s+=`<text x="${(ml+W-mr)/2}" y="${H-5}" text-anchor="middle" font-size="11.5" fill="currentColor" opacity=".75">Costo esperado (% del PIB por año) →</text><text x="12" y="${(mt+H-mb)/2}" transform="rotate(-90 12 ${(mt+H-mb)/2})" text-anchor="middle" font-size="11.5" fill="currentColor" opacity=".75">${eje==='costo'?'Riesgo de costo (extra en estrés, % PIB) →':'Riesgo de refinanciamiento (% que vence en 12 meses) →'}</text>`;
  filas.forEach(r=>{s+=`<circle cx="${X(r.costo)}" cy="${Y(R(r))}" r="${r.tu?8:6}" fill="${r.tu?'var(--pierde)':'var(--acento)'}" opacity="${r.tu?1:.75}"/><text x="${X(r.costo)+10}" y="${Y(R(r))+4}" font-size="11.5" ${r.tu?'font-weight="700"':''} fill="currentColor">${r.n}</text>`});
  g2.innerHTML=s+'</svg>';
  const M=macro(base);$('es-macro').innerHTML=`Escenario base (${base==='rem'?'REM '+(E.rem?E.rem.edicion:''):'mercado'}): inflación ${M.inf.slice(0,3).map(v=>nf(v,0)+'%').join(', ')} y devaluación ${M.dev.slice(0,3).map(v=>nf(v,0)+'%').join(', ')} en los próximos 3 años. Estrés: inflación y devaluación 10 puntos más por año (y la tasa fija nueva sube esos 10 puntos), el dólar real salta 30% el primer año y las tasas para refinanciar suben 5 puntos más los primeros 2 años.`}
const raiz=$('es');
$('es-mix').innerHTML=INS.map(([id,n,,,r])=>`<label>${n} <output id="es-${id}-o"></output><input type="range" id="es-${id}" min="0" max="100" step="5"><small>tasa de hoy ${nf(r,1)}%${id.startsWith('cer')?' + CER':id==='dl'?' + dólar':''}</small></label>`).join('');
$('es-pre').innerHTML='<span>Probá:</span>'+Object.entries(PRESETS).map(([k,[n]])=>`<button type="button" class="chip${k==='hoy'?' on':''}" data-p="${k}">${n}</button>`).join('');
raiz.addEventListener('input',e=>{const id=(e.target.id||'').replace('es-','');if(id==='pb'){pb=+e.target.value}else if(id==='g'){g=+e.target.value}else if(INS.some(x=>x[0]===id)){mix[id]=+e.target.value;raiz.querySelectorAll('[data-p]').forEach(c=>c.classList.remove('on'))}else return;todo()});
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-p],[data-b],[data-eje]');if(!b)return;if(b.dataset.eje){eje=b.dataset.eje;raiz.querySelectorAll('[data-eje]').forEach(c=>c.classList.toggle('on',c===b))}else if(b.dataset.p){mix={...PRESETS[b.dataset.p][1]};raiz.querySelectorAll('[data-p]').forEach(c=>c.classList.toggle('on',c===b))}else{base=b.dataset.b;raiz.querySelectorAll('[data-b]').forEach(c=>c.classList.toggle('on',c===b))}todo()});
$('es-pb').value=pb;$('es-g').value=g;
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(todo,150)});todo();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    return f"""<section class="card" id="estrategia"><div class="eti">Estrategia</div><h2>¿Con qué refinancio lo que vence?</h2>
<p class="lead">Elegí con qué instrumentos se renueva la deuda que vence en los próximos 5 años y compará el costo y el riesgo de tu estrategia contra otras.</p>
<div id="es">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Armá la mezcla de instrumentos para refinanciar (o probá una estrategia armada) y elegí el escenario base: REM o mercado.</span></div><div><i>→</i><span><b>Qué ves</b>Cuánto cuesta cada estrategia, cuánto más costaría si las cosas salen mal y cómo queda la deuda en 5 años.</span></div></div>
<div class="fila"><span>Escenario base:</span><button type="button" class="chip on" data-b="mercado">Mercado (lo que descuentan los bonos)</button><button type="button" class="chip" data-b="rem">REM (lo que esperan los economistas)</button></div>
<div class="fila" id="es-pre"></div>
<div class="ctr" id="es-mix"></div>
<p class="suma" id="es-suma"></p>
<div class="ctr"><label>Superávit primario <output id="es-pb-o"></output><input type="range" id="es-pb" min="-3" max="4" step=".1"><small>baja lo que hay que refinanciar</small></label>
<label>Crecimiento real <output id="es-g-o"></output><input type="range" id="es-g" min="-2" max="6" step=".1"><small>por año; 2,2% es el promedio 2004-2025</small></label></div>
<p class="ds-ref" id="es-macro"></p>
<div class="dos"><div><h3>Costo contra riesgo</h3><div class="fila"><span>Riesgo:</span><button type="button" class="chip on" data-eje="costo">De costo (si sale mal)</button><button type="button" class="chip" data-eje="refi">De refinanciamiento (cuánto vence pronto)</button></div><div class="graf" id="es-graf"></div><p class="mut">Más a la izquierda, más barata; más abajo, menos riesgosa. Lo ideal es abajo a la izquierda, pero en general hay que elegir: lo corto en pesos tiene poco riesgo de costo pero mucho de refinanciamiento; lo largo, al revés.
Hoy, alargar es caro: los bonos CER y en dólares que vencen después del cambio de gobierno de 2027 piden tasas reales de 9% a 13%, porque el mercado cobra el riesgo político (ver la página de bonos).</p></div>
<div><h3>Cada estrategia, en números</h3><div class="tabla"><table id="es-tabla"></table></div></div></div>
<p class="mut">Simulación mes a mes a 5 años, en términos reales. Parte de la deuda con privados y organismos instrumento por instrumento (sin la deuda dentro del Estado; incluye los títulos que tienen el FGS y el Banco Nación, que no se pueden separar con datos públicos).
Datos al {datos.get("periodo", "")}: lo que venció desde entonces se toma como renovado al comienzo con tu estrategia. Cada mes, lo que vence menos el superávit primario se refinancia con tu mezcla a las tasas de hoy de la curva para ese plazo
(tasa fija: LECAP y BONCAP; CER; dólar linked; dólares: bonos en dólares de ley local y, a 10 años, riesgo país + Treasury). Los organismos (FMI, BID, Banco Mundial) se renuevan solos a su tasa.
Costo: lo que crece en términos reales la deuda por intereses y por el movimiento del dólar, promedio por año en % del PIB. Riesgo: costo extra en el escenario de estrés. Escenario de mercado: inflación = tasa fija contra CER; devaluación = tasa fija contra dólar linked (a 1 y 2 años).
Simplificaciones: tasas de emisión fijas (las de hoy, salvo el estrés), sin efecto de lo que se emite sobre las tasas, cupones de pesos capitalizados.</p>
</div>
<script type="application/json" id="es-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    dd = json.loads((BASE / "datos" / "deuda_publica.json").read_text(encoding="utf-8"))
    import actualizar as A, riesgo_pais as RP, simulador as SIM, dolares as D
    d = A.cargar()
    rp = RP.calcular(d)
    sim = SIM.exportar(d, rp["serie"][-1][1], {}, (rp.get("spread") or {}).get("ust"), D.CAMBIO_GOBIERNO)
    e = exportar(sim, dd)
    from collections import Counter
    c = Counter()
    for t in e["tramos"]:
        c[t["t"]] += t["m"]
    print(len(e["tramos"]), "tramos", {k: round(v) for k, v in c.items()}, "multi", round(e["multi"]))
    print({k: v[:4] for k, v in e["curvas"].items()}, e["usd_ny"], e["rem"])
