# Coyuntura argentina

Un tablero abierto que muestra cómo viene la economía argentina, explicado en simple: inflación,
dólar, actividad, empleo, salarios, tasas y reservas. Cada número sale de fuentes oficiales
(INDEC, BCRA) a través de [Argentina Data MCP](https://argentinadata.mymcps.dev).

**Miralo andando:** https://abenassi.github.io/coyuntura-argentina/

Este repo está pensado para que lo copies y armes **tu propio tablero**, con los indicadores que
quieras, solo o con la ayuda de un agente (Claude o Claude Code). Abajo están los pasos para una
persona, una sección para el agente y un prompt listo para pegarle.

- **Para cualquiera:** cada sección abre con una frase que dice qué pasó, con un gráfico simple.
- **Para curiosos:** debajo de cada gráfico, «Para curiosos» despliega las tablas, la serie
  exacta, la fuente y la consulta al MCP que la trae. Todos los datos crudos están en `data.json`.

La página es HTML estático con gráficos SVG, sin librerías ni dependencias, y se puede abrir con
doble clic. Se actualiza sola todos los días con GitHub Actions y se publica en GitHub Pages.

## Contenido

- [Qué plan de Argentina Data necesitás](#qué-plan-de-argentina-data-necesitás)
- [Hacé tu propio tablero, paso a paso](#hacé-tu-propio-tablero-paso-a-paso)
- [Pedile cambios a un agente](#pedile-cambios-a-un-agente)
- [Para el agente: cómo replicar y modificar este tablero](#para-el-agente-cómo-replicar-y-modificar-este-tablero)
- [Cómo está hecho](#cómo-está-hecho)
- [La sección de ahorro](#la-sección-dónde-rindieron-más-100000)
- [La sección «¿Cuántas veces le ganó a la inflación?»](#la-sección-cuántas-veces-le-ganó-a-la-inflación)
- [Fuentes y aviso](#fuentes-y-aviso)

## Qué plan de Argentina Data necesitás

Cada actualización hace **10 consultas** al MCP, con estas cuatro herramientas:

| Herramienta | Para qué la usa el tablero | Canal | Plan |
|---|---|---|---|
| `dolar_cotizaciones` | cotizaciones del dólar de hoy | estable | Gratis |
| `dolar_historico` | blue, oficial y MEP a fin de cada mes, y blue y MEP desde 2016 y 2020 (5 consultas) | estable | Gratis |
| `series` | inflación, actividad, desempleo, expectativas, reservas, tasas, UVA; y la historia larga de inflación, tasa y UVA desde 2016 (3 consultas) | estable | Gratis |
| `coyuntura_economica` | el «termómetro»: la tabla de actividad, industria, construcción, consumo, empleo, salario real e inflación, y el recuadro de actividad de arriba | **beta** | **Pro** |

- **Con el plan Pro** (canal beta) anda todo tal cual. El precio está en
  [argentinadata.mymcps.dev](https://argentinadata.mymcps.dev).
- **Con el plan gratis** (canal estable, 20 consultas por día) la key no ve `coyuntura_economica` y
  la actualización falla en esa consulta. Para usar el plan gratis, sacá el termómetro: está explicado
  en [Sin plan Pro](#sin-plan-pro-sacar-el-termómetro). Lo demás entra de sobra en el cupo gratis.

Una key del canal estable no ve las herramientas beta: el canal lo da el plan.

## Hacé tu propio tablero, paso a paso

Vas a necesitar una cuenta de GitHub. No hace falta instalar nada: todo se hace desde la web.

### 1. Copiá el repo: hacé un fork

Usá **Fork** (botón arriba a la derecha de esta página, después *Create fork*). Es lo más simple
porque:

- con un clic tenés el código, los datos guardados y el workflow que actualiza y publica la página;
- no necesitás git ni nada instalado en tu compu;
- si este tablero mejora, traés los cambios con *Sync fork*.

Clonar (`git clone`) sirve si vas a trabajar en tu compu o con Claude Code, pero igual vas a necesitar
un repo tuyo en GitHub para que el workflow corra y la página se publique. Con Claude Code, un solo
comando hace las dos cosas: `gh repo fork abenassi/coyuntura-argentina --clone`.

### 2. Sacá tu cuenta y tu key en Argentina Data MCP

1. Entrá a [argentinadata.mymcps.dev](https://argentinadata.mymcps.dev) y creá tu cuenta (con
   Google).
2. Copiá tu key desde tu panel. Es secreta: no la pegues en el código, en un issue ni en un chat.
3. Si querés el tablero completo, suscribite al plan Pro desde la misma página (ver
   [qué plan necesitás](#qué-plan-de-argentina-data-necesitás)).

### 3. Cargá la key como secreto en GitHub

En tu fork: *Settings → Secrets and variables → Actions → New repository secret*.

- **Name:** `ARGENTINA_DATA_API_KEY`
- **Secret:** tu key

GitHub la guarda cifrada: el workflow la usa y nunca aparece en los logs ni en los archivos.

### 4. Activá GitHub Pages

*Settings → Pages → Build and deployment → Source: **GitHub Actions***.

### 5. Corré el workflow

1. Abrí la pestaña *Actions*. En un fork, GitHub pide confirmar: tocá *I understand my workflows,
   go ahead and enable them*.
2. Elegí *Actualizar y publicar el tablero → Run workflow*.
3. Cuando termine en verde, tu tablero está en `https://<tu-usuario>.github.io/<tu-repo>/`.

Desde ahí se actualiza solo todos los días a las 19 h de Argentina. Si no cargaste la key, publica los
datos que vinieron con el fork (`data/snapshot.json`) y avisa con un *warning*.

### Sin plan Pro: sacar el termómetro

Con una key del plan gratis, hacé estos tres cambios (o pedíselos al agente con el prompt de abajo):

1. `scripts/fetch_data.py`: borrá la línea `"coyuntura": ("coyuntura_economica", {}),` de
   `CONSULTAS`.
2. `scripts/build.py`, en `build()`: sacá `{seccion_termometro(snap)}` de la página y el recuadro
   «Actividad» de `tiles` (con las líneas de `emae` y `emae_v` que lo calculan). Si querés mantener
   un recuadro de actividad, calculalo con la serie `emae` que ya trae `series_mensuales`.
3. Probá en tu compu con `python scripts/build.py` (ver abajo) antes de subirlo.

### Correrlo en tu compu (opcional)

Solo hace falta Python 3.9 o más nuevo; no hay dependencias.

```bash
python scripts/build.py        # arma site/index.html con los datos guardados (sin key)
open site/index.html           # o abrilo con doble clic

export ARGENTINA_DATA_API_KEY=tu_key   # solo si querés traer datos nuevos
python scripts/fetch_data.py           # actualiza data/snapshot.json (10 consultas)
```

## Pedile cambios a un agente

Lo más fácil es abrir tu fork con **Claude Code** (o darle a Claude acceso al repo) y pedirle lo que
quieras en castellano. Qué archivo toca cada tipo de cambio:

| Querés cambiar… | Archivo | Qué se toca |
|---|---|---|
| Qué indicadores se traen | `scripts/fetch_data.py` | el diccionario `CONSULTAS` (nombre → herramienta del MCP y argumentos) |
| Cuánta historia se trae | `scripts/fetch_data.py` | `HISTORIA` (meses) |
| Una sección, su texto o sus gráficos | `scripts/build.py` | las funciones `seccion_*` |
| Qué secciones aparecen y en qué orden | `scripts/build.py` | la función `build()` |
| Los recuadros de arriba | `scripts/build.py` | `tiles`, dentro de `build()` |
| Colores, letras, espaciado | `scripts/build.py` | las constantes `CSS` y `CSS_REST` |
| Título y link al repo | `scripts/build.py` | `TITULO` y `REPO_URL` |
| Horario de la actualización | `.github/workflows/actualizar.yml` | el `cron` (en UTC: `0 22 * * *` son las 19 h de Argentina) |

### Prompt de ejemplo para pegarle a Claude

```text
Quiero mi propio tablero de economía argentina a partir de
https://github.com/abenassi/coyuntura-argentina. Leé su README entero, en especial la sección
"Para el agente", y seguila.

1. Hacé un fork en mi cuenta de GitHub y clonalo (gh repo fork abenassi/coyuntura-argentina --clone).
2. Tengo [plan gratis | plan Pro] en Argentina Data MCP. Si es el gratis, sacá el termómetro como dice
   el README.
3. Cambios que quiero: [por ejemplo: sumá una sección con la recaudación tributaria de los últimos
   24 meses, sacá la sección de reservas, y usá un color verde para los gráficos].
4. Probalo con python scripts/build.py y mostrame cómo queda.
5. Subí los cambios a main de mi fork, decime cómo cargar mi key como secreto
   ARGENTINA_DATA_API_KEY (no me la pidas en el chat), activá Pages y corré el workflow.
```

## Para el agente: cómo replicar y modificar este tablero

Instrucciones para Claude, Claude Code u otro agente que trabaje sobre este repo o un fork.

**Reglas**

- **Nunca escribas una key ni un secreto en el repo**: ni en el código, ni en un commit, ni en un
  log, ni en `data/snapshot.json`. La key vive solo en el secreto de Actions
  `ARGENTINA_DATA_API_KEY` y, para pruebas locales, en la variable de entorno del mismo nombre. No le
  pidas a la persona que la pegue en el chat: que la cargue ella en *Settings → Secrets*, o con
  `gh secret set ARGENTINA_DATA_API_KEY -R <dueño>/<repo>` (el comando la pide por la terminal, sin
  mostrarla).
- No imprimas la key ni los headers de las consultas. `fetch_data.py` imprime solo la herramienta y
  sus argumentos; mantenelo así.
- Python, solo biblioteca estándar. Gráficos SVG a mano, sin librerías de JavaScript.

**Replicar**

1. `gh repo fork abenassi/coyuntura-argentina --clone` (o `--clone=false` si no vas a editar).
2. Que la persona cargue el secreto `ARGENTINA_DATA_API_KEY` (ver Reglas).
3. Pages con origen GitHub Actions:
   `gh api -X POST repos/<dueño>/<repo>/pages -f build_type=workflow` (si ya existe, responde 409:
   está bien).
4. Habilitá los workflows del fork en la pestaña *Actions* (la API no lo hace por la persona) y corré
   `gh workflow run actualizar.yml -R <dueño>/<repo>`; seguí la corrida con `gh run watch`.
5. Verificá que `https://<dueño>.github.io/<repo>/` cargue y que `data.json` no contenga la key.
6. En `scripts/build.py`, cambiá `REPO_URL` (y `TITULO`, si quiere otro nombre) para que el pie
   apunte al fork.

**Antes de agregar un indicador**

- Confirmá que la herramienta existe y que la key la ve: el canal lo da el plan (gratis = estable;
  Pro = beta y estable). `que_puedo_consultar` (no consume cuota) lista lo que ve esa key, y
  `series_search` busca series por texto (sí consume). Desde Claude con el conector de Argentina Data
  se puede probar cada herramienta antes de sumarla.
- Contá la cuota: cada entrada de `CONSULTAS` es una consulta por corrida. El plan gratis da 20 por
  día, 100 por semana y 300 por mes; hoy el tablero usa 7 por día.
- Cada llamada a `series` acepta varios `ids` a la vez: preferí sumar ids a una consulta existente
  antes que agregar otra.

**Cómo fluyen los datos**

1. `fetch_data.py` llama a cada entrada de `CONSULTAS` y guarda la respuesta estructurada de la
   herramienta, tal cual, en `data/snapshot.json` → `calls[<nombre>]`.
2. `build.py` lee `snap["calls"][<nombre>]` y arma la página en `site/index.html`, y copia el
   snapshot a `site/data.json`.
3. Para ver la forma de una respuesta, abrí `data/snapshot.json`; para una herramienta nueva, corré
   `fetch_data.py` con la key en el entorno y mirá la clave nueva.

**Para sumar una sección**

1. Entrada nueva en `CONSULTAS` (por ejemplo `"recaudacion": ("recaudacion_tributaria", {})`).
2. Función `seccion_<algo>(snap) -> str` en `build.py`, siguiendo el patrón de las existentes:
   título y frase simple arriba, gráfico con `line_chart(lineas, fmt)` o `bar_chart(barras, fmt)`,
   y debajo `para_curiosos(...)` con `tabla(...)` y `snippet(tool, args)` para que se vea de dónde
   sale el dato. Las ayudas para leer series son `serie(snap, call, nombre_contiene)`,
   `serie_id(snap, call, sid)` y `puntos(s)`.
3. Sumala en `build()` donde corresponda.
4. Probá sin key: `python scripts/build.py` tiene que terminar sin errores con el snapshot guardado.
   Si la sección necesita datos que el snapshot todavía no tiene, traelos con `fetch_data.py` y la
   key en el entorno, o hacé que la sección se omita si falta su clave.
5. Commiteá `scripts/` y `data/snapshot.json`; nunca `site/` (se arma en el workflow).

## Cómo está hecho

```
scripts/fetch_data.py   habla con el MCP (JSON-RPC por HTTPS) y guarda las respuestas tal cual
data/snapshot.json      las respuestas de cada consulta, con la fecha en que se pidieron
scripts/build.py        lee el snapshot y dibuja la página (gráficos SVG hechos a mano)
.github/workflows/      la actualización diaria y la publicación en GitHub Pages
```

El workflow trae los datos (si hay key), guarda el snapshot nuevo en el repo, arma la página y la
publica en Pages. Un push a `main` vuelve a publicar la página sin consultar el MCP.

**Medición de visitas.** El tablero original cuenta visitas y clics (la visita, los clics hacia
Argentina Data, el repo y `data.json`, y qué «Para curiosos» se abren) en el buzón de eventos de
Argentina Data, sin cookies y sin guardar la IP ([privacidad](https://argentinadata.mymcps.dev/privacy#analitica)).
**Tu copia no mide nada:** el script (`JS_ANALYTICS` en `scripts/build.py`) sólo emite desde
`abenassi.github.io/coyuntura-argentina/`. Si querés medir la tuya, cambiá esas constantes para que
apunten a tu propio servicio de analítica, o borralas.

## La sección «¿Dónde rindieron más $100.000?»

Compara qué hubiera pasado con $100.000 puestos hace 3, 6, 12, 24 o 36 meses (o desde el mes que
elijas) en un plazo fijo tradicional, un plazo fijo UVA, dólar MEP, blue u oficial, contra la
inflación del mismo período. Es la única parte con un poco de JavaScript (inline), para recalcular
según el período; sin JavaScript muestra los últimos 12 meses. Todo se calcula a fin de cada mes,
hasta el último mes con inflación publicada por el INDEC:

- **Plazo fijo tradicional:** a 30 días, renovado cada mes con la tasa de plazo fijo en pesos de
  personas humanas del cierre del mes anterior (`bcra:1190`, TNA). La tasa `bcra:1213` no sirve: no
  es una TNA en pesos (da 1 o 2%).
- **Plazo fijo UVA:** la UVA (`bcra:31`) más una tasa extra anual que elige el lector, de 0% a 4%
  (arranca en 2%; según el banco, el UVA paga entre 0% y 4% además de la UVA). El mismo control mueve
  la sección de abajo. Mínimo 90 días, así que el período más corto es de 3 meses.
- **Dólar:** se compra al precio de venta y se vende al de compra (el MEP trae un solo precio).
- **Inflación:** IPC nacional del INDEC encadenado mes a mes.
- **Hacia adelante:** inflación y dólar mayorista esperados del REM del BCRA (`inflacion_esperada`,
  `dolar_esperado`) y la tasa real esperada del plazo fijo de hoy.

Para eso `data/snapshot.json` guarda 42 meses de historia de las series mensuales, del dólar (blue,
oficial y MEP) y de las series diarias del BCRA pasadas a fin de mes.

## La sección «¿Cuántas veces le ganó a la inflación?»

Debajo de la de ahorro. En vez de un solo período, mira todas las **ventanas móviles**: entrar a fin
de cualquier mes desde abril de 2020 y salir 3, 6, 12 o 24 meses después. Para cada opción (plazo
fijo, plazo fijo UVA, dólar MEP y blue; el oficial no) cuenta en cuántas ventanas le ganó a la
inflación por más de 1%, en cuántas quedó pareja (±1%) y en cuántas perdió, y en cuántas ninguna
terminó arriba de la inflación. Muestra:

- una matriz opción × plazo (en el celular, de a dos plazos por fila), que resalta la columna del
  plazo elegido en la sección de ahorro;
- una tira por plazo con qué opción rindió más según el mes de entrada (pálida si ninguna le ganó a
  la inflación), con marcas en la devaluación de diciembre de 2023 y la baja de la inflación de 2024;
- el duelo plazo fijo UVA contra plazo fijo común;
- el título y la bajada se escriben solos con una escala fija: «en todas las N veces», «casi siempre»
  (90% o más y ninguna derrota de más de 5 puntos), «la mayoría de las veces» (75% o más) o «depende de
  cuándo entraste». Nunca dice «conviene» ni recomienda;
- avisos y, en «Para curiosos», el peor, el mediano y el mejor caso, los 6 duelos de a pares y la
  misma matriz desde diciembre de 2016 sin el MEP.

Supuestos: plazo fijo renovado cada mes a `bcra:1190`; UVA `bcra:31` más la tasa extra elegida; MEP con
1% de costo ida y vuelta; blue comprado a la venta y vendido a la compra; IPC del INDEC. Entre
diciembre de 2023 y diciembre de 2024 el UVA pedía 180 días, así que esas ventanas de 3 meses salen
rayadas («no disponible»); la fecha exacta en que volvió a 90 días está por verificar (`UVA_180` en
`scripts/build.py`).

Para eso el snapshot trae tres consultas más: `largo_series` (inflación, `bcra:1190` y UVA mensuales
desde diciembre de 2016), `largo_blue` (desde 2016) y `largo_mep` (desde marzo de 2020). Las cuentas
se prueban con `python -m unittest scripts/test_build.py`.

## Fuentes y aviso

Datos de INDEC, BCRA y Ámbito Financiero, vía Argentina Data MCP. Cada sección dice de qué fecha es
su último dato: algunas series (actividad, empleo) se publican con dos o tres meses de atraso. La
información es orientativa y no constituye asesoramiento financiero.

Licencia MIT.
