"""Herramientas interactivas para los bonos en dólares (cálculo en el navegador con los flujos y precios del día).

1. Reestructuración: condiciones de canje (fecha, quita, cupón, gracia, plazo, rendimiento de salida, trato a ley NY) →
   para cada bono, lo que se cobra antes del default + el valor del bono nuevo, contra el precio de hoy.
2. Riesgo país objetivo: riesgo país y fecha → precio de cada bono en esa fecha (TIR MEP de hoy + Δ riesgo país,
   desplazamiento paralelo) + cupones cobrados → retorno; y el riesgo país máximo para no perder.
3. ¿Barato o caro para vos?: con un recupero, la probabilidad de default por año que justifica el precio de cada bono
   (intensidad constante, descontando a la curva cero cupón de EE.UU.), y el retorno esperado con TU probabilidad.
Precios: especie D (dólar MEP). Flujos: los mismos de la valuación.
"""
from __future__ import annotations

import json
from datetime import date

import default_implicito as DI


def exportar(sim: dict, ust_par: list | None, cambio: date) -> dict:
    bonos = [{"id": a["id"], "ley": a["ley"], "precio": a["precio"], "tir": a["tir_mep"], "flujos": a["flujos"], "vto": a["vto"]}
             for a in sim["activos"] if a["tipo"] == "usd"]
    return {"hoy": sim["hoy"], "embi": sim.get("embi"), "cambio": cambio.isoformat(),
            "cero": [[round(t, 4), round(y, 4)] for t, y in DI.ceros(ust_par)] if ust_par else [], "bonos": bonos}


ESTILOS = """
#hu .tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:4px 0 16px;overflow-x:auto}
#hu .tabs button{font:inherit;font-size:14px;font-weight:600;border:0;background:none;color:var(--mut);padding:10px 14px;border-bottom:2px solid transparent;cursor:pointer;white-space:nowrap}
#hu .tabs button.on{color:var(--fg);border-bottom-color:var(--acento)}
#hu .ctr{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px 16px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--hover);margin-bottom:14px}
#hu .ctr label{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--mut);font-weight:500}
#hu .ctr input,#hu .ctr select{font:inherit;font-size:14px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 8px;min-width:0}
#hu .ctr input[type=range]{padding:0;border:0;background:none;accent-color:var(--acento)}
#hu .ctr output{font-size:15px;color:var(--fg);font-weight:700;font-variant-numeric:tabular-nums}
#hu .barras{display:flex;flex-direction:column;gap:5px;margin:6px 0 4px}
#hu .br{display:grid;grid-template-columns:62px 1fr 74px;gap:10px;align-items:center;font-size:13px}
#hu .br b{font-weight:600}
#hu .br .p{height:14px;background:var(--line);border-radius:4px;position:relative;overflow:hidden}
#hu .br .p:after{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:var(--mut);opacity:.5}
#hu .br .p i{position:absolute;top:0;bottom:0}
#hu .br span{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
#hu .ny{color:#c8321e}#hu .ar{color:#1f5fa8}
#hu .pos{color:var(--gana)}#hu .neg{color:var(--pierde)}
#hu .clave{margin:4px 0 14px}
#hu .chip{display:inline-block;font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:999px}
#hu .chip.b{background:rgba(47,138,78,.13);color:var(--gana)}#hu .chip.c{background:rgba(200,50,30,.12);color:var(--pierde)}
#hu .ley{font-size:12px;color:var(--mut)}
#hu .seg-hu{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 12px;font-size:13.5px}
#hu .seg-hu span{color:var(--mut);margin-right:4px}
#hu .seg-hu button{font:inherit;font-size:13.5px;border:1px solid var(--line);background:var(--card);color:var(--mut);padding:6px 12px;border-radius:999px;cursor:pointer}
#hu .seg-hu button.on{border-color:var(--acento);color:var(--acento);font-weight:600;background:var(--hover)}
#hu .leyenda{font-size:12.5px;color:var(--mut);margin:-4px 0 10px}
#hu .b2 .br{grid-template-columns:62px 1fr 128px 104px}#hu .b2 .br span{white-space:nowrap}#hu .b2 .sp{color:var(--mut);font-weight:500}#hu .b2 .cab span{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);font-weight:600}#hu .b2 .cab .p{display:none}
@media (max-width:600px){#hu .b2 .br{grid-template-columns:48px 1fr 76px 64px;font-size:11px}#hu .b2 .br span{white-space:normal}}
"""

SCRIPT = r"""<script>(()=>{
const M=JSON.parse(document.getElementById('hu-datos').textContent),B=M.bonos;
const DIA=864e5,fd=s=>new Date(s+'T12:00:00'),T0=fd(M.hoy),an=t=>(t-T0)/DIA/365;
const nf=(v,d=1)=>(+v).toLocaleString('es-AR',{maximumFractionDigits:d,minimumFractionDigits:d});
const pc=(v,d=1)=>(v>=0?'+':'−')+nf(Math.abs(v)*100,d)+'%';
const iso=t=>new Date(t.getTime()-t.getTimezoneOffset()*6e4).toISOString().slice(0,10);
const sumaMeses=(t,m)=>{const x=new Date(t);x.setMonth(x.getMonth()+m);return x};
const z=t=>{const c=M.cero;if(!c.length)return 4.5;if(t<=c[0][0])return c[0][1];for(let i=1;i<c.length;i++)if(t<=c[i][0])return c[i-1][1]+(c[i][1]-c[i-1][1])*(t-c[i-1][0])/(c[i][0]-c[i-1][0]);return c[c.length-1][1]};
const df=t=>Math.pow(1+z(Math.max(t,1e-4))/100,-Math.max(t,0));
const tir=(f,p)=>{let lo=-.99,hi=5;for(let n=0;n<120;n++){const y=(lo+hi)/2,v=f.reduce((s,[t,m])=>s+m/Math.pow(1+y,Math.max(0,an(t))),0);if(v>p)lo=y;else hi=y}return (lo+hi)/2};
const leyTxt=l=>l==='NY'?'<span class="ny">NY</span>':'<span class="ar">Arg.</span>';
const barras=(filas,ext)=>'<div class="barras">'+filas.map(([n,l,v,txt])=>`<div class="br"><b>${n} <small class="${l==='NY'?'ny':'ar'}">${l==='NY'?'NY':'Arg'}</small></b><div class="p"><i style="left:${v<0?50-Math.min(1,Math.abs(v)/ext)*50:50}%;width:${Math.min(1,Math.abs(v)/ext)*50}%;background:${v<0?'var(--pierde)':'var(--gana)'}"></i></div><span class="${v>=0?'pos':'neg'}">${txt}</span></div>`).join('')+'</div>';
const val=id=>+document.getElementById(id).value;
const barras2=(filas,ext)=>'<div class="barras b2"><div class="br cab"><b></b><span></span><span>Escenario</span><span>Si paga</span></div>'+filas.map(([n,l,v,txt,tir])=>`<div class="br"><b>${n} <small class="${l==='NY'?'ny':'ar'}">${l==='NY'?'NY':'Arg'}</small></b><div class="p"><i style="left:${v<0?50-Math.min(1,Math.abs(v)/ext)*50:50}%;width:${Math.min(1,Math.abs(v)/ext)*50}%;background:${v<0?'var(--pierde)':'var(--gana)'}"></i></div><span class="${v>=0?'pos':'neg'}">${txt}</span><span class="sp">${pc(tir)} anual</span></div>`).join('')+'</div>';

// ---------- 1. Reestructuración ----------
function bonoNuevo(K,c,t0){const n=Math.max(1,Math.round(c.plazo*2)),g=Math.min(n-1,Math.max(0,Math.round(c.gracia*2))),cu=n-g,o=[];let v=K;
  for(let i=1;i<=n;i++){const a=i>g?K/cu:0;o.push([sumaMeses(t0,6*i),v*c.cup/200+a]);v-=a}return o}
function reestructura(){const fdef=fd(document.getElementById('re-f').value||'2028-01-09'),c={quita:val('re-q'),cup:val('re-c'),gracia:val('re-g'),plazo:val('re-p')},ys=val('re-y')/100,ny=document.getElementById('re-ny').value;
  ['re-q','re-c','re-g','re-p','re-y'].forEach(i=>document.getElementById(i+'-o').textContent=nf(val(i),i==='re-g'||i==='re-p'?0:1));
  const modo=(document.querySelector('#re-modo button.on')||{}).dataset?.m||'vendo',ff=t=>iso(t).split('-').reverse().join('/');
  const R=B.map(b=>{let antes=[],res=0;for(const [f,i,am] of b.flujos){const t=fd(f);if(t<fdef)antes.push([t,i+am]);else res+=am}
    const quita=b.ley==='NY'?(ny==='igual'?c.quita:ny==='menos'?c.quita/2:0):c.quita;
    const paga=b.ley==='NY'&&ny==='paga';let nuevo=[];
    if(paga)nuevo=b.flujos.filter(([f])=>fd(f)>=fdef).map(([f,i,am])=>[fd(f),i+am]);else if(res>0)nuevo=bonoNuevo(res*(1-quita/100),c,fdef);
    const t0=an(fdef),vNuevo=nuevo.reduce((s,[t,m])=>s+m/Math.pow(1+ys,Math.max(0,an(t)-t0)),0),cash=antes.reduce((s,[,m])=>s+m,0);
    // vendo: cobro hasta el canje y ese día vendo el bono nuevo a su valor de mercado; quedo: cobro todos los pagos del bono nuevo
    const F=modo==='vendo'?(nuevo.length?antes.concat([[fdef,vNuevo]]):antes):antes.concat(nuevo);
    const fin=new Date(Math.max(...F.map(([t])=>+t))),tot=F.reduce((s,[,m])=>s+m,0)/b.precio-1;
    return {b,cash,vNuevo,tot,anual:tir(F,b.precio),fin,ninguno:res<=0}}).sort((a,b)=>b.anual-a.anual);
  const ext=Math.max(.05,...R.map(x=>Math.abs(modo==='vendo'?x.tot:x.anual)));
  const mejor=R[0],peor=R[R.length-1],txt=x=>modo==='vendo'?`${pc(x.tot,0)} al ${ff(x.fin)}`:`${pc(x.anual)} anual`;
  const cuando=modo==='vendo'?`si vendés el bono nuevo el día del canje (${ff(fdef)})`:'si te quedás el bono nuevo hasta que vence';
  document.getElementById('re-out').innerHTML=`<p class="clave">${cuando[0].toUpperCase()+cuando.slice(1)}: el mejor es <b>${mejor.b.id}</b> (${txt(mejor)}) y el peor, <b>${peor.b.id}</b> (${txt(peor)}). `+
    `${R.filter(x=>x.tot<0).length} de ${R.length} bonos pierden.</p>`+
    `<p class="leyenda">La barra y el número de la izquierda: lo que te pasa <b>con el default</b>. A la derecha, para comparar: la tasa anual <b>si paga todo</b> y lo tenés hasta el final (la TIR de hoy).</p>`+
    barras2(R.map(x=>[x.b.id,x.b.ley,modo==='vendo'?x.tot:x.anual,txt(x),x.b.tir/100]),ext)+
    `<details class="detalle"><summary>Tabla</summary><div class="tabla"><table><tr><th>Bono</th><th>Ley</th><th class="n">Precio hoy</th><th class="n">Cobrás antes del canje</th><th class="n">Bono nuevo vale al canje</th><th class="n">Hasta</th><th class="n">Total</th><th class="n">Anual</th></tr>`+
    R.map(x=>`<tr><td><b>${x.b.id}</b></td><td>${leyTxt(x.b.ley)}</td><td class="n">${nf(x.b.precio,2)}</td><td class="n">${nf(x.cash,1)}</td><td class="n">${x.ninguno?'vence antes':nf(x.vNuevo,1)}</td><td class="n">${ff(x.fin)}</td><td class="n ${x.tot>=0?'pos':'neg'}"><b>${pc(x.tot)}</b></td><td class="n ${x.anual>=0?'pos':'neg'}">${pc(x.anual)}</td></tr>`).join('')+'</table></div></details>'}

// ---------- 2. Riesgo país objetivo ----------
// Precio en la fecha = valor esperado con default (01/12/2026): cada bono tiene hoy una intensidad de default que explica su precio
// (con el recupero elegido, descontando a la curva de EE.UU.). En la fecha se escala por riesgo país objetivo / riesgo país de hoy.
// Con riesgo país alto todos se acercan al recupero, cortos y largos (como en 2019); con riesgo país igual al de hoy, casi no cambia.
function lamHoy(b,Rc){const f=l=>vEsp(b,l,Rc);if(f(0)<=b.precio)return 0;let lo=0,hi=8;if(f(hi)>b.precio)return hi;
  for(let n=0;n<60;n++){const m=(lo+hi)/2;if(f(m)>b.precio)lo=m;else hi=m}return (lo+hi)/2}
function valorEn(b,l,Rc,fo){const t0=an(fo),d0=df(t0);let v=0,sa=1;
  for(const [f,i,am] of b.flujos){const t=an(fd(f));if(t<=t0)continue;const s=Math.exp(-l*(t-t0)),d=df(t)/d0;v+=(i+am)*s*d+Rc*b.vivo[f]*(sa-s)*d;sa=s}return v}
function objetivo(){const rp=val('ro-rp'),fo=fd(document.getElementById('ro-f').value),Rc=val('ro-r')/100,rp0=M.embi||rp;
  document.getElementById('ro-rp-o').textContent=nf(rp,0)+' pb';document.getElementById('ro-r-o').textContent=nf(Rc*100,0)+'%';
  const cobro=b=>b.flujos.reduce((s,[f,i,am])=>fd(f)<=fo?s+i+am:s,0);
  const ret=(b,rpX)=>(cobro(b)+valorEn(b,b._l*rpX/rp0,Rc,fo))/b.precio-1;
  // Los que vencen antes de la fecha no dependen del riesgo país de ese día: van aparte (si no, encabezan el ranking con lo que rinden si pagan)
  const antes=B.filter(b=>fd(b.vto)>T0&&fd(b.vto)<=fo).map(b=>({b,r:cobro(b)/b.precio-1}));
  B.forEach(b=>b._l=lamHoy(b,Rc));
  const R=B.filter(b=>fd(b.vto)>fo).map(b=>{const r=ret(b,rp);let be=null;
    if(b._l>0&&ret(b,20000)<0&&ret(b,0)>0){let lo=0,hi=20000;for(let n=0;n<50;n++){const m=(lo+hi)/2;if(ret(b,m)>0)lo=m;else hi=m}be=lo}
    return {b,r,anual:Math.pow(1+r,1/Math.max(an(fo),.05))-1,be,nunca:ret(b,0)<=0}}).sort((a,b)=>b.r-a.r);
  const ext=Math.max(.05,...R.map(x=>Math.abs(x.r)));
  if(!R.length){document.getElementById('ro-out').innerHTML='<p class="clave">Todos los bonos vencen antes de esa fecha: elegí una más cercana.</p>';return}
  document.getElementById('ro-out').innerHTML=`<p class="clave">Si el riesgo país está en <b>${nf(rp,0)} pb</b> el ${iso(fo).split('-').reverse().join('/')} (hoy ${nf(M.embi||0,0)}), el que más gana es <b>${R[0].b.id}</b> (${pc(R[0].r)}) y el que menos, <b>${R[R.length-1].b.id}</b> (${pc(R[R.length-1].r)}).</p>`+
    `<p class="leyenda">Supone que pagan todo hasta esa fecha y que ese día el mercado los valúa con ese riesgo país: lo que cobraste más lo que vale el bono, contra lo que pagás hoy.</p>`+
    `<p class="leyenda">A la izquierda: cuánto ganás o perdés <b>al ${iso(fo).split('-').reverse().join('/')}</b> si vendés ese día. A la derecha: la tasa anual <b>si paga todo</b> y lo tenés hasta el final.</p>`+
    barras2(R.map(x=>[x.b.id,x.b.ley,x.r,pc(x.r),x.b.tir/100]),ext)+
    (antes.length?`<p class="leyenda">Vencen antes del ${iso(fo).split('-').reverse().join('/')} y no dependen del riesgo país de ese día: ${antes.map(x=>`<b>${x.b.id}</b> (${pc(x.r)} si paga todo)`).join(', ')}. Con un riesgo país así de alto, que paguen es justamente lo dudoso.</p>`:'')+
    `<details class="detalle"><summary>Tabla, con el riesgo país máximo para no perder</summary><div class="tabla"><table><tr><th>Bono</th><th>Ley</th><th class="n">Precio hoy (MEP)</th><th class="n">Retorno</th><th class="n">Anual</th><th class="n">No perdés si el riesgo país queda debajo de</th></tr>`+
    R.map(x=>`<tr><td><b>${x.b.id}</b></td><td>${leyTxt(x.b.ley)}</td><td class="n">${nf(x.b.precio,2)}</td><td class="n ${x.r>=0?'pos':'neg'}"><b>${pc(x.r)}</b></td><td class="n">${pc(x.anual)}</td><td class="n">${x.nunca?'pierde igual':x.be==null?'gana siempre':nf(x.be,0)+' pb'}</td></tr>`).join('')+'</table></div></details>'}

// ---------- 3. ¿Barato o caro para vos? ----------
function vEsp(b,l,R){let v=0,sa=1;for(const [f,i,am] of b.fl){const t=an(fd(f)),s=Math.exp(-l*t),d=df(t);v+=(i+am)*s*d+R*b.vivo[f]*(sa-s)*d;sa=s}return v}
// capital vivo antes de cada pago (por 100 nominales originales): lo que falta amortizar
B.forEach(b=>{let vivo=b.flujos.reduce((s,[,,am])=>s+am,0);b.vivo={};b.fl=b.flujos;for(const [f,,am] of b.flujos){b.vivo[f]=vivo;vivo-=am}});
function barato(){const R=val('bc-r')/100,pu=val('bc-p')/100,lu=-Math.log(1-Math.min(.99,pu));
  document.getElementById('bc-r-o').textContent=nf(R*100,0)+'%';document.getElementById('bc-p-o').textContent=nf(pu*100,0)+'% por año';
  const X=B.filter(b=>fd(b.vto)>T0).map(b=>{
    const f=l=>vEsp(b,l,R);let lam=null;if(f(0)>b.precio){let lo=0,hi=5;if(f(hi)<b.precio){for(let n=0;n<70;n++){const m=(lo+hi)/2;if(f(m)>b.precio)lo=m;else hi=m}lam=(lo+hi)/2}}else lam=0;
    // retorno esperado con tu probabilidad: flujos esperados (si paga, el pago; si cae, el recupero) y su TIR
    const fl=[];let sa=1;for(const [fe,i,am] of b.flujos){const t=fd(fe),s=Math.exp(-lu*an(t));fl.push([t,(i+am)*s+R*b.vivo[fe]*(sa-s)]);sa=s}
    return {b,pm:lam==null?null:1-Math.exp(-lam),esp:tir(fl,b.precio)}}).sort((a,b)=>b.esp-a.esp);
  const bar=X.filter(x=>x.pm!=null&&x.pm>pu).length;
  const ext=Math.max(.05,...X.map(x=>Math.abs(x.esp)));
  document.getElementById('bc-out').innerHTML=`<p class="clave">Con un recupero de ${nf(R*100,0)}% y tu probabilidad de <b>${nf(pu*100,0)}% de default por año</b>, <b>${bar} de ${X.length}</b> bonos están baratos para vos: el precio descuenta más default del que creés. Mejor retorno esperado: <b>${X[0].b.id}</b> (${pc(X[0].esp)} anual).</p>`+
    barras(X.map(x=>[x.b.id,x.b.ley,x.esp,pc(x.esp)+' a.']),ext)+
    `<details class="detalle"><summary>Tabla: probabilidad que paga el precio contra la tuya</summary><div class="tabla"><table><tr><th>Bono</th><th>Ley</th><th class="n">TIR hoy (MEP)</th><th class="n">Default por año que paga el precio</th><th class="n">Tu probabilidad</th><th></th><th class="n">Retorno esperado con tu probabilidad</th></tr>`+
    X.map(x=>`<tr><td><b>${x.b.id}</b></td><td>${leyTxt(x.b.ley)}</td><td class="n">${pc(x.b.tir/100)}</td><td class="n"><b>${x.pm==null?'–':nf(x.pm*100,0)+'%'}</b></td><td class="n">${nf(pu*100,0)}%</td><td>${x.pm==null?'':x.pm>pu?'<span class="chip b">barato para vos</span>':'<span class="chip c">caro para vos</span>'}</td><td class="n ${x.esp>=0?'pos':'neg'}"><b>${pc(x.esp)}</b></td></tr>`).join('')+'</table></div></details>'}

const raiz=document.getElementById('hu');
raiz.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{raiz.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));raiz.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!==b.dataset.p)});
const fdef=(B.filter(b=>b.ley==='NY').flatMap(b=>b.flujos.map(([f])=>f)).filter(f=>fd(f)>fd(M.cambio)).sort()[0])||'2028-01-09';  // primer pago de los Globales después del cambio de gobierno
document.getElementById('re-f').value=fdef;
const un=new Date(T0);un.setFullYear(un.getFullYear()+1);document.getElementById('ro-f').value=iso(un);document.getElementById('ro-f').min=M.hoy;
raiz.querySelectorAll('#re-modo button').forEach(b=>b.onclick=()=>{raiz.querySelectorAll('#re-modo button').forEach(x=>x.classList.toggle('on',x===b));reestructura()});
raiz.addEventListener('input',e=>{const id=e.target.id||'';if(id.startsWith('re-'))reestructura();else if(id.startsWith('ro-'))objetivo();else if(id.startsWith('bc-'))barato()});
raiz.addEventListener('change',e=>{const id=e.target.id||'';if(id.startsWith('re-'))reestructura();else if(id.startsWith('ro-'))objetivo()});
reestructura();objetivo();barato();
})()</script>"""


def seccion(datos: dict) -> str:
    if not datos.get("bonos"):
        return ""
    rng = lambda i, mn, mx, st, v, n: f'<label>{n} <output id="{i}-o"></output><input type="range" id="{i}" min="{mn}" max="{mx}" step="{st}" value="{v}"></label>'
    return f"""<h2 id="herramientas">Bonos en dólares: ¿qué pasa con cada bono si…?</h2>
<div id="hu">
<p class="lead">Elegí una pregunta, mové los controles y mirá cómo queda toda la curva.</p>
<div class="tabs" role="tablist"><button type="button" class="on" data-p="hu-re">…hay reestructuración</button><button type="button" data-p="hu-ro">…el riesgo país va a X</button><button type="button" data-p="hu-bc">…yo creo otra probabilidad de default</button></div>
<div class="panel" id="hu-re">
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí cuándo deja de pagar y las condiciones del canje (quita, cupón, plazo).</span></div><div><i>→</i><span><b>Qué ves</b>Cuánto gana o pierde cada bono si hay default (a la fecha o por año si te quedás el bono nuevo) y, al lado, la tasa anual si paga todo.</span></div></div>
<div class="ctr"><label>Deja de pagar desde<input type="date" id="re-f"></label>
{rng("re-q", 0, 70, 1, 30, "Quita de capital (%)")}{rng("re-c", 0, 10, .25, 3, "Cupón del bono nuevo (%)")}
{rng("re-g", 0, 8, 1, 3, "Años sin amortizar")}{rng("re-p", 3, 30, 1, 12, "Plazo del bono nuevo (años)")}{rng("re-y", 6, 25, .5, 12, "Rendimiento de salida (%)")}
<label>Ley Nueva York<select id="re-ny"><option value="igual">Mismo canje</option><option value="menos">Mitad de quita</option><option value="paga">Queda afuera (cobra todo)</option></select></label></div>
<div class="seg-hu" id="re-modo" role="group" aria-label="Qué hacés con el bono nuevo"><span>El bono que te dan en el canje:</span><button type="button" data-m="vendo" class="on">Lo vendo ese día</button><button type="button" data-m="quedo">Me lo quedo hasta que vence</button></div>
<div id="re-out"></div>
</div>
<div class="panel" id="hu-ro" hidden>
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Elegí un riesgo país y una fecha.</span></div><div><i>→</i><span><b>Qué ves</b>Cuánto ganaría cada bono si el riesgo país llega a ese nivel en esa fecha (cupones incluidos). Con riesgo país muy alto, todos se acercan al recupero. Al lado, la tasa anual si paga todo.</span></div></div>
<div class="ctr">{rng("ro-rp", 200, 3000, 25, 600, "Riesgo país objetivo")}<label>En la fecha<input type="date" id="ro-f"></label>{rng("ro-r", 10, 70, 1, 35, "Recupero si hay default (% del capital)")}</div>
<div id="ro-out"></div>
</div>
<div class="panel" id="hu-bc" hidden>
<div class="guia"><div><i>✎</i><span><b>Qué hacés</b>Poné qué probabilidad de default por año creés vos y cuánto se recupera.</span></div><div><i>→</i><span><b>Qué ves</b>Qué bonos están baratos o caros para vos y su retorno esperado con tu probabilidad.</span></div></div>
<div class="ctr">{rng("bc-p", 0, 50, 1, 10, "Tu probabilidad de default por año")}{rng("bc-r", 10, 70, 1, 40, "Recupero si hay default (% del capital)")}</div>
<div id="bc-out"></div>
</div>
<p class="mut">Reestructuración: se cobra todo hasta la fecha del default; por el capital que quedaba se recibe un bono nuevo (quita, cupón semestral, años sin
amortizar, amortización en cuotas iguales) valuado al rendimiento de salida en esa fecha. "Total vs precio" suma lo cobrado antes y el valor del bono nuevo, sin descontar.
Riesgo país objetivo: cada bono tiene hoy una intensidad de default que explica su precio (con el recupero elegido, descontando a la curva cero cupón de EE.UU.); en la fecha esa intensidad se multiplica por riesgo país objetivo / riesgo país de hoy y el bono se valúa como valor esperado (si paga, el pago; si cae, el recupero sobre el capital que quede), sumando lo cobrado hasta la fecha. Así, con riesgo país alto los bonos cortos también caen hacia el recupero, como en 2019.
Barato o caro: intensidad de default constante por bono que iguala el valor esperado de sus pagos (descontado a la curva cero cupón de EE.UU.) al precio; es neutral al
riesgo (un techo de la probabilidad real). Precios de la especie D (dólar MEP).</p>
</div>
<script type="application/json" id="hu-datos">{json.dumps(datos, ensure_ascii=False)}</script>{SCRIPT}"""
