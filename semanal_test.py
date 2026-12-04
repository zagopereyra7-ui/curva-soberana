"""Pruebas del control del Semanal: errores que la IA podría cometer y que el control TIENE que frenar.
Uso: python semanal_test.py   (sale con error si alguna prueba no da lo esperado)"""
import json
import sys
from pathlib import Path

import semanal_fichas as FI

sys.stdout.reconfigure(encoding="utf-8")
h = json.load(open(sorted(Path("datos/semanal").glob("hechos_*.json"))[-1], encoding="utf-8"))
F = FI.fichas(dict(h, variables=[v for v in h["variables"] if not v.get("en_revision")]))
be = next(k[:-8] for k in F if k.startswith("be.") and k.endswith(".periodo"))
be2 = [k[:-8] for k in F if k.startswith("be.") and k.endswith(".periodo")][1]
PRUEBAS = [  # (texto, ¿tiene que pasar?, qué prueba)
    ("El riesgo país cerró en {embi.valor}.", True, "dato correcto"),
    ("El riesgo país cerró en {brecha.valor}.", False, "dato de otra variable"),
    ("El riesgo país cerró en 970 pb.", False, "número escrito a mano"),
    ("El riesgo país cerró en {embi.valor_final}.", False, "referencia inventada"),
    ("La T15E7 rinde {T30A7.tir}.", False, "TIR de otro bono"),
    ("La T15E7 rinde {T30A7.tir} y la T30A7 rinde {T15E7.tir}.", False, "bonos cruzados"),
    ("La T15E7 rinde {T15E7.tir} y la T30A7 rinde {T30A7.tir}.", True, "dos bonos bien"),
    (f"El breakeven es {{{be}.mercado}}.", False, "breakeven sin período"),
    (f"Para {{{be}.periodo}} el breakeven fue {{{be2}.mercado}}.", False, "breakeven de otro período"),
    (f"Para la inflación de {{{be}.mes}} el breakeven es {{{be}.mercado}}.", True, "breakeven por mes de inflación"),
    (f"Para la inflación de {{{be}.mes}} el breakeven es {{{be2}.mercado}}.", False, "breakeven de otro mes"),
    (f"Para {{{be}.periodo}} el breakeven fue {{{be}.mercado}}.", True, "breakeven bien"),
    ("La T15E7 rinde una TEM de {T15E7.tem} y la S16L7, una TEM de {S16L7.tem}.", True, "dos bonos, dato después del nombre"),
    ("La TEM pasa de {T15E7.tem} en la T15E7 a {S16L7.tem} en la S16L7.", False, "dato antes del nombre del bono (ambiguo)"),
    ("El índice dólar (DXY) cerró en {dxy.valor}, su máximo de 12 meses.", F["dxy.valor"]["txt"] == F.get("dxy.max12", {}).get("txt"), "máximo de 12 meses (según el dato)"),
    ("El riesgo país cerró en {embi.valor}, su máximo de 12 meses.", F["embi.valor"]["txt"] == F.get("embi.max12", {}).get("txt"), "máximo de 12 meses falso"),
    ("El riesgo país cerró en {embi.valor}, el pico de la semana.", F["embi.valor"]["txt"] == F.get("embi.pico_sem", {}).get("txt"), "pico de la semana falso"),
    ("El pico del riesgo país fue {embi.pico_sem} el {embi.pico_sem_fecha}.", True, "pico citado con su fecha"),
    ("El riesgo país cerró en {embi.valor}, lejos de su máximo de 12 meses de {embi.max12}.", True, "cita el máximo, no lo afirma"),
    ("El riesgo país cayó {embi.cambio}.", False, "doble signo («cayó −98 pb»)"),
    ("El riesgo país tuvo un cambio de {embi.cambio}.", True, "cambio sin doble signo"),
    ("El riesgo país bajó {embi.cambio_abs}.", True, "verbo correcto con dato sin signo"),
    ("El riesgo país subió {embi.cambio_abs}.", False, "verbo en la dirección equivocada"),
    ("La TZXD6 fue la excepción: subió {TZXD6.cambio_abs}, hasta {TZXD6.tir}.", F.get("TZXD6.cambio_abs", {}).get("signo", 1) > 0, "dos puntos no cortan la oración"),
    ("La brecha quedó en {brecha.valor} y el riesgo país en 1.000 pb.", False, "un número a mano entre datos buenos"),
]
mal = 0
for texto, debe, que in PRUEBAS:
    ok = FI.verificar_texto(texto, F)["ok"]
    bien = ok == debe
    mal += not bien
    print("✓" if bien else "✗", que, "→", "pasa" if ok else "frena")
import semanal as S
nan = float("nan")
LIQ = [  # (fila del historial, ¿queda afuera?, qué prueba)
    ({"ops": 3.0, "motivo": nan, "fecha_precio": "2026-12-04"}, True, "liquidez: menos de 10 operaciones"),
    ({"ops": 250.0, "motivo": nan}, False, "liquidez: bono con operaciones suficientes"),
    ({"ops": 250.0, "motivo": "Poca liquidez: 3.1% entre comprador y vendedor durante la rueda"}, True, "liquidez: spread ancho en la rueda"),
    ({"ops": nan, "motivo": nan}, False, "liquidez: sin dato guardado no excluye"),
]
for fila, debe, que in LIQ:
    fuera = bool(S._liquidez(fila))
    bien = fuera == debe
    mal += not bien
    print("✓" if bien else "✗", que, "→", "afuera" if fuera else "adentro")
lecaps = [(x / 20, 28 + x / 4, "") for x in range(2, 10)]
CORTE = [
    (len(S._tramos(lecaps + [(1.81, 31.9, "TY30P")])) == 2, "curva: un bono solo a 1,4 años de las LECAP queda aparte"),
    (len(S._tramos(lecaps)) == 1, "curva: LECAP seguidas no se cortan"),
]
for bien, que in CORTE:
    mal += not bien
    print("✓" if bien else "✗", que)
PRUEBAS = PRUEBAS + LIQ + CORTE
print(f"{len(PRUEBAS) - mal}/{len(PRUEBAS)} pruebas bien")
sys.exit(1 if mal else 0)
