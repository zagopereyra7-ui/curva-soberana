"""Página docs/escenarios.html: escenarios macro con supuestos, ecuaciones estimadas, errores correlacionados y Monte Carlo.
El motor de simulación corre en el navegador (los supuestos se cambian y el resultado se recalcula al instante);
las estimaciones vienen de escenarios.calcular()."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).parent

ESTILOS = r"""
#esc .chip{font:inherit;font-size:12.5px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--fg);cursor:pointer}
#esc .chip.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#esc .fila{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0}
#esc .fila>span:first-child{font-size:12.5px;color:var(--mut);min-width:120px}
#esc .lay{display:grid;grid-template-columns:330px 1fr;gap:20px;align-items:start}
@media(max-width:960px){#esc .lay{grid-template-columns:1fr}}
#esc .panel{position:sticky;top:64px;max-height:calc(100vh - 80px);overflow:auto;border:1px solid var(--line);border-radius:14px;padding:12px 14px;background:var(--card)}
@media(max-width:960px){#esc .panel{position:static;max-height:none}}
#esc .panel h4{margin:14px 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.05em;color:var(--mut)}
#esc .panel h4:first-child{margin-top:0}
#esc .panel label{display:block;font-size:12.5px;margin:6px 0}
#esc .panel input[type=number]{width:72px;font:inherit;font-size:12.5px;padding:3px 6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
#esc .panel small{display:block;color:var(--mut);font-size:11.5px;line-height:1.35}
#esc .sub{margin:4px 0 2px 2px;padding-left:8px;border-left:2px solid var(--line)}
#esc .graf{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
#esc .g{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:var(--card)}
#esc .g h5{margin:0 0 2px;font-size:13.5px}#esc .g p{margin:0 0 4px;font-size:12px;color:var(--mut)}
#esc svg text{fill:var(--mut);font-size:10.5px}
#esc .kpis{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
#esc .kpi b{font-size:20px}
#esc .prob{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px}
#esc .prob div{border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:13px;background:var(--card)}
#esc .prob b{font-size:18px;display:block}
#esc .prob input{width:64px;font:inherit;font-size:12.5px;padding:2px 5px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
#esc .txt{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card);font-size:14px;line-height:1.55}
#esc .txt p{margin:0 0 6px}
#esc .hm td{width:38px;height:26px;text-align:center;font-size:10px;padding:0}
#esc .estado{font-size:12px;color:var(--mut);margin:4px 0}
#esc details.det>summary{cursor:pointer;font-weight:600;margin:14px 0 6px}
#esc .bad{color:var(--pierde);font-weight:600}
"""

SCRIPT = r"""<script>(()=>{
const R=JSON.parse(document.getElementById('esc-datos').textContent),$=id=>document.getElementById(id);
const nf=(v,d=1)=>v==null||!isFinite(v)?'–':(+v).toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const at=h=>String(h).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const MES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
const E0=R.estado,[y0,m0]=E0.mes.split('-').map(Number);
const mesDe=k=>{const t=m0-1+k;return [y0+Math.floor(t/12),((t%12)+12)%12+1]};       // k=1: el mes siguiente al último dato
const lab=k=>{const [y,m]=mesDe(k);return MES[m-1]+" '"+String(y).slice(2)};
const key=k=>{const [y,m]=mesDe(k);return y+'-'+String(m).padStart(2,'0')};
// ---------- supuestos ----------
const ST={reg:'r2426',H:24,N:1500,dolar:'modelo',crawl:1.5,salto:0,mesSalto:3,tasa:'modelo',tfija:25,rstar:5,meta:15,
  embi:'modelo',embiObj:600,embiMeses:12,compras:null,mundo:'normal',param:{},incPar:true,colas:true,umb:{inf:25,tc:2500,br:20}};
const CAL=R.calibracion;
Object.keys(CAL).forEach(k=>ST.param[k]={f:CAL[k].defecto||'historia',v:null});
// ---------- números aleatorios con semilla (mismos sorteos al cambiar supuestos: las diferencias son por los supuestos) ----------
function rng(seed){let a=seed>>>0;return()=>{a+=0x6D2B79F5;let t=a;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return((t^t>>>14)>>>0)/4294967296}}
function normal(r){let u=0,v=0;while(!u)u=r();while(!v)v=r();return Math.sqrt(-2*Math.log(u))*Math.cos(2*Math.PI*v)}
const DF=5,TESC=Math.sqrt((DF-2)/DF);
function shock(r){const z=normal(r);if(!ST.colas)return z;let c=0;for(let k=0;k<DF;k++){const q=normal(r);c+=q*q}return z/Math.sqrt(c/DF)*TESC}
function chol(A){const n=A.length,L=A.map(()=>Array(n).fill(0));for(let i=0;i<n;i++)for(let j=0;j<=i;j++){let s=A[i][j];for(let k=0;k<j;k++)s-=L[i][k]*L[j][k];L[i][j]=i===j?Math.sqrt(Math.max(s,1e-9)):s/L[j][j]}return L}
// ---------- motor ----------
function coef(eq,P){const e=P.eq[eq],b={};e.x.forEach((x,i)=>b[x]=e.b[i]);return b}
function override(eq,b){Object.entries(CAL).forEach(([k,c])=>{if(c.eq!==eq)return;const p=ST.param[k];if(p.f==='historia')return;
  b[c.x]=p.f==='propio'?p.v:c.teoria[+p.f.slice(1)][1]})}
function pv(b,v){let s=0;for(const k in b)s+=b[k]*(k==='c'?1:(v[k]??0));return s}
function simular(){
  const P=R.regimenes[ST.reg],EQ=['embi','dev','br','pi','i','g','w'],ORD=['dvix','dust','dsoja','dres','embi','dev','br','pi','i','g','w'];
  const oi={};P.orden.forEach((v,i)=>oi[v]=i);
  // matriz de correlación en el orden de cálculo (si a un régimen le falta una ecuación, ese error va independiente)
  const C=ORD.map(a=>ORD.map(b=>a===b?1:(oi[a]!=null&&oi[b]!=null?P.corr[oi[a]][oi[b]]:0)));
  const L=chol(C);
  const sig={dvix:P.ext.dvix.s,dust:P.ext.dust.s,dsoja:P.ext.dsoja.s,dres:P.ext.dres.s};EQ.forEach(e=>sig[e]=P.eq[e].s);
  const B0={};EQ.forEach(e=>{B0[e]=coef(e,P)});
  const LV={};EQ.forEach(e=>{LV[e]=chol(P.eq[e].V)});
  const H=ST.H,N=ST.N,r=rng(12345);
  const res0=E0.reservas[1],compras=ST.compras??Math.round(P.ext.dres.media*res0/100/50)*50;
  // mundo: caminos fijos de las externas (en 3 meses) o aleatorio
  const MUNDO={normal:null,riskoff:{vix:35,ust:-.5,soja:-20},tasas:{vix:24,ust:1.5,soja:-5},favorable:{vix:13,ust:-.5,soja:15}}[ST.mundo];
  const histPi=Object.keys(R.historia).sort().filter(m=>m<=E0.mes).slice(-11).map(m=>R.historia[m].pi);
  const histG=Object.keys(R.historia).sort().filter(m=>R.historia[m].g!=null).slice(-11).map(m=>R.historia[m].g);
  const V=['inf12','pim','tc','blue','br','i','embi','act12','salr','res'];
  const out={};V.forEach(v=>out[v]=Array.from({length:H},()=>new Float64Array(N)));
  for(let n=0;n<N;n++){
    // parámetros del camino: estimados + incertidumbre (normal con la varianza de la estimación), y después los que elige el analista
    const B={};EQ.forEach(e=>{const b={...B0[e]};if(ST.incPar){const x=P.eq[e].x,zz=x.map(()=>normal(r)),l=LV[e];x.forEach((k,i)=>{let s=0;for(let j=0;j<=i;j++)s+=l[i][j]*zz[j];b[k]+=s})}override(e,b);B[e]=b});
    let s={pi_1:E0.pi_1,pi_2:E0.pi_2,dev_1:E0.dev_1,br_1:E0.br_1,i_1:E0.i_1,g_1:E0.g_1,dres_1:0,lvix:Math.log(E0.vix[1]),lembi:Math.log(E0.embi[1]),ltc:Math.log(E0.tc[1]),res:res0,lsal:0,lp:0};
    const pis=histPi.slice(),gs=histG.slice();
    for(let k=0;k<H;k++){
      const z=Array(ORD.length).fill(0),v={pi_1:s.pi_1,pi_2:s.pi_2,dev_1:s.dev_1,br_1:s.br_1,i_1:s.i_1,g_1:s.g_1,dres_1:s.dres_1,rr_1:s.i_1/12-s.pi_1};
      // fija el valor de la variable j: politica = sin información sobre los otros shocks; mercado = condiciona (acotado a ±3 desvíos)
      const fijar=(j,val,pred,tipo)=>{if(tipo==='politica'){z[j]=0;return val}let u=(val-pred)/sig[ORD[j]];let a=0;for(let q=0;q<j;q++)a+=L[j][q]*z[q];z[j]=Math.max(-3,Math.min(3,(u-a)/L[j][j]));return val};
      const libre=(j,pred)=>{z[j]=shock(r);let a=0;for(let q=0;q<=j;q++)a+=L[j][q]*z[q];return pred+sig[ORD[j]]*a};
      // externas
      const tr=Math.min(1,(k+1)/3),trP=Math.min(1,k/3);
      if(MUNDO){const lv=Math.log(19)+(Math.log(MUNDO.vix)-Math.log(19))*tr,lvP=Math.log(19)+(Math.log(MUNDO.vix)-Math.log(19))*trP;
        v.dvix=fijar(0,k===0?100*(lv-s.lvix):100*(lv-lvP),0,'politica');v.dust=fijar(1,k<3?MUNDO.ust/3:0,0,'politica');v.dsoja=fijar(2,k<3?MUNDO.soja/3:0,0,'politica')}
      else{v.dvix=libre(0,10*(Math.log(19)-s.lvix)*100/10*.1);v.dust=libre(1,0);v.dsoja=libre(2,0)}
      s.lvix+=v.dvix/100;
      v.dres=libre(3,100*compras/s.res);
      // riesgo país
      const pe=pv(B.embi,v);
      if(ST.embi==='camino'){const obj=Math.log(ST.embiObj),dif=(obj-Math.log(E0.embi[1]))/ST.embiMeses;v.dembi=fijar(4,k<ST.embiMeses?100*dif:0,pe,'mercado')}else v.dembi=libre(4,pe);
      // dólar oficial
      const pd=pv(B.dev,v);
      if(ST.salto&&k===ST.mesSalto-1)v.dev=fijar(5,100*Math.log(1+ST.salto/100),pd,'politica');
      else if(ST.dolar==='crawl')v.dev=fijar(5,100*Math.log(1+ST.crawl/100),pd,'politica');
      else if(ST.dolar==='ppa')v.dev=fijar(5,s.pi_1,pd,'politica');
      else v.dev=libre(5,pd);
      // brecha (no baja de −5%: el blue casi nunca queda muy por debajo del oficial)
      v.br=Math.max(-5,libre(6,pv(B.br,v)));v.dbr=v.br-s.br_1;
      // inflación (no baja de −1% mensual)
      v.pi=Math.max(-1,libre(7,pv(B.pi,v)));
      // tasa
      const pi_=pv(B.i,v);
      if(ST.tasa==='fija')v.i=fijar(8,ST.tfija,pi_,'politica');
      else if(ST.tasa==='taylor'){const p3=(v.pi+s.pi_1+s.pi_2)/3,pe12=(Math.pow(1+p3/100,12)-1)*100,obj=ST.rstar+pe12+.5*(pe12-ST.meta);v.i=fijar(8,Math.max(0,.7*s.i_1+.3*obj),pi_,'politica')}
      else v.i=Math.max(0,libre(8,pi_));
      v.g=libre(9,pv(B.g,v));
      v.w=libre(10,pv(B.w,v));
      // acumular
      s.lembi+=v.dembi/100;s.ltc+=v.dev/100;s.res*=Math.exp(v.dres/100);s.lsal+=(v.w-100*Math.log(1+v.pi/100))/100;
      pis.push(v.pi);if(pis.length>12)pis.shift();gs.push(v.g);if(gs.length>12)gs.shift();
      const tc=Math.exp(s.ltc);
      out.inf12[k][n]=(pis.reduce((a,b)=>a*(1+b/100),1)-1)*100;out.pim[k][n]=v.pi;out.tc[k][n]=tc;out.blue[k][n]=tc*(1+v.br/100);out.br[k][n]=v.br;
      out.i[k][n]=v.i;out.embi[k][n]=Math.exp(s.lembi);out.act12[k][n]=(Math.exp(gs.reduce((a,b)=>a+b,0)/100)-1)*100;out.salr[k][n]=100*Math.exp(s.lsal);out.res[k][n]=s.res/1000;
      s={...s,pi_2:s.pi_1,pi_1:v.pi,dev_1:v.dev,br_1:v.br,i_1:v.i,g_1:v.g,dres_1:v.dres};
    }
  }
  const pc=(a,q)=>a[Math.min(a.length-1,Math.max(0,Math.round(q*(a.length-1))))];
  const Q={};V.forEach(v=>Q[v]=out[v].map(a=>{const b=Float64Array.from(a).sort();return [pc(b,.1),pc(b,.25),pc(b,.5),pc(b,.75),pc(b,.9)]}));
  return {Q,raw:out,compras}}
// ---------- gráficos de abanico ----------
const SER=[['inf12','Inflación interanual','%',1,'pi'],['tc','Dólar oficial','$',0,'tc'],['br','Brecha con el blue','%',0,'br'],['i','Tasa (BADLAR, TNA)','%',1,'i'],
  ['embi','Riesgo país','pb',0,'embi'],['act12','Actividad: variación interanual','%',1,'g'],['salr','Salario real (hoy = 100)','',1,null],['res','Reservas brutas','mil M US$',1,'res']];
function histSerie(v){const desde=key(-14),ks=Object.keys(R.historia).sort().filter(m=>m>=desde&&m<=E0.mes),H=R.historia;
  if(v==='inf12'){const all=Object.keys(H).sort().filter(m=>H[m].pi!=null);return ks.map(m=>{const i=all.indexOf(m);if(i<11)return null;return [m,(all.slice(i-11,i+1).reduce((a,q)=>a*(1+H[q].pi/100),1)-1)*100]}).filter(Boolean)}
  if(v==='act12'){const all=Object.keys(H).sort().filter(m=>H[m].g!=null);return ks.filter(m=>H[m].g!=null).map(m=>{const i=all.indexOf(m);return i<11?null:[m,(Math.exp(all.slice(i-11,i+1).reduce((a,q)=>a+H[q].g,0)/100)-1)*100]}).filter(Boolean)}
  const f={tc:'tc',br:'br',i:'i',embi:'embi',res:'res'}[v];if(!f)return [];return ks.filter(m=>H[m][f]!=null).map(m=>[m,v==='res'?H[m][f]/1000:H[m][f]])}
function remSerie(v){if(!R.rem)return {};const o={};if(v==='tc')Object.entries(R.rem.tc).forEach(([k,x])=>{if(/^\d{4}-\d{2}$/.test(k))o[k]=x});return o}
const mi=s=>{const [y,m]=s.split('-').map(Number);return (y-y0)*12+(m-m0)};
function abanico(S,[v,tit,u,d]){const Q=S.Q[v],h=histSerie(v),rm=remSerie(v),W=330,Hh=170,ml=44,mr=8,mt=8,mb=20;
  const xs0=h.length?mi(h[0][0]):0,x1=ST.H;const vals=Q.flatMap(q=>[q[0],q[4]]).concat(h.map(p=>p[1])).concat(Object.values(rm));
  let y0_=Math.min(...vals),y1_=Math.max(...vals);const pad=(y1_-y0_)*.08||1;y0_-=pad;y1_+=pad;
  const X=k=>ml+(k-xs0)/(x1-xs0)*(W-ml-mr),Y=q=>mt+(y1_-q)/(y1_-y0_)*(Hh-mt-mb);
  let s=`<svg viewBox="0 0 ${W} ${Hh}" style="width:100%;height:auto">`;
  const paso=(()=>{const r=(y1_-y0_)/4,p=Math.pow(10,Math.floor(Math.log10(r))),f=r/p;return (f<1.5?1:f<3?2:f<7?5:10)*p})();
  for(let q=Math.ceil(y0_/paso)*paso;q<=y1_;q+=paso)s+=`<line x1="${ml}" x2="${W-mr}" y1="${Y(q)}" y2="${Y(q)}" stroke="currentColor" opacity=".07"/><text x="${ml-4}" y="${Y(q)+3}" text-anchor="end">${nf(q,paso<1?1:0)}</text>`;
  const sx=x1-xs0>30?12:6;for(let k=0;k>=xs0;k-=sx)if(k<0)s+=`<text x="${X(k)}" y="${Hh-6}" text-anchor="middle">${lab(k)}</text>`;for(let k=0;k<=x1;k+=sx)s+=`<text x="${X(k)}" y="${Hh-6}" text-anchor="middle">${lab(k)}</text>`;
  s+=`<line x1="${X(0)}" x2="${X(0)}" y1="${mt}" y2="${Hh-mb}" stroke="currentColor" opacity=".25" stroke-dasharray="3 3"/>`;
  const band=(a,b,op)=>`<path d="M${Q.map((q,k)=>X(k+1)+','+Y(q[a])).join('L')}L${Q.map((q,k)=>X(k+1)+','+Y(q[b])).reverse().join('L')}Z" fill="var(--acento)" opacity="${op}"/>`;
  s+=band(0,4,.14)+band(1,3,.22);
  if(h.length)s+=`<polyline fill="none" stroke="var(--fg)" stroke-width="1.6" points="${h.map(p=>X(mi(p[0]))+','+Y(p[1])).join(' ')}"/>`;
  s+=`<polyline fill="none" stroke="var(--acento)" stroke-width="2" points="${(h.length?[[0,h[h.length-1][1]]]:[]).concat(Q.map((q,k)=>[k+1,q[2]])).map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  Object.entries(rm).forEach(([m,x])=>{const k=mi(m);if(k>=1&&k<=x1)s+=`<circle cx="${X(k)}" cy="${Y(x)}" r="2.6" fill="#c98a00"/>`});
  Q.forEach((q,k)=>{const w=(W-ml-mr)/(x1-xs0);s+=`<rect x="${X(k+1)-w/2}" y="${mt}" width="${w}" height="${Hh-mt-mb}" fill="transparent" data-tip="${at('<b>'+lab(k+1)+'</b> · '+tit+'<br>mediana '+nf(q[2],d)+' '+u+'<br>50% de los casos: '+nf(q[1],d)+' a '+nf(q[3],d)+'<br>80%: '+nf(q[0],d)+' a '+nf(q[4],d)+(rm[key(k+1)]!=null?'<br>REM: '+nf(rm[key(k+1)],d):''))}"/>`});
  return s+'</svg>'}
// ---------- resultados ----------
let SIM=null;
function correr(){const t0=performance.now();SIM=simular();$('esc-tiempo').textContent=`${nf(ST.N,0)} caminos simulados en ${nf((performance.now()-t0)/1000,1)} s · compras de reservas supuestas US$ ${nf(SIM.compras,0)} M por mes`;pintar()}
function pintar(){const S=SIM,Q=S.Q,k12=Math.min(11,ST.H-1),q=v=>Q[v][k12];
  const rng_=(v,d,u)=>`${nf(q(v)[0],d)}${u} a ${nf(q(v)[4],d)}${u}`;
  $('esc-kpis').innerHTML=[['inf12','Inflación a 12 meses',1,'%'],['tc','Dólar oficial en 12 meses',0,''],['br','Brecha',0,'%'],['i','Tasa BADLAR',1,'%'],['embi','Riesgo país',0,' pb'],['act12','Actividad interanual',1,'%'],['salr','Salario real (hoy 100)',1,'']].map(([v,t,d,u])=>
    `<div class="kpi"><small>${t} (${lab(k12+1)})</small><b>${v==='tc'?'$ ':''}${nf(q(v)[2],d)}${u}</b><span>80% de los casos: ${rng_(v,d,u)}</span></div>`).join('');
  $('esc-graf').innerHTML=SER.map(x=>`<div class="g"><h5>${x[1]}</h5><p>${x[2]||'índice'} · negro: dato; azul: mediana; bandas: 50% y 80% de los caminos${x[0]==='tc'&&R.rem?'; puntos: REM':''}</p>${abanico(S,x)}</div>`).join('');
  // fin de año
  const dic=[];for(let k=1;k<=ST.H;k++)if(mesDe(k)[1]===12)dic.push(k);
  const remA=(v,y)=>!R.rem?null:v==='inf12'?R.rem.ipc[y]:v==='tc'?R.rem.tc[y]:null;
  $('esc-anual').innerHTML='<tr><th>Variable</th>'+dic.map(k=>`<th class="n">Dic ${mesDe(k)[0]}<br><small>mediana (80%)</small></th><th class="n">REM</th>`).join('')+'</tr>'+
    SER.map(([v,t,u,d])=>`<tr><td>${t}</td>`+dic.map(k=>{const x=Q[v][k-1],r=remA(v,String(mesDe(k)[0]));return `<td class="n"><b>${nf(x[2],d)}</b> <small class="mut">(${nf(x[0],d)} a ${nf(x[4],d)})</small></td><td class="n">${r!=null?nf(r,d):'–'}</td>`}).join('')+'</tr>').join('');
  probs();texto();
  window.DEUDA=window.DEUDA||{};DEUDA.esc={st:JSON.parse(JSON.stringify(ST)),Q,meses:Array.from({length:ST.H},(_,k)=>key(k+1))}}
function probs(){const S=SIM,k12=Math.min(11,ST.H-1),N=ST.N,p=(v,f)=>{let c=0;const a=S.raw[v][k12];for(let n=0;n<N;n++)if(f(a[n]))c++;return c/N*100};
  const sal=p('salr',x=>x<100),br=p('br',x=>x>ST.umb.br),inf=p('inf12',x=>x<ST.umb.inf),tc=p('tc',x=>x>ST.umb.tc);
  let maxbr=0;{const a=S.raw.br;for(let n=0;n<N;n++){for(let k=0;k<ST.H;k++)if(a[k][n]>ST.umb.br){maxbr++;break}}}
  $('esc-prob').innerHTML=`<div>Inflación a 12 meses menor a <input type="number" data-u="inf" value="${ST.umb.inf}">%<b>${nf(inf,0)}%</b></div>
  <div>Dólar oficial en 12 meses mayor a $ <input type="number" data-u="tc" value="${ST.umb.tc}" step="100"><b>${nf(tc,0)}%</b></div>
  <div>Brecha mayor a <input type="number" data-u="br" value="${ST.umb.br}">% en 12 meses<b>${nf(br,0)}%</b><small class="mut">en algún mes de los ${ST.H}: ${nf(maxbr/N*100,0)}%</small></div>
  <div>El salario real cae en 12 meses<b>${nf(sal,0)}%</b></div>`}
function texto(){const Q=SIM.Q,k=Math.min(11,ST.H-1),q=v=>Q[v][k],P=R.regimenes[ST.reg];
  const sup=[];sup.push(`parámetros del régimen "${P.nombre}"`);
  sup.push(ST.dolar==='crawl'?`dólar oficial con crawling de ${nf(ST.crawl,1)}% mensual`:ST.dolar==='ppa'?'dólar oficial que acompaña la inflación (tipo de cambio real constante)':'dólar oficial según su comportamiento histórico');
  if(ST.salto)sup.push(`salto cambiario de ${nf(ST.salto,0)}% en ${lab(ST.mesSalto)}`);
  sup.push(ST.tasa==='fija'?`tasa fija en ${nf(ST.tfija,0)}%`:ST.tasa==='taylor'?`tasa con regla de Taylor (meta ${nf(ST.meta,0)}%, tasa real neutral ${nf(ST.rstar,0)}%)`:'tasa según su comportamiento histórico');
  if(ST.embi==='camino')sup.push(`riesgo país hacia ${nf(ST.embiObj,0)} pb en ${ST.embiMeses} meses`);
  sup.push(`compras de reservas de US$ ${nf(SIM.compras,0)} M por mes`);
  sup.push({normal:'contexto internacional aleatorio',riskoff:'crisis global (VIX 35, tasa de EE.UU. −0,5 puntos, soja −20%)',tasas:'suba de tasas en EE.UU. (+1,5 puntos a 10 años)',favorable:'contexto internacional favorable (VIX 13, soja +15%)'}[ST.mundo]);
  const ov=Object.entries(ST.param).filter(([,p])=>p.f!=='historia').map(([k,p])=>CAL[k].nombre.toLowerCase()+' = '+nf(p.f==='propio'?p.v:CAL[k].teoria[+p.f.slice(1)][1],2));
  if(ov.length)sup.push('con '+ov.join(', '));
  const r=R.rem&&R.rem.ipc['12m'];
  const f=[`Supuestos: ${sup.join('; ')}.`,
    `A ${lab(k+1)}, la inflación interanual queda en ${nf(q('inf12')[2],1)}% en el caso central, con 80% de probabilidad entre ${nf(q('inf12')[0],0)}% y ${nf(q('inf12')[4],0)}%${r?` (el REM espera ${nf(r.valor,1)}% a ${r.hasta})`:''}.`,
    `El dólar oficial termina en $ ${nf(q('tc')[2],0)} (entre $ ${nf(q('tc')[0],0)} y $ ${nf(q('tc')[4],0)}) y la brecha en ${nf(q('br')[2],0)}%. La BADLAR, en ${nf(q('i')[2],1)}%, y el riesgo país, en ${nf(q('embi')[2],0)} pb.`,
    `La actividad crece ${nf(q('act12')[2],1)}% interanual y el salario real queda en ${nf(q('salr')[2],1)} (hoy = 100).`];
  $('esc-txt').innerHTML=f.map(x=>'<p>'+x+'</p>').join('')}
// ---------- panel de supuestos ----------
function panel(){const P=R.regimenes[ST.reg],ch=(g,v,t)=>`<button type="button" class="chip${ST[g]===v?' on':''}" data-g="${g}" data-v="${v}">${t}</button>`;
  const compras=ST.compras??Math.round(P.ext.dres.media*E0.reservas[1]/100/50)*50;
  let h=`<h4>¿De qué período salen las relaciones?</h4><div class="fila">${Object.entries(R.regimenes).map(([k,r])=>ch('reg',k,r.nombre)).join('')}</div>
  <small>Cada período tiene su traslado del dólar a precios, su inercia, etc. Los períodos cortos se apoyan en toda la historia (24 meses de peso).</small>
  <h4>Dólar oficial</h4><div class="fila">${ch('dolar','modelo','Como en el período')}${ch('dolar','crawl','Crawling fijo')}${ch('dolar','ppa','Acompaña la inflación')}</div>
  ${ST.dolar==='crawl'?`<label class="sub">Crawling mensual <input type="number" data-n="crawl" value="${ST.crawl}" step=".25">%<small>la presión que no va al oficial se va a la brecha</small></label>`:''}
  <label>Salto cambiario <input type="number" data-n="salto" value="${ST.salto}" step="5">% en el mes <input type="number" data-n="mesSalto" value="${ST.mesSalto}" min="1" max="${ST.H}" style="width:48px"><small>0 = sin salto. Los saltos son decisiones de política: el modelo no los genera solo.</small></label>
  <h4>Tasa de interés</h4><div class="fila">${ch('tasa','modelo','Como en el período')}${ch('tasa','taylor','Regla de Taylor')}${ch('tasa','fija','Fija')}</div>
  ${ST.tasa==='fija'?`<label class="sub">BADLAR <input type="number" data-n="tfija" value="${ST.tfija}" step="1">% TNA</label>`:''}
  ${ST.tasa==='taylor'?`<label class="sub">Meta de inflación <input type="number" data-n="meta" value="${ST.meta}" step="1">% · tasa real neutral <input type="number" data-n="rstar" value="${ST.rstar}" step=".5">%<small>tasa = neutral + inflación esperada + 0,5 × (inflación − meta), con suavizado (Taylor 1993)</small></label>`:''}
  <h4>Riesgo país</h4><div class="fila">${ch('embi','modelo','Como en el período')}${ch('embi','camino','Mi camino')}</div>
  ${ST.embi==='camino'?`<label class="sub">Llega a <input type="number" data-n="embiObj" value="${ST.embiObj}" step="50"> pb en <input type="number" data-n="embiMeses" value="${ST.embiMeses}" min="1" max="${ST.H}" style="width:48px"> meses<small>hoy ${nf(E0.embi[1],0)} pb. Lo demás se ajusta: si baja, suele bajar el dólar y la brecha (correlación histórica).</small></label>`:''}
  <h4>Reservas</h4><label>Compras netas por mes US$ <input type="number" data-n="compras" value="${compras}" step="100"> M<small>por defecto, el promedio del período (${nf(P.ext.dres.media,1)}% por mes)</small></label>
  <h4>Contexto internacional</h4><div class="fila">${ch('mundo','normal','Aleatorio')}${ch('mundo','riskoff','Crisis global')}${ch('mundo','tasas','Suben las tasas de EE.UU.')}${ch('mundo','favorable','Favorable')}</div><small>En 3 meses. Crisis global: VIX 35, huida a la calidad (tasa de EE.UU. −0,5), soja −20%. Suba de tasas: tasa a 10 años +1,5 puntos, VIX 24, soja −5%. Favorable: VIX 13, soja +15%.</small>
  <h4>Parámetros clave: ¿historia o teoría?</h4>`;
  Object.entries(CAL).forEach(([k,c])=>{const p=ST.param[k],est=P.eq[c.eq],ix=est.x.indexOf(c.x),hv=est.b[ix];
    h+=`<label>${c.nombre}<div class="fila"><button type="button" class="chip${p.f==='historia'?' on':''}" data-p="${k}" data-f="historia">Historia: ${nf(hv,2)}</button>${c.teoria.map(([n,x],i)=>`<button type="button" class="chip${p.f==='t'+i?' on':''}" data-p="${k}" data-f="t${i}" title="${at(n)}">${n.split(' (')[0]}${c.teoria.length>1?' ('+n.split(' (')[1]:''}: ${nf(x,2)}${c.defecto==='t'+i?' ✓':''}</button>`).join('')}<button type="button" class="chip${p.f==='propio'?' on':''}" data-p="${k}" data-f="propio">Propio</button>${p.f==='propio'?`<input type="number" data-pv="${k}" value="${p.v??hv.toFixed(2)}" step=".05">`:''}</div><small>${c.nota}</small></label>`});
  h+=`<h4>Simulación</h4><div class="fila"><span>Horizonte</span>${[12,24,36].map(x=>`<button type="button" class="chip${ST.H===x?' on':''}" data-h="${x}">${x} meses</button>`).join('')}</div>
  <label><input type="checkbox" data-c="incPar" ${ST.incPar?'checked':''}> Incluir la incertidumbre de los parámetros<small>cada camino usa coeficientes sorteados según su error de estimación</small></label>
  <label><input type="checkbox" data-c="colas" ${ST.colas?'checked':''}> Colas gruesas (t de Student, 5 g.l.)<small>en Argentina los meses extremos son más frecuentes que en una normal</small></label>
  <div class="fila"><button type="button" class="chip" id="esc-reset">Volver a los supuestos por defecto</button></div>`;
  $('esc-panel').innerHTML=h}
// ---------- transparencia: ecuaciones, correlaciones, backtest ----------
function modelo(){const P=R.regimenes[ST.reg],TIT={embi:'Riesgo país (var. % mensual)',dev:'Dólar oficial (devaluación mensual %)',br:'Brecha (%)',pi:'Inflación mensual (%)',i:'Tasa BADLAR (TNA)',g:'Actividad (var. % mensual)',w:'Salarios (var. % mensual)'};
  $('esc-ec').innerHTML=Object.entries(P.eq).map(([eq,e])=>`<tr><td colspan="4" style="padding-top:10px"><b>${TIT[eq]}</b> <small class="mut">${e.prestada?'sin datos en este período: se usa toda la historia':`${e.n} meses (${e.desde} a ${e.hasta})`} · error típico ${nf(e.s,2)} · R² ${nf(e.r2,2)}</small></td></tr>`+
    e.x.map((x,i)=>{const t=e.b[i]/(e.se[i]||1),c=Object.entries(CAL).find(([,c])=>c.eq===eq&&c.x===x);return `<tr><td>${R.nombres[x]||x}${c&&ST.param[c[0]].f!=='historia'?' <small class="bad">(reemplazado por el supuesto)</small>':''}</td><td class="n">${nf(e.b[i],3)}</td><td class="n">${nf(e.se[i],3)}</td><td class="n">${Math.abs(t)>=2?'sí':Math.abs(t)>=1.65?'débil':'<span class="mut">no</span>'}</td></tr>`}).join('')).join('');
  const NOM={dvix:'VIX',dust:'Tasa EE.UU.',dsoja:'Soja',dres:'Reservas',embi:'Riesgo país',dev:'Dólar',br:'Brecha',pi:'Inflación',i:'Tasa',g:'Actividad',w:'Salarios'};
  const o=P.orden,col=r=>{const a=Math.min(1,Math.abs(r));return r>0?`rgba(200,50,30,${a*.85})`:`rgba(30,100,200,${a*.85})`};
  $('esc-corr').innerHTML='<tr><th></th>'+o.map(v=>`<th style="font-size:10.5px;writing-mode:vertical-rl;transform:rotate(180deg)">${NOM[v]}</th>`).join('')+'</tr>'+o.map((a,i)=>`<tr><th style="font-size:11px;text-align:right">${NOM[a]}</th>`+o.map((b,j)=>`<td style="background:${i===j?'var(--hover)':col(P.corr[i][j])};color:${Math.abs(P.corr[i][j])>.45&&i!==j?'#fff':'inherit'}" data-tip="${at(NOM[a]+' y '+NOM[b]+': '+nf(P.corr[i][j],2))}">${i===j?'':nf(P.corr[i][j],2)}</td>`).join('')+'</tr>').join('');
  const B=R.backtest,T={'todo':'Todo','2017-19':'2017-19','2020-23':'2020-23','2024-26':'2024-26'};
  $('esc-bt').innerHTML='<tr><th>Período</th><th class="n">Error medio: modelo</th><th class="n">Error absoluto: modelo</th><th class="n">Error absoluto: ingenuo</th><th class="n">Pronósticos</th></tr>'+
    Object.keys(T).map(k=>{const m=B.modelo[k],g=B.ingenuo[k];return m?`<tr><td>${T[k]}</td><td class="n">${m.medio>0?'+':''}${nf(m.medio,1)} pp</td><td class="n"><b style="color:var(${m.absoluto<g.absoluto?'--gana':'--pierde'})">${nf(m.absoluto,1)} pp</b></td><td class="n">${nf(g.absoluto,1)} pp</td><td class="n">${m.n}</td></tr>`:''}).join('')}
// ---------- eventos ----------
function todo(){panel();modelo();correr()}
let tm=null;const luego=()=>{clearTimeout(tm);tm=setTimeout(correr,250)};
const raiz=$('esc');
raiz.addEventListener('click',e=>{const b=e.target.closest('[data-g],[data-p],[data-h],#esc-reset,#esc-copiar,#esc-xls');if(!b)return;
  if(b.id==='esc-copiar'){navigator.clipboard&&navigator.clipboard.writeText($('esc-txt').innerText).then(()=>{b.textContent='Copiado ✓';setTimeout(()=>b.textContent='Copiar texto',1500)});return}
  if(b.id==='esc-xls'){excel();return}
  if(b.id==='esc-reset'){Object.assign(ST,{dolar:'modelo',crawl:1.5,salto:0,mesSalto:3,tasa:'modelo',embi:'modelo',compras:null,mundo:'normal',incPar:true,colas:true});Object.keys(CAL).forEach(k=>ST.param[k]={f:CAL[k].defecto||'historia',v:null});todo();return}
  if(b.dataset.g){ST[b.dataset.g]=b.dataset.v;if(b.dataset.g==='reg')ST.compras=null;todo();return}
  if(b.dataset.h){ST.H=+b.dataset.h;todo();return}
  if(b.dataset.p){const p=ST.param[b.dataset.p];p.f=b.dataset.f;if(p.f==='propio'&&p.v==null){const c=CAL[b.dataset.p],e=R.regimenes[ST.reg].eq[c.eq];p.v=+e.b[e.x.indexOf(c.x)].toFixed(2)}todo()}});
raiz.addEventListener('input',e=>{const t=e.target;
  if(t.dataset.n){ST[t.dataset.n]=t.value===''?null:+t.value;luego()}
  else if(t.dataset.pv){ST.param[t.dataset.pv].v=+t.value;modelo();luego()}
  else if(t.dataset.u){ST.umb[t.dataset.u]=+t.value;clearTimeout(tm);tm=setTimeout(()=>{probs()},250)}});
raiz.addEventListener('change',e=>{const t=e.target;if(t.dataset.c){ST[t.dataset.c]=t.checked;correr()}});
// ---------- Excel ----------
function excel(){const X=DEUDA.esc,esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'),cel=v=>{const n=typeof v==='number'&&isFinite(v);return `<Cell><Data ss:Type="${n?'Number':'String'}">${n?+v.toFixed(3):v==null?'':esc(v)}</Data></Cell>`};
  const hoja=(n,f)=>`<Worksheet ss:Name="${esc(n).slice(0,31)}"><Table>${f.map(r=>`<Row>${r.map(cel).join('')}</Row>`).join('')}</Table></Worksheet>`;
  const H=[hoja('Supuestos',[['Supuesto','Valor']].concat([['Período de los parámetros',R.regimenes[ST.reg].nombre],['Dólar',ST.dolar],['Crawling %',ST.crawl],['Salto %',ST.salto],['Mes del salto',ST.mesSalto],['Tasa',ST.tasa],['Tasa fija',ST.tfija],['Meta (Taylor)',ST.meta],['Tasa neutral',ST.rstar],['Riesgo país',ST.embi],['Objetivo riesgo país',ST.embiObj],['Meses',ST.embiMeses],['Compras de reservas (US$ M/mes)',SIM.compras],['Contexto internacional',ST.mundo],['Caminos',ST.N],['Incertidumbre de parámetros',ST.incPar?'sí':'no'],['Colas gruesas',ST.colas?'sí':'no']]).concat(Object.entries(ST.param).map(([k,p])=>[CAL[k].nombre,p.f==='historia'?'historia':p.f==='propio'?p.v:CAL[k].teoria[+p.f.slice(1)][1]])).concat([[],['Resumen',$('esc-txt').innerText]]))];
  SER.forEach(([v,t])=>H.push(hoja(t,[['Mes','p10','p25','Mediana','p75','p90']].concat(X.Q[v].map((q,k)=>[X.meses[k]].concat(q))))));
  const P=R.regimenes[ST.reg];H.push(hoja('Ecuaciones',[['Ecuación','Variable','Coeficiente','Error estándar','Meses','Error típico']].concat(Object.entries(P.eq).flatMap(([eq,e])=>e.x.map((x,i)=>[eq,R.nombres[x]||x,e.b[i],e.se[i],e.n,e.s])))));
  H.push(hoja('Backtest',[['Desde','Pronóstico 12m','Inflación real 12m','Ingenuo (últimos 12m)']].concat(R.backtest.filas)));
  const xml=`<?xml version="1.0"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">${H.join('')}</Workbook>`;
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([xml],{type:'application/vnd.ms-excel'}));a.download=`escenarios_${new Date().toISOString().slice(0,10)}.xls`;document.body.appendChild(a);a.click();a.remove()}
todo()})()</script>"""


def html(R: dict) -> str:
    from deuda_pagina import ESTILOS as DP_EST
    from pagina import ESTILO_UX, SCRIPT_UX
    e = R["estado"]
    rem = R.get("rem") or {}
    datos = json.dumps(R, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Escenarios macro</title>
<meta name="description" content="Escenarios para la economía argentina: supuestos del analista, relaciones estimadas con la historia, errores correlacionados y miles de caminos simulados.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{ESTILO_UX}{DP_EST}{ESTILOS}</style></head><body>
<header class="top"><div class="top-in"><a class="marca" href="escenarios.html">Escenarios macro <span>AR</span></a>
<nav class="nav"><a href="#resultados">Resultados</a><a href="#modelo">El modelo</a><a href="#error">¿Cuánto se equivoca?</a><a href="deuda.html">Deuda</a><a href="index.html">Bonos</a></nav>
<button type="button" class="tema" aria-label="Cambiar tema claro u oscuro">☾</button></div></header>
<main id="dp">
<div class="hero"><h1>Escenarios macro</h1>
<p class="intro">Elegí los supuestos (dólar, tasa, riesgo país, reservas, contexto internacional) y el modelo arma el resto: las relaciones entre las variables salen de la historia argentina o de la teoría, con su error y sus correlaciones. El resultado no es un número sino un abanico de caminos con su probabilidad.</p>
<div class="meta"><span>Último dato: inflación {e["mes"][5:]}/{e["mes"][:4]} · dólar, tasas y riesgo país al {R["actualizado"][8:10]}/{R["actualizado"][5:7]}</span><span>INDEC · BCRA · Yahoo Finance · REM {rem.get("edicion", "")}</span><span>Por <a href="https://www.linkedin.com/in/zago-pereyra-50bb212b2">Zago Pereyra</a></span></div></div>
<section class="card" id="resultados"><div class="eti">Escenario</div><h2>Tus supuestos y lo que sale</h2>
<div id="esc"><div class="lay"><div class="panel" id="esc-panel"></div><div>
<p class="estado" id="esc-tiempo"></p>
<div class="kpis" id="esc-kpis"></div>
<div class="graf" id="esc-graf"></div>
<h3>Fin de cada año</h3><div class="tabla"><table id="esc-anual"></table></div>
<h3>Probabilidades</h3><div class="prob" id="esc-prob"></div>
<h3>Resumen para el informe</h3><div class="txt" id="esc-txt"></div>
<div class="fila" style="margin-top:8px"><button type="button" class="chip" id="esc-copiar">Copiar texto</button><button type="button" class="chip" id="esc-xls">Descargar Excel (supuestos, percentiles, ecuaciones)</button></div>
</div></div>
<section id="modelo" style="margin-top:22px"><h3>El modelo: ecuaciones del período elegido</h3>
<p class="ds-ref">Cada variable depende de otras (mismo mes o mes anterior). Coeficiente: cuánto cambia la variable por cada punto de la otra. "Significativo": si el coeficiente es al menos 2 veces su error (sí), entre 1,65 y 2 (débil) o menos (no: puede ser cero).</p>
<div class="dos" style="display:grid;grid-template-columns:1.2fr .8fr;gap:18px"><div class="tabla"><table id="esc-ec"><tr><th>Variable</th><th class="n">Coeficiente</th><th class="n">Error</th><th class="n">Significativo</th></tr></table></div>
<div><h4 style="margin:0 0 6px">Cómo se mueven juntos los errores</h4><div class="tabla"><table class="hm" id="esc-corr"></table></div>
<p class="ds-ref">Rojo: suben juntos; azul: uno sube cuando el otro baja. Es lo que las ecuaciones no explican pero pasa a la vez (por ejemplo, una corrida mueve riesgo país, dólar y tasa el mismo mes).</p></div></div></section>
<section id="error" style="margin-top:22px"><h3>¿Cuánto se equivoca? Backtest</h3>
<p class="ds-ref">Desde cada mes entre 2017 y hace un año: se estima el modelo solo con los datos que había hasta ese mes y se pronostica la inflación de los 12 meses siguientes (sin supuestos del analista: sin saltos ni cambios de política). Se compara con lo que pasó y con el pronóstico ingenuo "los próximos 12 meses = los últimos 12". En verde, cuando el modelo le gana al ingenuo.</p>
<div class="tabla"><table id="esc-bt"></table></div>
<p class="ds-ref">Lectura: el modelo funciona bien cuando el régimen no cambia (2024-26) y se equivoca en las crisis (2018-19, 2023), que vienen de decisiones de política (saltos, controles) que solo el analista puede poner como supuesto. Por eso la herramienta separa lo que el modelo sabe (las relaciones) de lo que hay que suponer (la política).</p></section>
</div>
<p class="mut">Datos mensuales: inflación (INDEC, vía BCRA), dólar oficial mayorista (A3500), dólar blue (Bluelytics), BADLAR, reservas brutas (BCRA), riesgo país (JP Morgan), EMAE desestacionalizado e índice de salarios (INDEC), VIX, tasa a 10 años de EE.UU. y soja (Yahoo Finance). 2007-2015 queda afuera: el IPC de esos años no es confiable.
Estimación: mínimos cuadrados robustos (Huber) ecuación por ecuación; en cada período, los coeficientes se apoyan en los de toda la historia con un peso de 24 meses (g-prior), para que los períodos cortos no den coeficientes extremos. En la ecuación del dólar no entran los meses con saltos de más de {12}% (son decisiones, no dinámica).
Simulación: orden recursivo (contexto internacional → reservas → riesgo país → dólar → brecha → inflación → tasa → actividad → salarios); los errores se sortean con la correlación histórica (Cholesky), con colas de una t de Student si se elige. Cuando fijás el camino del riesgo país, el resto de los errores se sortea condicionado a ese movimiento (hasta 3 desvíos): si baja más de lo que el modelo espera, el dólar y la brecha tienden a bajar, como en la historia. Cuando fijás una variable de política (crawling, salto, tasa) o el contexto internacional, su efecto pasa solo por las ecuaciones (sin condicionar los otros errores, para no volver a meter correlaciones históricas que la teoría reemplazó). Los sorteos usan siempre la misma semilla: al cambiar un supuesto, la diferencia es por el supuesto y no por el azar.
Limitaciones: relaciones lineales (en una crisis el traslado y la inercia suben); las ecuaciones del riesgo país y de la actividad explican poco (R² bajo: dependen de cosas que no están en el modelo); no hay sector fiscal explícito; las reservas no reaccionan al resto. Es una herramienta para ordenar supuestos y ver su coherencia y su incertidumbre, no un pronóstico.</p>
</section></main>
<script type="application/json" id="esc-datos">{datos}</script>{SCRIPT}{SCRIPT_UX}</body></html>"""


def escribir() -> None:
    import escenarios as ES
    R = ES.calcular()
    for r in R["regimenes"].values():          # lo que el navegador no usa
        for e in r["eq"].values():
            e.pop("xtx_n", None)
    (BASE / "docs" / "escenarios.html").write_text(html(R), encoding="utf-8")
    print("página: escenarios.html")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    escribir()
