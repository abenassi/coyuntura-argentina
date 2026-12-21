#!/usr/bin/env python3
"""Arma la página del tablero (site/index.html) a partir de data/snapshot.json.

No necesita dependencias: los gráficos se dibujan como SVG dentro del HTML y la
página se puede abrir con doble clic. Sólo la sección de ahorro usa un poco de
JavaScript (inline, sin librerías) para recalcular según el período que elige quien
la mira; sin JavaScript muestra los últimos 12 meses.

Uso:
    python scripts/build.py
"""
from __future__ import annotations

import datetime as dt
import html
import json
import shutil
import sys
from pathlib import Path

from fetch_data import LARGO_DESDE

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "data" / "snapshot.json"
SITE = ROOT / "site"
TITULO = "Coyuntura argentina"
REPO_URL = "https://github.com/abenassi/coyuntura-argentina"

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES_LARGOS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                "septiembre", "octubre", "noviembre", "diciembre"]


# ---------------------------------------------------------------- utilidades

def esc(s) -> str:
    return html.escape(str(s), quote=True)


def num(x: float, dec: int = 1) -> str:
    """Número con formato argentino: 1.234,5"""
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def mes_corto(fecha: str) -> str:
    y, m = int(fecha[:4]), int(fecha[5:7])
    return f"{MESES[m - 1]} {str(y)[2:]}"


def mes_largo(fecha: str) -> str:
    y, m = int(fecha[:4]), int(fecha[5:7])
    return f"{MESES_LARGOS[m - 1]} de {y}"


def trimestre(fecha: str) -> str:
    y, m = int(fecha[:4]), int(fecha[5:7])
    return f"{(m - 1) // 3 + 1}.º trimestre de {y}"


def fecha_larga(fecha: str) -> str:
    y, m, d = int(fecha[:4]), int(fecha[5:7]), int(fecha[8:10])
    return f"{d} de {MESES_LARGOS[m - 1]} de {y}"


def serie(snap: dict, call: str, nombre_contiene: str) -> dict:
    for s in snap["calls"][call]["series"]:
        if nombre_contiene.lower() in (s["nombre"] + s["serie_id"]).lower():
            return s
    raise KeyError(nombre_contiene)


def serie_id(snap: dict, call: str, sid: str):
    """La serie con ese serie_id exacto, o None. Para las que no comparten id con otra."""
    for s in snap["calls"][call]["series"]:
        if s["serie_id"] == sid:
            return s
    return None


def puntos(s: dict, campo: str = "valor") -> list[tuple[str, float]]:
    return [(d["fecha"], d[campo]) for d in s["datos"] if d.get(campo) is not None]


# ---------------------------------------------------------------- gráficos SVG

W, H = 680, 260
PAD_L, PAD_R, PAD_T, PAD_B = 52, 64, 16, 34


def _escala(vmin: float, vmax: float, zero: bool = False):
    if zero:
        vmin = min(0, vmin)
        vmax = max(0, vmax)
    span = (vmax - vmin) or 1
    vmin -= span * 0.08 if not (zero and vmin == 0) else 0
    vmax += span * 0.08
    def y(v):
        return PAD_T + (H - PAD_T - PAD_B) * (1 - (v - vmin) / (vmax - vmin))
    return y, vmin, vmax


def _ticks(vmin: float, vmax: float, n: int = 4) -> list[float]:
    import math
    raw = (vmax - vmin) / n
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=mag)
    t = math.ceil(vmin / step) * step
    out = []
    while t <= vmax + 1e-9:
        out.append(round(t, 10))
        t += step
    return out


def _x_labels(fechas: list[str], x) -> str:
    out = []
    paso = max(1, len(fechas) // 6)
    for i, f in enumerate(fechas):
        if i % paso == 0 or i == len(fechas) - 1:
            if i != len(fechas) - 1 and len(fechas) - 1 - i < paso * 0.6:
                continue
            out.append(f'<text class="ax" x="{x(i):.1f}" y="{H - 10}" text-anchor="middle">{esc(mes_corto(f))}</text>')
    return "".join(out)


def _grid(ticks, y, fmt) -> str:
    out = []
    for t in ticks:
        cls = "base" if t == 0 else "grid"
        out.append(f'<line class="{cls}" x1="{PAD_L}" x2="{W - PAD_R}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>')
        out.append(f'<text class="ax" x="{PAD_L - 8}" y="{y(t) + 4:.1f}" text-anchor="end">{esc(fmt(t))}</text>')
    return "".join(out)


def line_chart(lineas: list[dict], fmt, zero: bool = False, area: bool = False, aria: str = "") -> str:
    """lineas: [{nombre, clase, puntos:[(fecha, valor)], dashed?}] con fechas alineadas."""
    fechas = sorted({f for l in lineas for f, _ in l["puntos"]})
    idx = {f: i for i, f in enumerate(fechas)}
    vals = [v for l in lineas for _, v in l["puntos"]]
    y, vmin, vmax = _escala(min(vals), max(vals), zero)
    n = len(fechas)
    def x(i):
        return PAD_L + (W - PAD_L - PAD_R) * (i / max(1, n - 1))
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" class="chart">']
    parts.append(_grid(_ticks(vmin, vmax), y, fmt))
    parts.append(_x_labels(fechas, x))
    for l in lineas:
        pts = [(x(idx[f]), y(v), f, v) for f, v in l["puntos"]]
        d = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py, _, _) in enumerate(pts))
        if area:
            base = y(max(vmin, 0) if zero else vmin)
            parts.append(f'<path class="area {l["clase"]}" d="{d} L{pts[-1][0]:.1f},{base:.1f} L{pts[0][0]:.1f},{base:.1f} Z"/>')
        dash = ' stroke-dasharray="5 4"' if l.get("dashed") else ""
        parts.append(f'<path class="line {l["clase"]}" d="{d}"{dash}/>')
        for px, py, f, v in pts:
            parts.append(f'<g class="hit"><circle class="hov {l["clase"]}" cx="{px:.1f}" cy="{py:.1f}" r="4"/>'
                         f'<rect x="{px - 8:.1f}" y="{PAD_T}" width="16" height="{H - PAD_T - PAD_B}" fill="transparent"/>'
                         f'<title>{esc(l["nombre"])} · {esc(mes_largo(f))}: {esc(fmt(v))}</title></g>')
        lx, ly, _, lv = pts[-1]
        parts.append(f'<circle class="dot {l["clase"]}" cx="{lx:.1f}" cy="{ly:.1f}" r="4.5"/>')
        parts.append(f'<text class="lab" x="{lx + 8:.1f}" y="{ly + 4:.1f}">{esc(fmt(lv))}</text>')
    parts.append("</svg>")
    return "".join(parts)


def bar_chart(barras: list[dict], fmt, aria: str = "") -> str:
    """barras: [{fecha, valor, clase, nombre}]"""
    n = len(barras)
    vals = [b["valor"] for b in barras]
    y, vmin, vmax = _escala(min(vals), max(vals), zero=True)
    slot = (W - PAD_L - PAD_R) / n
    bw = max(4, slot - 4)
    def x(i):
        return PAD_L + slot * i + slot / 2
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" class="chart">']
    parts.append(_grid(_ticks(vmin, vmax), y, fmt))
    parts.append(_x_labels([b["fecha"] for b in barras], x))
    y0 = y(0)
    for i, b in enumerate(barras):
        top = y(b["valor"])
        h = max(1, abs(y0 - top))
        yy = min(top, y0)
        parts.append(f'<g class="hit"><rect class="bar {b["clase"]}" x="{x(i) - bw / 2:.1f}" y="{yy:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="3"/>'
                     f'<title>{esc(b["nombre"])} · {esc(mes_largo(b["fecha"]))}: {esc(fmt(b["valor"]))}</title></g>')
    for i, b in enumerate(barras):
        if b.get("etiqueta"):
            parts.append(f'<text class="lab" x="{x(i):.1f}" y="{y(b["valor"]) - 6:.1f}" text-anchor="middle">{esc(fmt(b["valor"]))}</text>')
    parts.append("</svg>")
    return "".join(parts)


def tabla(cabeceras: list[str], filas: list[list]) -> str:
    th = "".join(f"<th>{esc(c)}</th>" for c in cabeceras)
    tr = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in f) + "</tr>" for f in filas)
    return f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def para_curiosos(contenido: str, titulo: str = "Para curiosos: datos, fuente y cómo pedirlo") -> str:
    return f'<details class="adv"><summary>{esc(titulo)}</summary><div class="advb">{contenido}</div></details>'


def snippet(tool: str, args: dict) -> str:
    return (f'<p class="mut">Consulta al MCP:</p><pre><code>{esc(tool)}('
            f'{esc(json.dumps(args, ensure_ascii=False))})</code></pre>')


# ---------------------------------------------------------------- secciones

def seccion_inflacion(snap) -> tuple[str, dict]:
    mensual = serie(snap, "series_mensuales", "Inflación mensual (variación % del IPC nacional")
    interanual = serie(snap, "series_mensuales", "interanual")
    nucleo = serie(snap, "series_mensuales", "Núcleo")
    rem = serie_id(snap, "series_mensuales", "rem:ipc_mensual") or {"datos": [], "serie_id": "rem:ipc_mensual"}
    pm = puntos(mensual)[-24:]
    ult_f, ult_v = pm[-1]
    ia = puntos(interanual)[-1][1]
    nuc = puntos(nucleo)[-1][1]
    futuro = [(f, v) for f, v in puntos(rem) if f > ult_f][:6]
    barras = [{"fecha": f, "valor": v, "clase": "s1", "nombre": "Inflación mensual"} for f, v in pm]
    barras[-1]["etiqueta"] = True
    barras += [{"fecha": f, "valor": v, "clase": "ghost", "nombre": "Lo que esperan los analistas (REM)"} for f, v in futuro]
    canasta = 10000 * (1 + ia / 100)
    chart = bar_chart(barras, lambda v: f"{num(v)}%", "Inflación mensual de los últimos 24 meses y lo que esperan los analistas")
    adv = tabla(["Mes", "Inflación mensual", "Núcleo"],
                [[mes_largo(f), f"{num(v)}%", f"{num(dict(puntos(nucleo)).get(f, float('nan')))}%"] for f, v in reversed(pm[-12:])])
    adv += (f'<p>La <b>inflación núcleo</b> deja afuera los precios estacionales (frutas, verduras, ropa) y los regulados '
            f'(tarifas, combustibles), así que muestra mejor la tendencia de fondo. En {esc(mes_largo(ult_f))} fue '
            f'{num(nuc)}%.</p>')
    adv += ('<p>Las barras claras son la mediana del <b>Relevamiento de Expectativas de Mercado (REM)</b> del BCRA: '
            'lo que esperan consultoras y bancos para los próximos meses. Son pronósticos, no datos.</p>')
    adv += f'<p class="mut">Series: {esc(mensual["serie_id"])} (INDEC) · {esc(rem["serie_id"])} (BCRA)</p>'
    adv += snippet("series", {"ids": ["inflacion", "inflacion_interanual", "inflacion_nucleo", "inflacion_esperada"]})
    cuerpo = f"""
<section id="inflacion"><style>#inflacion .big{{color:var(--s1)}}</style>
<div class="wrap">
<p class="kick">Precios</p>
<h2>La inflación de {esc(mes_largo(ult_f))} fue <span class="big">{num(ult_v)}%</span></h2>
<p class="lead">En un año los precios subieron <b>{num(ia)}%</b>: lo que hace doce meses costaba <b>$10.000</b>, hoy cuesta
cerca de <b>${num(canasta, 0)}</b>. Los analistas esperan que en los próximos meses la suba mensual ande alrededor de
<b>{num(futuro[0][1]) if futuro else "s/d"}%</b>.</p>
<div class="card">
<div class="legend"><span><i class="sw s1"></i>Inflación de cada mes</span><span><i class="sw ghost"></i>Lo que esperan los analistas</span></div>
{chart}
</div>
{para_curiosos(adv)}
</div></section>"""
    return cuerpo, {"inflacion_mensual": ult_v, "inflacion_interanual": ia, "mes": ult_f}


def seccion_dolar(snap, infl_ia: float) -> str:
    cot = {c["tipo"]: c for c in snap["calls"]["cotizaciones"]["cotizaciones"]}
    blue = [(d["fecha"], d["venta"]) for d in snap["calls"]["blue"]["datos"] if d.get("venta")][-25:]
    ofi = [(d["fecha"], d["venta"]) for d in snap["calls"]["oficial"]["datos"] if d.get("venta")][-25:]
    b_hoy, o_hoy = cot["blue"]["venta"], cot["oficial"]["venta"]
    brecha = (b_hoy / o_hoy - 1) * 100
    b_12 = blue[-13][1] if len(blue) >= 13 else blue[0][1]
    var_12 = (b_hoy / b_12 - 1) * 100
    fecha = cot["blue"].get("fecha_dato", snap["generado"][:10])
    chart = line_chart([
        {"nombre": "Dólar oficial", "clase": "s1", "puntos": ofi},
        {"nombre": "Dólar blue", "clase": "s2", "puntos": blue},
    ], lambda v: f"${num(v, 0)}", aria="Dólar blue y oficial a fin de cada mes")

    # Escalera de dólares de hoy
    orden = [("oficial", "Oficial"), ("bna", "Banco Nación"), ("mayorista", "Mayorista"), ("bolsa", "MEP (bolsa)"),
             ("blue", "Blue"), ("contadoconliqui", "Contado con liqui"), ("cripto", "Cripto"), ("tarjeta", "Tarjeta")]
    filas = [(n, cot[t]) for t, n in orden if t in cot and cot[t].get("venta")]
    vmax = max(c["venta"] for _, c in filas)
    vmin = min(c["venta"] for _, c in filas) * 0.9
    escalera = []
    for n, c in sorted(filas, key=lambda r: r[1]["venta"]):
        w = 8 + 92 * (c["venta"] - vmin) / (vmax - vmin)
        clase = "s2" if c["tipo"] == "blue" else ("s1" if c["tipo"] == "oficial" else "s0")
        var = c.get("variacion")
        varh = f'<span class="mut">{"+" if (var or 0) > 0 else ""}{num(var, 2)}% hoy</span>' if var is not None else ""
        escalera.append(f'<div class="lad"><span class="ln">{esc(n)}</span><span class="lt"><span class="lb {clase}" style="width:{w:.0f}%"></span></span>'
                        f'<span class="lv">${num(c["venta"], 0)}</span>{varh}</div>')
    if var_12 < infl_ia:
        lectura = (f"En los últimos doce meses el blue subió <b>{num(var_12)}%</b>, mucho menos que los precios "
                   f"(<b>{num(infl_ia)}%</b>). Por eso, medida en dólares, la Argentina está más cara que hace un año.")
    else:
        lectura = (f"En los últimos doce meses el blue subió <b>{num(var_12)}%</b>, más que los precios "
                   f"(<b>{num(infl_ia)}%</b>): medida en dólares, la Argentina está más barata que hace un año.")
    adv = tabla(["Tipo", "Compra", "Venta", "Brecha vs mayorista", "Semana"],
                [[n, f"${num(c['compra'], 2)}" if c.get("compra") else "—", f"${num(c['venta'], 2)}",
                  f"{num(c['spread_vs_mayorista'], 1)}%" if c.get("spread_vs_mayorista") is not None else "—",
                  f"{num(c['tendencia_semanal_pct'], 2)}%" if c.get("tendencia_semanal_pct") is not None else "—"]
                 for n, c in filas])
    adv += ('<p>La <b>brecha</b> es cuánto más caro está un dólar que otro. Acá la calculamos contra el oficial minorista '
            '(el que te vende un banco) y, en la tabla, contra el mayorista, que no incluye el margen de los bancos.</p>')
    adv += f'<p class="mut">Fuente: {esc(snap["calls"]["cotizaciones"].get("fuente", "Ámbito Financiero"))}. El gráfico usa el cierre de cada mes; el último mes está en curso.</p>'
    adv += snippet("dolar_historico", {"tipo": "blue", "frecuencia": "mensual", "funcion_colapso": "last"})
    return f"""
<section id="dolar"><style>#dolar .big{{color:var(--s2)}}</style>
<div class="wrap">
<p class="kick">Dólar · {esc(fecha_larga(fecha))}</p>
<h2>El blue cerró a <span class="big">${num(b_hoy, 0)}</span>, {num(abs(brecha))}% {"arriba" if brecha >= 0 else "abajo"} del oficial</h2>
<p class="lead">{lectura}</p>
<div class="grid2">
<div class="card"><h3>Todos los dólares de hoy</h3><div class="ladder">{"".join(escalera)}</div></div>
<div class="card"><h3>Blue y oficial, mes a mes</h3>
<div class="legend"><span><i class="sw s1"></i>Oficial</span><span><i class="sw s2"></i>Blue</span></div>
{chart}</div>
</div>
{para_curiosos(adv)}
</div></section>"""


def seccion_termometro(snap) -> str:
    c = snap["calls"]["coyuntura"]
    meses = c["meses"]
    explicacion = {
        "actividad": "¿Produce más la economía en general?",
        "industria": "¿Producen más las fábricas?",
        "construccion": "¿Se construye más?",
        "consumo": "¿Se vende más en los súper?",
        "empleo": "¿Hay más trabajo formal en empresas?",
        "salarios": "¿El sueldo alcanza para más que hace un año?",
    }
    filas = [f for f in c["filas"] if f["seccion"] in explicacion]
    head = "".join(f'<span class="hm">{esc(MESES[int(m[5:7]) - 1])}</span>' for m in meses)
    rows = []
    resumen_pos = resumen_neg = 0
    for f in filas:
        vals = f["valores"]
        lim = max(1.0, max(abs(v) for v in vals if v is not None))
        cells = []
        for m, v in zip(meses, vals):
            if v is None:
                cells.append(f'<span class="hc na" title="{esc(mes_largo(m + "-01"))}: todavía no publicado">·</span>')
                continue
            a = min(1, abs(v) / lim)
            cls = "up" if v > 0 else ("dn" if v < 0 else "eq")
            cells.append(f'<span class="hc {cls}" style="--a:{0.18 + 0.82 * a:.2f}" title="{esc(mes_largo(m + "-01"))}: {"+" if v > 0 else ""}{num(v)}%"></span>')
        ult = next(v for v in reversed(vals) if v is not None)
        if ult > 0:
            resumen_pos += 1
        elif ult < 0:
            resumen_neg += 1
        flecha = "▲" if ult > 0 else ("▼" if ult < 0 else "■")
        cls = "up" if ult > 0 else ("dn" if ult < 0 else "eq")
        medida = "vs. mes anterior" if f["medida"].startswith("mensual") else "vs. un año atrás"
        rows.append(f'<div class="hr"><div class="hl"><b>{esc(explicacion[f["seccion"]])}</b>'
                    f'<span class="mut">{esc(f["indicador"])}</span></div>'
                    f'<div class="hs">{"".join(cells)}</div>'
                    f'<div class="hv {cls}">{flecha} {"+" if ult > 0 else ""}{num(ult)}%<span class="mut">{esc(medida)}, {esc(mes_corto(f["ultimo_dato"] + "-01"))}</span></div></div>')
    if resumen_pos > resumen_neg:
        titular = f"{resumen_pos} de {len(filas)} indicadores mejoraron en su último dato"
    else:
        titular = f"{resumen_neg} de {len(filas)} indicadores empeoraron en su último dato"
    adv = tabla(["Indicador", "Medida", "Último dato", "Fuente", "Serie"],
                [[f["indicador"], f["medida"].replace("_", " "), f["ultimo_dato"], f["fuente"], f["serie_id"]] for f in filas])
    adv += f'<p>{esc(c.get("nota_medidas", ""))}</p>' if c.get("nota_medidas") else ""
    adv += ('<p>«Desestacionalizada» quiere decir que se le quitan los efectos que se repiten todos los años '
            '(vacaciones, aguinaldo, fiestas), para poder comparar un mes con el anterior.</p>')
    adv += snippet("coyuntura_economica", {})
    return f"""
<section id="termometro">
<div class="wrap">
<p class="kick">Termómetro de la economía</p>
<h2>{esc(titular)}</h2>
<p class="lead">Cada cuadradito es un mes. <span class="pill up">Azul</span> es que mejoró y <span class="pill dn">rojo</span>
que empeoró; cuanto más intenso, más fuerte el cambio. Pasá el mouse por encima para ver el número.</p>
<div class="card heat"><div class="hr hh"><div class="hl"></div><div class="hs">{head}</div><div class="hv"></div></div>{"".join(rows)}</div>
{para_curiosos(adv)}
</div></section>"""


# ---------------------------------------------------------------- ¿dónde rindieron más $100.000?

CAPITAL = 100_000
SPREAD_UVA = 2       # TNA que paga un plazo fijo UVA por encima de la UVA: default del control (0% a 4%)
MIN_MESES = 3         # el plazo fijo UVA exige al menos 90 días
HORIZONTES = [3, 6, 12, 24, 36]

# clave, nombre, clase de color, cómo se calcula
OPCIONES = [
    ("pf", "Plazo fijo tradicional", "s3", "idx"),
    ("uva", "Plazo fijo UVA", "s4", "idx"),
    ("mep", "Dólar MEP", "s2", "usd"),
    ("blue", "Dólar blue", "s5", "usd"),
    ("oficial", "Dólar oficial", "s1", "usd"),
]
INFL = ("ipc", "Inflación (lo que necesitabas para no perder)", "ref", "idx")


def _ym(fecha: str) -> str:
    return fecha[:7]


def _dias_mes(ym: str) -> int:
    y, m = int(ym[:4]), int(ym[5:7])
    sig = dt.date(y + (m == 12), m % 12 + 1, 1)
    return (sig - dt.date(y, m, 1)).days


def _mes_ant(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"


def datos_ahorro(snap):
    """Índices mensuales (valor a fin de cada mes) para comparar ahorros, o None si faltan datos.

    - ipc: nivel de precios, encadenando la inflación mensual del INDEC.
    - pf: plazo fijo a 30 días renovado cada mes a la TNA de personas humanas del cierre del mes anterior.
    - uva: capital ajustado por UVA (cierre de cada mes) más SPREAD_UVA de TNA.
    - mep/blue/oficial: precio de venta (lo que pagás al comprar) y de compra (lo que te dan al vender).
    Los meses son un tramo sin huecos que termina en el último mes con todas las series; si una serie
    corta antes que la inflación o tiene un hueco, `avisos` lo dice.
    """
    faltan = [n for n, ok in (("bcra:1190", serie_id(snap, "series_diarias", "bcra:1190")),
                              ("bcra:31", serie_id(snap, "series_diarias", "bcra:31")),
                              ("mep", snap["calls"].get("mep")), ("blue", snap["calls"].get("blue")),
                              ("oficial", snap["calls"].get("oficial"))) if not ok]
    if faltan:
        print(f"::warning::ahorro: faltan {', '.join(faltan)} en el snapshot", file=sys.stderr)
        return None
    infl = {_ym(f): v for f, v in puntos(serie(snap, "series_mensuales", "Inflación mensual (variación % del IPC nacional"))}
    tasa = {_ym(f): float(v) for f, v in puntos(serie_id(snap, "series_diarias", "bcra:1190"))}
    uva = {_ym(f): float(v) for f, v in puntos(serie_id(snap, "series_diarias", "bcra:31"))}
    usd = {}
    for k in ("mep", "blue", "oficial"):
        # El MEP se publica con un solo precio; blue y oficial necesitan los dos.
        usd[k] = {_ym(d["fecha"]): (float(d["venta"]), float(d.get("compra") or d["venta"]) if k == "mep" else float(d["compra"]))
                  for d in snap["calls"][k].get("datos") or [] if d.get("venta") and (k == "mep" or d.get("compra"))}
    # Nombres para el lector: aparecen en los avisos de la página.
    nombres = {"tasa de plazo fijo": tasa, "UVA": uva, "dólar MEP": usd["mep"], "dólar blue": usd["blue"],
               "dólar oficial": usd["oficial"]}
    vacias = [n for n, ser in list(nombres.items()) + [("inflación", infl)] if not ser]
    if vacias:
        print(f"::warning::ahorro: sin datos de {', '.join(vacias)}", file=sys.stderr)
        return None

    def faltantes(m, con_infl=True):
        f = [n for n, ser in nombres.items() if m not in ser]
        return f + (["inflación"] if con_infl and m not in infl else [])

    avisos = []
    fin_infl = max(infl)
    fin = fin_infl
    while fin >= min(tasa) and faltantes(fin):
        fin = _mes_ant(fin)
    if fin < min(tasa):
        print("::warning::ahorro: ningún mes tiene todas las series", file=sys.stderr)
        return None
    if fin != fin_infl:
        avisos.append(f"La comparación llega hasta {mes_largo(fin + '-01')} y no hasta {mes_largo(fin_infl + '-01')}, "
                      f"el último mes con inflación, porque falta el dato de {', '.join(faltantes(fin_infl, False)) or 'alguna serie'} en ese mes.")
    meses = [fin]
    while True:
        p = _mes_ant(meses[0])
        if meses[0] not in infl or faltantes(p, False):
            break
        meses.insert(0, p)
    p = _mes_ant(meses[0])
    # El tramo se cortó por un hueco y no por el principio de las series. La inflación tiene que
    # cubrir meses[0] (su variación es la de ese mes) y las demás series, el mes anterior.
    if meses[0] not in infl and min(infl) < meses[0]:
        avisos.append(f"Falta la inflación de {mes_largo(meses[0] + '-01')}: la comparación arranca después de ese hueco.")
    elif meses[0] in infl and all(min(ser) <= p for ser in nombres.values()):
        avisos.append(f"Falta el dato de {', '.join(faltantes(p, False))} en {mes_largo(p + '-01')}: "
                      f"la comparación arranca después de ese hueco.")
    elif len(meses) - 1 < max(HORIZONTES):
        tarde = max(list(nombres.items()) + [("inflación", infl)], key=lambda x: min(x[1]))
        avisos.append(f"Hay menos historia de la que pedimos: la serie de {tarde[0]} arranca en "
                      f"{mes_largo(min(tarde[1]) + '-01')}.")
    for a in avisos:
        print(f"::warning::ahorro: {a}", file=sys.stderr)
    idx = {"ipc": [1.0], "pf": [1.0]}
    idx_uva = {sp: [1.0] for sp in SPREADS_UVA}
    for i in range(1, len(meses)):
        m, ant = meses[i], meses[i - 1]
        dias = _dias_mes(m)
        idx["ipc"].append(idx["ipc"][-1] * (1 + infl[m] / 100))
        idx["pf"].append(idx["pf"][-1] * (1 + tasa[ant] / 100 * dias / 365))
        for sp, serie_uva in idx_uva.items():
            serie_uva.append(serie_uva[-1] * uva[m] / uva[ant] * (1 + sp / 100 * dias / 365))
    idx["uva"] = idx_uva[SPREAD_UVA]
    if len(meses) - 1 < MIN_MESES:
        print(f"::warning::ahorro: sólo {len(meses) - 1} meses seguidos con todas las series", file=sys.stderr)
        return None
    return {"meses": meses, "idx": {k: [round(v, 8) for v in vs] for k, vs in idx.items()},
            "idx_uva": {sp: [round(v, 8) for v in vs] for sp, vs in idx_uva.items()},
            "usd": {k: {"venta": [usd[k][m][0] for m in meses], "compra": [usd[k][m][1] for m in meses]} for k in usd},
            "tasa": [tasa[m] for m in meses], "uva": [uva[m] for m in meses], "infl": [infl.get(m) for m in meses],
            "avisos": avisos}


def valores_ahorro(d: dict, s: int, e: int) -> dict[str, list[float]]:
    """Cuánto valen los $100.000 puestos a fin del mes s, en cada fin de mes de s a e."""
    out = {}
    for k, _, _, tipo in OPCIONES + [INFL]:
        if tipo == "idx":
            serie_ = d["idx"][k]
            out[k] = [CAPITAL * serie_[t] / serie_[s] for t in range(s, e + 1)]
        else:
            u = d["usd"][k]
            out[k] = [CAPITAL / u["venta"][s] * u["compra"][t] for t in range(s, e + 1)]
    return out


def _signo(x: float) -> str:
    return ("+" if x > 0 else "") + num(x) + "%"


FIN_CEPO = "2025-04"
NOTA_UVA = ("Ojo: el plazo fijo UVA lo calculamos con un {sp}% anual por encima de la UVA, el que elegiste arriba; "
            "cada banco paga distinto.")
AVISO_CEPO = ("Ojo: hasta abril de 2025 había cepo y el dólar oficial no se podía comprar libremente ni sin impuestos; "
              "el oficial de este período es un precio al que casi nadie accedía.")


def veredicto(vals: dict, inf_fin: float, mejor: str) -> str:
    """El mismo texto que arma render() en JS_AHORRO."""
    finales = [vals[k][-1] for k, _, _, _ in OPCIONES]
    c = sum(v > inf_fin for v in finales)
    margen = (max(finales) / inf_fin - 1) * 100
    if c == 0:
        txt = f"Ninguna de las {len(OPCIONES)} opciones le ganó."
    else:
        txt = (f"{c} de {len(OPCIONES)} opciones le {'ganó' if c == 1 else 'ganaron'}"
               + (", por menos de un punto." if margen < 1 else "."))
    if mejor == "uva":
        txt += " " + NOTA_UVA.format(sp=SPREAD_UVA)
    return txt


def seccion_ahorro(snap) -> str:
    d = datos_ahorro(snap)
    if d is None:
        return """
<section id="ahorro"><div class="wrap">
<p class="kick">Ahorro · ¿Dónde rindieron más $100.000?</p>
<p class="lead">Hoy no tenemos datos completos para esta comparación. Volvé con la próxima actualización.</p>
</div></section>"""
    meses = d["meses"]
    e = len(meses) - 1
    s = max(0, e - 12)
    vals = valores_ahorro(d, s, e)
    inf_fin = vals["ipc"][-1]
    ranking = sorted(OPCIONES, key=lambda o: -vals[o[0]][-1])
    mejor = ranking[0]
    cepo = meses[s] < FIN_CEPO
    fechas = [m + "-01" for m in meses[s:e + 1]]
    chart = line_chart(
        [{"nombre": n, "clase": c, "puntos": list(zip(fechas, vals[k]))} for k, n, c, _ in OPCIONES]
        + [{"nombre": "Inflación", "clase": "ref", "puntos": list(zip(fechas, vals["ipc"])), "dashed": True}],
        lambda v: f"${num(v / 1000, 0)} mil", aria="Valor de $100.000 en cada opción mes a mes")
    filas = []
    for k, n, _, _ in ranking:
        v = vals[k][-1]
        nombre = n + " (con cepo)" if k == "oficial" and cepo else n
        filas.append([nombre, f"${num(v, 0)}", _signo((v / inf_fin - 1) * 100), _signo((v / CAPITAL - 1) * 100)])
    filas.append(["Inflación", f"${num(inf_fin, 0)}", "—", _signo((inf_fin / CAPITAL - 1) * 100)])
    tabla_html = tabla(["Opción", "Tendrías", "Contra la inflación", "En pesos"], filas)
    periodo = f"En los últimos {e - s} meses" if e - s in HORIZONTES else f"Desde fin de {mes_largo(meses[s] + '-01')}"
    titular = (f"{periodo} rindió más el {mejor[1][0].lower() + mejor[1][1:]}: "
               f"$100.000 se hicieron ${num(vals[mejor[0]][-1], 0)}")
    lead = (f"La inflación fue {num((inf_fin / CAPITAL - 1) * 100)}%: para no perder poder de compra, los $100.000 "
            f"tenían que llegar a ${num(inf_fin, 0)}. " + veredicto(vals, inf_fin, mejor[0]))
    datos_js = json.dumps({
        "meses": meses, "idx": d["idx"], "idxUva": d["idx_uva"], "sp": SPREAD_UVA, "usd": d["usd"], "capital": CAPITAL, "min": MIN_MESES,
        "horizontes": HORIZONTES, "finCepo": FIN_CEPO, "notaUva": NOTA_UVA, "avisoCepo": AVISO_CEPO,
        "opciones": [{"k": k, "n": n, "c": c, "t": t} for k, n, c, t in OPCIONES + [INFL]],
    }, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    # Mirada hacia adelante: REM del BCRA. Si falta alguna serie, la tarjeta no se muestra.
    rem = serie_id(snap, "series_mensuales", "rem:ipc_mensual")
    tc = serie_id(snap, "series_mensuales", "rem:tipo_cambio_nominal")
    tasa_ser = serie_id(snap, "series_diarias", "bcra:1190")
    hoy_ym = snap["generado"][:7]
    may_hoy = next((c.get("venta") for c in snap["calls"]["cotizaciones"].get("cotizaciones", [])
                    if c.get("tipo") == "mayorista"), None)
    adelante = ""
    rem_fut = [(f, v) for f, v in puntos(rem) if _ym(f) >= hoy_ym][:6] if rem else []
    tc_p = {_ym(f): v for f, v in puntos(tc)} if tc else {}
    m_fin = _ym(rem_fut[-1][0]) if rem_fut else None
    if rem_fut and m_fin in tc_p and may_hoy:
        tna_hoy = puntos(tasa_ser)[-1][1]
        tem = tna_hoy * 30 / 365
        n_m = len(rem_fut)
        infl_esp_m = sum(v for _, v in rem_fut) / n_m
        infl_esp_acum = 1.0
        for _, v in rem_fut:
            infl_esp_acum *= 1 + v / 100
        real = ((1 + tem / 100) / (1 + infl_esp_m / 100) - 1) * 100
        tc1 = tc_p[m_fin]
        dep = (tc1 / may_hoy - 1) * 100
        pf_acum = ((1 + tem / 100) ** n_m - 1) * 100
        if abs(real) < 0.2:
            gana = f"Casi empata ({_signo(real)} por mes)"
        elif real > 0:
            gana = f"Sí: {_signo(real)} por mes"
        else:
            gana = f"No: {_signo(real)} por mes"
        adelante = f"""
<div class="card fwd"><h3>¿Y de acá en adelante? Lo que esperan los analistas</h3>
<div class="tiles3">
<div><div class="t">Inflación esperada</div><div class="v">{num((infl_esp_acum - 1) * 100)}%</div>
<div class="d">de {esc(mes_largo(rem_fut[0][0]))} a {esc(mes_largo(rem_fut[-1][0]))}: {num(infl_esp_m)}% por mes en promedio</div></div>
<div><div class="t">Dólar mayorista esperado</div><div class="v">${num(tc1, 0)}</div>
<div class="d">promedio de {esc(mes_largo(m_fin + "-01"))}: {_signo(dep)} contra el mayorista de hoy (${num(may_hoy, 0)})</div></div>
<div><div class="t">¿El plazo fijo le gana a la inflación esperada?</div><div class="v">{esc(gana)}</div>
<div class="d">paga {num(tem, 2)}% por mes (TNA {num(tna_hoy)}%) contra {num(infl_esp_m)}% de inflación esperada</div></div>
</div>
<p>Si los analistas aciertan, en los próximos {n_m} meses los precios suben {num((infl_esp_acum - 1) * 100)}%, el dólar
mayorista {"sube" if dep >= 0 else "baja"} {num(abs(dep))}% y un plazo fijo a la tasa de hoy rinde {num(pf_acum)}%.</p>
<p class="mut">Pronósticos del Relevamiento de Expectativas de Mercado (REM) del BCRA: la mediana de lo que esperan consultoras y bancos. No son datos y suelen errar.</p>
</div>"""
    else:
        motivo = ((f"rem:ipc_mensual no tiene meses desde {hoy_ym}" if rem else "falta rem:ipc_mensual") if not rem_fut else "falta el mayorista de hoy en cotizaciones" if not may_hoy
                  else f"rem:tipo_cambio_nominal no llega a {m_fin}")
        print(f"::warning::ahorro: no se muestra la mirada hacia adelante: {motivo}", file=sys.stderr)

    avisos_html = "".join(f"<p><b>Datos incompletos:</b> {esc(a)}</p>" for a in d["avisos"])
    adv = (f'<p><b>Cómo se calcula.</b> Todo se mide a fin de cada mes, hasta {esc(mes_largo(meses[-1] + "-01"))}, '
           f'el último mes con todos los datos (la inflación del INDEC es la que más tarda).</p>{avisos_html}<ul>'
           f'<li><b>Plazo fijo tradicional:</b> a 30 días, renovado cada mes con la tasa promedio que pagaron los bancos a '
           f'personas humanas al cierre del mes anterior (serie bcra:1190, BCRA, tasa nominal anual). '
           f'Cada banco paga distinto: es un promedio del sistema.</li>'
           f'<li><b>Plazo fijo UVA:</b> el capital sigue a la UVA (serie bcra:31, que ajusta por inflación con unos 45 días '
           f'de atraso) más la tasa extra que elegís arriba (de 0% a 4% anual según el banco; arranca en {SPREAD_UVA}%). '
           f'Como la UVA sigue a la inflación con atraso, cuando la inflación baja le gana y cuando sube le pierde. '
           f'Hay que dejar la plata al menos 90 días: por eso el período mínimo es de {MIN_MESES} meses.</li>'
           f'<li><b>Dólar:</b> comprar y guardar. Se compra al precio de <i>venta</i> de la casa de cambio (el más caro) y se '
           f'vende al de <i>compra</i> (el más barato), así que arranca perdiendo esa diferencia. Para el MEP la fuente '
           f'publica un solo precio, así que el MEP no paga esa diferencia y aparece un poco mejor de lo que es. '
           f'Fuente: {esc(snap["calls"]["cotizaciones"].get("fuente", "Ámbito Financiero"))}.</li>'
           f'<li><b>Inflación:</b> el IPC nacional del INDEC, mes a mes. «Contra la inflación» es cuánto más (o menos) '
           f'podés comprar con lo que tenés al final que con los $100.000 del principio.</li></ul>'
           f'<p>No se descuentan impuestos ni comisiones. Hasta abril de 2025 había cepo: las personas no podían comprar '
           f'dólar oficial libremente ni sin impuestos, así que antes de esa fecha el oficial muestra un precio al que casi '
           f'nadie accedía.</p>')
    adv += tabla(["Mes", "Inflación", "Tasa plazo fijo (TNA)", "UVA", "MEP", "Blue (venta)", "Oficial (venta)"],
                 [[mes_largo(m + "-01"), f"{num(d['infl'][i], 1)}%" if d["infl"][i] is not None else "—",
                   f"{num(d['tasa'][i])}%", num(d["uva"][i], 2), f"${num(d['usd']['mep']['venta'][i], 0)}",
                   f"${num(d['usd']['blue']['venta'][i], 0)}", f"${num(d['usd']['oficial']['venta'][i], 0)}"]
                  for i, m in reversed(list(enumerate(meses)))][:24])
    adv += ('<p class="mut">Series: bcra:1190 (tasa de plazo fijo), bcra:31 (UVA), rem:ipc_mensual y '
            'rem:tipo_cambio_nominal (REM, BCRA) · IPC del INDEC · dólar de Ámbito Financiero.</p>')
    adv += snippet("series", {"ids": ["bcra:1190", "uva"], "frecuencia": "mensual", "funcion_colapso": "last"})
    adv += snippet("dolar_historico", {"tipo": "mep", "frecuencia": "mensual", "funcion_colapso": "last"})

    presionado = ' aria-pressed="true"'
    botones = "".join(f'<button type="button" data-h="{h}"{presionado if h == e - s else ""}>{h} meses</button>'
                      for h in HORIZONTES if h <= e)
    opciones_desde = "".join(f'<option value="{i}">{esc(mes_largo(m + "-01"))}</option>'
                             for i, m in enumerate(meses) if e - i >= MIN_MESES)
    leyenda = "".join(f'<span><i class="sw {c}"></i>{esc(n)}</span>' for _, n, c, _ in OPCIONES)
    aviso_cepo = f'<p class="warn" id="ah-aviso"{"" if cepo else " hidden"}>{esc(AVISO_CEPO) if cepo else ""}</p>'
    return f"""
<section id="ahorro"><style>#ahorro .big{{color:var(--s4)}}</style>
<div class="wrap">
<p class="kick">Ahorro · ¿Dónde rindieron más $100.000?</p>
{control_uva()}
<h2 id="ah-tit">{esc(titular)}</h2>
<p class="lead" id="ah-lead">{esc(lead)}</p>
<div class="hz" role="group" aria-label="Período de la prueba">{botones}
<label>o desde fin de <select id="ah-desde"><option value="">elegí un mes</option>{opciones_desde}</select></label></div>
<p class="mut" id="ah-per">De fin de {esc(mes_largo(meses[s] + "-01"))} a fin de {esc(mes_largo(meses[e] + "-01"))}.</p>
{"".join(f'<p class="mut">{esc(a)}</p>' for a in d["avisos"])}
<div class="card">
<div class="legend">{leyenda}<span><i class="sw ref"></i>Inflación</span></div>
<div id="ah-chart">{chart}</div>
<div id="ah-tabla">{tabla_html}</div>
{aviso_cepo}
</div>
<div class="warn"><b>Antes de decidir:</b> el plazo fijo UVA te inmoviliza la plata al menos 90 días. El dólar se compra
más caro de lo que se vende: si lo vendés enseguida, perdés esa diferencia. No son opciones equivalentes: el dólar sirve para
cubrirse de una devaluación, aunque en estos meses haya rendido menos. No se descuentan impuestos ni comisiones. Lo que rindió
en el pasado no asegura lo que va a rendir. Esto no es asesoramiento financiero.</div>
{adelante}
{para_curiosos(adv)}
</div>
<script type="application/json" id="ah-datos">{datos_js}</script>
<script>{JS_AHORRO}</script>
</section>"""


def seccion_reservas_empleo(snap) -> str:
    res = serie(snap, "series_diarias", "Reservas")
    pr = [(f, v / 1000) for f, v in puntos(res)][-25:]
    hoy_f, hoy = pr[-1]
    hace = pr[-13][1] if len(pr) >= 13 else pr[0][1]
    dif = hoy - hace
    chart_r = line_chart([{"nombre": "Reservas del BCRA", "clase": "s4", "puntos": pr}],
                         lambda v: f"US$ {num(v, 1)} mil M", area=True, aria="Reservas internacionales del BCRA")
    des = serie(snap, "series_mensuales", "desempleo")
    pd_ = puntos(des)[-8:]
    d_f, d_v = pd_[-1]
    barras = [{"fecha": f, "valor": v, "clase": "s5", "nombre": "Desempleo"} for f, v in pd_]
    barras[-1]["etiqueta"] = True
    chart_d = bar_chart(barras, lambda v: f"{num(v)}%", "Tasa de desempleo por trimestre")
    personas = round(d_v)
    adv = (f'<p>Las <b>reservas</b> son los dólares y el oro que tiene el Banco Central. Sirven para pagar deuda e importaciones '
           f'y para respaldar al peso. El BCRA las publica con unos dos días hábiles de atraso: el último dato es del '
           f'{esc(fecha_larga(res["fecha_fin"]))}.</p>'
           f'<p>El <b>desempleo</b> sale de la Encuesta Permanente de Hogares del INDEC, que es trimestral y se publica con '
           f'unos tres meses de atraso.</p>')
    adv += tabla(["Mes", "Reservas (millones de US$)"], [[mes_largo(f), num(v * 1000, 0)] for f, v in reversed(pr[-12:])])
    adv += f'<p class="mut">Series: {esc(res["serie_id"])} (BCRA) · {esc(des["serie_id"])} (INDEC)</p>'
    adv += snippet("series", {"ids": ["reservas", "desempleo"]})
    return f"""
<section id="reservas">
<div class="wrap">
<div class="grid2">
<div><p class="kick">Reservas del Banco Central</p>
<h2>US$ {num(hoy, 1)} mil millones</h2>
<p class="lead">Son {num(abs(dif), 1)} mil millones {"más" if dif >= 0 else "menos"} que hace un año.</p>
<div class="card">{chart_r}</div></div>
<div><p class="kick">Trabajo</p>
<h2>{num(d_v)}% de desempleo</h2>
<p class="lead">De cada 100 personas que trabajan o buscan trabajo, unas {personas} no consiguen empleo ({esc(trimestre(d_f))}).</p>
<div class="card">{chart_d}</div></div>
</div>
{para_curiosos(adv)}
</div></section>"""



# ---------------------------------------------------------------- ¿cuántas veces le ganó a la inflación?

PLAZOS_VM = [3, 6, 12, 24]
INICIO_VM = "2020-04"         # primer mes de entrada del panel principal (el MEP arranca en mar-2020)
BANDA_VM = 1.0                # ±1%: empate (los datos son de cierre de mes, no del día exacto)
COSTO_MEP = 0.01              # 1% de costo ida y vuelta al comprar y vender MEP
# Entre estas entradas el plazo fijo UVA exigía 180 días (Com. A 7929): sus ventanas de 3 meses no
# existían. PENDIENTE de verificar el mes exacto en que volvió a 90 días; por ahora, hasta dic-2024.
UVA_180 = ("2023-12", "2024-12")
OPCIONES_VM = [  # clave, nombre, nombre con artículo, clase de color
    ("pf", "Plazo fijo tradicional", "el plazo fijo tradicional", "s3"),
    ("uva", "Plazo fijo UVA", "el plazo fijo UVA", "s4"),
    ("mep", "Dólar MEP", "el dólar MEP", "s2"),
    ("blue", "Dólar blue", "el dólar blue", "s5"),
]


def datos_ventanas(snap):
    """Series mensuales (cierre de cada mes) para las ventanas móviles, o None si faltan datos."""
    calls = snap["calls"]
    if not all(k in calls for k in ("largo_series", "largo_blue", "largo_mep")):
        print("::warning::ventanas: faltan las consultas de historia larga en el snapshot", file=sys.stderr)
        return None
    tasa_s, uva_s = serie_id(snap, "largo_series", "bcra:1190"), serie_id(snap, "largo_series", "bcra:31")
    if not (tasa_s and uva_s):
        print("::warning::ventanas: faltan bcra:1190 o bcra:31", file=sys.stderr)
        return None
    completos = lambda s: [(f, v) for f, v in puntos(s) if not any(d["fecha"] == f and d.get("periodo_incompleto") for d in s["datos"])]
    infl = {_ym(f): float(v) for f, v in puntos(serie(snap, "largo_series", "Inflación mensual (variación % del IPC nacional"))}
    tasa = {_ym(f): float(v) for f, v in completos(tasa_s)}
    uva = {_ym(f): float(v) for f, v in completos(uva_s)}
    usd = {}
    for k in ("blue", "mep"):
        usd[k] = {_ym(d["fecha"]): (float(d["venta"]), float(d.get("compra") or d["venta"]))
                  for d in calls[f"largo_{k}"].get("datos") or []
                  if d.get("venta") and (k == "mep" or d.get("compra")) and not d.get("periodo_incompleto")}
    if not (infl and tasa and uva and usd["blue"]):
        print("::warning::ventanas: alguna serie vino vacía", file=sys.stderr)
        return None
    # Tramo sin huecos con inflación, tasa, UVA y blue: el más reciente que alcance para el plazo más
    # largo contando desde INICIO_VM. Un hueco cerca del final corre el final para atrás, con aviso.
    def faltan(m: str, con_infl: bool = True) -> list[str]:
        nombres = [("inflación", infl), ("tasa de plazo fijo", tasa), ("UVA", uva), ("dólar blue", usd["blue"])]
        return [n for n, serie_ in nombres[(0 if con_infl else 1):] if m not in serie_]

    def tramo(fin: str) -> list[str]:
        meses = [fin]
        while True:
            p = _mes_ant(meses[0])
            if meses[0] not in infl or faltan(p, False):
                return meses
            meses.insert(0, p)

    fin, cortes = max(infl), []
    while True:
        while fin >= INICIO_VM and faltan(fin, False):
            cortes.append((fin, faltan(fin, False)))
            fin = _mes_ant(fin)
        if fin < INICIO_VM:
            print("::warning::ventanas: no hay un tramo sin huecos desde " + INICIO_VM + "; huecos: "
                  + "; ".join(f"{m} sin {', '.join(f)}" for m, f in cortes[:6]), file=sys.stderr)
            return None
        meses = tramo(fin)
        inicio = max(INICIO_VM, meses[0])
        if sum(m >= inicio for m in meses) - 1 >= max(PLAZOS_VM):
            break
        hueco = _mes_ant(meses[0])
        if not faltan(hueco, False):  # se cortó porque a meses[0] le falta la inflación; si no, el hueco lo anota el while
            cortes.append((meses[0], faltan(meses[0])))
        fin = hueco
    # Lo que achica la cuenta se dice en la página y en el log, nunca en silencio.
    avisos = []
    if fin != max(infl):
        motivo = "; ".join(f"{mes_largo(m + '-01')} sin {', '.join(f)}" for m, f in cortes[:3])
        avisos.append(f"La comparación llega hasta {mes_largo(fin + '-01')} y no hasta {mes_largo(max(infl) + '-01')}, "
                      f"el último mes con inflación. Faltan datos: {motivo}.")
    if inicio > INICIO_VM:
        avisos.append(f"Hay un hueco en los datos: la cuenta arranca en {mes_largo(inicio + '-01')} y no en "
                      f"{mes_largo(INICIO_VM + '-01')}.")
    sin_mep = [m for m in meses if m >= inicio and m not in usd["mep"]]
    if sin_mep:
        cuales = (", ".join(mes_largo(m + "-01") for m in sin_mep) if len(sin_mep) <= 4 else
                  f"{len(sin_mep)} meses, entre {mes_largo(sin_mep[0] + '-01')} y {mes_largo(sin_mep[-1] + '-01')}")
        avisos.append(f"Falta el dólar MEP de {cuales}: las entradas o salidas en esos meses no cuentan para el MEP.")
    for a in avisos:
        print(f"::warning::ventanas: {a}", file=sys.stderr)
    return {"meses": meses, "inicio": inicio, "fin_infl": max(infl), "avisos": avisos, "infl": [infl.get(m) for m in meses], "tasa": [tasa[m] for m in meses],
            "uva": [uva[m] for m in meses], "dias": [_dias_mes(m) for m in meses],
            "usd": {k: [usd[k].get(m) for m in meses] for k in usd}}


def ventana(d: dict, s: int, n: int, sp: float) -> dict[str, float | None]:
    """Cuánto más (o menos) que la inflación rindió cada opción entrando a fin del mes s y saliendo
    a fin del mes s+n, en %. None si la opción no existía en esa ventana."""
    e = s + n
    ipc = pf = uva = 1.0
    for t in range(s + 1, e + 1):
        ipc *= 1 + d["infl"][t] / 100
        pf *= 1 + d["tasa"][t - 1] / 100 * d["dias"][t] / 365
        uva *= 1 + sp / 100 * d["dias"][t] / 365
    uva *= d["uva"][e] / d["uva"][s]
    out = {"pf": pf, "uva": uva}
    if n == 3 and UVA_180[0] <= d["meses"][s] <= UVA_180[1]:
        out["uva"] = None
    b0, b1 = d["usd"]["blue"][s], d["usd"]["blue"][e]
    out["blue"] = b1[1] / b0[0]
    m0, m1 = d["usd"]["mep"][s], d["usd"]["mep"][e]
    out["mep"] = m1[1] / m0[0] * (1 - COSTO_MEP) if m0 and m1 else None
    return {k: (None if v is None else (v / ipc - 1) * 100) for k, v in out.items()}


def clase_vm(x: float) -> str:
    return "g" if x > BANDA_VM else "l" if x < -BANDA_VM else "p"


def ventanas(d: dict, n: int, sp: float, desde: str) -> list[tuple[str, dict]]:
    """[(mes de entrada, rendimiento contra la inflación por opción)] para cada entrada posible."""
    return [(d["meses"][s], ventana(d, s, n, sp)) for s in range(len(d["meses"]) - n) if d["meses"][s] >= desde]


def matriz_vm(vs: list[tuple[str, dict]], claves: list[str]) -> dict:
    """Por opción: cuántas veces ganó / parejo / perdió contra la inflación; y cuántas veces ninguna ganó."""
    out = {}
    for k in claves:
        cl = [clase_vm(r[k]) for _, r in vs if r.get(k) is not None]
        out[k] = {c: cl.count(c) for c in "gpl"} | {"n": len(cl)}
    # «Ninguna le ganó»: ninguna terminó arriba de la inflación, ni por poco.
    out["ninguna"] = sum(not any(r.get(k) is not None and r[k] > 0 for k in claves) for _, r in vs)
    out["n"] = len(vs)
    return out


SPREADS_UVA = [0, 1, 2, 3, 4]
assert SPREAD_UVA in SPREADS_UVA, "SPREAD_UVA tiene que ser uno de los botones del control"
NOMBRE_VM = {k: n for k, n, _, _ in OPCIONES_VM} | {"ipc": "Inflación"}
ART_VM = {k: a for k, _, a, _ in OPCIONES_VM}
COLOR_VM = {k: c for k, _, _, c in OPCIONES_VM}


def plazo_txt(n: int) -> str:
    return {12: "1 año", 24: "2 años"}.get(n, f"{n} meses")


def escala_vm(veces: int, n: int, derrota_grande: bool) -> str:
    """La escala de palabras de la card: nunca «conviene» ni «mejor opción»."""
    if n and veces == n:
        return f"en todas las {n} veces"
    if n and veces / n >= .9 and not derrota_grande:
        return f"casi siempre ({veces} de {n})"
    if n and veces / n >= .75:
        return f"la mayoría de las veces ({veces} de {n})"
    return f"depende de cuándo entraste ({veces} de {n})"


def hallazgos_vm(por_plazo: dict) -> list[dict]:
    """Todos los «A le ganó a B» (B puede ser la inflación) por plazo, con su proporción."""
    out = []
    claves = [k for k, _, _, _ in OPCIONES_VM]
    for n, vs in por_plazo.items():
        for a in claves:
            for b in claves + ["ipc"]:
                if a == b:
                    continue
                pares = [(r[a], 0.0 if b == "ipc" else r[b]) for _, r in vs
                         if r.get(a) is not None and (b == "ipc" or r.get(b) is not None)]
                if not pares:
                    continue
                # A le gana a B: A/B - 1 > banda (en términos reales, sobre la inflación).
                rel = [((1 + x / 100) / (1 + y / 100) - 1) * 100 for x, y in pares]
                out.append({"a": a, "b": b, "plazo": n, "n": len(rel), "veces": sum(v > BANDA_VM for v in rel),
                            "grande": any(v < -5 for v in rel)})
                if b == "ipc":  # y al revés: la inflación le ganó a A
                    out.append({"a": "ipc", "b": a, "plazo": n, "n": len(rel), "veces": sum(v < -BANDA_VM for v in rel),
                                "grande": any(v > 5 for v in rel)})
    return out


def titular_vm(por_plazo: dict, inicio: str) -> tuple[str, str]:
    hs = hallazgos_vm(por_plazo)
    h = max(hs, key=lambda h: (h["veces"] / h["n"], h["plazo"], h["n"]))
    ult = por_plazo[h["plazo"]][-1][0]
    per = f"entrando en cualquier mes entre {mes_largo(inicio + '-01')} y {mes_largo(ult + '-01')}"
    if h["n"] < len(por_plazo[h["plazo"]]):
        per += (" (salvo cuando el UVA pedía 180 días)" if "uva" in (h["a"], h["b"]) and h["plazo"] == 3
                else " (sin los meses en que faltó algún dato)")
    esc_ = escala_vm(h["veces"], h["n"], h["grande"])
    if h["a"] == "ipc":
        frase = f"{ART_VM[h['b']]} quedó por debajo de la inflación"
    elif h["b"] == "ipc":
        frase = f"{ART_VM[h['a']]} le ganó a la inflación"
    else:
        frase = f"{ART_VM[h['a']]} rindió más que {ART_VM[h['b']]}"
    if h["veces"] / h["n"] < .75:
        tit = "Ninguna opción le ganó siempre a la inflación: dependió de cuándo entraste"
    else:
        tit = f"A {plazo_txt(h['plazo'])}, {frase} {esc_}, {per}"
    # Lead: en el plazo del titular, cuántas veces le ganó cada opción a la inflación.
    n = h["plazo"]
    m = matriz_vm(por_plazo[n], list(ART_VM))
    orden = sorted(ART_VM, key=lambda k: -m[k]["g"] / max(1, m[k]["n"]))
    lista = "; ".join(f"{ART_VM[k]}, en {m[k]['g']} de {m[k]['n']}" if m[k]["g"] else f"{ART_VM[k]}, en ninguna de las {m[k]['n']}"
                      for k in orden)
    lead = (f"Si entrabas a fin de cualquier mes desde {mes_largo(inicio + '-01')} y sacabas la plata {plazo_txt(n)} después, "
            f"le ganaste a la inflación por más de 1% con {lista}. En {m['ninguna']} de las {m['n']} veces, ninguna opción "
            f"terminó arriba de la inflación. Abajo, lo mismo a 3, 6, 12 y 24 meses.")
    return tit[0].upper() + tit[1:], lead


def _barra3(g: int, p: int, l: int, n: int, aria: str, clases: tuple = ("g", "p", "l")) -> str:
    if not n:
        return '<svg viewBox="0 0 100 10" class="b3" role="img" aria-label="sin datos"><rect width="100" height="10" class="na"/></svg>'
    x, out = 0.0, []
    for c, v in zip(clases, (g, p, l)):
        w = 100 * v / n
        if w:
            out.append(f'<rect x="{x:.2f}" width="{w:.2f}" height="10" class="{c}"/>')
        x += w
    return f'<svg viewBox="0 0 100 10" preserveAspectRatio="none" class="b3" role="img" aria-label="{esc(aria)}">{"".join(out)}</svg>'


def matriz_html(por_plazo: dict, claves: list[str], nota_uva: str = "") -> str:
    paneles = []
    for n, vs in por_plazo.items():
        m = matriz_vm(vs, claves)
        filas = []
        for k in claves:
            c = m[k]
            nota = f'<span class="mut"> {esc(nota_uva)}</span>' if k == "uva" and c["n"] < m["n"] and nota_uva else ""
            filas.append(f'<div class="vr"><span class="vn">{esc(NOMBRE_VM[k])}</span>'
                         f'{_barra3(c["g"], c["p"], c["l"], c["n"], f"ganó {c["g"]}, parejo {c["p"]}, perdió {c["l"]}")}'
                         f'<span class="vx"><b>{c["g"]} de {c["n"]}</b> <span class="mut">· {c["p"]} parejo · {c["l"]} perdió</span>{nota}</span></div>')
        filas.append(f'<div class="vr nin"><span class="vn">Ninguna le ganó</span><span></span>'
                     f'<span class="vx"><b>{m["ninguna"]} de {m["n"]}</b></span></div>')
        paneles.append(f'<div class="vp" data-h="{n}"><h3>A {plazo_txt(n)} <span class="mut">· {m["n"]} meses de entrada</span></h3>{"".join(filas)}</div>')
    return f'<div class="vmx">{"".join(paneles)}</div>'


MARCAS_VM = {"2023-12": "Devaluación (dic 2023)", "2024-05": "Baja la inflación (may 2024)"}
COLOR_GANADOR = {"pf": "s3", "uva": "s4", "dolar": "s2"}
CORTO_VM = {"pf": "plazo fijo", "uva": "UVA", "dolar": "dólar"}


def tira_html(por_plazo: dict, inicio: str) -> str:
    entradas = [m for m, _ in max(por_plazo.values(), key=len)]
    nc = len(entradas)
    W_, PL, rh = 680, 74, 18
    cw = (W_ - PL - 4) / nc
    alto = 46 + rh * len(por_plazo) + 6 * len(por_plazo)
    p = [f'<svg viewBox="0 0 {W_} {alto}" class="chart tira" role="img" aria-label="Opción que más rindió según el mes de entrada">'
]
    for i, m in enumerate(entradas):
        if m.endswith("-01"):
            p.append(f'<text class="ax" x="{PL + i * cw:.1f}" y="{alto - 2}">{m[:4]}</text>')
    for j, (n, vs) in enumerate(por_plazo.items()):
        y = 34 + j * (rh + 6)
        p.append(f'<text class="ax" x="{PL - 6}" y="{y + 13}" text-anchor="end">A {esc(plazo_txt(n))}</text>')
        for i, (m, r) in enumerate(vs):
            dolar = max([r[k] for k in ("mep", "blue") if r.get(k) is not None], default=None)
            cands = {"pf": r["pf"], "uva": r["uva"], "dolar": dolar}
            cands = {k: v for k, v in cands.items() if v is not None}
            gan = max(cands, key=cands.get)
            cls = COLOR_GANADOR[gan] if cands[gan] > 0 else "nadie"
            tit = (f"{mes_corto(m + '-01')}: " + ("ninguna" if cls == "nadie" else f"{CORTO_VM[gan]} {_signo(cands[gan])}")
                   + (" (sin UVA)" if r.get("uva") is None else ""))
            x = f"{PL + i * cw:.1f}"
            p.append(f'<rect x="{x}" y="{y}" width="{cw + .05:.2f}" height="{rh}" class="{cls}"><title>{tit}</title></rect>')
            if r.get("uva") is None:
                p.append(f'<rect x="{x}" y="{y}" width="{cw + .05:.2f}" height="{rh}" class="rr"/>')
    for j, (m, lab) in enumerate(MARCAS_VM.items()):
        if m in entradas:
            x = PL + entradas.index(m) * cw
            p.append(f'<line class="mk" x1="{x:.1f}" x2="{x:.1f}" y1="{4 + 12 * j}" y2="{alto - 14}"/>'
                     f'<text class="ax mkt" x="{x + 3:.1f}" y="{12 + 12 * j}">{esc(lab)}</text>')
    p.append("</svg>")
    ley = ('<div class="legend"><span><i class="sw s3"></i>Plazo fijo</span><span><i class="sw s4"></i>Plazo fijo UVA</span>'
           '<span><i class="sw s2"></i>Dólar (MEP o blue)</span><span><i class="sw nadie"></i>Ninguna le ganó a la inflación</span>'
           '<span><i class="sw rayado"></i>UVA no disponible</span></div>')
    return ley + "".join(p)


def duelo_html(por_plazo: dict, a: str, b: str) -> str:
    filas = []
    for n, vs in por_plazo.items():
        rel = [((1 + r[a] / 100) / (1 + r[b] / 100) - 1) * 100 for _, r in vs if r.get(a) is not None and r.get(b) is not None]
        g, l = sum(v > BANDA_VM for v in rel), sum(v < -BANDA_VM for v in rel)
        pa = len(rel) - g - l
        filas.append(f'<div class="vr"><span class="vn">A {esc(plazo_txt(n))}</span>'
                     f'{_barra3(g, pa, l, len(rel), f"{NOMBRE_VM[a]} más {g}, parejo {pa}, {NOMBRE_VM[b]} más {l}", (COLOR_VM[a], "p", COLOR_VM[b]))}'
                     f'<span class="vx"><b>{g} de {len(rel)}</b> <span class="mut">· {pa} parejo · {l} rindió más {esc(ART_VM[b])}</span></span></div>')
    return "".join(filas)


def _pct_q(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo = int(i)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (i - lo)


def curiosos_vm(d: dict, por_plazo: dict, largo: dict, sp: float) -> str:
    claves = list(ART_VM)
    filas = []
    for k in claves:
        for n, vs in por_plazo.items():
            xs = [r[k] for _, r in vs if r.get(k) is not None]
            if xs:
                filas.append([NOMBRE_VM[k], plazo_txt(n), _signo(min(xs)), _signo(_pct_q(xs, .5)), _signo(max(xs))])
    out = "<h3>Peor, mediano y mejor caso contra la inflación</h3>" + tabla(["Opción", "Plazo", "Peor", "Mediana", "Mejor"], filas)
    filas = []
    for i, a in enumerate(claves):
        for b in claves[i + 1:]:
            for n, vs in por_plazo.items():
                rel = [((1 + r[a] / 100) / (1 + r[b] / 100) - 1) * 100 for _, r in vs if r.get(a) is not None and r.get(b) is not None]
                g, l = sum(v > BANDA_VM for v in rel), sum(v < -BANDA_VM for v in rel)
                filas.append([f"{NOMBRE_VM[a]} vs {NOMBRE_VM[b]}", plazo_txt(n), f"{g}", f"{len(rel) - g - l}", f"{l}", f"{len(rel)}"])
    out += ("<h3>Los 6 duelos de a pares</h3>"
            + tabla(["Duelo", "Plazo", "Más el primero", "Parejo (±1%)", "Más el segundo", "Veces"], filas))
    ini_l = next(iter(largo.values()))[0][0]
    filas = []
    ms = [matriz_vm(vs, ["pf", "uva", "blue"]) for vs in largo.values()]
    for k in ("pf", "uva", "blue"):
        filas.append([NOMBRE_VM[k]] + [f'{m[k]["g"]}/{m[k]["p"]}/{m[k]["l"]} de {m[k]["n"]}' for m in ms])
    filas.append(["Ninguna le ganó"] + [f'{m["ninguna"]} de {m["n"]}' for m in ms])
    out += (f"<h3>La misma cuenta desde {esc(mes_largo(ini_l + '-01'))}, sin el MEP</h3>"
            f"<p>Ganó / parejo / perdió contra la inflación. Antes de 2020 no tenemos el dólar MEP.</p>"
            + tabla(["Opción"] + [f"A {plazo_txt(n)}" for n in largo], filas))
    return out


def bloque_vm(d: dict, sp: float) -> str:
    por_plazo = {n: ventanas(d, n, sp, d["inicio"]) for n in PLAZOS_VM}
    largo = {n: ventanas(d, n, sp, d["meses"][0]) for n in PLAZOS_VM}
    tit, lead = titular_vm(por_plazo, d["inicio"])
    return (f'<h2>{esc(tit)}</h2><p class="lead">{esc(lead)}</p>'
            f'<div class="card"><div class="legend"><span><i class="sw g"></i>Le ganó a la inflación por más de 1%</span>'
            f'<span><i class="sw p"></i>Parejo (±1%)</span><span><i class="sw l"></i>Perdió por más de 1%</span></div>'
            f'{matriz_html(por_plazo, list(ART_VM), "(sin entradas de dic 2023 a dic 2024: mínimo de 180 días)")}</div>'
            f'<h3 class="vh">¿Qué opción rindió más, según el mes en que entraste?</h3>'
            f'<div class="card"><div class="tw">{tira_html(por_plazo, d['inicio'])}</div></div>'
            f'<h3 class="vh">Plazo fijo UVA contra plazo fijo tradicional</h3>'
            f'<div class="card"><div class="legend"><span><i class="sw s4"></i>Rindió más el UVA (más de 1%)</span>'
            f'<span><i class="sw p"></i>Parejo (±1%)</span><span><i class="sw s3"></i>Rindió más el plazo fijo tradicional (más de 1%)</span></div>'
            f'{duelo_html(por_plazo, "uva", "pf")}</div>'
            f'<!--curiosos-->{curiosos_vm(d, por_plazo, largo, sp)}')


def control_uva() -> str:
    pres = ' aria-pressed="true"'
    bs = "".join(f'<button type="button" data-sp="{s}"{pres if s == SPREAD_UVA else ""}>{s}%</button>'
                 for s in SPREADS_UVA)
    return (f'<div class="hz uvasp" role="group" aria-label="Tasa extra del plazo fijo UVA">'
            f'<span class="mut">Según el banco, el plazo fijo UVA paga entre 0% y 4% anual además de la UVA. Usamos:</span>{bs}</div>')


def seccion_ventanas(snap) -> str:
    d = datos_ventanas(snap)
    kick = '<p class="kick">Ahorro · ¿Cuántas veces le ganó a la inflación?</p>'
    if d is None:
        return f'<section id="vm"><div class="wrap">{kick}<p class="lead">Hoy no tenemos datos completos para esta comparación.</p></div></section>'
    variantes, curiosos = [], []
    for s in SPREADS_UVA:
        principal, cur = bloque_vm(d, s).split("<!--curiosos-->")
        oculto = "" if s == SPREAD_UVA else " hidden"
        variantes.append(f'<div class="vmv" data-sp="{s}"{oculto}>{principal}</div>')
        curiosos.append(f'<div class="vmv" data-sp="{s}"{oculto}>{cur}</div>')
    ult_txt = ", el último mes con inflación publicada" if d["meses"][-1] == d["fin_infl"] else ""
    y, mm = int(UVA_180[1][:4]), int(UVA_180[1][5:])
    vuelta_90 = mes_largo(f"{y + (mm == 12)}-{mm % 12 + 1:02d}-01")
    n24 = len(ventanas(d, 24, 0, d["inicio"]))
    adv = (f'<p><b>Cómo se calcula.</b> Para cada mes de entrada (a fin de mes, desde {esc(mes_largo(d["inicio"] + "-01"))}) y cada plazo, '
           f'comparamos cuánto valían $100 en cada opción al salir contra lo que subieron los precios. Todo con datos de cierre '
           f'de cada mes, hasta {esc(mes_largo(d["meses"][-1] + "-01"))}{ult_txt}.</p><ul>'
           f'<li><b>Plazo fijo:</b> a 30 días, renovado cada mes a la tasa promedio para personas humanas (bcra:1190, TNA).</li>'
           f'<li><b>Plazo fijo UVA:</b> sigue a la UVA (bcra:31) más la tasa extra que elegís arriba. El mínimo es de 90 días; '
           f'entre fines de 2023 y 2024 fue de 180 (Com. A 7929), así que esas ventanas de 3 meses no cuentan. '
           f'Supusimos que el mínimo volvió a 90 días en {vuelta_90}; la fecha exacta está por verificar.</li>'
           f'<li><b>Dólar MEP:</b> la fuente publica un solo precio; le restamos 1% por la ida y vuelta. Hasta abril de 2025 '
           f'tenía restricciones (cepo).</li>'
           f'<li><b>Dólar blue:</b> comprás al precio de venta y vendés al de compra. Es un mercado informal.</li>'
           f'<li><b>Inflación:</b> IPC nacional del INDEC.</li>'
           f'<li>El dólar oficial no está: casi nadie podía comprarlo libremente en estos años.</li></ul>'
           f'<p><b>Parejo</b> es una diferencia de hasta 1% para arriba o para abajo: los datos son de cierre de mes, no del día '
           f'exacto en que hubieras entrado o salido. «Ninguna le ganó» cuenta las veces en que ninguna opción terminó arriba '
           f'de la inflación, ni por poco.</p>'
           + "".join(curiosos) +
           '<p class="mut">Series: inflación (IPC nacional, INDEC), bcra:1190 (tasa de plazo fijo en pesos, personas humanas), '
           'bcra:31 (UVA), dólar blue y MEP de Ámbito Financiero.</p>'
           + snippet("series", {"ids": ["inflacion", "bcra:1190", "uva"], "fecha_desde": LARGO_DESDE, "frecuencia": "mensual",
                                "funcion_colapso": "last"})
           + snippet("dolar_historico", {"tipo": "blue", "fecha_desde": LARGO_DESDE + "-01", "frecuencia": "mensual",
                                         "funcion_colapso": "last"})
           + snippet("dolar_historico", {"tipo": "mep", "fecha_desde": "2020-03-01", "frecuencia": "mensual",
                                         "funcion_colapso": "last"}))
    return f"""
<section id="vm" data-h="12"><div class="wrap">
{kick}
{control_uva()}
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><pattern id="rayas" width="4" height="4"
patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="4" class="ray"/></pattern></defs></svg>
{"".join(variantes)}
{"".join(f'<p class="mut"><b>Datos incompletos:</b> {esc(a)}</p>' for a in d["avisos"])}
<div class="warn"><b>Ojo al leerlo:</b> es lo que pasó, no lo que va a pasar, y no es una recomendación. Los casos se pisan:
las {n24} entradas a 2 años son en realidad unos {round((n24 + 24) / 24)} períodos distintos. Quién rindió más dependió
mucho de la época. Una diferencia de hasta 1% la contamos como pareja: usamos datos de cierre de mes. El plazo fijo UVA exige al menos 90
días (180 entre fines de 2023 y 2024), el blue es informal y el MEP tuvo restricciones hasta abril de 2025. Salvo el 1% del MEP, no
se descuentan impuestos ni comisiones.</div>
{para_curiosos(adv)}
</div>
<script>{JS_VM}</script>
</section>"""


# Medición de uso: visitas y clics al buzón de eventos de Argentina Data MCP (POST /api/eventos), el mismo
# que usan la calculadora de inflación y coyuntura agrícola. Ahí no se guarda la IP: el visitante se cuenta
# con un hash que rota cada 30 días. Sin cookies; la sesión vive en sessionStorage y muere al cerrar la pestaña.
# SI FORKEASTE ESTE REPO: no manda nada. Sólo emite desde HOST_ANALYTICS y RUTA_ANALYTICS (el tablero
# original); en cualquier otro host o ruta, localhost y el archivo abierto con doble clic incluidos, es un
# no-op. El buzón además sólo acepta los sitios que tiene en su lista.
SITIO_ANALYTICS = "coyuntura-argentina"
HOST_ANALYTICS = "abenassi.github.io"
RUTA_ANALYTICS = "/coyuntura-argentina/"
ENDPOINT_ANALYTICS = "https://argentinadata.mymcps.dev/api/eventos"
# Los links a Argentina Data llevan este ref: dice de dónde vino quien crea una cuenta, nada de la persona.
URL_MCP = "https://argentinadata.mymcps.dev/?ref=coyuntura-argentina"
URL_PRIVACIDAD = "https://argentinadata.mymcps.dev/privacy#analitica"

JS_ANALYTICS = r"""
(function () {
  var SITIO = "__SITIO__", HOST = "__HOST__", RUTA = "__RUTA__", ENDPOINT = "__ENDPOINT__";
  function activo(l) { return !!l && l.hostname === HOST && (l.pathname || "").indexOf(RUTA) === 0; }
  if (!activo(window.location)) return;
  function sesion() {
    try {
      var id = sessionStorage.getItem("sesion-analytics");
      if (!id) { id = Math.random().toString(36).slice(2) + Date.now().toString(36); sessionStorage.setItem("sesion-analytics", id); }
      return id;
    } catch (e) { return null; }
  }
  function param(n) { try { return new URLSearchParams(location.search).get(n); } catch (e) { return null; } }
  function evento(nombre, props) {
    try {
      var cuerpo = JSON.stringify({ sitio: SITIO, evento: nombre, sesion: sesion(), ruta: location.pathname,
        referrer: document.referrer || null, utm_source: param("utm_source"), utm_medium: param("utm_medium"),
        utm_campaign: param("utm_campaign"), props: props || {} });
      var blob = new Blob([cuerpo], { type: "text/plain;charset=UTF-8" });
      try { if (navigator.sendBeacon && navigator.sendBeacon(ENDPOINT, blob)) return; } catch (e) { /* sigue con fetch */ }
      fetch(ENDPOINT, { method: "POST", body: cuerpo, headers: { "Content-Type": "text/plain;charset=UTF-8" }, keepalive: true }).catch(function () {});
    } catch (e) { /* sin red, sin medición: nunca rompe la página */ }
  }
  evento("pageview");
  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest("a") : null;
    if (!a) return;
    var href = a.getAttribute("href") || "";
    if (href.indexOf("argentinadata.mymcps.dev") >= 0 && href.indexOf("/privacy") < 0) evento("clic_mcp", { destino: a.closest("header") ? "encabezado" : "pie" });
    else if (href.indexOf("github.com/abenassi/coyuntura-argentina") >= 0) evento("clic_repo", { destino: href.indexOf("#readme") >= 0 ? "readme" : "repo" });
    else if (/(^|\/)data\.json$/.test(href)) evento("clic_repo", { destino: "datos" });
  });
  // toggle no burbujea: se escucha en captura.
  document.addEventListener("toggle", function (ev) {
    var d = ev.target;
    if (!d || d.tagName !== "DETAILS" || !d.open || !d.classList.contains("adv")) return;
    var s = d.closest("section");
    evento("curiosos_abierto", s && s.id ? { seccion: s.id } : {});
  }, true);
})();
""".replace("__SITIO__", SITIO_ANALYTICS).replace("__HOST__", HOST_ANALYTICS).replace("__RUTA__", RUTA_ANALYTICS).replace("__ENDPOINT__", ENDPOINT_ANALYTICS)

# El control de la tasa extra del UVA aparece en las dos secciones de ahorro: su script va siempre,
# aunque la de ventanas no tenga datos.
JS_UVA = r"""
(function(){
function poner(sp){
 document.querySelectorAll('.vmv').forEach(function(v){v.hidden=v.dataset.sp!==String(sp);});
 document.querySelectorAll('.uvasp button').forEach(function(b){b.setAttribute('aria-pressed',b.dataset.sp===String(sp)?'true':'false');});
 document.dispatchEvent(new CustomEvent('uva-sp',{detail:sp}));}
document.querySelectorAll('.uvasp button').forEach(function(b){b.addEventListener('click',function(){poner(+b.dataset.sp);});});
})();
"""

JS_VM = r"""
(function(){
var vm=document.getElementById('vm');
document.addEventListener('ahorro-h',function(ev){vm.dataset.h=String(ev.detail);});
})();
"""

CSS_VM = """
.vmx{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
@media (max-width:900px){.vmx{grid-template-columns:repeat(2,1fr)}}
@media (max-width:520px){.vmx{gap:8px}.vp{padding:8px}.vp h3 .mut{display:block}.vx .mut{display:block}}
.tira{min-width:620px}
.vp{border:1px solid var(--line);border-radius:12px;padding:10px;transition:border-color .2s}
#vm[data-h="3"] .vp[data-h="3"],#vm[data-h="6"] .vp[data-h="6"],#vm[data-h="12"] .vp[data-h="12"],#vm[data-h="24"] .vp[data-h="24"]{border-color:var(--s4);box-shadow:0 0 0 2px var(--s4) inset}
.vp h3{margin:0 0 8px;font-size:15px;color:var(--fg)}
.vr{display:grid;grid-template-columns:1fr;gap:2px;margin-bottom:8px;font-size:13px}
.vp .vr .vn{font-weight:600;color:var(--fg2)}
.card>.vr{grid-template-columns:90px 1fr minmax(180px,1.2fr);align-items:center;gap:10px}
@media (max-width:620px){.card>.vr{grid-template-columns:1fr}}
.vr.nin{border-top:1px solid var(--line);padding-top:6px}
.b3{width:100%;height:12px;display:block;border-radius:3px}
.b3 .g,.sw.g{fill:var(--s3);background:var(--s3)}.b3 .p,.sw.p{fill:var(--eq);background:var(--eq)}.b3 .l,.sw.l{fill:var(--dn);background:var(--dn)}.b3 .na{fill:var(--na)}.b3 .s3{fill:var(--s3)}.b3 .s4{fill:var(--s4)}
.vx b{font-size:15px}
.vh{margin-top:22px;font-size:17px;color:var(--fg)}
.tira .s3{fill:var(--s3)}.tira .s4{fill:var(--s4)}.tira .s2{fill:var(--s2)}.tira .nadie{fill:var(--na)}
.tira rect:hover{opacity:.75}.tira .rr{fill:url(#rayas);pointer-events:none}#vm .ray{stroke:var(--fg);stroke-width:1.2;opacity:.45}
.tira .mk{stroke:var(--fg2);stroke-dasharray:3 3}.tira .mkt{font-size:10px;fill:var(--fg2)}
.sw.nadie{background:var(--na);border:1px solid var(--line)}.sw.rayado{background:repeating-linear-gradient(45deg,var(--na),var(--na) 2px,var(--fg2) 2px,var(--fg2) 3px)}
.uvasp{margin:4px 0 14px}.uvasp .mut{font-size:14px;margin-right:4px}
"""


JS_AHORRO = r"""
(function(){
var D=JSON.parse(document.getElementById('ah-datos').textContent);
var M=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
var ML=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
var W=680,H=260,PL=52,PR=64,PT=16,PB=34,e=D.meses.length-1;
function n(x,d){return x.toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});}
function pct(x){return (x>0?'+':'')+n(x,1)+'%';}
function mc(ym){return M[+ym.slice(5,7)-1]+' '+esc(ym.slice(2,4));}
function ml(ym){return ML[+ym.slice(5,7)-1]+' de '+ym.slice(0,4);}
function esc(t){return String(t).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function valores(s){var o={};D.opciones.forEach(function(op){var a=[];for(var t=s;t<=e;t++){
 if(op.t==='idx'){a.push(D.capital*D.idx[op.k][t]/D.idx[op.k][s]);}
 else{var u=D.usd[op.k];a.push(D.capital/u.venta[s]*u.compra[t]);}}o[op.k]=a;});return o;}
function ticks(a,b){var raw=(b-a)/4,mag=Math.pow(10,Math.floor(Math.log10(raw))),st=mag;
 [1,2,2.5,5,10].some(function(m){if(m*mag>=raw){st=m*mag;return true;}});var out=[];
 for(var t=Math.ceil(a/st)*st;t<=b+1e-9;t+=st)out.push(t);return out;}
function chart(s,v){var all=[];D.opciones.forEach(function(op){all=all.concat(v[op.k]);});
 var lo=Math.min.apply(null,all),hi=Math.max.apply(null,all),sp=(hi-lo)||1;lo-=sp*.08;hi+=sp*.08;
 var N=e-s;function x(i){return PL+(W-PL-PR)*(i/Math.max(1,N));}
 function y(val){return PT+(H-PT-PB)*(1-(val-lo)/(hi-lo));}
 var f=function(val){return '$'+n(val/1000,0)+' mil';};
 var p=['<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Valor de $100.000 en cada opción mes a mes" class="chart">'];
 ticks(lo,hi).forEach(function(t){p.push('<line class="grid" x1="'+PL+'" x2="'+(W-PR)+'" y1="'+y(t).toFixed(1)+'" y2="'+y(t).toFixed(1)+'"/><text class="ax" x="'+(PL-8)+'" y="'+(y(t)+4).toFixed(1)+'" text-anchor="end">'+f(t)+'</text>');});
 var paso=Math.max(1,Math.floor((N+1)/6));
 for(var i=0;i<=N;i++){if((i%paso===0&&!(i!==N&&N-i<paso*.6))||i===N)p.push('<text class="ax" x="'+x(i).toFixed(1)+'" y="'+(H-10)+'" text-anchor="middle">'+mc(D.meses[s+i])+'</text>');}
 D.opciones.forEach(function(op){var a=v[op.k],d='';a.forEach(function(val,i){d+=(i?'L':'M')+x(i).toFixed(1)+','+y(val).toFixed(1)+' ';});
  p.push('<path class="line '+op.c+'" d="'+d+'"'+(op.c==='ref'?' stroke-dasharray="5 4"':'')+'/>');
  a.forEach(function(val,i){p.push('<g class="hit"><circle class="hov '+op.c+'" cx="'+x(i).toFixed(1)+'" cy="'+y(val).toFixed(1)+'" r="4"/><rect x="'+(x(i)-8).toFixed(1)+'" y="'+PT+'" width="16" height="'+(H-PT-PB)+'" fill="transparent"/><title>'+esc(op.n)+' · fin de '+ml(D.meses[s+i])+': $'+n(val,0)+'</title></g>');});
  var L=a.length-1;p.push('<circle class="dot '+op.c+'" cx="'+x(L).toFixed(1)+'" cy="'+y(a[L]).toFixed(1)+'" r="4.5"/>');});
 p.push('</svg>');return p.join('');}
function render(s){var v=valores(s),inf=v.ipc[v.ipc.length-1],ops=D.opciones.filter(function(o){return o.k!=='ipc';});
 function fin(k){return v[k][v[k].length-1];}
 ops.sort(function(a,b){return fin(b.k)-fin(a.k);});
 var best=ops[0],bv=fin(best.k),N=e-s,cepo=D.meses[s]<D.finCepo;
 var per=D.horizontes.indexOf(N)>=0?'En los últimos '+N+' meses':'Desde fin de '+ml(D.meses[s]);
 var c=ops.filter(function(o){return fin(o.k)>inf;}).length,ver;
 if(c===0){ver='Ninguna de las '+ops.length+' opciones le ganó.';}
 else{ver=c+' de '+ops.length+' opciones le '+(c===1?'ganó':'ganaron')+((bv/inf-1)*100<1?', por menos de un punto.':'.');}
 if(best.k==='uva')ver+=' '+D.notaUva.replace('{sp}',D.sp);
 document.getElementById('ah-tit').textContent=per+' rindió más el '+best.n.charAt(0).toLowerCase()+best.n.slice(1)+': $100.000 se hicieron $'+n(bv,0);
 document.getElementById('ah-lead').textContent='La inflación fue '+n((inf/D.capital-1)*100,1)+'%: para no perder poder de compra, los $100.000 tenían que llegar a $'+n(inf,0)+'. '+ver;
 document.getElementById('ah-per').textContent='De fin de '+ml(D.meses[s])+' a fin de '+ml(D.meses[e])+'.';
 document.getElementById('ah-chart').innerHTML=chart(s,v);
 var rows=ops.map(function(o){var x=fin(o.k),nom=o.k==='oficial'&&cepo?o.n+' (con cepo)':o.n;return '<tr><td>'+esc(nom)+'</td><td>$'+n(x,0)+'</td><td>'+pct((x/inf-1)*100)+'</td><td>'+pct((x/D.capital-1)*100)+'</td></tr>';});
 rows.push('<tr><td>Inflación</td><td>$'+n(inf,0)+'</td><td>—</td><td>'+pct((inf/D.capital-1)*100)+'</td></tr>');
 document.getElementById('ah-tabla').innerHTML='<div class="tw"><table><thead><tr><th>Opción</th><th>Tendrías</th><th>Contra la inflación</th><th>En pesos</th></tr></thead><tbody>'+rows.join('')+'</tbody></table></div>';
 var av=document.getElementById('ah-aviso');av.textContent=cepo?D.avisoCepo:'';av.hidden=!cepo;}
var bs=document.querySelectorAll('#ahorro .hz button[data-h]'),sel=document.getElementById('ah-desde');
function marcar(b){bs.forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});}
var actual=Math.max(0,e-12);
function ir(s){actual=s;render(s);}
bs.forEach(function(b){b.addEventListener('click',function(){marcar(b);sel.value='';ir(e-(+b.dataset.h));
 document.dispatchEvent(new CustomEvent('ahorro-h',{detail:+b.dataset.h}));});});
sel.addEventListener('change',function(){if(sel.value==='')return;marcar(null);ir(+sel.value);
 document.dispatchEvent(new CustomEvent('ahorro-h',{detail:e-(+sel.value)}));});
document.addEventListener('uva-sp',function(ev){D.sp=ev.detail;D.idx.uva=D.idxUva[ev.detail];render(actual);});
render(actual);
})();
"""

# ---------------------------------------------------------------- página

CSS = """
:root{--bg:#f7f5f0;--surface:#ffffff;--fg:#191919;--fg2:#555;--mut:#7a7670;--line:#e4e0d8;--grid:#ece8e1;
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#6a4ce2;--s5:#ee7fac;--up:#257de0;--dn:#dc3c3d;--eq:#9c9c9c;--na:#efefef;color-scheme:light}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#121212;--surface:#1c1c1c;--fg:#efefef;--fg2:#c4c4c4;--mut:#9c9c9c;--line:#2e2e2e;--grid:#262626;
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#9887ef;--s5:#e24d8b;--up:#338ced;--dn:#eb6263;--eq:#777;--na:#2a2a2a;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#121212;--surface:#1c1c1c;--fg:#efefef;--fg2:#c4c4c4;--mut:#9c9c9c;--line:#2e2e2e;--grid:#262626;
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#9887ef;--s5:#e24d8b;--up:#338ced;--dn:#eb6263;--eq:#777;--na:#2a2a2a;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:hidden}
"""

CSS_REST = """
.wrap{max-width:1100px;margin:0 auto;padding:0 16px}
section{padding:40px 0;border-top:1px solid var(--line)}
h1,h2,h3{line-height:1.2;margin:0 0 10px}
h2{font-size:clamp(22px,3.4vw,32px);font-weight:700;letter-spacing:-.01em}
h3{font-size:15px;color:var(--fg2);font-weight:600}
.kick{text-transform:uppercase;letter-spacing:.08em;font-size:12px;color:var(--mut);margin:0 0 6px;font-weight:600}
.lead{font-size:18px;color:var(--fg2);max-width:760px;margin:0 0 18px}
.mut{color:var(--mut);font-size:13px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media (max-width:820px){.grid2{grid-template-columns:1fr}}
.chart{width:100%;height:auto;display:block}
.chart .ax{font-size:11px;fill:var(--mut)}
.chart .grid{stroke:var(--grid);stroke-width:1}
.chart .base{stroke:var(--mut);stroke-width:1}
.chart .lab{font-size:12px;font-weight:700;fill:var(--fg)}
.chart .line{fill:none;stroke-width:2.2;stroke-linejoin:round;stroke-linecap:round}
.chart .area{stroke:none;opacity:.14}
.chart .hov{opacity:0}
.chart .hit:hover .hov{opacity:1}
.chart .hit:hover .bar{opacity:.8}
.line.s1,.dot.s1,.hov.s1{stroke:var(--s1)}.dot.s1,.hov.s1,.bar.s1,.area.s1{fill:var(--s1)}
.line.s2{stroke:var(--s2)}.dot.s2,.hov.s2,.bar.s2,.area.s2{fill:var(--s2)}
.line.s3{stroke:var(--s3)}.dot.s3,.hov.s3,.bar.s3,.area.s3{fill:var(--s3)}
.line.s4{stroke:var(--s4)}.dot.s4,.hov.s4,.bar.s4,.area.s4{fill:var(--s4)}
.bar.s5{fill:var(--s5)}
.dot{stroke:var(--surface);stroke-width:2}
.bar.ghost{fill:none;stroke:var(--s1);stroke-width:1.5;stroke-dasharray:3 3}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--fg2);margin-bottom:6px}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.sw.s1{background:var(--s1)}.sw.s2{background:var(--s2)}.sw.s3{background:var(--s3)}
.sw.ghost{border:1.5px dashed var(--s1)}
.adv{margin-top:14px;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
.adv summary{cursor:pointer;padding:10px 14px;font-size:14px;font-weight:600;color:var(--fg2)}
.adv summary:hover{color:var(--fg)}
.advb{padding:0 14px 14px;font-size:14px;color:var(--fg2)}
.tw{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--mut);font-weight:600}
pre{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px;overflow-x:auto;font-size:12px}
.ladder{display:flex;flex-direction:column;gap:8px}
.lad{display:grid;grid-template-columns:120px 1fr 70px 80px;align-items:center;gap:8px;font-size:14px}
.ln{color:var(--fg2)}.lv{font-weight:700;text-align:right;font-variant-numeric:tabular-nums}
.lt{height:14px;background:var(--bg);border-radius:4px;overflow:hidden}
.lb{display:block;height:100%;border-radius:0 4px 4px 0;background:var(--eq)}
.lb.s1{background:var(--s1)}.lb.s2{background:var(--s2)}.lb.s0{background:var(--mut);opacity:.55}
@media (max-width:520px){.lad{grid-template-columns:96px 1fr 64px}.lad .mut{display:none}}
.heat{display:flex;flex-direction:column;gap:6px}
.hr{display:grid;grid-template-columns:minmax(170px,1.2fr) 2fr minmax(120px,.8fr);gap:12px;align-items:center}
.hl{display:flex;flex-direction:column;font-size:14px}
.hs{display:grid;grid-template-columns:repeat(12,1fr);gap:3px}
.hm{font-size:10px;color:var(--mut);text-align:center}
.hc{aspect-ratio:1;border-radius:4px;display:block;max-height:34px;font-size:10px;text-align:center;color:var(--mut)}
.hc.up{background:color-mix(in srgb,var(--up) calc(var(--a)*100%),var(--na))}
.hc.dn{background:color-mix(in srgb,var(--dn) calc(var(--a)*100%),var(--na))}
.hc.eq,.hc.na{background:var(--na)}
.hv{font-weight:700;font-size:15px;display:flex;flex-direction:column}
.hv.up{color:var(--up)}.hv.dn{color:var(--dn)}.hv.eq{color:var(--mut)}
.hv .mut{font-weight:400}
.hh{margin-bottom:2px}
@media (max-width:720px){.hr{grid-template-columns:1fr;gap:4px}.hh .hl,.hh .hv{display:none}.hr{padding-bottom:10px;border-bottom:1px solid var(--line)}}
.pill{padding:1px 8px;border-radius:999px;color:#fff;font-size:14px}.pill.up{background:var(--up)}.pill.dn{background:var(--dn)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:22px}
@media (max-width:820px){.tiles{grid-template-columns:repeat(2,1fr)}}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px;text-decoration:none;color:inherit;display:block}
.tile:hover{border-color:var(--mut)}
.tile .t{font-size:13px;color:var(--mut)}.tile .v{font-size:clamp(24px,3.5vw,34px);font-weight:800;letter-spacing:-.02em;margin:2px 0}
.tile .d{font-size:13px;color:var(--fg2)}
footer{padding:40px 0 60px;border-top:1px solid var(--line);font-size:14px;color:var(--fg2)}
footer ol{padding-left:20px}
a{color:var(--s1)}
.line.s5{stroke:var(--s5)}.dot.s5,.hov.s5{fill:var(--s5)}
.line.ref{stroke:var(--fg2)}.dot.ref,.hov.ref{fill:var(--fg2)}
.sw.s4{background:var(--s4)}.sw.s5{background:var(--s5)}.sw.ref{border-top:2px dashed var(--fg2);height:0;border-radius:0;vertical-align:3px}
.hz{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.hz button{font:inherit;font-size:14px;padding:6px 12px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--fg);cursor:pointer}
.hz button[aria-pressed="true"]{background:var(--s4);border-color:var(--s4);color:#fff}
.hz label{font-size:14px;color:var(--fg2)}.hz select{font:inherit;font-size:14px;padding:4px 6px;border-radius:8px;border:1px solid var(--line);background:var(--surface);color:var(--fg)}
.warn{margin-top:14px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);border-left:4px solid var(--s2);background:var(--surface);font-size:14px;color:var(--fg2)}
.fwd{margin-top:14px}.tiles3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:8px 0}
@media (max-width:720px){.tiles3{grid-template-columns:1fr}}
.tiles3 .t{font-size:13px;color:var(--mut)}.tiles3 .v{font-size:26px;font-weight:800}.tiles3 .d{font-size:13px;color:var(--fg2)}
"""


def build() -> Path:
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    infl_html, infl = seccion_inflacion(snap)
    cot = {c["tipo"]: c for c in snap["calls"]["cotizaciones"]["cotizaciones"]}
    res = serie(snap, "series_diarias", "Reservas")
    emae = next(f for f in snap["calls"]["coyuntura"]["filas"] if f["seccion"] == "actividad")
    emae_v = next(v for v in reversed(emae["valores"]) if v is not None)
    generado = snap["generado"]
    gen_fecha = fecha_larga(generado[:10])
    brecha = (cot["blue"]["venta"] / cot["oficial"]["venta"] - 1) * 100

    tiles = f"""
<div class="tiles">
<a class="tile" href="#inflacion"><div class="t">Inflación de {esc(mes_corto(infl["mes"]))}</div><div class="v">{num(infl["inflacion_mensual"])}%</div><div class="d">{num(infl["inflacion_interanual"])}% en un año</div></a>
<a class="tile" href="#dolar"><div class="t">Dólar blue</div><div class="v">${num(cot["blue"]["venta"], 0)}</div><div class="d">Brecha con el oficial: {num(brecha)}%</div></a>
<a class="tile" href="#termometro"><div class="t">Actividad ({esc(mes_corto(emae["ultimo_dato"] + "-01"))})</div><div class="v">{"+" if emae_v > 0 else ""}{num(emae_v)}%</div><div class="d">contra el mes anterior</div></a>
<a class="tile" href="#reservas"><div class="t">Reservas del BCRA</div><div class="v">US$ {num(puntos(res)[-1][1] / 1000, 1)} mil M</div><div class="d">al {esc(fecha_larga(res["fecha_fin"]))}</div></a>
</div>"""

    page = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITULO}</title>
<meta name="description" content="La economía argentina en datos, explicada simple. Hecho con Argentina Data MCP.">
<style>{CSS}</style>
</head>
<body>
<header>
<div style="max-width:1100px;margin:0 auto;padding:40px 16px 32px">
<p style="text-transform:uppercase;letter-spacing:.08em;font-size:12px;color:var(--mut);margin:0 0 8px;font-weight:600">Tablero abierto · actualizado el {esc(gen_fecha)}</p>
<h1 style="font-size:clamp(30px,5vw,48px);margin:0 0 10px;letter-spacing:-.02em">{TITULO}</h1>
<p style="font-size:19px;color:var(--fg2);max-width:720px;margin:0">Cómo viene la economía, explicado en simple. Cada número sale de fuentes oficiales (INDEC, BCRA) a través de
<a href="{URL_MCP}" style="color:var(--s1)">Argentina Data MCP</a>. Si querés el detalle, abrí «Para curiosos» debajo de cada gráfico.</p>
{tiles}
</div>
</header>
<style>{CSS_REST}{CSS_VM}</style>
{seccion_termometro(snap)}
{infl_html}
{seccion_dolar(snap, infl["inflacion_interanual"])}
{seccion_ahorro(snap)}
{seccion_ventanas(snap)}
<script>{JS_UVA}</script>
{seccion_reservas_empleo(snap)}
<footer><div class="wrap">
<h2>Hacé tu propio tablero</h2>
<p>Todo el código es abierto. Para tener tu versión, con tus propios indicadores (el <a href="{REPO_URL}#readme">README</a> lo explica paso a paso, también para pedírselo a Claude):</p>
<ol>
<li>Sacá tu key en <a href="{URL_MCP}">argentinadata.mymcps.dev</a>. El tablero usa 10 consultas por día; el termómetro necesita el plan Pro, y con el plan gratis anda todo lo demás.</li>
<li>Hacé un fork de <a href="{REPO_URL}">{esc(REPO_URL.replace("https://", ""))}</a>.</li>
<li>En tu fork, cargá la key como secreto <code>ARGENTINA_DATA_API_KEY</code> (Settings → Secrets and variables → Actions).</li>
<li>Activá GitHub Pages con «GitHub Actions» como origen (Settings → Pages). Listo: se actualiza solo todos los días.</li>
</ol>
<p class="mut">Datos de {esc(snap.get("origen", "Argentina Data MCP"))}, consultados el {esc(gen_fecha)}. Descargá todo en <a href="data.json">data.json</a>.
La información es orientativa y no constituye asesoramiento financiero.</p>
<p class="mut">Contamos visitas y clics de forma anónima, sin cookies y sin guardar tu IP (<a href="{URL_PRIVACIDAD}">cómo</a>). Una copia de este tablero no mide nada.</p>
</div></footer>
<script>{JS_ANALYTICS}</script>
</body>
</html>
"""
    SITE.mkdir(exist_ok=True)
    out = SITE / "index.html"
    out.write_text(page, encoding="utf-8")
    shutil.copy(SNAPSHOT, SITE / "data.json")
    return out


if __name__ == "__main__":
    print(f"Listo: {build()}")
