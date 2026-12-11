#!/usr/bin/env python3
"""Arma la página del tablero (site/index.html) a partir de data/snapshot.json.

No necesita dependencias: los gráficos se dibujan como SVG dentro del HTML,
así que la página funciona sin JavaScript y se puede abrir con doble clic.

Uso:
    python scripts/build.py
"""
from __future__ import annotations

import datetime as dt
import html
import json
import shutil
from pathlib import Path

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
    rem = serie(snap, "series_mensuales", "REM")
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
    blue = [(d["fecha"], d["venta"]) for d in snap["calls"]["blue"]["datos"] if d.get("venta")]
    ofi = [(d["fecha"], d["venta"]) for d in snap["calls"]["oficial"]["datos"] if d.get("venta")]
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


def seccion_tasa(snap, infl_mensual: float) -> str:
    badlar = serie(snap, "series_diarias", "BADLAR")
    mensual = serie(snap, "series_mensuales", "Inflación mensual (variación % del IPC nacional")
    pb = puntos(badlar)
    tasa_hoy = pb[-1][1]
    tem = tasa_hoy / 12
    infl = dict(puntos(mensual))
    comp = [(f, v / 12) for f, v in pb if f in infl][-18:]
    inf_l = [(f, infl[f]) for f, _ in comp]
    gana = sum(1 for (f, t), (_, i) in zip(comp, inf_l) if t > i)
    chart = line_chart([
        {"nombre": "Tasa de plazo fijo (BADLAR, por mes)", "clase": "s3", "puntos": comp},
        {"nombre": "Inflación del mes", "clase": "s1", "puntos": inf_l},
    ], lambda v: f"{num(v)}%", zero=True, aria="Tasa mensual de plazo fijo contra inflación mensual")
    veredicto = "le ganó" if tem > infl_mensual else "le perdió"
    adv = (f'<p>La <b>BADLAR</b> es la tasa que pagan los bancos privados por plazos fijos de más de un millón de pesos. '
           f'Se publica como tasa nominal anual (hoy {num(tasa_hoy)}%); para compararla con la inflación del mes la dividimos por 12. '
           f'En los últimos {len(comp)} meses, la tasa le ganó a la inflación en {gana}.</p>')
    adv += tabla(["Mes", "Tasa por mes", "Inflación"], [[mes_largo(f), f"{num(t, 2)}%", f"{num(i, 2)}%"] for (f, t), (_, i) in reversed(list(zip(comp, inf_l)))])
    adv += f'<p class="mut">Series: {esc(badlar["serie_id"])} (BCRA, último dato {esc(badlar["fecha_fin"])}) · {esc(mensual["serie_id"])} (INDEC)</p>'
    adv += snippet("series", {"ids": ["badlar"], "frecuencia": "mensual", "funcion_colapso": "last"})
    return f"""
<section id="tasa"><style>#tasa .big{{color:var(--s3)}}</style>
<div class="wrap">
<p class="kick">Ahorro en pesos</p>
<h2>¿Le gana el plazo fijo a la inflación? Hoy paga <span class="big">{num(tem)}%</span> por mes</h2>
<p class="lead">Con la tasa actual, un plazo fijo rinde cerca de {num(tem)}% por mes. La última inflación fue {num(infl_mensual)}%:
con esos números, el ahorro en plazo fijo <b>{veredicto}</b> a la suba de precios.</p>
<div class="card">
<div class="legend"><span><i class="sw s3"></i>Lo que paga un plazo fijo por mes</span><span><i class="sw s1"></i>Inflación del mes</span></div>
{chart}</div>
{para_curiosos(adv)}
</div></section>"""


def seccion_reservas_empleo(snap) -> str:
    res = serie(snap, "series_diarias", "Reservas")
    pr = [(f, v / 1000) for f, v in puntos(res)]
    hoy_f, hoy = pr[-1]
    hace = pr[-13][1] if len(pr) >= 13 else pr[0][1]
    dif = hoy - hace
    chart_r = line_chart([{"nombre": "Reservas del BCRA", "clase": "s4", "puntos": pr}],
                         lambda v: f"US$ {num(v, 1)} mil M", area=True, aria="Reservas internacionales del BCRA")
    des = serie(snap, "series_mensuales", "desempleo")
    pd_ = puntos(des)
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
<a href="https://argentinadata.mymcps.dev" style="color:var(--s1)">Argentina Data MCP</a>. Si querés el detalle, abrí «Para curiosos» debajo de cada gráfico.</p>
{tiles}
</div>
</header>
<style>{CSS_REST}</style>
{seccion_termometro(snap)}
{infl_html}
{seccion_dolar(snap, infl["inflacion_interanual"])}
{seccion_tasa(snap, infl["inflacion_mensual"])}
{seccion_reservas_empleo(snap)}
<footer><div class="wrap">
<h2>Hacé tu propio tablero</h2>
<p>Todo el código es abierto. Para tener tu versión, con tus propios indicadores:</p>
<ol>
<li>Conseguí tu key gratis en <a href="https://argentinadata.mymcps.dev">argentinadata.mymcps.dev</a> (el plan gratis alcanza: el tablero usa 6 consultas por día).</li>
<li>Hacé un fork de <a href="{REPO_URL}">{esc(REPO_URL.replace("https://", ""))}</a>.</li>
<li>En tu fork, cargá la key como secreto <code>ARGENTINA_DATA_API_KEY</code> (Settings → Secrets and variables → Actions).</li>
<li>Activá GitHub Pages con «GitHub Actions» como origen (Settings → Pages). Listo: se actualiza solo todos los días.</li>
</ol>
<p class="mut">Datos de {esc(snap.get("origen", "Argentina Data MCP"))}, consultados el {esc(gen_fecha)}. Descargá todo en <a href="data.json">data.json</a>.
La información es orientativa y no constituye asesoramiento financiero.</p>
</div></footer>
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
