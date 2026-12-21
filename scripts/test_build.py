"""Pruebas del cálculo de «¿Cuántas veces le ganó a la inflación?». Uso: python -m unittest scripts/test_build.py"""
import copy
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as b  # noqa: E402

# Copia fija del snapshot (sólo las consultas largo_*): el gate prueba las cuentas, no los datos del día.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "snapshot_ventanas.json"


def datos(n_meses=30, infl=2.0, tasa=24.0, uva_mes=1.0, blue_mes=0.0, desde="2020-01"):
    meses = [desde]
    while len(meses) < n_meses:
        y, m = int(meses[-1][:4]), int(meses[-1][5:7])
        meses.append(f"{y + (m == 12)}-{m % 12 + 1:02d}")
    uva = [100 * (1 + uva_mes / 100) ** i for i in range(n_meses)]
    blue = [(100 * (1 + blue_mes / 100) ** i, 98 * (1 + blue_mes / 100) ** i) for i in range(n_meses)]
    return {"meses": meses, "infl": [infl] * n_meses, "tasa": [tasa] * n_meses, "uva": uva,
            "dias": [30] * n_meses, "usd": {"blue": blue, "mep": [(v, v) for v, _ in blue]}}


class Ventanas(unittest.TestCase):
    def test_cantidad_de_entradas(self):
        d = datos(30)
        for n in b.PLAZOS_VM:
            self.assertEqual(len(b.ventanas(d, n, 0, d["meses"][0])), 30 - n)

    def test_uva_sin_extra_sigue_a_la_uva(self):
        d = datos(30, infl=1.0, uva_mes=1.0)
        r = b.ventana(d, 0, 12, 0)
        self.assertAlmostEqual(r["uva"], 0.0, places=9)  # UVA = inflación: empata
        self.assertGreater(b.ventana(d, 0, 12, 2)["uva"], 1.9)  # 2% anual extra

    def test_dolar_compra_venta_y_costo_mep(self):
        d = datos(30, infl=0.0, blue_mes=0.0)
        r = b.ventana(d, 0, 3, 0)
        self.assertAlmostEqual(r["blue"], -2.0)  # compra 98 / venta 100
        self.assertAlmostEqual(r["mep"], -1.0)   # 1% ida y vuelta

    def test_uva_180_dias_sin_ventana_de_3_meses(self):
        d = datos(80, desde="2020-01")
        vs = dict(b.ventanas(d, 3, 0, "2020-01"))
        self.assertIsNone(vs["2024-06"]["uva"])
        self.assertIsNotNone(vs["2025-02"]["uva"])
        self.assertIsNotNone(b.ventana(d, d["meses"].index("2024-06"), 6, 0)["uva"])

    def test_matriz_banda_y_ninguna(self):
        vs = [("a", {"pf": 2.0, "uva": 0.5}), ("b", {"pf": -0.5, "uva": -3.0}), ("c", {"pf": -2, "uva": None})]
        m = b.matriz_vm(vs, ["pf", "uva"])
        self.assertEqual(m["pf"], {"g": 1, "p": 1, "l": 1, "n": 3})
        self.assertEqual(m["uva"], {"g": 0, "p": 1, "l": 1, "n": 2})
        self.assertEqual(m["ninguna"], 2)  # b y c: nadie arriba de la inflación


class DatosDelSnapshot(unittest.TestCase):
    """Un hueco en los datos achica la cuenta, pero lo dice: nunca en silencio."""

    @classmethod
    def setUpClass(cls):
        cls.snap = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_snapshot_completo_sin_avisos(self):
        d = b.datos_ventanas(copy.deepcopy(self.snap))
        self.assertEqual(d["inicio"], b.INICIO_VM)
        self.assertEqual(d["avisos"], [])

    def test_hueco_en_el_blue_mueve_el_inicio_y_avisa(self):
        snap = copy.deepcopy(self.snap)
        datos = snap["calls"]["largo_blue"]["datos"]
        snap["calls"]["largo_blue"]["datos"] = [x for x in datos if not x["fecha"].startswith("2022-07")]
        d = b.datos_ventanas(snap)
        self.assertEqual(d["inicio"], "2022-08")
        self.assertTrue(any("hueco" in a for a in d["avisos"]))
        tit, lead = b.titular_vm({n: b.ventanas(d, n, 2, d["inicio"]) for n in b.PLAZOS_VM}, d["inicio"])
        self.assertNotIn("abril de 2020", tit + lead)

    def test_mes_sin_mep_avisa(self):
        snap = copy.deepcopy(self.snap)
        datos = snap["calls"]["largo_mep"]["datos"]
        snap["calls"]["largo_mep"]["datos"] = [x for x in datos if not x["fecha"].startswith("2021-05")]
        d = b.datos_ventanas(snap)
        self.assertTrue(any("MEP" in a and "mayo de 2021" in a for a in d["avisos"]), d["avisos"])

    def test_hueco_cerca_del_final_corre_el_final_y_avisa(self):
        snap = copy.deepcopy(self.snap)
        datos = snap["calls"]["largo_blue"]["datos"]
        snap["calls"]["largo_blue"]["datos"] = [x for x in datos if not x["fecha"].startswith("2026-08")]
        d = b.datos_ventanas(snap)
        self.assertEqual(d["meses"][-1], "2026-07")
        aviso = next(a for a in d["avisos"] if "llega hasta julio de 2026" in a)
        self.assertIn("agosto de 2026 sin dólar blue", aviso)
        self.assertNotIn("septiembre", aviso)

    def test_hueco_de_tasa_nombra_el_mes_del_hueco(self):
        snap = copy.deepcopy(self.snap)
        s = next(x for x in snap["calls"]["largo_series"]["series"] if x.get("serie_id") == "bcra:1190")
        s["datos"] = [x for x in s["datos"] if not x["fecha"].startswith("2025-06")]
        d = b.datos_ventanas(snap)
        aviso = next(a for a in d["avisos"] if "llega hasta" in a)
        self.assertIn("junio de 2025 sin tasa de plazo fijo", aviso)
        self.assertNotIn("julio de 2025", aviso)

    def test_serie_cortada_temprano_no_rompe_el_build(self):
        snap = copy.deepcopy(self.snap)
        datos = snap["calls"]["largo_blue"]["datos"]
        snap["calls"]["largo_blue"]["datos"] = [x for x in datos if x["fecha"][:7] <= "2020-06"]
        self.assertIsNone(b.datos_ventanas(snap))

    def test_sin_historia_larga_no_hay_seccion_pero_el_control_tiene_script(self):
        snap = copy.deepcopy(self.snap)
        del snap["calls"]["largo_mep"]
        self.assertIsNone(b.datos_ventanas(snap))
        self.assertIn("uvasp", b.JS_UVA)
        self.assertNotIn("uvasp", b.JS_VM)


class Escala(unittest.TestCase):
    def test_palabras(self):
        self.assertEqual(b.escala_vm(55, 55, False), "en todas las 55 veces")
        self.assertEqual(b.escala_vm(50, 55, False), "casi siempre (50 de 55)")
        self.assertEqual(b.escala_vm(50, 55, True), "la mayoría de las veces (50 de 55)")
        self.assertEqual(b.escala_vm(30, 55, False), "depende de cuándo entraste (30 de 55)")


class Medicion(unittest.TestCase):
    """El tablero publicado manda visitas y clics al buzón; una copia (fork, localhost, archivo) no manda nada."""

    ARNES = r"""
const js = require("fs").readFileSync(0, "utf8");
const [host, ruta] = process.argv.slice(1);
const enviados = [], oyentes = {};
const a = (href, enHeader) => ({ getAttribute: () => href, closest: (s) => s === "a" ? a(href, enHeader) : (s === "header" && enHeader ? {} : null) });
global.window = { location: { hostname: host, pathname: ruta, search: "?utm_source=x" } };
global.location = window.location;
global.document = { referrer: "https://t.co/abc", addEventListener: (t, f) => { oyentes[t] = f; } };
global.sessionStorage = { _: {}, getItem(k) { return this._[k] || null; }, setItem(k, v) { this._[k] = v; } };
Object.defineProperty(global, "navigator", { value: { sendBeacon: (u, b) => { enviados.push(b); return true; } }, configurable: true });
new Function(js)();
if (oyentes.click) {
  oyentes.click({ target: { closest: () => a("https://argentinadata.mymcps.dev/?ref=coyuntura-argentina", false) } });
  oyentes.click({ target: { closest: () => a("https://github.com/abenassi/coyuntura-argentina#readme", false) } });
  oyentes.click({ target: { closest: () => a("data.json", false) } });
  oyentes.click({ target: { closest: () => a("https://argentinadata.mymcps.dev/privacy#analitica", false) } });
  oyentes.toggle({ target: { tagName: "DETAILS", open: true, classList: { contains: (c) => c === "adv" }, closest: () => ({ id: "dolar" }) } });
}
Promise.all(enviados.map((b) => b.text())).then((t) => console.log(JSON.stringify(t.map((x) => JSON.parse(x)))));
"""

    def correr(self, host, ruta):
        import subprocess
        r = subprocess.run(["node", "-e", self.ARNES, host, ruta], input=b.JS_ANALYTICS, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    @unittest.skipUnless(shutil.which("node"), "sin node")
    def test_publicado_manda_visita_y_clics(self):
        evs = self.correr("abenassi.github.io", "/coyuntura-argentina/")
        self.assertEqual([(e["evento"], e["props"]) for e in evs], [
            ("pageview", {}),
            ("clic_mcp", {"destino": "pie"}),
            ("clic_repo", {"destino": "readme"}),
            ("clic_repo", {"destino": "datos"}),
            ("curiosos_abierto", {"seccion": "dolar"}),
        ])
        self.assertEqual({e["sitio"] for e in evs}, {"coyuntura-argentina"})
        self.assertEqual(evs[0]["referrer"], "https://t.co/abc")
        self.assertEqual(evs[0]["utm_source"], "x")
        self.assertEqual(len({e["sesion"] for e in evs}), 1)

    @unittest.skipUnless(shutil.which("node"), "sin node")
    def test_una_copia_no_manda_nada(self):
        for host, ruta in [("otra-persona.github.io", "/coyuntura-argentina/"), ("abenassi.github.io", "/otro-repo/"),
                           ("localhost", "/"), ("", "/home/yo/site/index.html")]:
            self.assertEqual(self.correr(host, ruta), [], (host, ruta))

    def test_la_pagina_lleva_la_medicion_y_el_aviso(self):
        self.assertNotIn("__HOST__", b.JS_ANALYTICS)
        pagina = b.build().read_text(encoding="utf-8")
        self.assertIn(b.JS_ANALYTICS.strip()[:60], pagina)
        self.assertIn(b.URL_PRIVACIDAD, pagina)
        self.assertNotIn('href="https://argentinadata.mymcps.dev"', pagina)  # todo link al MCP lleva el ref
        self.assertIn(b.URL_MCP, pagina)

    def test_secciones_que_acepta_el_buzon(self):
        # El buzón de Argentina Data acepta `curiosos_abierto` sólo con estas secciones
        # (SECCIONES_TABLERO_COYUNTURA en su src/analytics/eventos-web.ts). Una sección nueva se suma en los dos.
        import re
        ids = set(re.findall(r'<section id="(\w+)"', Path(b.__file__).read_text(encoding="utf-8")))
        self.assertEqual(ids, {"termometro", "inflacion", "dolar", "ahorro", "vm", "reservas"})


if __name__ == "__main__":
    unittest.main()
