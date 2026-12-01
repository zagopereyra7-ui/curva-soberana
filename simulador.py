"""Simulador "¿gano o pierdo si lo tengo hasta que vence?" (sección de la página principal): un bono, escenarios de tipo
"paga" o "default" (con condiciones de canje por ley, o reperfilamiento en pesos), cada uno con probabilidad, motivo opcional y
los supuestos que el usuario quiera (dólar, inflación, tasa). Lo que no define sale de lo que descuenta hoy el mercado. La página calcula cuánto rinde cada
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


def exportar(d: dict, embi: float | None, k: dict | None = None, ust: list | None = None, cambio: date | None = None) -> dict:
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
            "cer_hoy": cer_hoy, "embi": embi, "neutro": neutro, "activos": activos, "ust": ust or [],
            "cambio": (cambio or date(2027, 12, 10)).isoformat()}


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
#sim .sup{display:grid;grid-template-columns:minmax(0,1fr) 134px 22px;gap:8px;align-items:center;font-size:13.5px}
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
#sim .ficha{display:flex;flex-wrap:wrap;gap:10px 26px;margin:12px 0 0;padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:var(--hover)}
#sim .ficha small{display:block;color:var(--mut);font-size:11.5px}
#sim .ficha b{font-size:14.5px;font-weight:600}
#sim #sim-bono{font-weight:600;max-width:100%}
#sim .toggle{margin:0}
#sim .res{display:flex;flex-direction:column;gap:8px}
#sim .rf{display:grid;grid-template-columns:minmax(120px,1.1fr) 1.3fr minmax(170px,1.4fr);gap:14px;align-items:center;padding:12px 14px;border:1px solid var(--line);border-left:4px solid var(--c);border-radius:10px;background:var(--card)}
#sim .rf small{display:block;color:var(--mut);font-size:12px;font-weight:400}
#sim .rf-v b{font-size:17px}
@media (max-width:640px){#sim .rf{grid-template-columns:1fr}#sim .rf .pista{order:3}}
#sim .ver p{margin:0 0 6px}#sim .ver p:last-child{margin:0}
#sim .resumen{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:12px 0 0}
#sim .tt{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}
#sim .tt small{display:block;color:var(--mut);font-size:12px}
#sim .tt b{display:block;font-size:22px;margin:4px 0 2px;font-variant-numeric:tabular-nums}
#sim .tt span{font-size:13px;color:var(--mut)}
#sim .tt.pos b{color:var(--sim-g)}#sim .tt.neg b{color:var(--sim-r)}
#sim .tt.prom{border-width:2px;border-color:var(--acento)}
#sim .rf-v small b{font-size:inherit}
#sim .seg{display:inline-flex;border:1px solid var(--line);border-radius:9px;padding:2px;background:var(--hover);align-self:flex-start}
#sim .seg button{font:inherit;font-size:13px;border:0;background:none;color:var(--mut);padding:5px 14px;border-radius:7px;cursor:pointer}
#sim .seg button.on{background:var(--card);color:var(--fg);font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}
#sim .ec.esdef .seg button.on{color:var(--sim-r)}
#sim .ec.esdef{background:linear-gradient(var(--card),var(--card)) padding-box}
#sim .sub small{font-size:12px;line-height:1.45}
#sim details.cond{margin:2px 0 0}#sim details.cond summary{cursor:pointer;font-size:12.5px;color:var(--acento);padding:4px 0}
#sim details.cond[open] summary{margin-bottom:6px}#sim details.cond .sup{margin:4px 0}
#sim .aviso-p{color:#8a5a00;font-size:12.5px;min-height:1em}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('sim-datos').textContent), N=M.neutro;
const A=M.activos, byId=Object.fromEntries(A.map(a=>[a.id,a]));
const DIA=864e5, fd=s=>new Date(s+'T12:00:00'), T0=fd(M.hoy), a0=M.a3500, CAMBIO=fd(M.cambio);
const COL=['#1f5fa8','#2f8a4e','#b45309','#7b3fa0','#0e8fa3'];
const nf=(v,dd=1)=>(+v).toLocaleString('es-AR',{maximumFractionDigits:dd});
const pc=v=>(v>=0?'+':'−')+nf(Math.abs(v)*100)+'%';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fF=s=>s.split('-').reverse().join('/'), iso=t=>new Date(t.getTime()-t.getTimezoneOffset()*6e4).toISOString().slice(0,10);
const TIPO={usd:'Bono en dólares',pesos:'Tasa fija en pesos',cer:'Ajusta por inflación (CER)',dl:'Dollar linked'};
const LEY={NY:'ley Nueva York',AR:'ley argentina'};
const venc=a=>fd(a.flujos[a.flujos.length-1][0]);
const meses=t=>(t-T0)/DIA/30.4375, anios=t=>(t-T0)/DIA/365;
const durTxt=x=>nf(x,1)+(x>=1.95||x<1.05?' años':' año');
const a3Mkt=t=>a0*Math.pow(1+N.dev/100,meses(t)), mepMkt=t=>a3Mkt(t)*(1+N.brecha/100);
const sumaMeses=(t,m)=>{const x=new Date(t);x.setMonth(x.getMonth()+m);return x};
// supuestos que se pueden agregar: id, nombre, unidad, prefijo, tipos de bono, valor de mercado
const VARS=[
 ['mep','Dólar MEP al vencimiento','','$',['pesos','cer','dl','usd'],a=>Math.round(mepMkt(venc(a)))],
 ['a3500','Dólar oficial al vencimiento','','$',['dl'],a=>Math.round(a3Mkt(venc(a)))],
 ['infl','Inflación promedio','% mes','',['cer'],()=>N.infl],
 ['tem','Tasa para reinvertir','% mes','',['pesos','cer','dl'],()=>N.tem]];
const VN=Object.fromEntries(VARS.map(v=>[v[0],v]));
// condiciones de canje por ley (2020: casi iguales para las dos; acá se pueden diferenciar)
const CANJE={NY:{modo:'canje',quitaK:30,cup:3,gracia:3,plazo:10,ysal:12,rec:45},AR:{modo:'canje',quitaK:35,cup:3,gracia:3,plazo:12,ysal:13,rec:35}};
const PESOS={estira:6,quita:0};
const fechaDef=a=>{const f=a.flujos.find(([x])=>fd(x)>CAMBIO);return f?f[0]:iso(sumaMeses(CAMBIO,1))};
function bonoNuevo(res,c,t0){ // pagos del bono que te dan en el canje por un capital 'res'
  const K=res*(1-c.quitaK/100),n=Math.max(1,Math.round(c.plazo*2)),g=Math.min(n-1,Math.max(0,Math.round(c.gracia*2))),cuotas=n-g,out=[];let vivo=K;
  for(let i=1;i<=n;i++){const am=i>g?K/cuotas:0;out.push([sumaMeses(t0,6*i),vivo*c.cup/200+am]);vivo-=am}return out}
function valorCanje(c){const t0=new Date(2000,0,1),y=c.ysal/100;return bonoNuevo(100,c,t0).reduce((s,[t,m])=>s+m/Math.pow(1+y,(t-t0)/DIA/365),0)}
const condDe=(e,ley)=>({...CANJE[ley],...((e.d||{})[ley]||{})});
const nuevoDef=(nombre,prob)=>({nombre,prob,motivo:'',tipo:'default',v:{},d:{},fdef:null,pesos:{...PESOS}});
const ejemplos=a=>({
 base:[{nombre:'Paga todo',prob:100,motivo:'',tipo:'paga',v:{}}],
 def:[{nombre:'Paga todo',prob:70,motivo:'',tipo:'paga',v:{}},nuevoDef('Reestructuración',30)],
 dolar:[{nombre:'Dólar tranquilo',prob:60,motivo:'',tipo:'paga',v:{mep:Math.round(M.mep*Math.pow(1.012,meses(venc(a))))}},
        {nombre:'Salto del dólar',prob:40,motivo:'',tipo:'paga',v:{mep:Math.round(M.mep*Math.pow(1.035,meses(venc(a))))}}]});
let st={bono:byId.AL30?'AL30':A[0].id,monto:1000,mon:'usd',esc:null};
try{const g=JSON.parse(localStorage.getItem('sim-v4')||'null');if(g&&byId[g.bono])st={...st,...g}}catch(e){}
if(!st.esc)st.esc=ejemplos(byId[st.bono]).def;
const guardar=()=>{try{localStorage.setItem('sim-v4',JSON.stringify(st))}catch(e){}};
const bono=()=>byId[st.bono];

// pagos que cobrás (fecha, monto) en la moneda de medida k, y lo que pagás hoy
function pagos(a,e,k){const v=e.v,V=venc(a),def=e.tipo==='default',fdef=fd(e.fdef||fechaDef(a)),mepV=v.mep??mepMkt(V),tem=(v.tem??N.tem)/100;
  const mepEn=t=>M.mep*Math.pow(mepV/M.mep,Math.max(0,(t-T0)/(V-T0)));
  if(a.tipo==='usd'){const out=[];let res=0;const c=condDe(e,a.ley);
    for(const [f,i,am] of a.flujos){const t=fd(f);if(!def||t<fdef)out.push([t,i+am]);else res+=am}
    if(def&&res>0){const t0=fdef<T0?T0:fdef;if(c.modo==='canje')out.push(...bonoNuevo(res,c,t0));else out.push([t0,res*c.rec/100])}
    return k==='usd'?{f:out,p:a.precio}:{f:out.map(([t,m])=>[t,m*mepEn(t)]),p:a.precio*M.mep}}
  const pz={...PESOS,...(e.pesos||{})},a3V=v.a3500??(v.mep!=null?v.mep/(1+N.brecha/100):a3Mkt(V)),infl=(v.infl??N.infl)/100;
  let fin=V,out=[];
  for(const [f,m] of a.flujos){let t=fd(f);
    let nom=a.tipo==='pesos'?m:a.tipo==='cer'?m*M.cer_hoy*Math.pow(1+infl,meses(t))/a.cer_base:m*a0*Math.pow(a3V/a0,(t-T0)/(V-T0));
    if(def&&t>=fdef){nom*=1-pz.quita/100;t=sumaMeses(t,pz.estira)}   // reperfilamiento: te pagan más tarde, sin compensación
    out.push([t,nom]);if(t>fin)fin=t}
  const c=out.reduce((s,[t,m])=>s+m*Math.pow(1+tem,(fin-t)/DIA/30.4375),0);
  const mepF=v.mep!=null&&fin>V?v.mep*Math.pow(1+N.dev/100,(fin-V)/DIA/30.4375):(v.mep??mepMkt(fin));
  return k==='ars'?{f:[[fin,c]],p:a.precio}:{f:[[fin,c/mepF]],p:a.precio/M.mep}}
function tir(f,p){let lo=-.99,hi=10;for(let n=0;n<200;n++){const y=(lo+hi)/2,vp=f.reduce((s,[t,m])=>s+m/Math.pow(1+y,Math.max(0,anios(t))),0);if(vp>p)lo=y;else hi=y}return (lo+hi)/2}
function resEsc(a,e,k){const x=pagos(a,e,k),tot=x.f.reduce((s,[,m])=>s+m,0);return {r:tot/x.p-1,anual:tir(x.f,x.p),f:x.f,p:x.p,fin:Math.max(...x.f.map(([t])=>+t))}}
const ustA=t=>{const u=M.ust;if(!u||!u.length)return null;if(t<=u[0][0])return u[0][1];
  for(let i=1;i<u.length;i++)if(t<=u[i][0])return u[i-1][1]+(u[i][1]-u[i-1][1])*(t-u[i-1][0])/(u[i][0]-u[i-1][0]);return u[u.length-1][1]};

const inp=(val,uni,pre,extra,tipo='number')=>`<span class="uni ${pre?'pre':''}"><input type="${tipo}" ${tipo==='number'?'step="any" inputmode="decimal"':''} ${extra} value="${val}">${(pre||uni)?`<em>${pre||uni}</em>`:''}</span>`;
const fila=(n,campo,j,extra='')=>`<div class="sup"><span>${n}</span>${campo}${extra||'<span></span>'}</div>`;
function barraProb(){const tot=st.esc.reduce((s,x)=>s+(+x.prob||0),0);
  document.getElementById('sim-pb').innerHTML=st.esc.map((x,k)=>`<span style="width:${tot?(+x.prob||0)/tot*100:0}%;background:${COL[k%5]}" title="${esc(x.nombre)}: ${nf(+x.prob||0)}%"></span>`).join('');
  document.getElementById('sim-pw').textContent=Math.abs(tot-100)>0.01?`Las probabilidades suman ${nf(tot)}%: se reescalan a 100%.`:''}
function cabecera(){const a=bono(),V=venc(a);
  document.getElementById('sim-ficha').innerHTML=[['Tipo',TIPO[a.tipo]+(a.ley?' · '+LEY[a.ley]:'')],['Precio hoy',(a.tipo==='usd'?'US$ ':'$ ')+nf(a.precio,2)+' por 100'],
    ['Vence',fF(a.flujos[a.flujos.length-1][0])+` (${durTxt(anios(V))})`],['TIR hoy',a.tipo==='usd'?nf(a.tir_mep,1)+'% en MEP':nf(a.tir,1)+'%'+(a.tipo==='cer'?' + CER':a.tipo==='dl'?' + dólar':'')],
    ['Pagos que quedan',a.flujos.length]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}
function bloqueDefault(e,j,a){const fdef=e.fdef||fechaDef(a);
  let h=`<div class="sub"><small class="mut">Cómo es el default</small>`+fila('Deja de pagar desde',inp(fdef,'','',`data-j="${j}" data-d="fdef" aria-label="Fecha del default"`,'date'),j);
  if(fd(fdef)>=venc(a))h+=`<small class="aviso-p">Este bono vence antes: lo cobrás completo.</small>`;
  if(a.tipo==='usd'){const c=condDe(e,a.ley),cm=(id,n,u)=>fila(n,inp(c[id],u,'',`data-j="${j}" data-c="${id}" aria-label="${n}"`),j);
    h+=`<details class="cond" data-j="${j}"><summary>Condiciones del canje (${LEY[a.ley]}): ${c.modo==='canje'?`quita ${nf(c.quitaK,0)}%, cupón ${nf(c.cup,1)}%, ${nf(c.plazo,0)} años`:`recupero ${nf(c.rec,0)}%`}</summary>`+
      fila('Qué te dan',`<select data-j="${j}" data-c="modo" aria-label="Tipo de reestructuración"><option value="canje" ${c.modo==='canje'?'selected':''}>Un bono nuevo</option><option value="simple" ${c.modo!=='canje'?'selected':''}>Un % del capital</option></select>`,j);
    if(c.modo==='canje')h+=cm('quitaK','Quita de capital','%')+cm('cup','Cupón nuevo','% año')+cm('gracia','Años sin amortizar','años')+cm('plazo','Plazo del bono nuevo','años')+cm('ysal','Rendimiento de salida','% año')+
      `<small class="mut">El bono nuevo vale <b>${nf(valorCanje(c),0)}</b> por cada 100 de capital a ${nf(c.ysal,1)}% (valor de recupero). En el resultado lo tenés hasta que vence.</small>`;
    else h+=cm('rec','Recupero','% capital');
    h+='</details>';
  }else{const pz={...PESOS,...(e.pesos||{})};
    h+=fila('Te estiran los pagos',inp(pz.estira,'meses','',`data-j="${j}" data-p="estira" aria-label="Meses de estiramiento"`),j)+
       fila('Quita',inp(pz.quita,'%','',`data-j="${j}" data-p="quita" aria-label="Quita"`),j)+
       `<small class="mut">Como en el reperfilamiento de 2019: los pagos posteriores al default se corren esos meses, sin compensación.</small>`}
  return h+'</div>'}
function escenarios(){const a=bono();barraProb();
  const abiertos=new Set([...document.querySelectorAll('#sim-esc details.cond[open]')].map(d=>d.dataset.j));
  document.getElementById('sim-esc').innerHTML=st.esc.map((e,j)=>{
    const usados=Object.keys(e.v).filter(k=>VN[k]&&VN[k][4].includes(a.tipo));
    const filas=usados.map(k=>{const [id,n,u,pre]=VN[k];return fila(n,inp(e.v[k],u,pre,`data-j="${j}" data-v="${k}" aria-label="${n}"`),j,`<button type="button" class="x" data-j="${j}" data-del="${k}" aria-label="Quitar ${n}">×</button>`)}).join('');
    const libres=VARS.filter(v=>v[4].includes(a.tipo)&&!usados.includes(v[0]));
    return `<div class="ec ${e.tipo==='default'?'esdef':''}" style="--c:${COL[j%5]}">
      <div class="ec-top"><input type="text" value="${esc(e.nombre)}" data-j="${j}" data-f="nombre" aria-label="Nombre del escenario">${st.esc.length>1?`<button type="button" class="x" data-quitar="${j}" aria-label="Quitar escenario">×</button>`:''}</div>
      <div class="seg" role="group" aria-label="Qué pasa con el bono"><button type="button" data-j="${j}" data-tipo="paga" class="${e.tipo!=='default'?'on':''}">Paga</button><button type="button" data-j="${j}" data-tipo="default" class="${e.tipo==='default'?'on':''}">Default</button></div>
      <div class="prob"><input type="range" min="0" max="100" step="1" value="${+e.prob||0}" data-j="${j}" data-f="prob" aria-label="Probabilidad">${inp(e.prob,'%','',`data-j="${j}" data-f="prob" min="0" max="100" aria-label="Probabilidad"`)}</div>
      ${e.tipo==='default'?bloqueDefault(e,j,a):''}${filas}
      ${libres.length?`<select class="add" data-j="${j}" data-add="1" aria-label="Agregar supuesto"><option value="">+ Agregar supuesto…</option>${libres.map(v=>`<option value="${v[0]}">${v[1]}</option>`).join('')}</select>`:''}
    </div>`}).join('')+(st.esc.length<5?'<button type="button" class="nuevo" id="sim-nuevo">+ Agregar escenario</button>':'');
  document.querySelectorAll('#sim-esc details.cond').forEach(d=>{if(abiertos.has(d.dataset.j))d.open=true});
  const V=venc(a),m=[];
  if(a.tipo!=='usd'||st.mon==='ars')m.push(['dólar MEP al '+fF(a.flujos[a.flujos.length-1][0]),'$ '+nf(mepMkt(V),0)]);
  if(a.tipo==='cer')m.push(['inflación',nf(N.infl,2)+'% por mes']);
  if(a.tipo==='dl')m.push(['dólar oficial al vencimiento','$ '+nf(a3Mkt(V),0)]);
  if(a.tipo!=='usd')m.push(['reinversión',nf(N.tem,2)+'% por mes']);
  document.getElementById('sim-merc').innerHTML=m.length?'Lo que no definas sale de lo que descuenta hoy el mercado: '+m.map(([k,v])=>`${k} <b>${v}</b>`).join(' · ')+'.':(st.esc.some(e=>e.tipo==='default')?'':'Comprado con dólares MEP y cobrado en dólares, lo único que importa es si paga: marcá un escenario como Default para ver qué pasa si no.')}
function defRef(a){const e=st.esc.find(e=>e.tipo==='default')||nuevoDef('',0),c=condDe(e,a.ley||'AR'),fdef=e.fdef||fechaDef(a);
  const nb=c.modo==='canje'?bonoNuevo(100,c,fd(fdef)):[];
  return {f:fdef,rec:c.modo==='canje'?valorCanje(c):c.rec,canje:c.modo==='canje',nominal:nb.reduce((s,[,m])=>s+m,0),fin:nb.length?nb[nb.length-1][0]:null,ysal:c.ysal}}
function resultados(){const a=bono(),k=st.mon,V=venc(a),mon=k==='usd'?'US$':'$',monto=+st.monto||0,tot=st.esc.reduce((s,e)=>s+(+e.prob||0),0)||1;
  document.getElementById('sim-monto').nextElementSibling.textContent=mon;
  const R=st.esc.map(e=>resEsc(a,e,k)),P=R[0].p,ext=Math.max(.05,...R.map(x=>Math.abs(x.r))),plata=v=>mon+' '+nf(Math.round(v),0);
  document.getElementById('sim-res').innerHTML=st.esc.map((e,j)=>{const x=R[j],r=x.r;
    return `<div class="rf" style="--c:${COL[j%5]}"><div class="rf-n"><b>${esc(e.nombre)}</b><small>${e.tipo==='default'?'default · ':''}${nf(+e.prob||0)}% de probabilidad${e.motivo?' · '+esc(e.motivo):''}</small></div>
    <div class="pista"><i style="left:${r<0?50-Math.abs(r)/ext*50:50}%;width:${Math.abs(r)/ext*50}%;background:${r<0?'var(--sim-r)':'var(--sim-g)'}"></i></div>
    <div class="rf-v ${r>=0?'pos':'neg'}"><b>${pc(x.anual)} anual</b><small>${r>=0?'Ganás':'Perdés'} <b>${plata(Math.abs(monto*r))}</b> (${pc(r)} en ${durTxt(anios(new Date(x.fin)))}) · cobrás ${plata(monto*(1+r))}</small></div></div>`}).join('');
  const hayDef=st.esc.some(e=>e.tipo==='default');
  const grupo=js=>{const w=js.reduce((s,j)=>s+(+st.esc[j].prob||0)/tot,0);if(!w)return null;
    const f=js.flatMap(j=>R[j].f.map(([t,m])=>[t,m*(+st.esc[j].prob||0)/tot/w]));return {w,r:f.reduce((s,[,m])=>s+m,0)/P-1,anual:tir(f,P)}};
  const idx=st.esc.map((_,j)=>j),gan=grupo(idx.filter(j=>hayDef?st.esc[j].tipo!=='default':R[j].r>=0)),per=grupo(idx.filter(j=>hayDef?st.esc[j].tipo==='default':R[j].r<0)),tod=grupo(idx);
  const tile=(t,x)=>x?`<div class="tt ${x.r>=0?'pos':'neg'}"><small>${t} · ${nf(x.w*100,0)}% de probabilidad</small><b>${pc(x.anual)} anual</b><span>${x.r>=0?'ganás':'perdés'} ${plata(Math.abs(monto*x.r))} en promedio</span></div>`:`<div class="tt"><small>${t}</small><b>–</b><span>ningún escenario</span></div>`;
  document.getElementById('sim-sum').innerHTML=tile(hayDef?'Si paga':'Si sale bien',gan)+tile(hayDef?'Si hay default':'Si sale mal',per)+
    `<div class="tt prom ${tod.r>=0?'pos':'neg'}"><small>Promedio ponderado por probabilidad</small><b>${pc(tod.anual)} anual</b><span>${tod.r>=0?'ganás':'perdés'} ${plata(Math.abs(monto*tod.r))} (${pc(tod.r)} en total)</span></div>`;
  const notas=[],u=ustA(anios(V));
  if(k==='usd'&&u!=null)notas.push(`Un Treasury a ${durTxt(anios(V))} rinde <b>${nf(u,2)}%</b> anual sin riesgo de default: con tus supuestos este bono paga <b>${nf(Math.abs(tod.anual*100-u)*100,0)} pb ${tod.anual*100>=u?'más':'menos'}</b> por año.`);
  notas.push(equilibrio(a,k));if(a.tipo==='usd'&&u!=null)notas.push(implicita(a,u));
  document.getElementById('sim-tot').innerHTML=notas.filter(Boolean).map(n=>`<p>${n}</p>`).join('')}
function equilibrio(a,k){
  if(a.tipo==='usd'){if(k!=='usd')return '';const d=defRef(a),fdef=fd(d.f);let c=0,res=0;
    for(const [f,i,am] of a.flujos){if(fd(f)<fdef)c+=i+am;else res+=am}
    if(res<=0)return `Vence antes del ${fF(d.f)}: si el default fuera después de esa fecha, lo cobrás completo.`;
    const be=Math.max(0,(a.precio-c)/res*100);
    return d.canje?`Si deja de pagar el ${fF(d.f)}, para no perder plata necesitás cobrar al menos <b>${nf(be,0)}</b> por cada 100 de capital que quede. Con el canje de tu escenario cobrás <b>${nf(d.nominal,0)}</b> en total hasta ${d.fin.getFullYear()} (valuado al ${nf(d.ysal,0)}% en el momento del canje, vale ${nf(d.rec,0)}): ${d.nominal>=be?'recuperás lo invertido, pero tarde':'no recuperás lo invertido'}.`
      :`Si deja de pagar el ${fF(d.f)}, no perdés plata si el recupero es de al menos <b>${nf(be,0)}%</b> del capital que quede.`}
  if(k!=='usd')return '';
  if(a.tipo==='dl')return 'Paga el dólar oficial: te cubre de una devaluación; en dólares MEP solo perdés si se abre la brecha (si ponés solo el MEP, el oficial lo acompaña con la brecha de hoy).';
  const x=pagos(a,{tipo:'paga',v:{}},'ars'),be=x.f[0][1]/x.p*M.mep;
  return `Si paga${a.tipo==='cer'?' y con la inflación de mercado':''}, ganás en dólares mientras el MEP al vencimiento quede por debajo de <b>$ ${nf(be,0)}</b> (hoy $ ${nf(M.mep,0)}).`}
function implicita(a,u){const d=defRef(a),fdef=fd(d.f),y=u/100,df=t=>Math.pow(1+y,Math.max(0,anios(t)));
  let pv0=0,pv1=0,res=0;for(const [f,i,am] of a.flujos){const t=fd(f),v=(i+am)/df(t);pv0+=v;if(t<fdef)pv1+=v;else res+=am}
  if(res<=0||pv0<=pv1)return '';pv1+=res*d.rec/100/df(fdef);const p=Math.max(0,Math.min(1,(pv0-a.precio)/(pv0-pv1)));
  return `El precio de hoy equivale a una probabilidad de default de <b>~${nf(p*100,0)}%</b> desde el ${fF(d.f)} (recupero ${nf(d.rec,0)} por cada 100${d.canje?', según el canje de tu escenario':''}; descontando a la tasa de EE.UU.). Si tu probabilidad de default es menor, el bono está barato para vos; si es mayor, caro.`}
function todo(){cabecera();escenarios();resultados()}
const raiz=document.getElementById('sim');
raiz.addEventListener('input',ev=>{const t=ev.target;
  if(t.id==='sim-monto'){st.monto=+t.value||0;guardar();resultados();return}
  const j=t.dataset.j;if(j==null||t.dataset.add||t.tagName==='SELECT')return;const e=st.esc[+j];
  if(t.dataset.f){e[t.dataset.f]=t.dataset.f==='prob'?Math.max(0,Math.min(100,+t.value||0)):t.value;
    if(t.dataset.f==='prob'){raiz.querySelectorAll(`[data-j="${j}"][data-f="prob"]`).forEach(o=>{if(o!==t)o.value=e.prob});barraProb()}}
  else if(t.dataset.v){if(t.value!=='')e.v[t.dataset.v]=+t.value}
  else if(t.dataset.c){if(t.value!==''){const ley=bono().ley;e.d=e.d||{};e.d[ley]={...(e.d[ley]||{}),[t.dataset.c]:+t.value}}}
  else if(t.dataset.p){if(t.value!=='')e.pesos={...PESOS,...(e.pesos||{}),[t.dataset.p]:+t.value}}
  else if(t.dataset.d){if(t.value)e.fdef=t.value}
  guardar();if(t.dataset.f!=='motivo')resultados()});
raiz.addEventListener('change',ev=>{const t=ev.target;
  if(t.id==='sim-bono'){st.bono=t.value;st.esc.forEach(e=>{if(e.tipo==='default')e.fdef=null});guardar();todo();return}
  if(t.dataset.c==='modo'){const e=st.esc[+t.dataset.j],ley=bono().ley;e.d=e.d||{};e.d[ley]={...(e.d[ley]||{}),modo:t.value};guardar();escenarios();resultados();return}
  if(t.dataset.c||t.dataset.d){escenarios();resultados();return}
  if(t.dataset.add&&t.value){const e=st.esc[+t.dataset.j],k=t.value;e.v[k]=+(+VN[k][5](bono())).toFixed(2);guardar();escenarios();resultados()}});
raiz.addEventListener('click',ev=>{const b=ev.target.closest('button');if(!b)return;
  if(b.dataset.mon){st.mon=b.dataset.mon;raiz.querySelectorAll('[data-mon]').forEach(x=>x.classList.toggle('on',x===b));guardar();escenarios();resultados();return}
  if(b.dataset.tipo){const e=st.esc[+b.dataset.j];e.tipo=b.dataset.tipo;if(e.tipo==='default'){e.d=e.d||{};e.pesos=e.pesos||{...PESOS}}}
  else if(b.dataset.quitar!=null)st.esc.splice(+b.dataset.quitar,1);
  else if(b.dataset.del!=null)delete st.esc[+b.dataset.j].v[b.dataset.del];
  else if(b.id==='sim-nuevo')st.esc.push({nombre:'Escenario '+(st.esc.length+1),prob:0,motivo:'',tipo:'paga',v:{}});
  else if(b.dataset.ej)st.esc=ejemplos(bono())[b.dataset.ej];
  else return;guardar();escenarios();resultados()});
const sel=document.getElementById('sim-bono');
sel.innerHTML=Object.keys(TIPO).map(tp=>`<optgroup label="${TIPO[tp]}">`+A.filter(a=>a.tipo===tp).map(a=>`<option value="${a.id}">${a.nombre} · vence ${fF(a.vto)}</option>`).join('')+'</optgroup>').join('');
sel.value=st.bono;document.getElementById('sim-monto').value=st.monto;
raiz.querySelectorAll('[data-mon]').forEach(x=>x.classList.toggle('on',x.dataset.mon===st.mon));
document.getElementById('sim-ej').innerHTML='<span class="mut">Ejemplos:</span>'+[['def','Paga o reestructura'],['dolar','Dos precios del dólar'],['base','Paga todo']].map(([k,n])=>`<button type="button" class="chip" data-ej="${k}">${n}</button>`).join('');
todo();
})()</script>"""


def seccion(datos: dict) -> str:
    return f"""<h2 id="simulador">Un bono: ¿gano o pierdo si lo tengo hasta que vence?</h2>
<div id="sim">
<p class="lead">Para un bono puntual: armás tus escenarios y te dice cuánto ganás o perdés por año.</p>
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí el bono, después armá 1 a 5 escenarios (¿paga o hay default?, con qué probabilidad). Podés arrancar con un ejemplo.</span></div><div><i>→</i><span><b>Qué ves</b>Cuánto ganás o perdés por año en cada escenario y el promedio ponderado. Lo que no definas sale del mercado de hoy.</span></div></div>
<div class="paso"><i>1</i>Elegí el bono</div>
<div class="fila-h"><select id="sim-bono" aria-label="Bono"></select>
<label>Invierto <span class="uni pre" style="display:inline-flex;width:150px"><input type="number" id="sim-monto" min="0" step="100" inputmode="decimal"><em>$</em></span></label>
<div class="toggle" role="group" aria-label="Medir en"><button type="button" data-mon="usd">En dólares MEP</button><button type="button" data-mon="ars">En pesos</button></div></div>
<div class="ficha" id="sim-ficha"></div>
<div class="paso"><i>2</i>Armá tus escenarios</div>
<div class="fila-h" id="sim-ej"></div>
<div class="probbar" id="sim-pb" aria-hidden="true"></div><div class="aviso-p" id="sim-pw"></div>
<div class="esc" id="sim-esc"></div>
<p class="mercado" id="sim-merc"></p>
<div class="paso"><i>3</i>Resultado si lo tenés hasta que vence</div>
<div class="res" id="sim-res"></div>
<div class="resumen" id="sim-sum"></div>
<div class="ver" id="sim-tot"></div>
<details class="nota"><summary>Cómo se calcula, fuentes y notas</summary>
<ul class="mut">
<li>Comprás hoy al precio de mercado y cobrás todos los pagos hasta el final. "Anual" es la TIR de lo que cobrás (si paga, coincide con la TIR de hoy);
"total" es lo cobrado contra lo pagado. En los bonos en pesos, lo cobrado antes del final se reinvierte a la tasa supuesta.</li>
<li>Default en bonos en dólares: cobrás todo hasta la fecha del default (por defecto, el primer pago después del cambio de gobierno) y por el capital que
quedaba te dan un bono nuevo con la quita, el cupón (semestral), los años sin amortizar y el plazo que pongas, que amortiza en cuotas iguales; lo tenés hasta
que vence. Su valor al rendimiento de salida es el "valor de recupero" (así se analizaron 2005 y 2020). Las condiciones se guardan por ley.</li>
<li>Default en pesos: como en 2019, los pagos posteriores se corren los meses que pongas (y con la quita que pongas).</li>
<li>Probabilidad implícita: la que hace que el valor esperado de los pagos, descontado a la tasa de EE.UU. al mismo plazo, sea igual al precio de hoy
(neutral al riesgo: es un techo).</li>
<li>Si no los definís: dólar con la devaluación mensual implícita a 3 meses y la brecha de hoy (en plazos largos es solo una referencia), inflación breakeven a
3 meses, tasa de LECAP de hoy. No contempla comisiones ni impuestos.</li>
</ul></details>
</div>
<script type="application/json" id="sim-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""


def control(datos: dict) -> list[str]:
    """Control diario: sin default, la TIR que calcula el simulador con los flujos y el precio exportados tiene que coincidir
    con la TIR MEP de la página (misma fuente de datos). Devuelve los bonos que no coinciden (más de 15 pb)."""
    hoy = date.fromisoformat(datos["hoy"])
    malos = []
    for a in datos["activos"]:
        if a["tipo"] != "usd":
            continue
        fl = [((date.fromisoformat(f) - hoy).days / 365, i + am) for f, i, am in a["flujos"]]
        lo, hi = -0.99, 10.0
        for _ in range(200):
            y = (lo + hi) / 2
            vp = sum(m / (1 + y) ** max(0.0, t) for t, m in fl)
            lo, hi = (y, hi) if vp > a["precio"] else (lo, y)
        if abs((lo + hi) / 2 * 100 - a["tir_mep"]) > 0.15:
            malos.append(f'{a["id"]} ({(lo + hi) / 2 * 100:.2f}% vs {a["tir_mep"]:.2f}%)')
    return malos
