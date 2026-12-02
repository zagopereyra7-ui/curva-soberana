"""Simulador de licitaciones en pesos, mes a mes (Monitor de deuda pública).

Parte de lo que vence en pesos cada mes (stock al día: Secretaría de Finanzas + comunicados de licitación).
El usuario elige cuánto se renueva (rollover) y con qué instrumentos, con una regla general y excepciones por mes.
Lo que se emite vuelve a vencer en el mes que corresponde a su plazo, con sus intereses, y se encadena.
Lo que no se renueva se paga con el colchón de pesos del Tesoro (depósitos en el BCRA).
"""
from __future__ import annotations

import json
from datetime import date

PESOS = {"Pesos (tasa fija)": "fija", "Pesos (tasa variable)": "fija", "CER": "cer", "Dólar linked": "dl"}


def _cer(desde: str, hasta: str) -> dict:
    import instrumentos as I
    try:
        return {k.isoformat(): v for k, v in I.serie_bcra(30, desde, hasta).items()}
    except Exception as e:  # noqa: BLE001
        print("licitaciones (CER):", e)
        return {}


def exportar(sd: dict | None, es: dict | None, lq: dict | None, dd: dict | None = None) -> dict | None:
    """Vencimientos en pesos por instrumento con lo que se paga al vencer, pagos en dólares por mes y colchones."""
    if not sd or not es:
        return None
    tc = sd["tc_hoy"]
    hoy = date.today()
    emis = [s["emision"] for s in sd["stock"] if s.get("emision")]
    cer = _cer(min(emis), hoy.isoformat()) if emis else {}
    cer_en = lambda f: cer[max(k for k in cer if k <= f)] if cer and any(k <= f for k in cer) else None
    cer_hoy = cer[max(cer)] if cer else None
    items, exacto, total = [], 0.0, 0.0
    for s in sd["stock"]:
        t = PESOS.get(s["moneda"])
        if not t or s["dentro_del_estado"] or s["vto"] < hoy.isoformat():
            continue
        b, g = s["usd_hoy"] * tc / 1e6, "curva"          # por defecto: valor de mercado de hoy, llevado al vencimiento con la curva
        vno, em = s.get("vno"), s.get("emision")
        if s.get("tipo") == "fija" and vno and s.get("tem") and em:
            # LECAP y BONCAP: pagan el valor nominal capitalizado a su tasa mensual desde la emisión hasta el vencimiento
            n = (date.fromisoformat(s["vto"]) - date.fromisoformat(em)).days / 30.4375
            b, g = vno * (1 + s["tem"] / 100) ** n / 1e6, "fijo"
        elif s.get("tipo") == "cer" and vno and em and cer_hoy and cer_en(em):
            # CER cero cupón: valor nominal ajustado por CER hasta hoy; de hoy al vencimiento crece con la inflación del escenario
            b, g = vno * cer_hoy / cer_en(em) / 1e6, "inf"
        elif s.get("tir") is not None and s["moneda"] != "Pesos (tasa variable)" and -5 < s["tir"] < 80:
            # cero cupón con precio de hoy: lo que vale hoy × (1 + su propia TIR) hasta el vencimiento (CER y dólar linked: TIR real o
            # sobre el dólar, más la inflación o la devaluación del escenario)
            g = "tir"
        elif s.get("tipo") == "dl" and vno:
            b, g = vno * tc / 1e6, "dev"                     # dólar linked: valor nominal en dólares al tipo de cambio del vencimiento
        total += b
        if g != "curva":
            exacto += b
        items.append({"tk": s["ticker"] or s["nombre"][:24], "t": t, "vto": s["vto"], "b": round(b, 4), "g": g, **({"r": s["tir"]} if g == "tir" else {})})
    colchon = None
    if lq and lq.get("depositos", {}).get("pesos"):
        p = lq["depositos"]["pesos"]
        colchon = {"valor": round(p["valor"] / 1e6, 3), "fecha": p["fecha"]}
    usd = None
    pu = (dd or {}).get("pagos_usd") or {}
    if pu.get("pagos24") and lq:
        P = pu["pagos24"]
        usd = {"meses": pu["meses24"], "priv": [round(P["gb"][m] + P["nuevos"][m], 1) for m in pu["meses24"]],
               "org": [round(P["org"][m], 1) for m in pu["meses24"]],
               "deposito": round(lq["depositos"]["usd"]["valor"] / tc), "fecha": lq["depositos"]["usd"]["fecha"],
               "netas": lq["reservas_netas"]["valor"], "tasa": round(lq.get("tasa_usd") or 10, 1),
               "desemb": round(sum(o["monto"] * o["nacion"] / 100 for o in lq["organismos"])),
               "desemb_fuente": "; ".join(f"{o['nombre']}: {o['fuente']}" for o in lq["organismos"] if o["monto"])}
    return {"hoy": hoy.isoformat(), "tc": tc, "items": items, "exacto": round(exacto / total * 100) if total else 0,
            "curvas": es["curvas"], "rem": es.get("rem"), "techos": es.get("techos") or {},
            "colchon": colchon, "ultima": sd.get("ultima_licitacion"), "usd": usd}


ESTILOS = """
#li .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin:0 0 10px}
#li .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#li .ctr output{font-size:15px;color:var(--fg);font-weight:700;font-variant-numeric:tabular-nums}
#li .ctr input[type=range]{accent-color:var(--acento)}
#li .ctr small{font-size:11px;color:var(--mut);font-weight:400}
#li .edita{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:10px 0 6px;font-size:14px}
#li .edita b{font-size:16px}
#li .edita .exc{background:#c98a00;color:#fff;border-radius:999px;padding:2px 9px;font-size:11.5px;font-weight:600}
#li .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:6px 0 12px}
#li .kpi{border:1px solid var(--line);border-radius:12px;padding:10px 14px;background:var(--card)}
#li .kpi small{display:block;font-size:11.5px;color:var(--mut)}#li .kpi b{font-size:19px}#li .kpi span{display:block;font-size:12px;color:var(--mut)}
#li .neg{color:var(--pierde)}
#li .ley{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--mut);margin:4px 0}
#li .ley i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
#li #li-graf svg{display:block;width:100%}
#li #li-graf g[data-m]{cursor:pointer}
#li tr.sel td{background:color-mix(in srgb,var(--acento) 14%,transparent)!important}
#li tr.exc td:first-child::after{content:' ✎';color:#c98a00}
#li td input[type=number]{width:62px;font:inherit;text-align:right}
#li .tabla{max-height:520px;overflow:auto}
#li tr.tuya td{background:color-mix(in srgb,var(--acento) 10%,transparent)}
"""

SCRIPT = r"""<script>(()=>{
const E=JSON.parse(document.getElementById('li-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
const interp=(c,t)=>{if(!c||!c.length)return null;if(t<=c[0][0])return c[0][1];for(let i=1;i<c.length;i++)if(t<=c[i][0])return c[i-1][1]+(c[i][1]-c[i-1][1])*(t-c[i-1][0])/(c[i][0]-c[i-1][0]);return c[c.length-1][1]};
const C=E.curvas,H=24,h0=new Date(E.hoy+'T12:00:00'),Y0=h0.getFullYear(),M0=h0.getMonth();
const lab=m=>{const k=M0+m;return MES[k%12]+" '"+String(Y0+Math.floor(k/12)).slice(2)};
const labL=m=>{const k=M0+m;return MES[k%12]+' '+(Y0+Math.floor(k/12))};
const mesDe=f=>{const [y,mm]=f.split('-').map(Number);return (y-Y0)*12+(mm-1-M0)};
// instrumentos para renovar: [id, nombre, tipo, plazo en meses, color]
const INS=[['L3','LECAP 3 meses','fija',3,'#9cc3ee'],['L6','LECAP 6 meses','fija',6,'#5b9be0'],['L12','LECAP 12 meses','fija',12,'#2f6fbf'],
  ['B24','BONCAP 24 meses','fija',24,'#173f78'],['C12','CER 12 meses','cer',12,'#e3a64a'],['C24','CER 24 meses','cer',24,'#b45309'],['D6','Dólar linked 6 meses','dl',6,'#7b3fa0']];
const tasa=(t,pl)=>{const v=interp(C[t],pl/12);return v!=null?v:{fija:30,cer:8,dl:5}[t]};
// escenario macro: inflación y devaluación anuales para los próximos 3 años (mercado: tasa fija contra CER y dólar linked; o REM)
let esc='mercado';
function macro(sh){sh=sh||{inf:0};const inf=[],dev=[];
  for(let k=0;k<4;k++){if(esc==='rem'&&E.rem){const r=E.rem.inf,y=String(Y0+k),u=r[y]??r[Object.keys(r).sort().pop()];inf.push(u);dev.push((E.rem.dev||{})[y]??u)}
    else{const t=Math.min(k+1,2),fi=interp(C.fija,t),cr=interp(C.cer,t),dl=interp(C.dl,t);
      const pi=(fi!=null&&cr!=null)?((1+fi/100)/(1+cr/100)-1)*100:25;inf.push(pi);dev.push((fi!=null&&dl!=null)?((1+fi/100)/(1+dl/100)-1)*100:pi)}}
  return {inf:inf.map(v=>v+sh.inf),dev:dev.map(v=>v+sh.inf)}}
// cuánto vale al vencer algo emitido en el mes a por pl meses
function crece(t,r,a,pl,MC){let f=Math.pow(1+r/100,pl/12);if(t!=='fija'){for(let m=a;m<a+pl;m++){const k=Math.min(3,Math.floor(m/12));f*=Math.pow(1+(t==='cer'?MC.inf[k]:MC.dev[k])/100,1/12)}}return f}
// regla general por defecto: la mezcla de las licitaciones del último año (promedio por mes de cada tipo)
const T=E.techos||{},pm=k=>((T[k]||{}).prom_mes||0),tot=['lecap','boncap','cer2','cer5','dl'].reduce((s,k)=>s+pm(k),0)||1;
const r5=v=>Math.round(v/5)*5;
const HIST=(()=>{const m={L3:r5(pm('lecap')/tot*100/3),L6:r5(pm('lecap')/tot*100/3),B24:r5(pm('boncap')/tot*100),C12:r5(pm('cer2')/tot*100/2),C24:r5((pm('cer2')/2+pm('cer5'))/tot*100),D6:r5(pm('dl')/tot*100)};
  m.L12=Math.max(0,100-Object.values(m).reduce((a,b)=>a+b,0));return m})();
const PRE={hist:['Como el último año',HIST],corto:['Todo a 3 meses',{L3:100}],medio:['LECAP 6 y 12 meses',{L6:50,L12:50}],largo:['Alargar (12 y 24 meses)',{L12:30,B24:30,C24:40}],cer:['Más CER',{L6:30,C12:30,C24:40}]};
let gen={roll:100,mix:{...HIST}};const exc={};let sel=-1;   // sel = -1: regla general; si no, el mes que se edita
let colchon0=E.colchon?E.colchon.valor:0;
const EU=E.usd;let U=EU?{roll:0,tasa:EU.tasa,compra:0,otros:0,des27:EU.desemb,des28:0,netas:EU.netas}:null;
const anioDe=m=>Y0+Math.floor((M0+m)/12);
const regla=m=>exc[m]||gen;
// correr(sh, R0): sh = golpe (inflación y devaluación +x por año, tasas de emisión +y el primer año); R0 = regla fija (para comparar)
function correr(sh,R0){sh=sh||{inf:0,tasa:0};const MC=macro(sh);
  // deflactor: pesos de cada mes llevados a pesos de hoy
  const defl=[1];for(let m=1;m<=H+30;m++)defl.push(defl[m-1]*Math.pow(1+MC.inf[Math.min(3,Math.floor((m-1)/12))]/100,1/12));
  let intReal=0;
  const orig=Array(H).fill(0),detO=Array.from({length:H},()=>[]),nuevo=Array.from({length:H},()=>({})),detN=Array.from({length:H},()=>[]),despues={};
  for(const x of E.items){const m=mesDe(x.vto);if(m<0)continue;const pl=Math.max(0,(new Date(x.vto)-h0)/864e5/30.4);
    const n=Math.round(pl),v=x.g==='tir'?x.b*crece(x.t,x.r,0,n,MC):x.g==='fijo'?x.b:x.g==='inf'?x.b*crece('cer',0,0,n,MC):x.g==='dev'?x.b*crece('dl',0,0,n,MC):x.b*crece(x.t,tasa(x.t,Math.max(1,pl)),0,n,MC);
    if(m<H){orig[m]+=v;detO[m].push([x.tk,v])}else despues.orig=(despues.orig||0)+v}
  let col=colchon0,interes=0,emit=0,plazoP=0;const filas=[];
  for(let m=0;m<H;m++){const nv=Object.values(nuevo[m]).reduce((a,b)=>a+b,0),vence=orig[m]+nv,R=R0||regla(m),roll=vence*R.roll/100;
    const sw=Object.values(R.mix).reduce((a,b)=>a+b,0)||1;
    for(const [id,,t,pl] of INS){const w=(R.mix[id]||0)/sw;if(w<=0)continue;const q=roll*w,r=tasa(t,pl)+(m<12?sh.tasa:0)+(t==='fija'?sh.inf:0),v=q*crece(t,r,m,pl,MC);interes+=v-q;intReal+=v/defl[m+pl]-q/defl[m];emit+=q;plazoP+=q*pl;
      if(m+pl<H){nuevo[m+pl][id]=(nuevo[m+pl][id]||0)+v;detN[m+pl].push([id,m,v])}else despues[id]=(despues[id]||0)+v}
    col+=roll-vence;
    // dólares que el Tesoro le compra al BCRA: se pagan con pesos del colchón (al dólar de ese mes)
    if(U&&U.compra>0){const tcm=E.tc*Math.pow(1+MC.dev[0]/100,Math.min(m,12)/12)*(m>12?Math.pow(1+MC.dev[1]/100,(m-12)/12):1);col-=U.compra*tcm/1e6}
    filas.push({m,orig:orig[m],nuevo:nv,vence,roll:R.roll,renueva:roll,col,exc:!R0&&!!exc[m]})}
  // ---- dólares ----
  let fu=null;
  if(U){let c=EU.deposito+U.otros,deuda=0;fu=[];
    const n27=[...Array(H).keys()].filter(m=>anioDe(m)===2027).length||1,n28=[...Array(H).keys()].filter(m=>anioDe(m)===2028).length||1;
    for(let m=0;m<H;m++){const priv=EU.priv[m]||0,org=EU.org[m]||0,ref=priv*U.roll/100,int=deuda*U.tasa/100/12;
      const des=anioDe(m)===2027?U.des27/n27:anioDe(m)===2028?U.des28/n28:0;
      deuda+=ref;c+=ref+des+U.compra-priv-org-int;fu.push({m,priv,org,ref,int,des,compra:U.compra,c})}}
  const v2=filas.slice(12).reduce((a,f)=>a+f.vence/defl[f.m],0),min=Math.min(...filas.map(f=>f.col));
  return {filas,nuevo,detO,detN,despues,interes,intReal,v2,min,emit,plazo:emit?plazoP/emit:0,MC,fu}}
// costo y riesgo: tu plan contra otras formas de renovar (misma renovación %, sin excepciones)
const GOLPE={inf:10,tasa:5};
function evaluar(R0){const b=correr(null,R0),e=correr(GOLPE,R0);return {costo:b.intReal,estres:e.intReal-b.intReal,plazo:b.plazo,v2:b.v2/12,min:b.min}}
function comparar(){const filas=[['Tu plan',null,true]].concat(Object.entries(PRE).map(([k,[n,m]])=>[n,{roll:gen.roll,mix:m},false])).map(([n,R,tu])=>({n,tu,...evaluar(R)}));
  const mejor=(k,menor)=>{const v=filas.map(f=>f[k]);if(Math.max(...v)-Math.min(...v)<.05)return null;return filas.reduce((a,f)=>(menor?f[k]<a[k]:f[k]>a[k])?f:a,filas[0]).n};
  const b={costo:mejor('costo',1),estres:mejor('estres',1),plazo:mejor('plazo',0),v2:mejor('v2',1),min:mejor('min',0)};
  const td=(f,k,txt)=>`<td class="n"${b[k]===f.n?' style="color:var(--gana);font-weight:700"':''}>${txt}</td>`;
  $('li-comp').innerHTML='<tr><th>Cómo se renueva</th><th class="n">Costo: intereses (billones de $ de hoy)</th><th class="n">Riesgo: costo extra si sale mal</th><th class="n">Plazo promedio de lo emitido</th><th class="n">Hay que licitar por mes, 2.º año (billones de hoy)</th><th class="n">Colchón más bajo</th></tr>'+
    filas.map(f=>`<tr class="${f.tu?'tuya':''}"><td>${f.tu?'<b>Tu plan</b>':f.n}</td>${td(f,'costo',nf(f.costo,1))}${td(f,'estres','+'+nf(f.estres,1))}${td(f,'plazo',nf(f.plazo,1)+' meses')}${td(f,'v2',nf(f.v2,1))}${td(f,'min',nf(f.min,1))}</tr>`).join('');
  window.DEUDA=window.DEUDA||{};DEUDA.licComp=filas.map(f=>[f.n,+f.costo.toFixed(2),+f.estres.toFixed(2),+f.plazo.toFixed(1),+f.v2.toFixed(2),+f.min.toFixed(2)])}
function dibujar(){const S=correr(),F=S.filas;
  // gráfico: lo que vence cada mes (lo que ya existía + lo emitido en la simulación, por instrumento) y el colchón
  const g=$('li-graf'),W=Math.max(g.clientWidth,320),Hh=W<600?250:300,ml=44,mr=10,mt=14,mb=26;
  const y1=Math.max(...F.map(f=>f.vence),...F.map(f=>f.col),1)*1.1,y0=Math.min(0,...F.map(f=>f.col))*1.1;
  const bw=(W-ml-mr)/H*.7,X=i=>ml+(i+.5)*(W-ml-mr)/H,Y=v=>mt+(y1-v)/(y1-y0)*(Hh-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Vencimientos en pesos por mes">`;
  const rgp=y1-y0,paso=rgp>160?40:rgp>80?20:rgp>30?10:5;
  for(let v=Math.ceil(y0/paso)*paso;v<=y1;v+=paso)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity="${v===0?.4:.08}"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${v}</text>`;
  F.forEach((f,i)=>{let a=0;const cap=[['orig','Lo que ya existía','#8a8a94',f.orig]].concat(INS.map(([id,n,,,c])=>[id,n,c,S.nuevo[i][id]||0]));
    const det=S.detO[i].sort((x,y)=>y[1]-x[1]),dn=S.detN[i];
    const th=`<b>${labL(i)}</b>: vencen <b>$ ${nf(f.vence,1)} billones</b><table>`+(det.length?`<tr><td colspan="2"><b>Lo que ya existía</b></td></tr>`+det.slice(0,6).map(([t,v])=>`<tr><td>${t}</td><td>${nf(v,2)}</td></tr>`).join('')+(det.length>6?`<tr><td>y ${det.length-6} más</td><td></td></tr>`:''):'')+
      (dn.length?`<tr><td colspan="2"><b>Emitido en la simulación</b></td></tr>`+dn.map(([id,desde,v])=>`<tr><td>${INS.find(x=>x[0]===id)[1]}, emitida en ${lab(desde)}</td><td>${nf(v,2)}</td></tr>`).join(''):'')+
      `</table>Se renueva el ${f.roll}%${f.exc?' (excepción de este mes)':''}; colchón al cierre: $ ${nf(f.col,1)} billones.<br><span style="opacity:.7">Tocá la barra para cambiar este mes.</span>`;
    s+=`<g data-m="${i}" data-tip="${at(th)}"><rect x="${X(i)-bw/2-2}" y="${mt}" width="${bw+4}" height="${Hh-mt-mb}" fill="${i===sel?'var(--hover)':'transparent'}"/>`;
    cap.forEach(([,,c,v])=>{if(v<=0)return;s+=`<rect x="${X(i)-bw/2}" y="${Y(a+v)}" width="${bw}" height="${Y(a)-Y(a+v)}" fill="${c}" opacity=".9"/>`;a+=v});
    if(f.exc)s+=`<text x="${X(i)}" y="${Y(a)-4}" text-anchor="middle" font-size="11" fill="#c98a00">✎</text>`;
    s+=`</g>`;if(i%(W<600?3:2)===0)s+=`<text x="${X(i)}" y="${Hh-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${lab(i)}</text>`});
  s+=`<polyline fill="none" stroke="var(--pierde)" stroke-width="2.2" points="${F.map((f,i)=>X(i)+','+Y(f.col)).join(' ')}"/>`;
  g.innerHTML=s+'</svg>';
  // indicadores
  const v12a=F.slice(0,12).reduce((a,f)=>a+f.orig,0),v12b=F.slice(12,24).reduce((a,f)=>a+f.vence,0),min=F.reduce((a,f)=>f.col<a.col?f:a,F[0]);
  $('li-kpis').innerHTML=`<div class="kpi"><small>Plazo promedio de lo que emitís</small><b>${nf(S.plazo,1)} meses</b><span>lo que ya existe vence en promedio en ${nf(E.items.reduce((a,x)=>a+x.b*Math.max(0,mesDe(x.vto)),0)/Math.max(1e-9,E.items.reduce((a,x)=>a+x.b,0)),1)} meses</span></div>`+
    `<div class="kpi"><small>Lo que hay que licitar en el segundo año</small><b>$ ${nf(v12b,0)} billones</b><span>en el primero, $ ${nf(F.slice(0,12).reduce((a,f)=>a+f.vence,0),0)} billones. Suma cada renovación: algo a 3 meses vuelve a vencer 4 veces por año (y en pesos de cada mes, con inflación)</span></div>`+
    `<div class="kpi"><small>Intereses de lo que emitís</small><b>$ ${nf(S.interes,1)} billones</b><span>los que se pagan al vencer, en los 24 meses y después</span></div>`+
    `<div class="kpi"><small>Colchón más bajo</small><b class="${min.col<0?'neg':''}">$ ${nf(min.col,1)} billones</b><span>en ${labL(min.m)}${min.col<0?': no alcanza, haría falta que el BCRA le preste al Tesoro (emisión)':''}; hoy $ ${nf(colchon0,1)}</span></div>`;
  // tabla mes a mes
  $('li-tabla').innerHTML='<tr><th>Mes</th><th class="n">Vence lo que ya existía</th><th class="n">Vence lo emitido en la simulación</th><th class="n">Total</th><th class="n">Se renueva (%)</th><th class="n">Se renueva</th><th class="n">Colchón al cierre</th></tr>'+
    F.map(f=>`<tr data-m="${f.m}" class="${f.m===sel?'sel':''} ${f.exc?'exc':''}"><td>${labL(f.m)}</td><td class="n">${nf(f.orig,1)}</td><td class="n">${nf(f.nuevo,1)}</td><td class="n"><b>${nf(f.vence,1)}</b></td><td class="n"><input type="number" data-roll="${f.m}" value="${f.roll}" min="0" max="200" step="5"></td><td class="n">${nf(f.renueva,1)}</td><td class="n ${f.col<0?'neg':''}">${nf(f.col,1)}</td></tr>`).join('')+
    `<tr><td colspan="7" style="color:var(--mut)">Después de ${labL(H-1)} vencen $ ${nf(Object.values(S.despues).reduce((a,b)=>a+b,0),1)} billones más (lo que ya existía y lo emitido a plazos largos).</td></tr>`;
  $('li-macro').innerHTML=`Lo que se paga al vencer: calculado con el precio y la TIR de cada bono, o con su tasa de emisión, para el ${E.exacto}% del monto; el resto (bonos sin precio, con cupones o a tasa variable), aproximado con la curva. Escenario ${esc==='rem'?'REM':'de mercado'}: inflación ${S.MC.inf.slice(0,2).map(v=>nf(v,0)+'%').join(' y ')} y devaluación ${S.MC.dev.slice(0,2).map(v=>nf(v,0)+'%').join(' y ')} en los próximos 2 años (para CER y dólar linked). Tasas de emisión: las de hoy de la curva para cada plazo (${INS.map(([id,,t,pl])=>id+' '+nf(tasa(t,pl),1)+'%').join(', ')}).`;
  if(S.fu)dolares(S);
  comparar();
  window.DEUDA=window.DEUDA||{};DEUDA.lic={filas:F.map(f=>[labL(f.m),+f.orig.toFixed(2),+f.nuevo.toFixed(2),+f.vence.toFixed(2),f.roll,+f.renueva.toFixed(2),+f.col.toFixed(2)]),gen:{...gen,mix:{...gen.mix}},exc:JSON.parse(JSON.stringify(exc))}}
function dolares(S){const F=S.fu,g=$('li-graf-usd'),W=Math.max(g.clientWidth,320),Hh=W<600?230:270,ml=50,mr=10,mt=14,mb=26;
  const y1=Math.max(...F.map(f=>f.priv+f.org+f.int),...F.map(f=>f.c),1)*1.1,y0=Math.min(0,...F.map(f=>f.c))*1.1;
  const bw=(W-ml-mr)/H*.7,X=i=>ml+(i+.5)*(W-ml-mr)/H,Y=v=>mt+(y1-v)/(y1-y0)*(Hh-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Pagos en dólares y colchón por mes">`;
  const rg=y1-y0,paso=rg>40000?10000:rg>16000?4000:rg>8000?2000:rg>3000?1000:500;
  for(let v=Math.ceil(y0/paso)*paso;v<=y1;v+=paso)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(v)}" y2="${Y(v)}" stroke="currentColor" opacity="${v===0?.4:.08}"/><text x="${ml-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="currentColor" opacity=".6">${nf(v/1000,1)}</text>`;
  F.forEach((f,i)=>{let a=0;const th=`<b>${labL(i)}</b><table><tr><td>Bonos con privados (Globales, Bonares, AO27…)</td><td>US$ ${nf(f.priv,0)} M</td></tr><tr><td>Organismos (FMI, BID, Banco Mundial…)</td><td>US$ ${nf(f.org,0)} M</td></tr>`+
      (f.int?`<tr><td>Intereses del bono nuevo</td><td>US$ ${nf(f.int,0)} M</td></tr>`:'')+`<tr><td colspan="2"><b>Entra</b></td></tr><tr><td>Refinanciado con un bono nuevo</td><td>US$ ${nf(f.ref,0)} M</td></tr><tr><td>Desembolsos de organismos</td><td>US$ ${nf(f.des,0)} M</td></tr><tr><td>Compras al BCRA</td><td>US$ ${nf(f.compra,0)} M</td></tr></table>Colchón al cierre: <b>US$ ${nf(f.c,0)} M</b>`;
    s+=`<g data-tip="${at(th)}"><rect x="${X(i)-bw/2-2}" y="${mt}" width="${bw+4}" height="${Hh-mt-mb}" fill="transparent"/>`;
    [[f.priv,'#1f5fa8'],[f.org,'#b45309'],[f.int,'#7b3fa0']].forEach(([v,c])=>{if(v<=0)return;s+=`<rect x="${X(i)-bw/2}" y="${Y(a+v)}" width="${bw}" height="${Y(a)-Y(a+v)}" fill="${c}" opacity=".9"/>`;a+=v});
    s+=`</g>`;if(i%(W<600?3:2)===0)s+=`<text x="${X(i)}" y="${Hh-8}" text-anchor="middle" font-size="10.5" fill="currentColor" opacity=".6">${lab(i)}</text>`});
  s+=`<polyline fill="none" stroke="var(--pierde)" stroke-width="2.2" points="${F.map((f,i)=>X(i)+','+Y(f.c)).join(' ')}"/>`;
  g.innerHTML=s+'</svg>';
  const p12=F.slice(0,12).reduce((a,f)=>a+f.priv,0),o12=F.slice(0,12).reduce((a,f)=>a+f.org,0),min=F.reduce((a,f)=>f.c<a.c?f:a,F[0]);
  const liq=EU.deposito+U.otros+U.netas,r=p12/Math.max(1,liq),nv=r<1?['Fuera de la zona','#2f8a4e']:r<2?['En la zona de vulnerabilidad','#c98a00']:['Muy expuesto','#c8321e'];
  $('li-kpis-usd').innerHTML=`<div class="kpi"><small>Pagos en 12 meses</small><b>US$ ${nf((p12+o12)/1000,1)} mil M</b><span>${nf(p12/1000,1)} a bonistas y ${nf(o12/1000,1)} a organismos</span></div>`+
    `<div class="kpi"><small>Colchón más bajo</small><b class="${min.c<0?'neg':''}">US$ ${nf(min.c/1000,1)} mil M</b><span>en ${labL(min.m)}${min.c<0?': faltan dólares, habría que usar reservas del BCRA':''}; hoy US$ ${nf((EU.deposito+U.otros)/1000,1)} mil M</span></div>`+
    `<div class="kpi"><small>¿Puede haber una corrida?</small><b style="color:${nv[1]}">${nv[0]}</b><span>a bonistas vence ${nf(r,1)} veces los dólares propios (colchón + reservas netas de US$ ${nf(U.netas/1000,1)} mil M): Cole y Kehoe</span></div>`;
  $('li-tabla-usd').innerHTML='<tr><th>Mes</th><th class="n">Bonistas</th><th class="n">Organismos</th><th class="n">Intereses bono nuevo</th><th class="n">Refinanciado</th><th class="n">Desembolsos</th><th class="n">Compras al BCRA</th><th class="n">Colchón al cierre</th></tr>'+
    F.map(f=>`<tr><td>${labL(f.m)}</td><td class="n">${nf(f.priv,0)}</td><td class="n">${nf(f.org,0)}</td><td class="n">${nf(f.int,0)}</td><td class="n">${nf(f.ref,0)}</td><td class="n">${nf(f.des,0)}</td><td class="n">${nf(f.compra,0)}</td><td class="n ${f.c<0?'neg':''}">${nf(f.c,0)}</td></tr>`).join('');
  window.DEUDA=window.DEUDA||{};DEUDA.licUSD=F.map(f=>[labL(f.m),f.priv,f.org,+f.int.toFixed(1),+f.ref.toFixed(1),+f.des.toFixed(1),f.compra,+f.c.toFixed(1)])}
function panel(){const R=sel<0?gen:(exc[sel]||gen),es=sel>=0&&exc[sel];
  $('li-quien').innerHTML=sel<0?`<span>Estás cambiando la <b>regla general</b> (todos los meses sin excepción)</span>`:
    `<span>Estás cambiando <b>${labL(sel)}</b></span>${es?'<span class="exc">excepción</span> <button type="button" class="chip" data-acc="quitar">Volver a la regla general</button>':'<small style="opacity:.75">(por ahora usa la regla general: si cambiás algo, queda como excepción)</small>'} <button type="button" class="chip" data-acc="gen">Editar la regla general</button>`;
  const sw=Object.values(R.mix).reduce((a,b)=>a+b,0);
  $('li-roll').value=R.roll;$('li-roll-o').textContent=R.roll+'%';
  INS.forEach(([id])=>{$('li-'+id).value=R.mix[id]||0;$('li-'+id+'-o').textContent=(R.mix[id]||0)+'%'});
  $('li-suma').textContent=sw===100?'':`La mezcla suma ${sw}%: se reparte en proporción.`}
function editar(f){const R=sel<0?gen:(exc[sel]||(exc[sel]={roll:gen.roll,mix:{...gen.mix}}));f(R);panel();dibujar()}
const raiz=$('li');
$('li-ctr').innerHTML=`<label>Se renueva <output id="li-roll-o"></output><input type="range" id="li-roll" min="0" max="150" step="5"><small>% de lo que vence; más de 100% suma pesos al colchón</small></label>`+
  INS.map(([id,n,t,pl])=>`<label>${n} <output id="li-${id}-o"></output><input type="range" id="li-${id}" min="0" max="100" step="5"><small>hoy ${nf(tasa(t,pl),1)}%${t==='cer'?' + CER':t==='dl'?' + dólar':' anual'}</small></label>`).join('');
$('li-pre').innerHTML='<span>Probá:</span>'+Object.entries(PRE).map(([k,[n]])=>`<button type="button" class="chip" data-pre="${k}">${n}</button>`).join('');
raiz.addEventListener('input',e=>{const id=e.target.id||'';if(U&&e.target.dataset.u){U[e.target.dataset.u]=+e.target.value||0;const o=$('li-u-'+e.target.dataset.u+'-o');if(o)o.textContent=e.target.value+(e.target.dataset.u==='roll'?'%':'');dibujar();return}if(id==='li-roll')editar(R=>R.roll=+e.target.value);else if(id.startsWith('li-')&&INS.some(x=>'li-'+x[0]===id))editar(R=>R.mix[id.slice(3)]=+e.target.value);else if(id==='li-col'){colchon0=+e.target.value||0;dibujar()}});
raiz.addEventListener('change',e=>{const m=e.target.dataset.roll;if(m!=null){sel=+m;editar(R=>R.roll=+e.target.value||0)}});
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-pre],[data-acc],[data-esc],[data-vis],g[data-m],tr[data-m]');if(!b||e.target.tagName==='INPUT')return;
  if(b.dataset.pre){editar(R=>R.mix={...PRE[b.dataset.pre][1]})}
  else if(b.dataset.acc==='quitar'){delete exc[sel];panel();dibujar()}
  else if(b.dataset.acc==='gen'){sel=-1;panel();dibujar()}
  else if(b.dataset.vis){raiz.querySelectorAll('[data-vis]').forEach(c=>c.classList.toggle('on',c===b));$('li-pes').hidden=b.dataset.vis!=='pes';$('li-usd').hidden=b.dataset.vis!=='usd';dibujar()}
  else if(b.dataset.esc){esc=b.dataset.esc;raiz.querySelectorAll('[data-esc]').forEach(c=>c.classList.toggle('on',c===b));dibujar()}
  else {sel=+b.dataset.m;panel();dibujar();$('li-quien').scrollIntoView({block:'nearest',behavior:'smooth'})}});
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(dibujar,150)});
panel();dibujar();
})()</script>"""


def seccion(datos: dict | None) -> str:
    if not datos:
        return ""
    c = datos.get("colchon") or {"valor": 0, "fecha": "–"}
    u = datos.get("usd") or {"tasa": 10, "desemb": 0, "netas": 8000, "fecha": "–", "desemb_fuente": ""}
    tasa, des, netas, desf = u["tasa"], u["desemb"], u["netas"], u["desemb_fuente"] or "sin anuncios cargados"
    fusd = u["fecha"][8:10] + "/" + u["fecha"][5:7] if len(u["fecha"]) >= 10 else '–'
    return f"""<style>{ESTILOS}</style><section class="card" id="licitaciones"><div class="eti">Licitaciones</div><h2>¿Cómo se paga lo que vence? Simulador mes a mes</h2>
<p class="lead">Los próximos 24 meses, en pesos y en dólares. Decidí cuánto se renueva de lo que vence y con qué: lo que emitís vuelve a vencer cuando corresponde, con sus intereses, y ahí decidís de nuevo. Lo que no se renueva sale del colchón.</p>
<div id="li">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Armá una regla general (cuánto se renueva y con qué). Para cambiar un mes en particular, tocá su barra o su fila: queda como excepción.</span></div><div><i>→</i><span><b>Qué ves</b>Qué vence cada mes (gris: lo que ya existe; colores: lo que emitiste vos), cómo se va moviendo el colchón de pesos (línea roja) y si en algún mes no alcanza.</span></div></div>
<div class="fila"><span>Escenario:</span><button type="button" class="chip on" data-esc="mercado">Mercado</button><button type="button" class="chip" data-esc="rem">REM</button>
<label style="font-size:12.5px">Colchón de partida: $ <input type="number" id="li-col" value="{c['valor']}" step=".5" style="width:70px"> billones <small style="opacity:.7">(depósitos del Tesoro en el BCRA al {c['fecha'][8:10]}/{c['fecha'][5:7]})</small></label></div>
<div class="fila"><span>Ver:</span><button type="button" class="chip on" data-vis="pes">Pesos</button><button type="button" class="chip" data-vis="usd">Dólares</button></div>
<div id="li-pes">
<div class="edita" id="li-quien"></div>
<div class="fila" id="li-pre"></div>
<div class="ctr" id="li-ctr"></div>
<p class="ds-ref" id="li-suma"></p>
<div class="kpis" id="li-kpis"></div>
<div class="ley"><span><i style="background:#8a8a94"></i>Lo que ya existía</span><span><i style="background:#9cc3ee"></i>LECAP 3m</span><span><i style="background:#5b9be0"></i>LECAP 6m</span><span><i style="background:#2f6fbf"></i>LECAP 12m</span><span><i style="background:#173f78"></i>BONCAP 24m</span><span><i style="background:#e3a64a"></i>CER 12m</span><span><i style="background:#b45309"></i>CER 24m</span><span><i style="background:#7b3fa0"></i>Dólar linked 6m</span><span><i style="background:var(--pierde);height:3px"></i>Colchón</span><span>· billones de pesos de cada mes</span></div>
<div id="li-graf"></div>
<p class="ds-ref" id="li-macro"></p>
<h3>¿Cuánto cuesta y qué tan riesgoso es tu plan?</h3>
<p class="ds-ref">Tu plan contra otras formas de renovar lo mismo (con el mismo % de renovación, sin tus excepciones). <b>Costo</b>: intereses de lo que se emite en los 24 meses, en pesos de hoy (descontada la inflación). <b>Riesgo</b>: cuánto más cuesta si la inflación y el dólar suben 10 puntos más por año y las tasas de emisión 5 puntos más el primer año. <b>Riesgo de refinanciamiento</b>: cuánto hay que salir a licitar por mes. En verde, lo mejor de cada columna: en general hay que elegir, porque lo corto es más barato y más riesgoso para renovar, y lo largo al revés.</p>
<div class="tabla"><table id="li-comp"></table></div>
<details class="detalle" open><summary>Mes a mes (podés cambiar el % de cada mes en la tabla)</summary><div class="tabla"><table id="li-tabla"></table></div></details>
</div>
<div id="li-usd" hidden>
<div class="ctr"><label>Se refinancia con un bono nuevo <output id="li-u-roll-o">0%</output><input type="range" data-u="roll" min="0" max="100" step="5" value="0"><small>% de lo que se paga a bonistas; el resto sale del colchón</small></label>
<label>Tasa del bono nuevo (%)<input type="number" data-u="tasa" value="{tasa}" step=".5"><small>riesgo país + Treasury de hoy; intereses mensuales</small></label>
<label>Desembolsos de organismos 2027 (US$ M)<input type="number" data-u="des27" value="{des}" step="250"><small>parte de la Nación; repartido en el año</small></label>
<label>Desembolsos 2028 (US$ M)<input type="number" data-u="des28" value="0" step="250"><small>completar si hay anuncios</small></label>
<label>Compras al BCRA por mes (US$ M)<input type="number" data-u="compra" value="0" step="100"><small>se pagan con pesos del colchón de pesos</small></label>
<label>Otros dólares del Tesoro (US$ M)<input type="number" data-u="otros" value="0" step="250"><small>fuera de la cuenta en el BCRA (Banco Nación)</small></label>
<label>Reservas netas (US$ M)<input type="number" data-u="netas" value="{netas}" step="500"><small>solo para medir la vulnerabilidad; el BCRA no las publica</small></label></div>
<div class="kpis" id="li-kpis-usd"></div>
<div class="ley"><span><i style="background:#1f5fa8"></i>Bonistas</span><span><i style="background:#b45309"></i>Organismos</span><span><i style="background:#7b3fa0"></i>Intereses del bono nuevo</span><span><i style="background:var(--pierde);height:3px"></i>Colchón (depósitos del Tesoro en dólares)</span><span>· miles de millones de US$</span></div>
<div id="li-graf-usd"></div>
<details class="detalle"><summary>Mes a mes, en millones de US$</summary><div class="tabla"><table id="li-tabla-usd"></table></div></details>
</div>
<p class="mut">Vencimientos: stock al día en pesos, CER y dólar linked sin la deuda dentro del Estado (Secretaría de Finanzas y comunicados de licitación hasta el {datos.get('ultima') or '–'}). El stock está a valor de mercado de hoy; para saber cuánto se paga al vencer se lo lleva a esa fecha con la tasa de la curva para su plazo (y la inflación o la devaluación del escenario en CER y dólar linked): es una aproximación.
Lo que se emite: cada mes, lo que vence por el % que se renueva, repartido según la mezcla, a la tasa de hoy de la curva para ese plazo (tasa fija: LECAP y BONCAP; CER: tasa real + inflación; dólar linked: tasa + devaluación). Vuelve a vencer al cumplir el plazo, con sus intereses. Las LECAP pagan todo al vencer (capitalizan).
Dólares: pagos de capital e intereses de los bonos con privados bono por bono y perfil oficial de organismos (si falta el dato, el del mismo mes de años anteriores); colchón: depósitos del Tesoro en dólares en el BCRA al {fusd}. Desembolsos: {desf}. El bono nuevo paga intereses todos los meses y no vence dentro de los 24 meses.
Zona de vulnerabilidad (Cole y Kehoe 2000): lo que vence con bonistas en 12 meses contra los dólares propios (colchón + reservas netas); si es más, una corrida es posible aunque nada cambie. Dice cuándo es posible, no si va a pasar.
Colchón de pesos: depósitos del Tesoro en pesos en el BCRA; baja con lo que no se renueva y sube si se renueva más de lo que vence. No incluye el superávit primario, los cupones de BONCAP y CER antes del vencimiento, ni las compras de dólares del Tesoro. Las tasas de emisión no cambian con lo que se emite; en la realidad, emitir mucho de un plazo sube su tasa.</p>
</div>
<script type="application/json" id="li-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}</section>"""
