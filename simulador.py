"""Simulador de escenarios: el usuario pone supuestos (quién gana y con qué probabilidad; con cada escenario inflación,
dólar, brecha, tasa en pesos, riesgo país y, si hay default, el recupero por ley y la quita en pesos) y la página calcula
cuánto rinde cada instrumento en dólares MEP hasta el horizonte, por escenario y ponderado por probabilidad.

Lo que pone Python (cada rueda): precio de hoy y flujos de cada bono (los mismos de la página principal) y los datos de
mercado (A3500, MEP, CER, EMBI). Todo el cálculo de escenarios corre en el navegador (JS), así el usuario cambia
supuestos y ve el resultado al instante.

Modelo (hold hasta el horizonte H, todo se vende o valúa en H):
- Bonos en dólares: cobra cupones y amortizaciones hasta H; en H vale sus flujos restantes descontados a
  TIR MEP de hoy + (riesgo país en H − riesgo país hoy). Con default en H: recupero (% del capital residual) según ley.
- Tasa fija en pesos: flujos hasta H reinvertidos a la TEM del escenario; los posteriores, descontados a esa TEM.
- CER: CER futuro = CER hoy × (1 + inflación mensual)^meses; lo posterior a H, descontado a la tasa real del escenario.
- Dollar linked: A3500 interpolado geométricamente hasta el valor de H; lo posterior, descontado a la TIR DL del escenario.
- Pesos (caución renovada) y dólar MEP quieto como referencia.
- Los pesos se pasan a dólares con MEP hoy y MEP en H = A3500 en H × (1 + brecha).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import calculos as c

BASE = Path(__file__).parent


def exportar(d: dict, embi: float | None) -> dict:
    precios, liq = d["precios"], d["liq"]
    fam = json.loads((BASE / "bonos.json").read_text(encoding="utf-8"))["familias"]
    por_tk = {tk: (f, ley) for f in fam.values() for tk, ley in f["bonos"].items()}
    tit = d.get("tit") or {}
    activos, cer_hoy = [], None
    for f in d["filas"]:
        tk, cal = f["ticker"], f.get("calc", {})
        if f["curva"] == "dolares":
            p = (precios.get(tk + "D") or {}).get("c")
            if not p or f.get("tir_mep") is None:
                continue
            if tk in por_tk:
                fa, ley = por_tk[tk]
                fl = [[x.fecha_pago.isoformat(), round(x.interes, 6), round(x.amortizacion, 6)] for x in c.flujos(fa) if x.fecha_pago > liq]
                ley = "NY" if ley.endswith("York") else "AR"
            else:
                t = next((t for t in tit.values() if t["fecha_vencimiento"] == f["vto"] and t["tipo"] == "bono_dolares"), None)
                if not t:
                    continue
                am = {a["fecha"]: a["porcentaje"] for a in t["amortizacion"]}
                fl = []
                for fecha, monto in cal.get("flujos", []):
                    a = next((v for k, v in am.items() if abs((date.fromisoformat(k) - date.fromisoformat(fecha)).days) <= 4), 0.0)
                    fl.append([fecha, round(monto - a, 6), a])
                ley = "AR"
            activos.append({"id": tk, "nombre": tk, "tipo": "usd", "grupo": f["grupo"], "ley": ley, "precio": p,
                            "tir_mep": f["tir_mep"], "vto": f["vto"], "flujos": fl})
        elif f["curva"] == "pesos_fija" and cal.get("flujos"):
            activos.append({"id": tk, "nombre": tk, "tipo": "pesos", "grupo": "Tasa fija en pesos", "precio": f["precio"],
                            "vto": f["vto"], "flujos": cal["flujos"], "tir": f["tir"]})
        elif f["curva"] == "cer" and cal.get("flujos"):
            cer_hoy = cal.get("cer_hoy") or cer_hoy
            activos.append({"id": tk, "nombre": tk, "tipo": "cer", "grupo": "CER", "precio": f["precio"], "vto": f["vto"],
                            "flujos": cal["flujos"], "cer_base": cal["cer_base"], "tir": f["tir"]})
        elif f["curva"] == "dolar_linked" and cal.get("flujos"):
            activos.append({"id": tk, "nombre": tk, "tipo": "dl", "grupo": "Dollar linked", "precio": f["precio"], "vto": f["vto"],
                            "flujos": cal["flujos"], "tir": f["tir"]})
    activos.sort(key=lambda a: (a["tipo"], a["vto"]))
    al30, al30d = ((precios.get(t) or {}).get("c") for t in ("AL30", "AL30D"))
    a3500 = d["a3500"][max(d["a3500"])]
    return {"hoy": liq.isoformat(), "cierre": d["cierre"], "a3500": a3500, "mep": al30 / al30d if al30 and al30d else a3500 * 1.04,
            "cer_hoy": cer_hoy, "embi": embi, "activos": activos}


ESTILOS = """
.sim-grid{width:100%;border-collapse:collapse;font-size:14px}
.sim-grid th,.sim-grid td{font-size:14px;padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
.sim-grid th{font-weight:600;font-size:13px;color:var(--mut)}
.sim-grid td.lbl{min-width:190px;font-size:14px;font-weight:500;color:var(--fg)}
.sim-grid td.lbl small{display:block;color:var(--mut);font-size:12px}
.sim-grid input[type=number],.sim-grid input[type=text]{width:100%;min-width:84px;max-width:140px;font:inherit;padding:5px 7px;border:1px solid var(--line);border-radius:7px;background:var(--card);color:var(--fg)}
.sim-grid input[type=text]{font-weight:600}
.sim-grid tr.def td{background:rgba(200,50,30,.05)}
.sim-barra{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
.sim-barra select,.sim-barra input{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);max-width:100%}
.sim-btn{font:inherit;font-size:13px;padding:6px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);cursor:pointer}
.sim-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:12px 0}
.sim-card{border:1px solid var(--line);border-radius:12px;padding:14px;background:var(--card);min-width:0}
.sim-card.mejor{border-color:#2f8a4e;box-shadow:0 0 0 1px #2f8a4e inset}
.sim-card select{font:inherit;width:100%;padding:6px 8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
.sim-card .big{font-size:26px;font-weight:700;margin:10px 0 0}
.sim-card .sub{color:var(--mut);font-size:13px}
.sim-esc{margin-top:10px;font-size:13px}
.sim-esc div{display:grid;grid-template-columns:minmax(70px,1fr) 2fr 58px;gap:6px;align-items:center;margin:3px 0}
.sim-esc .pista{height:10px;background:var(--line);border-radius:5px;position:relative;overflow:hidden}
.sim-esc .pista i{position:absolute;top:0;bottom:0;border-radius:5px}
.sim-esc span:last-child{text-align:right;font-variant-numeric:tabular-nums}
.sim-veredicto{border-left:4px solid #1f5fa8;padding:10px 14px;background:var(--card);border-radius:8px;margin:12px 0;font-size:15px}
.sim-aviso{color:#8a5a00;font-size:13px}
.pos{color:#2f7a45}.neg{color:#c8321e}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('sim-datos').textContent);
const A=M.activos.concat([{id:'_mep',nombre:'Dólar MEP quieto',tipo:'cash_usd',grupo:'Referencia'},{id:'_pesos',nombre:'Pesos a tasa (caución renovada)',tipo:'cash_pesos',grupo:'Referencia'}]);
const byId=Object.fromEntries(A.map(a=>[a.id,a]));
const DIA=864e5, d=s=>new Date(s+'T12:00:00'), T0=d(M.hoy);
const fmtP=v=>(v>=0?'+':'')+(v*100).toLocaleString('es-AR',{maximumFractionDigits:1})+'%';
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const a0=M.a3500, r=x=>Math.round(x);
const FILAS=[
 ['nombre','Escenario','','text'],
 ['prob','Probabilidad','%','number'],
 ['infl','Inflación mensual promedio','% por mes, de hoy al horizonte','number'],
 ['a3500','Dólar oficial A3500 en el horizonte','$','number'],
 ['brecha','Brecha MEP vs oficial en el horizonte','%','number'],
 ['tem','Tasa en pesos (TEM)','% mensual: reinversión y descuento de tasa fija','number'],
 ['real','Tasa real CER en el horizonte','% anual sobre CER','number'],
 ['dly','TIR dollar linked en el horizonte','% anual','number'],
 ['rp','Riesgo país en el horizonte','pb (hoy '+(M.embi?r(M.embi):'–')+')','number'],
 ['def','¿Default en el horizonte?','bonos en dólares (se cobra todo lo anterior)','checkbox'],
 ['recNY','Recupero ley Nueva York','% del capital residual','number'],
 ['recAR','Recupero ley argentina','% del capital residual','number'],
 ['quita','Quita sobre deuda en pesos','% de los flujos posteriores al horizonte','number']];
const BASE_ESC=[
 {nombre:'Continuidad',prob:50,infl:1.6,a3500:r(a0*1.18),brecha:3,tem:1.9,real:6,dly:6,rp:550,def:false,recNY:50,recAR:40,quita:0},
 {nombre:'Cambio de gobierno ordenado',prob:35,infl:2.5,a3500:r(a0*1.45),brecha:10,tem:3,real:9,dly:10,rp:950,def:false,recNY:50,recAR:40,quita:0},
 {nombre:'Ruptura con default',prob:15,infl:6,a3500:r(a0*2.6),brecha:40,tem:6,real:15,dly:20,rp:2500,def:true,recNY:45,recAR:35,quita:30}];
const lecaps=A.filter(a=>a.tipo==='pesos'&&/^[ST]\d/.test(a.id)).sort((x,y)=>x.vto<y.vto?1:-1);
let st={h:'2027-12-31',esc:BASE_ESC.map(e=>({...e})),sel:[byId.GD30?'GD30':A[0].id,byId.AL30?'AL30':A[1].id,(lecaps[0]||A[2]).id]};
try{const g=JSON.parse(localStorage.getItem('sim-v1')||'null');if(g&&g.esc&&g.h)st={...st,...g,sel:(g.sel||st.sel).map((s,i)=>byId[s]?s:st.sel[i])}}catch(e){}
const guardar=()=>{try{localStorage.setItem('sim-v1',JSON.stringify(st))}catch(e){}};

function valorH(a,e,H){ // devuelve el retorno en dólares MEP de hoy a H
  const dias=(H-T0)/DIA; if(dias<=0)return null;
  const mes=x=>x/30.4375, tem=e.tem/100, mepH=e.a3500*(1+e.brecha/100), q=1-(e.quita||0)/100;
  const enPesos=pH=>pH/a.precio*M.mep/mepH-1;
  if(a.tipo==='cash_usd')return 0;
  if(a.tipo==='cash_pesos')return Math.pow(1+tem,mes(dias))*M.mep/mepH-1;
  let v=0;
  if(a.tipo==='usd'){
    const y=a.tir_mep/100+((e.rp-(M.embi||e.rp))/1e4);
    let resid=0;
    for(const [f,i,am] of a.flujos){const t=d(f);
      if(t<=H)v+=i+am; else if(e.def)resid+=am; else v+=(i+am)/Math.pow(1+y,(t-H)/DIA/365)}
    if(e.def)v+=resid*(a.ley==='NY'?e.recNY:e.recAR)/100;
    return v/a.precio-1}
  for(const [f,m] of a.flujos){const t=d(f),dt=(t-T0)/DIA;
    let nom;
    if(a.tipo==='pesos')nom=m;
    else if(a.tipo==='cer')nom=m*M.cer_hoy*Math.pow(1+e.infl/100,mes(Math.min(dt,dias)))/a.cer_base;
    else nom=m*a0*Math.pow(e.a3500/a0,Math.min(dt,dias)/dias);
    if(t<=H)v+=nom*Math.pow(1+tem,mes((H-t)/DIA));
    else{const yrs=(t-H)/DIA/365,mm=mes((t-H)/DIA);
      const dis=a.tipo==='pesos'?Math.pow(1+tem,mm):a.tipo==='cer'?Math.pow(1+e.real/100,yrs):Math.pow(1+e.dly/100,yrs);
      v+=nom*q/dis}}
  return enPesos(v)}

function calcular(){
  const H=d(st.h), tot=st.esc.reduce((s,e)=>s+(+e.prob||0),0)||1;
  return A.map(a=>{const rs=st.esc.map(e=>valorH(a,e,H));if(rs.some(x=>x==null||!isFinite(x)))return null;
    const esp=rs.reduce((s,x,i)=>s+x*(+st.esc[i].prob||0)/tot,0), anios=(H-T0)/DIA/365;
    return {a,rs,esp,anual:Math.pow(1+esp,1/anios)-1,peor:Math.min(...rs)}}).filter(Boolean)}

function tablaEsc(){
  const t=document.getElementById('sim-esc');
  let h='<tr><th></th>'+st.esc.map((_,j)=>`<th>${st.esc.length>1?`<button type="button" class="sim-btn" data-quitar="${j}" aria-label="Quitar escenario">✕</button>`:''}</th>`).join('')+'</tr>';
  for(const [k,n,u,tp] of FILAS){
    h+=`<tr class="${['recNY','recAR','quita'].includes(k)?'def':''}"><td class="lbl">${n}${u&&tp!=='text'?`<small>${u}</small>`:''}</td>`+st.esc.map((e,j)=>{
      if(tp==='checkbox')return `<td><input type="checkbox" data-j="${j}" data-k="${k}" ${e[k]?'checked':''}></td>`;
      const off=['recNY','recAR','quita'].includes(k)&&!e.def;
      return `<td><input type="${tp}" step="any" data-j="${j}" data-k="${k}" value="${esc(e[k])}" ${off?'disabled title="Solo con default"':''}></td>`}).join('')+'</tr>'}
  t.innerHTML=h;
  const tot=st.esc.reduce((s,e)=>s+(+e.prob||0),0);
  document.getElementById('sim-prob').textContent=Math.abs(tot-100)>0.01?`Las probabilidades suman ${tot.toLocaleString('es-AR')}%: se reescalan a 100%.`:'';
}
function selector(i){return `<select data-sel="${i}">`+[...new Set(A.map(a=>a.grupo))].map(g=>`<optgroup label="${esc(g)}">`+A.filter(a=>a.grupo===g).map(a=>`<option value="${a.id}" ${a.id===st.sel[i]?'selected':''}>${esc(a.nombre)}${a.vto?' · vence '+a.vto.slice(8,10)+'/'+a.vto.slice(5,7)+'/'+a.vto.slice(2,4):''}</option>`).join('')+'</optgroup>').join('')+'</select>'}
function render(){
  const R=calcular(), por=Object.fromEntries(R.map(x=>[x.a.id,x])), H=d(st.h);
  
  const elegidos=st.sel.map(s=>por[s]).filter(Boolean), ext=Math.max(0.05,...elegidos.flatMap(x=>x.rs.map(Math.abs))), mejor=elegidos.reduce((b,x)=>!b||x.esp>b.esp?x:b,null);
  document.getElementById('sim-cards').innerHTML=st.sel.map((s,i)=>{const x=por[s];
    if(!x)return `<div class="sim-card">${selector(i)}<p class="sim-aviso">Vence antes de hoy o sin datos para este horizonte.</p></div>`;
    return `<div class="sim-card ${x===mejor?'mejor':''}">${selector(i)}<div class="big ${x.esp>=0?'pos':'neg'}">${fmtP(x.esp)}</div>
    <div class="sub">esperado en dólares MEP al ${st.h.split('-').reverse().join('/')} · ${fmtP(x.anual)} anual</div>
    <div class="sim-esc">${x.rs.map((v,j)=>`<div><span>${esc(st.esc[j].nombre)}</span><span class="pista"><i style="left:${v<0?50-Math.abs(v)/ext*50:50}%;width:${Math.abs(v)/ext*50}%;background:${v<0?'#c8321e':'#2f8a4e'}"></i></span><span class="${v>=0?'pos':'neg'}">${fmtP(v)}</span></div>`).join('')}</div></div>`}).join('');
  if(mejor){const otros=elegidos.filter(x=>x!==mejor);
    const seg=otros.length?otros.reduce((b,x)=>x.esp>b.esp?x:b):null;
    document.getElementById('sim-ver').innerHTML=`Con estos supuestos conviene <b>${esc(mejor.a.nombre)}</b>: ${fmtP(mejor.esp)} esperado en dólares MEP hasta el horizonte`+
      (seg?`, contra ${fmtP(seg.esp)} de ${esc(seg.a.nombre)}`:'')+`. En el peor escenario ${mejor.peor<0?'pierde':'gana'} ${fmtP(Math.abs(mejor.peor)).replace('+','')}.`+
      (por._mep&&mejor.a.id!=='_mep'?` Dólar quieto: 0%.`:'')}
  document.querySelectorAll('#sim-cards select').forEach(s=>s.onchange=()=>{st.sel[+s.dataset.sel]=s.value;guardar();render()});
  const orden=R.filter(x=>!x.a.id.startsWith('_')||true).sort((x,y)=>y.esp-x.esp);
  document.getElementById('sim-rank').innerHTML='<tr><th>Instrumento</th><th>Tipo</th><th class="n">Esperado</th><th class="n">Anual</th>'+st.esc.map(e=>`<th class="n">${esc(e.nombre)}</th>`).join('')+'</tr>'+
    orden.map(x=>`<tr><td><b>${esc(x.a.nombre)}</b></td><td>${esc(x.a.grupo)}</td><td class="n ${x.esp>=0?'pos':'neg'}"><b>${fmtP(x.esp)}</b></td><td class="n">${fmtP(x.anual)}</td>`+x.rs.map(v=>`<td class="n ${v>=0?'pos':'neg'}">${fmtP(v)}</td>`).join('')+'</tr>').join('');
}
const raiz=document.getElementById('sim');
raiz.addEventListener('input',ev=>{const t=ev.target;if(t.dataset.k==null)return;const e=st.esc[+t.dataset.j];
  e[t.dataset.k]=t.type==='checkbox'?t.checked:t.type==='number'?(t.value===''?0:+t.value):t.value;
  if(t.type==='checkbox'){tablaEsc()}else if(t.dataset.k==='prob'){const tot=st.esc.reduce((s,e)=>s+(+e.prob||0),0);document.getElementById('sim-prob').textContent=Math.abs(tot-100)>0.01?`Las probabilidades suman ${tot.toLocaleString('es-AR')}%: se reescalan a 100%.`:''}
  guardar();render()});
raiz.addEventListener('click',ev=>{const b=ev.target.closest('button');if(!b)return;
  if(b.dataset.quitar!=null){st.esc.splice(+b.dataset.quitar,1)}
  else if(b.id==='sim-agregar'){if(st.esc.length<5)st.esc.push({...st.esc[st.esc.length-1],nombre:'Escenario '+(st.esc.length+1),prob:0})}
  else if(b.id==='sim-reset'){st={...st,h:'2027-12-31',esc:BASE_ESC.map(e=>({...e}))};document.getElementById('sim-h').value=st.h}
  else return; guardar();tablaEsc();render()});
const hIn=document.getElementById('sim-h');hIn.value=st.h;hIn.min=M.hoy;hIn.addEventListener('change',()=>{if(hIn.value>M.hoy){st.h=hIn.value;guardar();render()}});
tablaEsc();render();
})()</script>"""


def seccion(datos: dict) -> str:
    return f"""<h2 id="sim-esc-t">Escenarios</h2>
<div id="sim">
<p class="lead">Poné tus supuestos por escenario (por ejemplo, quién gana en 2027 y qué pasa con cada resultado) y su probabilidad. Los valores
iniciales son <b>ejemplos</b>, no una proyección: cambialos. Se guardan en este navegador.</p>
<div class="sim-barra"><label>Horizonte <input type="date" id="sim-h"></label>
<button type="button" class="sim-btn" id="sim-agregar">+ Agregar escenario</button><button type="button" class="sim-btn" id="sim-reset">Volver a los ejemplos</button></div>
<div class="tabla"><table class="sim-grid" id="sim-esc"></table></div>
<p class="sim-aviso" id="sim-prob"></p>
<h3>¿Cuál conviene?</h3>
<p class="mut">Elegí tres instrumentos. Retorno total en <b>dólares MEP</b> de hoy al horizonte (comprando hoy al precio de mercado y valuando todo en
el horizonte), por escenario y ponderado por probabilidad. Verde: el mejor esperado de los tres.</p>
<div class="sim-cards" id="sim-cards"></div>
<div class="sim-veredicto" id="sim-ver"></div>
<details class="detalle"><summary>Ranking de todos los instrumentos con estos supuestos</summary>
<div class="tabla"><table id="sim-rank"></table></div></details>
<details class="detalle"><summary>Cómo se calcula y qué no contempla</summary>
<ul class="mut">
<li><b>Bonos en dólares</b>: se cobran cupones y amortizaciones hasta el horizonte (en dólares, sin reinvertir). En el horizonte el bono vale sus
flujos restantes descontados a su TIR MEP de hoy más el cambio del riesgo país (desplazamiento paralelo: cada bono mantiene su distancia de hoy a la curva).
Con default, vale el recupero sobre el capital residual según su ley; lo que vence antes del horizonte se cobra.</li>
<li><b>Tasa fija en pesos</b>: lo que se cobra antes del horizonte se reinvierte a la TEM del escenario; lo posterior se descuenta a esa TEM.</li>
<li><b>CER</b>: el coeficiente crece con la inflación supuesta; lo posterior al horizonte se descuenta a la tasa real del escenario. <b>Dollar linked</b>:
A3500 interpolado hasta su valor en el horizonte; lo posterior se descuenta a la TIR DL del escenario. La quita en pesos se aplica a los flujos posteriores al horizonte.</li>
<li>Pesos a dólares: MEP hoy ({f'{datos["mep"]:,.2f}'.replace(",", "X").replace(".", ",").replace("X", ".")}) y MEP en el horizonte = A3500 × (1 + brecha).</li>
<li>No contempla: comisiones, impuestos, liquidez para vender, cambios de pendiente de la curva, rezago del CER, default antes del horizonte
(AO27 y similares cobran completo si vencen antes), TAMAR ni duales.</li>
</ul></details>
</div>
<script type="application/json" id="sim-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""
