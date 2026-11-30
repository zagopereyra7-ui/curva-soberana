"""Simulador de escenarios (sección de la página principal): el usuario arma escenarios con los supuestos que quiera
(dólar, inflación, tasa en pesos, riesgo país, probabilidad de default con recupero por ley y quita en pesos, etc.), cada uno con
probabilidad y motivo opcional. Lo que no define sale de lo que descuenta hoy el mercado. La página calcula cuánto rinde cada
instrumento en dólares MEP hasta el horizonte, por escenario y ponderado por probabilidad.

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


def exportar(d: dict, embi: float | None, k: dict | None = None) -> dict:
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
    mep = al30 / al30d if al30 and al30d else a3500 * 1.04
    # Lo que descuenta hoy el mercado: se usa para todo supuesto que el usuario no defina.
    import statistics as st
    from variables import num
    k = k or {}
    med = lambda xs, por=None: round(st.median(xs), 2) if xs else por
    tem = med([((1 + a["tir"] / 100) ** (30 / 365) - 1) * 100 for a in activos if a["tipo"] == "pesos" and a["id"][0] in "ST"], 2.0)
    infl = num(k.get("inf")) or num(k.get("inf_rem")) or 2.0
    d3 = num(k.get("dolar"))
    dev = round(((d3 / a3500) ** (1 / 3) - 1) * 100, 2) if d3 else 1.5
    neutro = {"infl": infl, "dev": dev, "tem": tem, "real": med([a["tir"] for a in activos if a["tipo"] == "cer"], 8.0),
              "dly": med([a["tir"] for a in activos if a["tipo"] == "dl"], 5.0), "brecha": round((mep / a3500 - 1) * 100, 1),
              "rp": embi or 900}
    return {"hoy": liq.isoformat(), "cierre": d["cierre"], "a3500": a3500, "mep": mep,
            "cer_hoy": cer_hoy, "embi": embi, "neutro": neutro, "activos": activos}


ESTILOS = """
#sim *,#sim *:before,#sim *:after{box-sizing:border-box}
#sim{--sim-g:var(--gana,#2f8a4e);--sim-r:var(--pierde,#c8321e)}
#sim .paso{display:flex;align-items:center;gap:10px;margin:22px 0 8px;font-weight:600;font-size:15px}
#sim .paso i{font-style:normal;display:inline-grid;place-items:center;width:24px;height:24px;border-radius:50%;background:var(--acento);color:#fff;font-size:13px}
#sim .fila-h{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
#sim .chip{font:inherit;font-size:13px;padding:6px 12px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#sim .chip:hover{background:var(--hover)}
#sim input,#sim select,#sim textarea{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 9px;min-width:0}
#sim input:focus,#sim select:focus,#sim textarea:focus{outline:2px solid var(--acento);outline-offset:-1px}
#sim .probbar{display:flex;height:10px;border-radius:5px;overflow:hidden;background:var(--line);margin:10px 0 4px}
#sim .probbar span{height:100%}
#sim .esc{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
#sim .ec{border:1px solid var(--line);border-radius:12px;padding:14px;background:var(--card);display:flex;flex-direction:column;gap:10px;min-width:0;border-top:4px solid var(--c)}
#sim .ec-top{display:flex;gap:8px;align-items:center}
#sim .ec-top input{flex:1;font-weight:600;font-size:15px;border-color:transparent;padding-left:4px}
#sim .ec-top input:hover{border-color:var(--line)}
#sim .x{border:0;background:none;color:var(--mut);font-size:18px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:6px}
#sim .x:hover{background:var(--hover);color:var(--fg)}
#sim .prob{display:grid;grid-template-columns:1fr 92px;gap:10px;align-items:center}
#sim .prob input[type=range]{padding:0;border:0;accent-color:var(--c)}
#sim .uni{display:flex;align-items:center;gap:5px;min-width:0}
#sim .uni input{flex:1;width:100%;text-align:right;font-variant-numeric:tabular-nums}
#sim .uni em{font-style:normal;color:var(--mut);font-size:11.5px;white-space:nowrap;min-width:30px}
#sim .uni.pre em{order:-1;min-width:0}
#sim textarea{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 9px;min-width:0}
#sim input:focus,#sim select:focus,#sim textarea:focus{outline:2px solid var(--acento);outline-offset:-1px}
#sim .probbar{display:flex;height:10px;border-radius:5px;overflow:hidden;background:var(--line);margin:10px 0 4px}
#sim .probbar span{height:100%}
#sim .esc{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
#sim .ec{border:1px solid var(--line);border-radius:12px;padding:14px;background:var(--card);display:flex;flex-direction:column;gap:10px;min-width:0;border-top:4px solid var(--c)}
#sim .ec-top{display:flex;gap:8px;align-items:center}
#sim .ec-top input{flex:1;font-weight:600;font-size:15px;border-color:transparent;padding-left:4px}
#sim .ec-top input:hover{border-color:var(--line)}
#sim .x{border:0;background:none;color:var(--mut);font-size:18px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:6px}
#sim .x:hover{background:var(--hover);color:var(--fg)}
#sim .prob{display:grid;grid-template-columns:1fr 92px;gap:10px;align-items:center}
#sim .prob input[type=range]{padding:0;border:0;accent-color:var(--c)}
#sim .uni{position:relative;display:block}
#sim .uni input{width:100%;padding-right:40px;text-align:right;font-variant-numeric:tabular-nums}
#sim .uni em{position:absolute;right:9px;top:50%;transform:translateY(-50%);font-style:normal;color:var(--mut);font-size:11.5px;pointer-events:none}
#sim .uni.pre input{padding-left:22px;padding-right:9px}
#sim .uni.pre em{left:9px;right:auto}
#sim textarea{resize:vertical;min-height:38px;font-size:13.5px}
#sim .sup{display:grid;grid-template-columns:minmax(0,1fr) 132px 26px;gap:8px;align-items:center;font-size:13.5px}
#sim .sup small{display:block;color:var(--mut);font-size:11.5px}
#sim .sub{margin-left:8px;padding-left:10px;border-left:2px solid var(--line);display:flex;flex-direction:column;gap:6px}
#sim .add{border-style:dashed;color:var(--mut)}
#sim .nuevo{border:1.5px dashed var(--line);border-radius:12px;background:none;color:var(--mut);font:inherit;cursor:pointer;min-height:120px}
#sim .nuevo:hover{color:var(--fg);border-color:var(--mut)}
#sim .mercado{font-size:12.5px;color:var(--mut);margin:10px 0 0;line-height:1.6}
#sim .mercado b{color:var(--fg);font-weight:600}
#sim .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
#sim .rc{border:1px solid var(--line);border-radius:12px;padding:14px;background:var(--card);min-width:0}
#sim .rc.mejor{border-color:var(--sim-g);box-shadow:0 0 0 1px var(--sim-g) inset}
#sim .rc select{width:100%}
#sim .rc .big{font-size:28px;font-weight:700;margin:12px 0 0;font-variant-numeric:tabular-nums}
#sim .rc .s{color:var(--mut);font-size:12.5px}
#sim .barras{margin-top:12px;display:flex;flex-direction:column;gap:6px;font-size:12.5px}
#sim .barras div{display:grid;grid-template-columns:minmax(60px,.9fr) 1.6fr 58px;gap:8px;align-items:center}
#sim .barras b{font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#sim .pista{height:8px;background:var(--line);border-radius:4px;position:relative}
#sim .pista:after{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:var(--mut);opacity:.5}
#sim .pista i{position:absolute;top:0;bottom:0;border-radius:4px}
#sim .barras span{text-align:right;font-variant-numeric:tabular-nums}
#sim .ver{border-left:4px solid var(--sim-g);padding:12px 14px;background:var(--hover);border-radius:8px;margin:12px 0;font-size:15px;line-height:1.5}
#sim .ver:empty{display:none}
#sim .pos{color:var(--sim-g)}#sim .neg{color:var(--sim-r)}
#sim .aviso-p{color:#8a5a00;font-size:12.5px;min-height:1em}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('sim-datos').textContent), N=M.neutro;
const A=M.activos.concat([{id:'_mep',nombre:'Dólar MEP quieto',tipo:'cash_usd',grupo:'Referencia'},{id:'_pesos',nombre:'Pesos a caución',tipo:'cash_pesos',grupo:'Referencia'}]);
const byId=Object.fromEntries(A.map(a=>[a.id,a]));
const DIA=864e5, fd=s=>new Date(s+'T12:00:00'), T0=fd(M.hoy), a0=M.a3500;
const COL=['#1f5fa8','#2f8a4e','#b45309','#7b3fa0','#0e8fa3'];
const nf=(v,dd=1)=>(+v).toLocaleString('es-AR',{maximumFractionDigits:dd});
const fmtP=v=>(v>=0?'+':'−')+nf(Math.abs(v)*100)+'%';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fF=s=>s.split('-').reverse().join('/');
const meses=H=>(H-T0)/DIA/30.4375;
const VARS=[
 ['a3500','Dólar oficial (A3500)','','$',H=>Math.round(a0*Math.pow(1+N.dev/100,meses(H)))],
 ['mep','Dólar MEP','','$',H=>Math.round(a0*Math.pow(1+N.dev/100,meses(H))*(1+N.brecha/100))],
 ['infl','Inflación','% mes','',()=>N.infl],
 ['tem','Tasa en pesos (TEM)','% mes','',()=>N.tem],
 ['rp','Riesgo país','pb','',()=>Math.round(N.rp)],
 ['real','Tasa real de los CER','% año','',()=>N.real],
 ['dly','TIR de los dollar linked','% año','',()=>N.dly],
 ['pd','Probabilidad de default','%','',()=>30]];
const VN=Object.fromEntries(VARS.map(v=>[v[0],v]));
const SUBDEF=[['recNY','Recupero ley NY','% capital',50],['recAR','Recupero ley arg.','% capital',40],['quita','Quita en pesos','%',0]];
const EJ={
 dolar:()=>[{nombre:'Dólar tranquilo',prob:60,motivo:'',v:{a3500:Math.round(a0*1.15)}},{nombre:'Salto del dólar',prob:40,motivo:'',v:{a3500:Math.round(a0*1.6)}}],
 elec:()=>[{nombre:'Gana el oficialismo',prob:55,motivo:'Continúa el programa y baja el riesgo país.',v:{rp:550,a3500:Math.round(a0*1.18),infl:1.6}},
           {nombre:'Gana la oposición',prob:45,motivo:'Transición con dudas sobre la deuda.',v:{rp:1300,a3500:Math.round(a0*1.7),infl:3,pd:25,recNY:50,recAR:40,quita:0}}],
 vacio:()=>[{nombre:'Escenario 1',prob:100,motivo:'',v:{}}]};
const lecap=A.filter(a=>a.tipo==='pesos'&&/^[ST]\d/.test(a.id)).sort((x,y)=>x.vto<y.vto?1:-1)[0];
let st={h:'2027-12-31',esc:EJ.dolar(),sel:[byId.GD30?'GD30':A[0].id,byId.AL30?'AL30':A[1].id,(lecap||A[2]).id]};
try{const g=JSON.parse(localStorage.getItem('sim-v2')||'null');if(g&&Array.isArray(g.esc)&&g.esc.length)st={...st,...g,sel:(g.sel||st.sel).map((s,i)=>byId[s]?s:st.sel[i])}}catch(e){}
const guardar=()=>{try{localStorage.setItem('sim-v2',JSON.stringify(st))}catch(e){}};

function params(e,H){const v=e.v,m=meses(H);
  const a3=v.a3500??(v.mep!=null?v.mep/(1+N.brecha/100):a0*Math.pow(1+N.dev/100,m));
  return {a3500:a3,mepH:v.mep??a3*(1+N.brecha/100),infl:v.infl??N.infl,tem:v.tem??N.tem,real:v.real??N.real,dly:v.dly??N.dly,rp:v.rp??N.rp,
    pd:Math.min(100,Math.max(0,v.pd??0))/100,recNY:v.recNY??50,recAR:v.recAR??40,quita:v.quita??0}}
function ret(a,p,H,def){const dias=(H-T0)/DIA,mes=x=>x/30.4375,tem=p.tem/100;
  if(a.tipo==='cash_usd')return 0;
  if(a.tipo==='cash_pesos')return Math.pow(1+tem,mes(dias))*M.mep/p.mepH-1;
  let v=0;
  if(a.tipo==='usd'){const y=a.tir_mep/100+(p.rp-(M.embi||p.rp))/1e4;let res=0;
    for(const [f,i,am] of a.flujos){const t=fd(f);if(t<=H)v+=i+am;else if(def)res+=am;else v+=(i+am)/Math.pow(1+y,(t-H)/DIA/365)}
    if(def)v+=res*(a.ley==='NY'?p.recNY:p.recAR)/100;return v/a.precio-1}
  const q=def?1-p.quita/100:1;
  for(const [f,m] of a.flujos){const t=fd(f),dt=(t-T0)/DIA;let nom;
    if(a.tipo==='pesos')nom=m;else if(a.tipo==='cer')nom=m*M.cer_hoy*Math.pow(1+p.infl/100,mes(Math.min(dt,dias)))/a.cer_base;
    else nom=m*a0*Math.pow(p.a3500/a0,Math.min(dt,dias)/dias);
    if(t<=H)v+=nom*Math.pow(1+tem,mes((H-t)/DIA));
    else{const yrs=(t-H)/DIA/365;v+=nom*q/(a.tipo==='pesos'?Math.pow(1+tem,mes((t-H)/DIA)):Math.pow(1+(a.tipo==='cer'?p.real:p.dly)/100,yrs))}}
  return v/a.precio*M.mep/p.mepH-1}
function retEsc(a,e,H){const p=params(e,H),r0=ret(a,p,H,false);return p.pd>0?(1-p.pd)*r0+p.pd*ret(a,p,H,true):r0}
function calcular(){const H=fd(st.h);if(H<=T0)return[];const tot=st.esc.reduce((s,e)=>s+(+e.prob||0),0)||1,an=(H-T0)/DIA/365;
  return A.map(a=>{const rs=st.esc.map(e=>retEsc(a,e,H));if(rs.some(x=>!isFinite(x)))return null;
    const esp=rs.reduce((s,x,i)=>s+x*(+st.esc[i].prob||0)/tot,0);return {a,rs,esp,anual:Math.pow(1+esp,1/an)-1,peor:Math.min(...rs)}}).filter(Boolean)}

function inp(val,uni,pre,extra){return `<span class="uni ${pre?'pre':''}"><input type="number" step="any" inputmode="decimal" ${extra} value="${val}">${(pre||uni)?`<em>${pre||uni}</em>`:''}</span>`}
function barraProb(){const tot=st.esc.reduce((s,x)=>s+(+x.prob||0),0);
  document.getElementById('sim-pb').innerHTML=st.esc.map((x,k)=>`<span style="width:${tot?(+x.prob||0)/tot*100:0}%;background:${COL[k%5]}" title="${esc(x.nombre)}: ${nf(+x.prob||0)}%"></span>`).join('');
  document.getElementById('sim-pw').textContent=Math.abs(tot-100)>0.01?`Las probabilidades suman ${nf(tot)}%: se reescalan a 100%.`:''}
function escenarios(){const H=fd(st.h);barraProb();
  document.getElementById('sim-esc').innerHTML=st.esc.map((e,j)=>{
    const usados=Object.keys(e.v).filter(k=>VN[k]);
    const filas=usados.map(k=>{const [id,n,u,pre]=VN[k];
      let h=`<div class="sup"><span>${n}</span>${inp(e.v[k],u,pre,`data-j="${j}" data-v="${k}" aria-label="${n}"`)}<button type="button" class="x" data-j="${j}" data-del="${k}" aria-label="Quitar ${n}">×</button></div>`;
      if(k==='pd')h+=`<div class="sub"><small class="mut">Si hay default:</small>`+SUBDEF.map(([sid,sn,su,sd])=>`<div class="sup"><span>${sn}</span>${inp(e.v[sid]??sd,su,'',`data-j="${j}" data-v="${sid}" aria-label="${sn}"`)}<span></span></div>`).join('')+'</div>';
      return h}).join('');
    const libres=VARS.filter(v=>!usados.includes(v[0]));
    return `<div class="ec" style="--c:${COL[j%5]}">
      <div class="ec-top"><input type="text" value="${esc(e.nombre)}" data-j="${j}" data-f="nombre" aria-label="Nombre del escenario">${st.esc.length>1?`<button type="button" class="x" data-quitar="${j}" aria-label="Quitar escenario">×</button>`:''}</div>
      <div class="prob"><input type="range" min="0" max="100" step="1" value="${+e.prob||0}" data-j="${j}" data-f="prob" aria-label="Probabilidad">${inp(e.prob,'%','',`data-j="${j}" data-f="prob" min="0" max="100" aria-label="Probabilidad"`)}</div>
      <textarea rows="1" placeholder="Motivo (opcional)" data-j="${j}" data-f="motivo" aria-label="Motivo">${esc(e.motivo)}</textarea>
      ${filas}
      ${libres.length?`<select class="add" data-j="${j}" data-add="1" aria-label="Agregar supuesto"><option value="">+ Agregar supuesto…</option>${libres.map(v=>`<option value="${v[0]}">${v[1]}</option>`).join('')}</select>`:''}
    </div>`}).join('')+(st.esc.length<5?'<button type="button" class="nuevo" id="sim-nuevo">+ Agregar escenario</button>':'');
  document.getElementById('sim-merc').innerHTML='Lo que no definas sale de lo que descuenta hoy el mercado: '+[
    ['A3500 al '+fF(st.h),'$ '+nf(VN.a3500[4](H),0)],['MEP','$ '+nf(VN.mep[4](H),0)],['inflación',nf(N.infl,2)+'% mes'],['TEM pesos',nf(N.tem,2)+'%'],
    ['riesgo país',nf(N.rp,0)+' pb'],['real CER',nf(N.real,1)+'%'],['TIR DL',nf(N.dly,1)+'%']].map(([k,v])=>`${k} <b>${v}</b>`).join(' · ')+'. Sin default, salvo que lo agregues.'}
function selector(i){return `<select data-sel="${i}" aria-label="Instrumento ${i+1}">`+[...new Set(A.map(a=>a.grupo))].map(g=>`<optgroup label="${esc(g)}">`+A.filter(a=>a.grupo===g).map(a=>`<option value="${a.id}" ${a.id===st.sel[i]?'selected':''}>${esc(a.nombre)}${a.vto?' · '+fF(a.vto):''}</option>`).join('')+'</optgroup>').join('')+'</select>'}
function resultados(){const R=calcular(),por=Object.fromEntries(R.map(x=>[x.a.id,x]));
  const el=st.sel.map(s=>por[s]).filter(Boolean),ext=Math.max(.05,...el.flatMap(x=>x.rs.map(Math.abs)));
  const mejor=el.reduce((b,x)=>!b||x.esp>b.esp?x:b,null);
  document.getElementById('sim-cards').innerHTML=st.sel.map((s,i)=>{const x=por[s];
    if(!x)return `<div class="rc">${selector(i)}<p class="s">Sin datos para este horizonte.</p></div>`;
    return `<div class="rc ${x===mejor&&el.length>1?'mejor':''}">${selector(i)}<div class="big ${x.esp>=0?'pos':'neg'}">${fmtP(x.esp)}</div>
    <div class="s">esperado en dólares MEP · ${fmtP(x.anual)} anual</div>
    <div class="barras">${x.rs.map((v,j)=>`<div><b title="${esc(st.esc[j].nombre)}">${esc(st.esc[j].nombre)}</b><span class="pista"><i style="left:${v<0?50-Math.abs(v)/ext*50:50}%;width:${Math.abs(v)/ext*50}%;background:${v<0?'var(--sim-r)':'var(--sim-g)'}"></i></span><span class="${v>=0?'pos':'neg'}">${fmtP(v)}</span></div>`).join('')}</div></div>`}).join('');
  const v=document.getElementById('sim-ver');
  if(mejor&&el.length>1){const resto=el.filter(x=>x!==mejor).sort((a,b)=>b.esp-a.esp);
    v.innerHTML=`Con tus supuestos conviene <b>${esc(mejor.a.nombre)}</b>: ${fmtP(mejor.esp)} esperado en dólares MEP al ${fF(st.h)}, contra ${resto.map(x=>`${fmtP(x.esp)} de ${esc(x.a.nombre)}`).join(' y ')}. `+
      `En su peor escenario ${mejor.peor<0?'pierde':'gana'} ${nf(Math.abs(mejor.peor)*100)}%.`}else v.innerHTML='';
  const orden=[...R].sort((x,y)=>y.esp-x.esp);
  document.getElementById('sim-rank').innerHTML='<tr><th>Instrumento</th><th>Tipo</th><th class="n">Esperado</th><th class="n">Anual</th>'+st.esc.map(e=>`<th class="n">${esc(e.nombre)}</th>`).join('')+'</tr>'+
    orden.map(x=>`<tr><td><b>${esc(x.a.nombre)}</b></td><td>${esc(x.a.grupo)}</td><td class="n ${x.esp>=0?'pos':'neg'}"><b>${fmtP(x.esp)}</b></td><td class="n">${fmtP(x.anual)}</td>`+x.rs.map(r=>`<td class="n ${r>=0?'pos':'neg'}">${fmtP(r)}</td>`).join('')+'</tr>').join('')}
function todo(){escenarios();resultados()}
const raiz=document.getElementById('sim');
raiz.addEventListener('input',ev=>{const t=ev.target,j=t.dataset.j;if(j==null||t.dataset.add)return;const e=st.esc[+j];
  if(t.dataset.f){e[t.dataset.f]=t.dataset.f==='prob'?Math.max(0,Math.min(100,+t.value||0)):t.value;
    if(t.dataset.f==='prob'){raiz.querySelectorAll(`[data-j="${j}"][data-f="prob"]`).forEach(o=>{if(o!==t)o.value=e.prob});barraProb()}}
  else if(t.dataset.v){if(t.value!=='')e.v[t.dataset.v]=+t.value}
  guardar();if(t.dataset.f!=='motivo')resultados()});
raiz.addEventListener('change',ev=>{const t=ev.target;
  if(t.dataset.add&&t.value){const e=st.esc[+t.dataset.j],k=t.value;e.v[k]=+(+VN[k][4](fd(st.h))).toFixed(2);if(k==='pd')SUBDEF.forEach(([s,,,d])=>{if(e.v[s]==null)e.v[s]=d});guardar();todo()}
  else if(t.dataset.sel!=null){st.sel[+t.dataset.sel]=t.value;guardar();resultados()}});
raiz.addEventListener('click',ev=>{const b=ev.target.closest('button');if(!b)return;
  if(b.dataset.quitar!=null)st.esc.splice(+b.dataset.quitar,1);
  else if(b.dataset.del!=null){const e=st.esc[+b.dataset.j];delete e.v[b.dataset.del];if(b.dataset.del==='pd')SUBDEF.forEach(([s])=>delete e.v[s])}
  else if(b.id==='sim-nuevo')st.esc.push({nombre:'Escenario '+(st.esc.length+1),prob:0,motivo:'',v:{}});
  else if(b.dataset.ej)st.esc=EJ[b.dataset.ej]();
  else return;guardar();todo()});
const hIn=document.getElementById('sim-h');hIn.value=st.h;hIn.min=M.hoy;hIn.addEventListener('change',()=>{if(hIn.value>M.hoy){st.h=hIn.value;guardar();todo()}});
todo();
})()</script>"""


def seccion(datos: dict) -> str:
    mep = f'{datos["mep"]:,.2f}'.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"""<h2 id="simulador">Simulador: ¿qué conviene con tus supuestos?</h2>
<div id="sim">
<p class="lead">Armá tus escenarios con lo que te importe (puede ser solo un precio del dólar, o dos), dales probabilidad y, si querés, un motivo.
Lo que no definas sale de lo que hoy descuenta el mercado. El resultado es el retorno en dólares MEP de cada instrumento comprado hoy.</p>
<div class="paso"><i>1</i>Horizonte y punto de partida</div>
<div class="fila-h"><label>Hasta el <input type="date" id="sim-h"></label>
<span class="mut">Empezar con:</span><button type="button" class="chip" data-ej="dolar">Dos precios del dólar</button>
<button type="button" class="chip" data-ej="elec">Elecciones 2027 con riesgo de default</button><button type="button" class="chip" data-ej="vacio">En blanco</button></div>
<div class="paso"><i>2</i>Tus escenarios</div>
<div class="probbar" id="sim-pb" aria-hidden="true"></div><div class="aviso-p" id="sim-pw"></div>
<div class="esc" id="sim-esc"></div>
<p class="mercado" id="sim-merc"></p>
<div class="paso"><i>3</i>Compará hasta tres instrumentos</div>
<div class="cards" id="sim-cards"></div>
<div class="ver" id="sim-ver"></div>
<details class="detalle"><summary>Ranking de todos los instrumentos con estos supuestos</summary>
<div class="tabla"><table id="sim-rank"></table></div></details>
<details class="detalle"><summary>Cómo se calcula y qué no contempla</summary>
<ul class="mut">
<li><b>Bonos en dólares</b>: cupones y amortizaciones hasta el horizonte (sin reinvertir); el resto se valúa a su TIR MEP de hoy más el cambio del
riesgo país (cada bono mantiene su distancia a la curva). Con probabilidad de default p: (1 − p) × resultado sin default + p × resultado con default,
donde el bono vale el recupero sobre su capital residual según su ley. Lo que vence antes del horizonte se cobra.</li>
<li><b>Tasa fija en pesos</b>: lo cobrado antes del horizonte se reinvierte a la TEM; lo posterior se descuenta a esa TEM. <b>CER</b>: el coeficiente crece con la
inflación supuesta y lo posterior se descuenta a la tasa real. <b>Dollar linked</b>: A3500 interpolado hasta el horizonte. La quita en pesos aplica a los flujos posteriores, solo en default.</li>
<li>Pesos a dólares con el MEP de hoy ($ {mep}) y el del horizonte (si no lo definís: A3500 × brecha de hoy). Valores de mercado: dólar con la devaluación
mensual implícita a 3 meses, inflación breakeven a 3 meses, medianas de TEM, tasa real CER y TIR DL de hoy, EMBI de hoy.</li>
<li>No contempla comisiones, impuestos, liquidez para vender, cambios de pendiente de la curva, rezago del CER, TAMAR ni duales.</li>
</ul></details>
</div>
<script type="application/json" id="sim-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""
