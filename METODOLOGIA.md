# Metodología — Curva soberana argentina

**Versión vigente: 1.0** (desde el 13/11/2026)

Regla: los números pueden cambiar porque cambia el mercado, **no** porque cambia la cuenta. Ningún parámetro de
este documento se toca sin decidirlo, subir la versión y anotarlo en el registro de cambios del final. Las críticas
y mejoras nuevas van a la lista de pendientes y se aplican juntas, en una versión nueva.

## Qué se publica

- La página publicada (`docs/index.html`) se arma **solo con precios de cierre** (corrida automática de las 19:30,
  o cualquier corrida después de las 17:30 o en un día no hábil).
- Si se corre con la rueda abierta, la página se guarda aparte como `docs/preliminar.html` (con un cartel) y no se
  guarda nada en los historiales.

## Inflación implícita: un único método

**Bootstrapping de curvas nominal y real** (el que usa el BCRA, Nota Técnica 3/2019). Pasos:

1. **Tasa fija al plazo de cada bono CER**: la LECAP/BONCAP que vence el mismo día (gemela); si no hay,
   interpolación lineal de ln(1 + TIR) entre las dos LECAP/BONCAP vecinas. Sin extrapolar.
2. **Inflación futura que paga cada bono CER**: suba total del CER = (1 + tasa fija)^t ÷ (1 + TIR real)^t,
   dividida por la parte del CER ya publicada. Ventana: del último CER publicado al CER que usa el bono al vencer
   (vencimiento − 10 días hábiles).
3. **Bloques**: entre dos vencimientos CER consecutivos, inflación promedio por mes de IPC
   = (suba futura hasta el bono ÷ suba futura hasta el anterior)^(1/meses) − 1.
4. **Mes a mes**: interpolación lineal de la curva acumulada (ln de la suba) en meses de IPC. Un mes sin
   vencimiento propio toma el promedio de su bloque y se marca "promedio de su bloque"; no se compara con el REM.
5. **Ritmo anualizado** = (1 + inflación del mes)^12 − 1.
6. **Puntas**: ± media punta (spread comprador/vendedor) de cada bono que delimita el bloque.
7. **Zigzag**: si bloques seguidos se contradicen más allá de sus puntas y en más de 0,5 pp, se busca el bono que
   lo explica (el que, al sacarlo, deja menos contradicciones) y se avisa.
8. **Regla del CER (BCRA)**: la inflación del mes M sube el CER del 16 de M+1 al 15 de M+2.

Por qué este y no otros: es exacto (con los mismos precios da siempre lo mismo, sin parámetros que elegir) y es el
estándar cuando hay pocos bonos. Comparar pares del mismo vencimiento solo da números donde hay gemelos; las curvas
suaves Nelson-Siegel/Svensson (Fed, bancos centrales) están pensadas para decenas de bonos y con 4–6 CER cortos
sobreajustan (Svensson tiene 6 parámetros).

## Parámetros fijos (v1.0)

| Parámetro | Valor | Dónde |
|---|---|---|
| Operaciones mínimas en el día para usar un precio | 10 | `actualizar.py` MIN_OPERACIONES |
| Spread máximo entre puntas | 2% | `actualizar.py` MAX_SPREAD_PCT |
| Bono "lejos de su curva" (pp de TIR contra sus vecinos) | dólares 4; tasa fija 5; CER 4; dollar linked 6 | `actualizar.py` UMBRAL_PP |
| Días mínimos al vencimiento para entrar a una curva | 7 | `nelson_siegel.py` |
| Días mínimos entre vencimientos CER para armar bloque | 20 | `nelson_siegel.py` MIN_DIAS_BLOQUE |
| Spread mínimo usado como peso | 0,05% | `nelson_siegel.py` |
| Rezago del CER | 10 días hábiles | resoluciones del Tesoro |
| Zigzag | bandas que no se tocan y diferencia > 0,5 pp | `nelson_siegel.py` |
| Bonos con cupón (TY30P, TX28, TX31) | fuera de la inflación mes a mes | `nelson_siegel.py` |
| Comparación con el REM | solo meses que la encuesta pregunta uno por uno | `nelson_siegel.py` |
| Puntaje "quién le pega": foto del mercado | último cierre ≤ día de cierre de la encuesta (hasta 4 días antes) | `nelson_siegel.py` MAX_DIAS_ANTES |
| Ediciones mínimas para declarar ganador | 6 | `quien_acierta.py` |
| TAMAR: serie | BCRA id 44 (bancos privados) | `tamar.py` |
| TAMAR: márgenes de emisión | TMF27 6,50 · TML27 5,40 · TMG27 6,00 · TMF28 6,50 · TMG28 6,90 · M30A7 2,50 | `tamar.py` |
| TAMAR TEM | [(1 + (TAMAR + margen) × 32/365)^(365/32)]^(1/12) − 1 (supuesto) | `tamar.py` |
| Dollar linked | A3500 del 3er día hábil antes del vencimiento | `expectativas.py` |

## Pendientes (para una versión futura; se deciden juntos)

- Estacionalidad dentro de cada bloque (Banco Central de Brasil, WP 493, 2022).
- Valuar TY30P, TX28 y TX31 flujo por flujo dentro del método (hoy solo el tramo largo indicativo).
- Curva en dólares separada por ley y antes/después de diciembre 2027 (AO27 vs AO28: riesgo electoral).
- Backtest: leer las resoluciones de bonos ya vencidos (hoy hay una sola ventana: no permite concluir).
- Que un bono no entre y salga por un solo día de poca liquidez (por ejemplo, excluir solo si falla 2 días seguidos).
- Duales CER/TAMAR y TAMAR/dólar linked (requieren modelo de opciones).

## Registro de cambios

- **1.0 (13/11/2026)**: primera versión congelada. Inflación por bootstrapping (bloques + mes a mes con
  interpolación de la curva acumulada), TAMAR implícita, dólar implícito, publicación solo con precios de cierre.
  Antes de esta versión el método cambió varias veces el mismo día (pares → curva suave → por tramo → bloques);
  los números anteriores al 13/11/2026 no son comparables.

## Agregado el 30/11/2026

- **Riesgo país** (`riesgo_pais.py`): EMBI Argentina de JP Morgan (argentinadatos.com) desde 1999. Eventos curados en
  `datos/eventos.json`; reacción = rueda previa contra 5 ruedas después. "Saltos sin evento": variación diaria ≥ 8% y
  ≥ 60 pb sin evento a ±7 días. Spread propio: TIR de cada Global pasada a semestral menos el Treasury par interpolado a
  su duration de Macaulay aproximada (MD × (1 + TIR/2)); promedio simple, se compara con el EMBI como control.
  Mercados globales para superponer (Yahoo Finance): UST 10 años, soja, Brent, DXY, ETF EMB.
- **Curva en dólares**: Nelson-Siegel conjunto para ley NY y ley argentina (misma pendiente y curvatura, nivel propio
  por ley), λ por grilla entre 1 y 6 con nivel de largo plazo positivo. Con MD entre 1 y 5 años λ libre no está
  identificado. La diferencia de niveles es la prima por legislación del modelo.
- **Salto de dic-2027**: AO27 (cobra todo antes del 10/12/2027) contra AO28/AO29/AN29 (mismo emisor, ley y estructura
  bullet). Forward del tramo = ((1+y2)^D2 / (1+y1)^D1)^(1/(D2−D1)) − 1 con D ≈ MD × (1 + TIR).
- **Comparador**: retorno total con dividendos en pesos de Yahoo (especie .BA) reinvertidos en la fecha de corte;
  caución = pases entre terceros a 1 día (BCRA, var. 150) capitalizada diaria; LECAP/BONCAP con precios propios
  (no hay historia pública), aparece cuando el historial cubre la ventana.
- **Nota del día**: tres líneas armadas por reglas con los datos del cierre (sin IA).
- **Futuros de dólar**: no se incluyen; no hay una fuente pública gratuita de precios de Matba-Rofex/A3.

## Agregado el 30/11/2026 (tarde): funcionamiento sin intervención

- **Alta de títulos sin IA (reglas.py).** Los comunicados de resultados de licitación tienen formato fijo: de la fila
  "(TICKER - nueva)" salen el vencimiento exacto, la TEM y la TIREA; la emisión es la licitación + 2 días hábiles. Con
  plantillas por tipo (LECAP, BONCAP, LECER, BONCER cero cupón, dollar linked) alcanza para valuar. La IA sigue siendo
  la fuente principal cuando hay crédito; las reglas cubren el resto. Control contra la IA en todo el historial:
  TEM 6/6 iguales; fecha de emisión 27/29 (las 2 restantes se liquidaron a T+3). Quedan afuera TAMAR y BONTE con cupón.
- **Control de frescura (salud.py).** Al final de cada corrida se compara la fecha del último dato de cada fuente
  con la última rueda; si alguna supera su tolerancia la corrida termina en rojo (mail de GitHub) y la página lo
  muestra arriba. Un segundo workflow (vigia.yml, 9:00 de martes a sábado) verifica que la corrida de la noche
  haya existido: cubre el caso en que el proceso ni siquiera arranca.
- **Histórico de variables (variables.py).** Cada cierre se guarda una fila en datos/variables_historial.csv con
  los números de la página; EMBI, A3500 y caución se completan hacia atrás desde el 02/11/2026 con su fuente.
- **Sin fechas fijas.** La sección de riesgo político usa la próxima asunción presidencial (10/12 cada 4 años) y
  arma los nombres de los bonos de la lista; el comparador toma el BONCER con cupón vigente más corto.

## Simulador de escenarios (30/11/2026)

Sección de la página principal (simulador.py). El usuario arma hasta 5 escenarios con probabilidad, motivo opcional y solo los
supuestos que quiera (A3500 o MEP en el horizonte, inflación, TEM, riesgo país, tasa real CER, TIR DL, probabilidad de default con
recupero por ley y quita en pesos); lo que no define sale de lo que descuenta el mercado hoy. Con probabilidad de default p el
resultado del escenario es (1 − p) × sin default + p × default. Para cada instrumento calcula el retorno total en dólares MEP de hoy al horizonte (hold, valuando en H)
por escenario y ponderado. Bonos en dólares: flujos hasta H + flujos restantes descontados a TIR MEP de hoy + Δ riesgo país
(desplazamiento paralelo); con default, recupero × capital residual. Pesos: reinversión y descuento a la TEM del escenario;
CER con inflación supuesta; DL con A3500 interpolado. No contempla impuestos, comisiones, cambios de pendiente ni default antes de H.
Además: la tabla de bonos en dólares muestra TIR cable (convención Bloomberg) y TIR MEP, y la vista preliminar rotula los
precios en vivo con la fecha del día.

### Simulador, versión "¿gano o pierdo al vencimiento?" (30/11/2026)
Se elige un solo bono y se lo tiene hasta el vencimiento. Cada escenario (probabilidad, motivo opcional y solo los supuestos
que el usuario agregue según el tipo de bono: dólar MEP u oficial al vencimiento, inflación, tasa de reinversión, probabilidad
de default con fecha y recupero o quita) da lo que se cobra en total y su TIR, en dólares MEP o en pesos. Con default, se cobra
todo hasta la fecha del default y después el recupero (dólares) o los pagos con quita (pesos). El total ponderado usa los pagos
ponderados por probabilidad; también se muestra el umbral que separa ganar de perder (recupero mínimo o MEP máximo).

### Probabilidad de default implícita y reestructuración con condiciones (30/11/2026)
- default_implicito.py: para cada bono en dólares se despeja la intensidad de default constante λ que iguala el valor esperado
  de sus pagos (si paga: cupón y amortización; si no: 40% del capital vivo), descontado a la curva de Treasuries, con el precio
  cable de hoy. Se muestra la probabilidad por año (1 − e^−λ), hasta el próximo cambio de gobierno y hasta el vencimiento (y con
  recupero 25%). Es neutral al riesgo (techo de la probabilidad real). Con los precios del 30/11/2026: AO27 ~8% por año; resto
  de la curva 18–27% por año; ley argentina ~5 pp más acumulado que ley Nueva York al mismo plazo.
- Simulador: el default en bonos en dólares puede ser un canje por un bono nuevo (quita de capital, cupón semestral, años de
  gracia, plazo con amortización en cuotas iguales) que se tiene hasta su vencimiento; su valor al rendimiento de salida es el
  "valor de recupero" que se usa en la probabilidad implícita y se compara con el umbral de equilibrio.

## Reorganización para research (30/11/2026, noche)
- Página en tres bloques: riesgo soberano (riesgo país, curva USD, riesgo político 2027), pesos (dólar e inflación implícitos)
  y herramientas (simulador, comparador, histórico). Arriba, "Lo que dice hoy el mercado": una línea por tema armada por reglas.
- Riesgo político: una sola tarjeta con dos mediciones. (1) Curva de default por tramos y por ley: λ constante por tramo
  (hasta el cambio de gobierno, dos años siguientes, 3–5, 6–9, 10+), ajuste conjunto de todos los bonos de cada ley con error
  en puntos de TIR (error de precio % / vida media) y penalidad chica a los saltos entre tramos posteriores al cambio de
  gobierno (en ese corte no hay penalidad: es el quiebre que se mide). Descuento con curva cero cupón de EE.UU. obtenida por
  bootstrap de los rendimientos par. (2) Forward entre Bonares. Con datos sintéticos el ajuste recupera un escalón 5% → 40%.
- Simulador: el default es un tipo de escenario (ya no un % dentro de otro); fecha por defecto = primer pago posterior al
  cambio de gobierno; condiciones de canje por ley; en pesos, reperfilamiento (pagos corridos N meses) y quita.
- Controles diarios (datos/controles_modelos.json, salud.py): el simulador sin default tiene que reproducir la TIR MEP de
  cada bono (si no, la corrida queda en rojo) y el ajuste por tramos no puede errar más de US$ 5 por bono (aviso).
- Los datos pesados (EMBI desde 1999 e histórico) van a docs/datos/*.json y se cargan después: la página pasa de ~680 a ~180 KB.

## Agregado el 30/11/2026 (tarde-noche)
- Riesgo 2027: rangos según recupero (25–40%) en portada y tarjetas, y ajuste sin los bonos poco líquidos como control de robustez.
- Histórico: se guardan también la probabilidad de default por tramo (gobierno actual, dos años siguientes, tramo largo; ley arg.
  y NY) y la TAMAR esperada del bono TAMAR más largo.
- Pesos · 3 (carry.py): dólar de equilibrio de cada LECAP/BONCAP contra el techo de la banda, y TAMAR que espera el mercado
  (tamar.py, antes solo en la página técnica). Duales sin valuar (requieren modelo de opciones).
- Workflow: opción "publicar ahora" (PUBLICAR_AHORA=1) que publica con precios en vivo sin guardar ningún historial.

## Herramientas y reorganización (30/11/2026, noche)
- La página pone primero el análisis propio (riesgo 2027, herramientas, simulador, carry, qué mueve al riesgo país) y abajo los
  "Datos de base" (curvas, implícitos, comparador, histórico), que se consiguen en otros lados.
- herramientas_usd.py, tres herramientas sobre todos los bonos en dólares (cálculo en el navegador): reestructuración de toda la
  curva con condiciones de canje y trato a ley NY; precio y retorno con un riesgo país objetivo en una fecha (y el máximo para no
  perder); probabilidad de default que paga el precio de cada bono contra la del usuario y retorno esperado con la suya.
- Estudio de eventos: reacción del riesgo país por tipo de evento en los últimos 10 años (5 ruedas, en % del nivel). Se sumaron
  23 eventos 2016–2025 (79 en total). Faltan los de 2026.
