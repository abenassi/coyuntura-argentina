#!/usr/bin/env python3
"""Trae los datos del tablero desde Argentina Data MCP y los guarda en data/snapshot.json.

Usa solo la biblioteca estándar de Python: habla con el servidor MCP por
"Streamable HTTP" (JSON-RPC sobre HTTPS), igual que lo hace Claude.

Uso:
    export ARGENTINA_DATA_API_KEY=tu_key
    python scripts/fetch_data.py

Cada corrida hace 10 consultas (entra en el plan gratis, 20 por día).
Para sumar o cambiar indicadores, editá la lista CONSULTAS de abajo.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

MCP_URL = os.environ.get("ARGENTINA_DATA_MCP_URL", "https://argentinadata.mymcps.dev/mcp")
SNAPSHOT = Path(__file__).resolve().parent.parent / "data" / "snapshot.json"


def _desde(meses: int) -> str:
    hoy = dt.date.today()
    y, m = hoy.year, hoy.month - meses
    while m <= 0:
        m += 12
        y -= 1
    return f"{y}-{m:02d}"


# Meses de historia: el comparador de ahorro deja elegir hasta 36 meses hacia atrás desde el
# último mes con inflación publicada (que va uno o dos meses detrás de hoy).
HISTORIA = 42
# Desde cuándo trae historia la sección de ventanas móviles (panel largo, sin MEP).
LARGO_DESDE = "2016-12"

# nombre en el snapshot -> (tool del MCP, argumentos)
CONSULTAS = {
    # Panorama: EMAE, industria, construcción, consumo, empleo, salario real, IPC.
    "coyuntura": ("coyuntura_economica", {}),
    # Todas las cotizaciones del dólar de hoy.
    "cotizaciones": ("dolar_cotizaciones", {}),
    # Dólar blue, oficial y MEP, cierre de cada mes.
    "blue": ("dolar_historico", {"tipo": "blue", "fecha_desde": _desde(HISTORIA) + "-01",
                                 "frecuencia": "mensual", "funcion_colapso": "last"}),
    "oficial": ("dolar_historico", {"tipo": "oficial", "fecha_desde": _desde(HISTORIA) + "-01",
                                    "frecuencia": "mensual", "funcion_colapso": "last"}),
    "mep": ("dolar_historico", {"tipo": "mep", "fecha_desde": _desde(HISTORIA) + "-01",
                                "frecuencia": "mensual", "funcion_colapso": "last"}),
    # Series mensuales y trimestrales (inflación esperada y dólar esperado: REM del BCRA).
    "series_mensuales": ("series", {
        "ids": ["inflacion", "inflacion_interanual", "inflacion_nucleo",
                "inflacion_esperada", "emae", "desempleo", "dolar_esperado"],
        "fecha_desde": _desde(HISTORIA)}),
    # Series diarias del BCRA, pasadas a fin de mes: reservas, tasa de plazo fijo en pesos
    # de personas humanas (TNA) y UVA.
    "series_diarias": ("series", {"ids": ["reservas", "bcra:1190", "uva"], "fecha_desde": _desde(HISTORIA),
                                  "frecuencia": "mensual", "funcion_colapso": "last"}),
    # Historia larga para "¿Cuántas veces le ganó a la inflación?": inflación, tasa de plazo fijo y
    # UVA desde dic-2016 y dólar blue desde dic-2016, MEP desde mar-2020 (cierre de cada mes).
    "largo_series": ("series", {"ids": ["inflacion", "bcra:1190", "uva"], "fecha_desde": LARGO_DESDE,
                                "frecuencia": "mensual", "funcion_colapso": "last"}),
    "largo_blue": ("dolar_historico", {"tipo": "blue", "fecha_desde": LARGO_DESDE + "-01",
                                       "frecuencia": "mensual", "funcion_colapso": "last"}),
    "largo_mep": ("dolar_historico", {"tipo": "mep", "fecha_desde": "2020-03-01",
                                      "frecuencia": "mensual", "funcion_colapso": "last"}),
}


class MCPClient:
    """Cliente mínimo de MCP por Streamable HTTP."""

    def __init__(self, url: str, api_key: str):
        self.url = url
        self.api_key = api_key
        self.session_id: str | None = None
        self._id = 0

    def _post(self, payload: dict) -> dict | None:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.api_key}",
            "MCP-Protocol-Version": "2025-06-18",
            # Cloudflare rechaza el user agent por defecto de urllib (error 1010).
            "User-Agent": "tablero-coyuntura/1.0 (+https://github.com/abenassi/coyuntura-argentina)",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=120) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self.session_id = sid
            body = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
        if "id" not in payload or not body.strip():
            return None
        if "text/event-stream" in ctype:
            # Buscamos el mensaje de respuesta entre los eventos SSE.
            for block in body.split("\n\n"):
                data = "\n".join(l[5:].lstrip() for l in block.splitlines() if l.startswith("data:"))
                if data:
                    msg = json.loads(data)
                    if msg.get("id") == payload["id"]:
                        return msg
            raise RuntimeError("El servidor no devolvió respuesta para la consulta")
        return json.loads(body)

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        msg = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
        if msg is None or "error" in (msg or {}):
            raise RuntimeError(f"{method}: {msg and msg.get('error')}")
        return msg["result"]

    def initialize(self) -> None:
        self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "tablero-coyuntura", "version": "1.0"},
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call_tool(self, name: str, arguments: dict) -> dict:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError(f"{name}: {result.get('content')}")
        if result.get("structuredContent"):
            return result["structuredContent"]
        texto = "".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        return json.loads(texto)


def main() -> int:
    api_key = os.environ.get("ARGENTINA_DATA_API_KEY")
    if not api_key:
        print("Falta ARGENTINA_DATA_API_KEY. Conseguí tu key gratis en https://argentinadata.mymcps.dev",
              file=sys.stderr)
        return 1
    client = MCPClient(MCP_URL, api_key)
    client.initialize()
    calls = {}
    for nombre, (tool, args) in CONSULTAS.items():
        print(f"→ {tool} {json.dumps(args, ensure_ascii=False)}")
        calls[nombre] = client.call_tool(tool, args)
    snapshot = {
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "origen": f"Argentina Data MCP ({MCP_URL})",
        "calls": calls,
    }
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Listo: {SNAPSHOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
