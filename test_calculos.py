import json
import unittest
from datetime import date
from pathlib import Path

import calculos as c

FAM = json.loads((Path(__file__).parent / "bonos.json").read_text(encoding="utf-8"))["familias"]


class TestFlujos(unittest.TestCase):
    def test_amortiza_100(self):
        for k, f in FAM.items():
            self.assertAlmostEqual(sum(x.amortizacion for x in c.flujos(f)), 100, places=9, msg=k)

    def test_gd30_cuotas(self):
        am = c.cronograma_amortizacion(FAM["2030"]["amortizacion"])
        self.assertEqual(am[date(2024, 7, 9)], 4.0)
        self.assertAlmostEqual(am[date(2030, 7, 9)], 8.0)
        self.assertEqual(len(am), 13)

    def test_gd30_cupon_enero_2027(self):
        # residual 64 (pagó 4 + 4x8), tasa 0,75% semestral -> 64 * 0,375% = 0,24
        f = next(x for x in c.flujos(FAM["2030"]) if x.fecha == date(2027, 1, 9))
        self.assertAlmostEqual(f.residual_antes, 64.0)
        self.assertAlmostEqual(f.interes, 0.24)

    def test_primer_cupon_periodo_corto(self):
        # 4/9/2020 a 9/7/2021 = 305 días 30/360
        f = c.flujos(FAM["2030"])[0]
        self.assertAlmostEqual(f.interes, 100 * 0.00125 * 305 / 360)

    def test_step_up_gd35(self):
        fl = {x.fecha: x for x in c.flujos(FAM["2035"])}
        self.assertAlmostEqual(fl[date(2028, 1, 9)].interes, 4.75 / 2)
        self.assertAlmostEqual(fl[date(2029, 1, 9)].interes, 5.0 / 2)

    def test_tir_ida_y_vuelta(self):
        liq = date(2026, 11, 11)
        for k, f in FAM.items():
            fut = [x for x in c.flujos(f) if x.fecha_pago > liq]
            t = [(x.fecha_pago - liq).days / 365 for x in fut]
            precio = c._vp([x.total for x in fut], t, 0.10)
            r = c.valuar(f, precio, liq)
            self.assertAlmostEqual(r.tir, 0.10, places=7, msg=k)

    def test_dia_habil(self):
        self.assertEqual(c.dia_habil(date(2027, 1, 9)), date(2027, 1, 11))  # sábado



class TestFeriados(unittest.TestCase):
    def test_pago_en_feriado_pasa_al_habil(self):
        import feriados
        feriados.FERIADOS.add(date(2030, 7, 9))  # 9 de julio siempre es feriado
        self.assertEqual(c.dia_habil(date(2030, 7, 9)), date(2030, 7, 10))

    def test_liquidacion_saltea_feriado(self):
        import feriados
        feriados.FERIADOS.add(date(2026, 11, 23))
        self.assertEqual(c.liquidacion_t1(date(2026, 11, 20)), date(2026, 11, 24))  # viernes -> martes


class TestBoncer(unittest.TestCase):
    def test_tx28_residual_y_cuotas(self):
        import instrumentos as I
        t = json.loads((Path(__file__).parent / "datos" / "titulos_manuales.json").read_text(encoding="utf-8"))["titulos"][0]
        fl = dict(I.flujos_cupon(t, 2.25))
        # 9/11/2026: cuota 10 + interés semestral sobre residual 50 (ya pagó 5 cuotas) = 10 + 50*2,25%/2
        self.assertAlmostEqual(fl[date(2026, 11, 9)], 10 + 50 * 0.0225 / 2)
        self.assertAlmostEqual(sum(a["porcentaje"] for a in t["amortizacion"]), 100)
        self.assertEqual(max(fl), date(2028, 11, 9))


class TestNelsonSiegel(unittest.TestCase):
    def test_recupera_una_curva_conocida(self):
        # se inventa una curva NS, se leen 8 "bonos" sobre ella y el ajuste tiene que volver a pasar por ellos
        import nelson_siegel as N
        real = {"b0": 0.20, "b1": 0.06, "b2": -0.04, "tau": 0.8}
        pts = [(t, N.tir_en(real, t)) for t in (0.05, 0.15, 0.3, 0.5, 0.8, 1.1, 1.5, 2.0)]
        c = N.ajustar(pts)
        self.assertLess(c["error_medio_pb"], 1.0)
        for t, y in pts:
            self.assertAlmostEqual(N.tir_en(c, t), y, places=2)

    def test_bloques_exactos_y_sin_separar_lo_que_no_se_puede(self):
        # inflación inventada mes a mes; bonos CER "perfectos" que vencen el 15/1, 15/3 y 15/4.
        # Nov sale solo; dic y ene NO se pueden separar (ningún bono vence en el medio): un bloque con el
        # promedio geométrico de los dos; feb solo.
        import math
        from datetime import timedelta
        import nelson_siegel as N
        pub = date(2026, 12, 15)
        verdad = {"2026-11": 1.8, "2026-12": 2.4, "2027-01": 1.6, "2027-02": 1.9}
        def suba(hasta):
            g = 1.0
            for mes, pi in verdad.items():
                d0, d1 = N.ventana_mes(mes)
                dentro = (min(d1, hasta) - max(d0, pub)).days
                if dentro > 0:
                    g *= (1 + pi / 100) ** (dentro / (d1 - d0).days)
            return g
        fines = [date(2027, 1, 15), date(2027, 3, 15), date(2027, 4, 15)]
        pts = [{"ticker": f"B{i}", "cer_hasta": f, "suba_futura": suba(f), "spread": 0.1, "tasa_fija_de": "curva"}
               for i, f in enumerate(fines)]
        bl = N.bloques(pts, {pub: 1.0, pub - timedelta(days=40): 0.98})
        self.assertEqual([b["nombre"] for b in bl], ["nov-26", "dic-26 a ene-27", "feb-27"])
        self.assertAlmostEqual(bl[0]["mercado"], 1.8, places=9)
        self.assertAlmostEqual(bl[1]["mercado"], (math.sqrt(1.024 * 1.016) - 1) * 100, places=9)
        self.assertAlmostEqual(bl[2]["mercado"], 1.9, places=9)
        # banda = media punta de cada bono que delimita el bloque
        self.assertTrue(bl[1]["banda_min"] < bl[1]["mercado"] < bl[1]["banda_max"])

    def test_interpolacion_exacta_en_los_vencimientos(self):
        # con inflación pareja de 2% mensual, la interpolación tiene que dar 2% en todos los meses (anual 26,8%)
        import math
        from datetime import timedelta
        import nelson_siegel as N
        pub = date(2026, 12, 15)
        def suba(hasta):
            g = 1.0
            for k in range(12):
                mes = N._mas_meses("2026-11", k)
                d0, d1 = N.ventana_mes(mes)
                dentro = (min(d1, hasta) - max(d0, pub)).days
                if dentro > 0:
                    g *= 1.02 ** (dentro / (d1 - d0).days)
            return g
        pts = [{"ticker": f"B{i}", "cer_hasta": f, "suba_futura": suba(f), "spread": 0.1, "tasa_fija_de": "x"}
               for i, f in enumerate([date(2027, 1, 15), date(2027, 3, 15), date(2027, 5, 15)])]
        cer = {pub: 1.0, pub - timedelta(days=40): 0.98}
        bl = N.bloques(pts, cer)
        meses = N.meses_interpolados(pts, cer, bl)
        self.assertEqual([m["mes"] for m in meses][:4], ["2026-11", "2026-12", "2027-01", "2027-02"])
        for m in meses:
            self.assertAlmostEqual(m["mensual"], 2.0, delta=0.02)
            self.assertAlmostEqual(m["anual"], (1.02 ** 12 - 1) * 100, delta=0.3)
            self.assertTrue(m["mensual_min"] <= m["mensual"] <= m["mensual_max"])   # nunca fuera de sus puntas
        self.assertTrue(meses[0]["vencimiento_propio"])     # noviembre: lo cierra el bono del 15/1
        self.assertFalse(meses[1]["vencimiento_propio"])    # diciembre: ningún bono vence el 15/2

    def test_mes_interpolado_es_el_promedio_del_bloque(self):
        # dic 2,4% y ene 1,6% sin bono en el medio: los dos meses tienen que dar el promedio del bloque, no inventar
        # una pendiente (crítica del agente 2, 3ra vuelta)
        import math
        from datetime import timedelta
        import nelson_siegel as N
        pub = date(2026, 12, 15)
        verdad = {"2026-11": 1.8, "2026-12": 2.4, "2027-01": 1.6, "2027-02": 1.9}
        def suba(hasta):
            g = 1.0
            for mes, pi in verdad.items():
                d0, d1 = N.ventana_mes(mes)
                dentro = (min(d1, hasta) - max(d0, pub)).days
                if dentro > 0:
                    g *= (1 + pi / 100) ** (dentro / (d1 - d0).days)
            return g
        pts = [{"ticker": f"B{i}", "cer_hasta": f, "suba_futura": suba(f), "spread": 0.1, "tasa_fija_de": "x"}
               for i, f in enumerate([date(2027, 1, 15), date(2027, 3, 15), date(2027, 4, 15)])]
        cer = {pub: 1.0, pub - timedelta(days=40): 0.98}
        meses = {m["mes"]: m for m in N.meses_interpolados(pts, cer, N.bloques(pts, cer))}
        prom = (math.sqrt(1.024 * 1.016) - 1) * 100
        self.assertAlmostEqual(meses["2026-12"]["mensual"], prom, places=6)
        self.assertAlmostEqual(meses["2027-01"]["mensual"], prom, places=6)
        self.assertAlmostEqual(meses["2026-11"]["mensual"], 1.8, places=6)

    def test_tasa_fija_interpolada_sin_extrapolar(self):
        import math
        import nelson_siegel as N
        pf = [{"plazo": 0.2, "tir": 25.0}, {"plazo": 0.6, "tir": 29.0}]
        self.assertAlmostEqual(N.tasa_fija_interpolada(pf, 0.4), (math.log(1.25) + math.log(1.29)) / 2, places=12)
        self.assertIsNone(N.tasa_fija_interpolada(pf, 0.7))

    def test_tamar_tem_ida_y_vuelta(self):
        import tamar as TM
        for x in (10.0, 24.4375 + 2.5, 35.0):
            self.assertAlmostEqual(TM.tasa_desde_tem(TM.tem(x)), x, places=9)

    def test_ventana_del_mes_regla_bcra(self):
        # la inflación de noviembre sube el CER del 16/12 al 15/1 (ventana 15/12 exclusive → 15/1 inclusive)
        import nelson_siegel as N
        self.assertEqual(N.ventana_mes("2026-11"), (date(2026, 12, 15), date(2027, 1, 15)))
        self.assertEqual(N.ventana_mes("2026-12"), (date(2027, 1, 15), date(2027, 2, 15)))

    def test_inflacion_futura_saca_lo_ya_publicado(self):
        # tasa fija plana 30%, un CER cero cupón a 1 año que paga real 5%, CER ya publicado +3%:
        # suba total = 1,30/1,05; la futura tiene que ser eso dividido 1,03
        import math
        from datetime import timedelta
        import nelson_siegel as N
        import instrumentos as I
        liq = date(2026, 11, 13)
        a = I.restar_habiles(liq, 10)
        pub = a + timedelta(days=46)
        cer = {a: 100.0, pub: 103.0}
        fija = {"b0": math.log(1.30), "b1": 0.0, "b2": 0.0, "tau": 1.0, "plazo_max": 2.0}
        b = I.restar_habiles(liq + timedelta(days=365), 10)
        pts = N.inflacion_futura(fija, [{"ticker": "X", "plazo": 1.0, "tir": 5.0, "spread": 0.1, "cer_hasta": b}], liq, cer)
        self.assertAlmostEqual(pts[0]["suba_futura"], 1.30 / 1.05 / 1.03, places=12)
        self.assertEqual(pts[0]["dias_futuros"], (b - pub).days)

    def test_ponderar_por_duration_ignora_el_ruido_corto(self):
        # una letra de 2 semanas con 3 puntos de error de tasa casi no debe mover una curva de 7 bonos
        import nelson_siegel as N
        verdad = {"b0": 0.25, "b1": 0.02, "b2": 0.0, "tau": 1.0}
        pts = [(t, N.tir_en(verdad, t), t) for t in (0.3, 0.5, 0.8, 1.1, 1.5, 2.0)]
        pts.append((0.04, N.tir_en(verdad, 0.04) + 3.0, 0.04))
        c = N.ajustar(pts)
        self.assertAlmostEqual(N.tir_en(c, 1.0), N.tir_en(verdad, 1.0), delta=0.05)

    def test_bonte_flujo_por_flujo_en_curva_plana(self):
        # curva plana al 25% continuo hasta 0,6 años; un bono con cupones hasta 3 años valuado a esa misma tasa
        # tiene que devolver una forward de 25% (si no, la valuación flujo por flujo está mal)
        import math
        import nelson_siegel as N
        fija = {"b0": 0.25, "b1": 0.0, "b2": 0.0, "tau": 1.0, "plazo_max": 0.6}
        flujos = [(0.5 * k, 14.75) for k in range(1, 6)] + [(3.0, 114.75)]
        precio = sum(c * math.exp(-0.25 * t) for t, c in flujos)
        self.assertAlmostEqual(N._forward_que_valua(fija, flujos, precio), 0.25, places=9)

    def test_rem_reparte_lo_que_falta_sin_pasarse(self):
        # 12 meses = 21,8%; los meses explícitos ya se llevan una parte: los otros se reparten SOLO lo que falta
        import math, json, glob
        import expectativas as X
        r = json.load(open(sorted(glob.glob("datos/rem/*.json"))[-1], encoding="utf-8"))["total"]
        h = r["ipc"]["12m"]["hasta"]
        meses = ["2026-11", "2026-12"] + [f"2027-{k:02d}" for k in range(1, 11)]
        if h == "oct-27":
            tot = math.prod(1 + X.inflacion_rem(r, m) / 100 for m in meses)
            self.assertAlmostEqual((tot - 1) * 100, r["ipc"]["12m"]["valor"], places=9)

    def test_no_usa_cer_mas_largos_que_la_curva_fija(self):
        # sin tasa fija a ese plazo no hay contra qué comparar: el bono CER queda fuera (no se extrapola)
        import nelson_siegel as N
        fija = {"b0": 0.2, "b1": 0.0, "b2": 0.0, "tau": 1.0, "plazo_max": 0.5}
        cer = {date(2026, 10, 29): 100.0, date(2026, 12, 15): 103.0}
        p = {"ticker": "LARGO", "plazo": 1.5, "tir": 5.0, "spread": 0.1, "cer_hasta": date(2028, 4, 1)}
        self.assertEqual(N.inflacion_futura(fija, [p], date(2026, 11, 13), cer), [])



class TestPuntas(unittest.TestCase):
    def test_mediana_ignora_una_foto_rara(self):
        import json, tempfile
        from pathlib import Path
        import puntas as P
        viejo = P.CARPETA
        P.CARPETA = Path(tempfile.mkdtemp())
        try:
            for h, (b, a) in zip(("1600", "1620", "1640"), ((100, 100.2), (100, 100.4), (100, 110))):
                (P.CARPETA / f"2026-11-17_{h}.json").write_text(json.dumps({"bonos": {"T30A7": {"px_bid": b, "px_ask": a}}}))
            r = P.del_dia(date(2026, 11, 17))["T30A7"]
            self.assertAlmostEqual(r["spread"], 0.3992, places=3)
            self.assertEqual((r["fotos"], r["de"]), (3, 3))
            self.assertEqual(P.del_dia(date(2026, 11, 18)), {})
        finally:
            P.CARPETA = viejo

    def test_sin_fotos_no_excluye_por_puntas_del_cierre(self):
        import actualizar as A
        p = {"symbol": "T30A7", "px_bid": 137.55, "px_ask": 150.0, "q_op": 1113}
        self.assertIsNone(A.liquidez(p, {})[2])
        self.assertEqual(A.liquidez(p, {})[3], "cierre")
        self.assertIsNotNone(A.liquidez(p, {"T30A7": {"spread": 3.0, "fotos": 3, "de": 3}})[2])

class TestControlesIA(unittest.TestCase):
    """Los controles tienen que FALLAR cuando la IA lee mal: se prueban con lecturas adulteradas."""
    TEXTO = "LETRA ... CON VENCIMIENTO 29 DE ENERO DE 2027 ... tasa efectiva mensual del 2,25% ..."

    def lectura(self, **cambios):
        t = {"nombre": "Letra capitalizable con vencimiento 29 de enero de 2027", "fecha_emision": "2026-09-01",
             "fecha_vencimiento": "2027-01-29", "amortizacion": [{"fecha": "2027-01-29", "porcentaje": 100}],
             "fechas_pago_intereses": ["2027-01-29"], "tasa_nominal_anual_pct": None, "tasa_efectiva_mensual_pct": 2.25}
        t.update(cambios)
        return {"titulos": [t]}

    def fallas(self, lectura):
        import controles_ia as C
        return [c["regla"] for c in C.control_resolucion("1", lectura, self.TEXTO) if not c["ok"]]

    def test_lectura_correcta_pasa(self):
        self.assertEqual(self.fallas(self.lectura()), [])

    def test_detecta_errores(self):
        self.assertIn("Vencimiento del nombre = vencimiento leído", self.fallas(self.lectura(fecha_vencimiento="2027-02-26")))
        self.assertIn("La TEM leída figura en el texto", self.fallas(self.lectura(tasa_efectiva_mensual_pct=2.5)))
        self.assertIn("Amortización suma 100%", self.fallas(self.lectura(amortizacion=[{"fecha": "2027-01-29", "porcentaje": 50}])))
        self.assertIn("Emisión anterior al vencimiento", self.fallas(self.lectura(fecha_emision="2027-03-01")))

    def test_ticker_licitacion(self):
        import controles_ia as C
        lect = {"titulos": [{"nombre": "x", "ticker": "S29E7", "fecha_vencimiento": "2027-02-26", "tem_capitalizacion_pct": 2.25}]}
        malas = [c["regla"] for c in C.control_licitacion("a", lect, self.TEXTO) if not c["ok"]]
        self.assertEqual(malas, ["El ticker corresponde al vencimiento"])


class TestReglasSinIA(unittest.TestCase):
    """El alta por reglas (reglas.py) tiene que coincidir con lo que leyó la IA en todo el historial."""

    def test_tem_igual_a_la_ia(self):
        import reglas
        r = reglas.control()
        self.assertEqual(r["tasas_distintas"], [])
        self.assertGreaterEqual(r["tasas_ok"], 5)

    def test_emision_casi_siempre_igual(self):
        import reglas
        r = reglas.control()   # 2 de 29 se liquidaron a T+3 (S10N5, S31G6): se tolera hasta 10%
        self.assertLessEqual(len(r["emision_distinta"]), 0.1 * (r["emision_ok"] + len(r["emision_distinta"])))

    def test_lee_fila_de_comunicado(self):
        import reglas
        t = "|".join(["LETRA DEL TESORO NACIONAL CAPITALIZABLE EN PESOS CON VENCIMIENTO 26 DE FEBRERO DE 2027 (S26F7 - nueva)",
                      "$ 3.783.368", "$ 2.078.224", "$ 2.078.224", "2,10% (**)", "28,32%", "$ 2.078.224"])
        n = reglas.leer_comunicado(t)[0]
        self.assertEqual((n["ticker"], n["vencimiento"], n["porcentajes"][:2]), ("S26F7", "2027-02-26", [2.10, 28.32]))


class TestDefaultImplicito(unittest.TestCase):
    """Probabilidad de default implícita: con datos sintéticos conocidos, el cálculo tiene que devolver lo que se puso."""

    def bono(self, anios, cupon=10.0):
        n = int(anios * 2)
        return [((i + 1) / 2, cupon / 2 + (100 if i == n - 1 else 0), 100.0) for i in range(n)]

    def test_ceros_de_curva_plana(self):
        import default_implicito as DI
        z = DI.ceros([(0.25, 5.0), (30, 5.0)])
        self.assertAlmostEqual(DI._interp(z, 10), 5.0625, places=3)   # 5% semestral = 5,0625% efectivo anual

    def test_recupera_lambda(self):
        import default_implicito as DI
        z, fl = DI.ceros([(0.25, 5.0), (30, 5.0)]), self.bono(5)
        precio = DI.valor(fl, z, 40, lambda t: 0.10 * t)
        self.assertAlmostEqual(DI.lam_constante(fl, precio, z, 40), 0.10, places=4)

    def test_lambda_cerca_de_spread_sobre_uno_menos_recupero(self):
        import default_implicito as DI
        z, fl = DI.ceros([(0.25, 5.0), (30, 5.0)]), self.bono(5)
        precio = DI.valor(fl, z, 40, lambda t: 0.05 * t)
        lo, hi = 0.0, 1.0                                    # TIR del bono a ese precio
        for _ in range(100):
            y = (lo + hi) / 2
            lo, hi = (y, hi) if sum(p / (1 + y) ** t for t, p, _ in fl) > precio else (lo, y)
        spread = (lo + hi) / 2 - 0.050625
        self.assertAlmostEqual(spread / 0.6, 0.05, delta=0.01)   # regla práctica: λ ≈ spread / (1 − R)

    def test_tramos_recuperan_escalon(self):
        import default_implicito as DI
        z = DI.ceros([(0.25, 5.0), (30, 5.0)])
        cortes = [1.0, 3.0, 6.0, 10.0, 40.0]
        verdad = DI.integral_tramos(cortes, [0.05, 0.40, 0.15, 0.15, 0.15])
        bonos = []
        for i, a in enumerate((0.9, 2.5, 2.9, 5.5, 9.0, 15.0)):
            fl = self.bono(a)
            bonos.append({"ticker": f"B{i}", "anios": a, "flujos": fl, "precio": DI.valor(fl, z, 40, verdad), "lam": 0.2})
        r = DI.bootstrap(bonos, z, cortes)
        self.assertAlmostEqual(r[0]["lam"], 0.05, delta=0.02)
        self.assertAlmostEqual(r[1]["lam"], 0.40, delta=0.05)
        self.assertLess(max(abs(e) for e in r[0]["errores"].values()), 1.0)


class TestSimuladorDatos(unittest.TestCase):
    def test_control_detecta_tir_distinta(self):
        import simulador as SIM
        datos = {"hoy": "2026-12-01", "activos": [
            {"id": "X", "tipo": "usd", "precio": 100.0, "tir_mep": 10.0, "flujos": [["2027-12-01", 10.0, 100.0]]},
            {"id": "Y", "tipo": "usd", "precio": 100.0, "tir_mep": 5.0, "flujos": [["2027-12-01", 10.0, 100.0]]}]}
        self.assertEqual([m.split()[0] for m in SIM.control(datos)], ["Y"])


if __name__ == "__main__":
    unittest.main()
