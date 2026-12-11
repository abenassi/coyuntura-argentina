# Coyuntura argentina

Un tablero abierto que muestra cómo viene la economía argentina, explicado en simple: inflación,
dólar, actividad, empleo, salarios, tasas y reservas. Cada número sale de fuentes oficiales
(INDEC, BCRA) a través de [Argentina Data MCP](https://argentinadata.mymcps.dev).

- **Para cualquiera:** cada sección abre con una frase que dice qué pasó, con un gráfico simple.
- **Para curiosos:** debajo de cada gráfico, «Para curiosos» despliega las tablas, la serie
  exacta, la fuente y la consulta al MCP que la trae. Todos los datos crudos están en `data.json`.

La página es HTML estático con gráficos SVG: no necesita JavaScript ni librerías, y se puede abrir
con doble clic.

## Hacé tu propio tablero (5 minutos)

1. **Conseguí tu key** en [argentinadata.mymcps.dev](https://argentinadata.mymcps.dev) (entrás con
   Google). El plan gratis alcanza: el tablero hace 6 consultas por día y el plan gratis permite 20.
2. **Hacé un fork** de este repositorio (botón *Fork*, arriba a la derecha).
3. **Cargá la key** en tu fork: *Settings → Secrets and variables → Actions → New repository
   secret*, con el nombre `ARGENTINA_DATA_API_KEY`.
4. **Activá GitHub Pages**: *Settings → Pages → Source: GitHub Actions*.
5. **Corré la actualización**: en la pestaña *Actions* aceptá habilitar los workflows del fork y
   después *Actualizar y publicar el tablero → Run workflow*.

Listo: tu tablero queda en `https://<tu-usuario>.github.io/<tu-repo>/` y se actualiza solo todos
los días a las 19 h (hora argentina).

## Correrlo en tu compu

Solo hace falta Python 3.9 o más nuevo; no hay dependencias.

```bash
export ARGENTINA_DATA_API_KEY=tu_key
python scripts/fetch_data.py   # trae los datos a data/snapshot.json
python scripts/build.py        # arma site/index.html
open site/index.html           # o abrilo con doble clic
```

Sin key podés correr directamente `python scripts/build.py`: usa los datos que ya están guardados
en `data/snapshot.json`.

## Cómo está hecho

```
scripts/fetch_data.py   habla con el MCP (JSON-RPC por HTTPS) y guarda las respuestas tal cual
data/snapshot.json      las respuestas de cada consulta, con la fecha en que se pidieron
scripts/build.py        lee el snapshot y dibuja la página (gráficos SVG hechos a mano)
.github/workflows/      la actualización diaria y la publicación en GitHub Pages
```

### Cambiar o sumar indicadores

1. En `scripts/fetch_data.py`, sumá una entrada a `CONSULTAS`: un nombre, la tool del MCP y sus
   argumentos. Por ejemplo, para la recaudación:
   `"recaudacion": ("recaudacion_tributaria", {})`. Para buscar series, usá la tool
   `series_search` del MCP desde Claude o cualquier cliente MCP.
2. En `scripts/build.py`, escribí una función `seccion_...` que lea
   `snap["calls"]["recaudacion"]` y devuelva su HTML (podés reusar `line_chart`, `bar_chart`,
   `tabla` y `para_curiosos`), y sumala en `build()`.

Cada consulta descuenta una de tu cuota diaria: con el plan gratis tenés lugar para 14 más.

## Fuentes y aviso

Datos de INDEC, BCRA y Ámbito Financiero, vía Argentina Data MCP. Cada sección dice de qué fecha es
su último dato: algunas series (actividad, empleo) se publican con dos o tres meses de atraso. La
información es orientativa y no constituye asesoramiento financiero.

Licencia MIT.
