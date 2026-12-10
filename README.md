# Football Injuries | Data & Performance

Proyecto académico de **Infraestructura y Computación en la Nube**. API REST y dashboard web para explorar lesiones de futbolistas, consultar estadísticas y ejecutar estimaciones históricas con un modelo KNN local.

> Las estimaciones son experimentales y educativas, no pronósticos clínicos. El conjunto sintético incluido no representa futbolistas reales. La aplicación distingue el origen del conjunto de datos activo.

## Inicio rápido

Se recomienda Python 3.12 o 3.13 (revisión técnica ejecutada con Python 3.13.5). No se requiere Node.js, Docker, una base de datos externa, GPU ni una API de IA. Internet es necesario para instalar las dependencias, no para consultar la muestra local.

1. Clona el repositorio de GitHub con su URL HTTPS (`git clone URL_DEL_REPOSITORIO`) o descarga **Code → Download ZIP** y descomprímelo.
2. Abre una terminal en la raíz, donde están `requirements.txt` y `app.py`.
3. Crea y activa un entorno virtual. Elige la terminal que estés utilizando:

| Terminal | Crear | Activar |
|---|---|---|
| Windows Git Bash | `python -m venv .venv` | `source .venv/Scripts/activate` |
| Windows PowerShell | `python -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| Windows CMD | `python -m venv .venv` | `.venv\Scripts\activate.bat` |
| Linux/macOS | `python3 -m venv .venv` | `source .venv/bin/activate` |

4. Ejecuta los comandos siguientes:

```bash
python -m pip install -r requirements.txt
python -m pip check
python setup_local.py
python -m uvicorn app:app --no-access-log
```

5. Abre **http://127.0.0.1:8000/**. Swagger está en **http://127.0.0.1:8000/docs**. Detén Uvicorn con `Ctrl+C`.

Si la instalación de pip se cancela, repite el comando antes de ejecutar el proyecto. En Windows, si PowerShell impide activar el entorno, usa `.\.venv\Scripts\python.exe` en lugar de `python` para cada comando. No hace falta cambiar la política de ejecución.

En siguientes sesiones, activa el mismo entorno y ejecuta Uvicorn. Consulta [INSTALACION.md](docs/INSTALACION.md) para solucionar errores y cambiar entre conjuntos de datos.

## 1. Datos reales y muestra de demostración

La ubicación acordada por el grupo para el CSV real es:

```text
data/raw/lesiones_reales.csv
```

La carpeta `data/` está ignorada por Git. En un clon limpio el CSV real no está incluido. Debe proporcionarlo el equipo por un canal autorizado, respetando licencia, atribución, condiciones de reutilización y protección de datos. No hay un enlace de descarga verificado en el repositorio. Antes de publicar datos de salud identificables, confirmar base jurídica y derechos de difusión; no basta con que sean accesibles en Internet.

Coloca el archivo **sin modificar sus bytes** en esa ruta y, con el servidor detenido, ejecuta:

```bash
python setup_local.py --real
python -m uvicorn app:app --no-access-log
```

La configuración selecciona `data/real/injuries.db` en `.env`. En una instalación sin configuración previa, `python setup_local.py` prioriza el CSV real si está presente; si no está, crea una base sintética. La selección queda guardada y se respeta en las siguientes ejecuciones. No se mezclan automáticamente datos reales y ficticios.

Para volver a la muestra de 120 registros sintéticos:

```bash
python setup_local.py --demo
python -m uvicorn app:app --no-access-log
```

`--demo` usa `data/demo/injuries.db`. Los dos archivos de base de datos se conservan. Un antiguo `data/injuries.db` no se borra ni se migra automáticamente; se puede seleccionar con `INJURIES_DB=data/injuries.db` en `.env`. Una base sin manifiesto registrado se identifica como origen desconocido, no como real certificado.

`--real` no vuelve a importar si la base ya está preparada. Para incorporar un CSV actualizado a la base real seleccionada:

```bash
python setup_local.py --real --refresh
```

Esto añade solo registros exactos no importados previamente. No modifica ni elimina automáticamente episodios existentes. Si falta el CSV requerido, el comando termina con error explícito; no se sustituye por datos ficticios a escondidas.

### Contrato del CSV

| Campo | Tipo/normalización |
|---|---|
| `Season` | Texto, p. ej. `24/25` |
| `Injury` | Tipo de lesión, texto no vacío |
| `Days` | Entero no negativo; admite `35 days` |
| `Games missed` | Entero no negativo; admite `4 games` o `4 matches` |
| `injury_from_parsed`, `injury_until_parsed` | Fecha ISO `YYYY-MM-DD` o estadounidense `M/D/YYYY`; fin no anterior al inicio |
| `player_name` | Nombre no vacío |
| `player_age` | Entero no negativo; el predictor admite 16–60 |
| `player_position`, `club`, `league` | Textos no vacíos |

La lectura acepta UTF-8 con o sin BOM. El `id` de entrada, si existe, se descarta porque SQLite asigna su propio identificador. Se recortan espacios y se eliminan únicamente duplicados exactos después de normalizar. Los datos originales se archivan byte a byte; los valores desconocidos, campos vacíos, fechas incoherentes y columnas no reconocidas se rechazan. No se inventan números ni se cambia el significado de `Days`: se conserva la duración declarada por la fuente, que puede usar una convención inclusiva distinta de la resta de fechas.

La normalización está probada con ejemplos que reproducen los formatos de error comunicados por el equipo (`\ufeffSeason`, `35 days`, `7/31/2024`). No se ha inspeccionado aquí el CSV real completo; podrían aparecer otros formatos y habrá que revisar el mensaje de validación y la documentación de su fuente.

## 2. Arquitectura y tecnologías

```mermaid
flowchart LR
    CSV[CSV local o JSON HTTP] --> I[ingest.py: normalizar y validar]
    I --> R[Raw original + SHA-256]
    I --> D[(SQLite + estado de ingesta)]
    D --> A[FastAPI: REST y estadísticas]
    D --> K[prediction.py: KNN]
    K --> A
    A <-->|HTTP / JSON| F[Navegador: HTML, CSS, JS]
    D --> B[backup.py]
```

| Componente | Decisión |
|---|---|
| Python + FastAPI / Uvicorn | Contrato REST y documentación OpenAPI; mismo servidor para el frontend |
| Pydantic | Validación de campos, fechas y entradas de la API |
| HTTPX | Adquisición HTTP con timeout y reintentos limitados |
| SQLite | SQL, índices, transacciones y WAL sin servidor de BD adicional |
| HTML/CSS/JavaScript | Interfaz autónoma, sin frameworks ni CDN |
| KNN con biblioteca estándar | Estimaciones pequeñas, comprensibles, sin API externa |
| Pytest / TestClient | Pruebas independientes de los datos del usuario |
| Git y GitHub | Ramas, cambios pequeños y revisiones por PR |

Los archivos originales, datos operativos y cálculos analíticos tienen responsabilidades distintas. SQLite es la fuente de verdad del estado operativo. Las estadísticas y el KNN se calculan bajo demanda sobre ese estado. No hay un clúster ni una base distribuida: sería innecesario para este alcance académico.

## 3. Ingesta, integridad y persistencia

```mermaid
flowchart TD
    S[Fuente CSV / JSON] --> V{Normalización y validación completa}
    V -->|Error| E[Abortar: conservar BD anterior]
    V -->|Válida| R[Guardar bytes + SHA-256]
    R --> T[Transacción SQLite]
    T --> H[Huella exacta + filas nuevas + estado de ingesta]
    H --> J[Exportar manifest.json de forma atómica]
```

- La fuente HTTP por defecto de `ingest.py` es un Gist simulado del proyecto. Se conserva para demostrar consumo de una API externa; no es una fuente real acreditada.
- `httpx.Client` aplica timeout de conexión de 3 s y timeout general por operación de 10 s; se reintenta hasta tres veces ante errores de transporte o HTTP 429/503. Se usa espera exponencial y, cuando `Retry-After` contiene segundos, se respeta hasta un máximo de 60 s. No hay reintentos ilimitados.
- El contrato HTTP por defecto espera una lista JSON completa, no una API paginada. Para una fuente paginada habría que implementar su cursor y validar todas las páginas antes de publicar.
- Las filas del CSV y JSON se validan antes de escribir en SQLite. El JSON rechaza duplicados exactos; el CSV los deduplica explícitamente, indicando cuántos se omiten.
- El proceso conserva el original en `raw/<sha256>.<ext>` dentro de la carpeta de la BD seleccionada. El manifiesto de la última ingesta contiene origen, UTC, hash, número de registros validados, insertados y modo. `import_state` en SQLite se actualiza en la misma transacción; si falla la exportación JSON, se avisa y el estado en la BD sigue siendo autoritativo.
- `import_fingerprints` conserva las huellas SHA-256 de los registros importados. Una reimportación exacta no duplica registros ni revive los eliminados manualmente, y conserva los IDs y modificaciones. Sin identificador estable de la fuente no podemos reconocer automáticamente una corrección de un episodio con campos distintos: puede crear otro registro. Es una ingesta incremental exacta, no un upsert por identidad clínica.

Importación manual sobre la base seleccionada en `.env`:

```bash
python ingest.py --from-csv data/raw/lesiones_reales.csv
# o, para la fuente HTTP de demostración, después de seleccionar la base demo:
python setup_local.py --demo
python ingest.py
# otra fuente JSON autorizada:
python ingest.py --url 'https://ejemplo.com/injuries.json' --dataset external
```

El último ejemplo requiere una BD separada vacía o ya etiquetada `external`. No es una URL real de descarga. Para rutas alternativas, `--dataset real|demo|external` permite declarar la procedencia; la etiqueta es una declaración, no una verificación externa. La ingesta rechaza mezclar tipos en una BD existente y rechaza anexar a una base antigua de origen desconocido con filas. No uses `--replace` salvo que quieras sustituir **toda** la tabla: detén la API, verifica la base seleccionada y ejecuta una copia. El modo `--replace` crea además una copia SQLite antes de sustituir y no reinicia IDs. Las copias y el manifiesto nunca se publican en el frontend.

## 4. API y uso de la aplicación

El dashboard permite filtrar, paginar, ver una ficha de lesión, comparar agregados y simular escenarios. Las operaciones administrativas permanecen en Swagger y en la API, no en el frontend público.

### Lectura pública local

| Método y ruta | Función |
|---|---|
| `GET /` | Frontend |
| `GET /docs`, `/redoc`, `/openapi.json` | Documentación del contrato |
| `GET /health` | Comprueba que se puede consultar SQLite; 503 si no está disponible |
| `GET /metadata` | Tipo de dataset, recuento y última ingesta; sin rutas privadas |
| `GET /catalog` | Sugerencias de lesiones, posiciones, temporadas, clubes y ligas (hasta 500 valores por campo) |
| `GET /injuries` | Colección con `player`, `club`, `injury`, `season`, `league`, `position`, `offset`, `limit` |
| `GET /injuries/{id}` | Detalle de lesión |
| `GET /stats` | Total de lesiones, días y partidos; tipo más frecuente |
| `GET /stats/player/{player_name}` | Agregados por jugador |
| `GET /stats/club/{club}` | Agregados por club |
| `GET /stats/season/{season}` | Agregados por temporada, admite `23/24` |
| `GET /stats/injuries/top` | Top 10 tipos por frecuencia |
| `GET /stats/seasons` | Recuentos de hasta 20 temporadas |
| `GET /predictions/estimate` | Días, partidos, rangos, proporciones históricas y fecha proyectada |
| `GET /predictions/recovery` | Ruta compatible con el predictor anterior, misma respuesta ampliada |

Los filtros textuales son parciales, salvo temporada exacta; SQLite `NOCASE`/`LIKE` tiene comparación insensible a mayúsculas principalmente ASCII. La paginación acepta `limit` de 1 a 100 y `offset` no negativo. La falta de coincidencias de un listado devuelve una página vacía, no 404.

```bash
curl 'http://127.0.0.1:8000/injuries?club=Barcelona&season=23%2F24&limit=10'
curl 'http://127.0.0.1:8000/stats/season/23/24'
curl 'http://127.0.0.1:8000/predictions/estimate?injury=Knock&age=25&start_date=2026-12-10'
```

Los ejemplos pueden no devolver coincidencias si el dataset activo no contiene esos datos. Los recuentos no son tasas de incidencia.

### Escritura protegida por `api-key`

| Método | Ruta | Estado de éxito |
|---|---|---|
| POST | `/injuries` | 201: alta |
| PUT | `/injuries/{id}` | 200: reemplazo completo, conserva ID |
| PATCH | `/injuries/{id}` | 200: actualización parcial |
| DELETE | `/injuries/{id}` | 204: sin cuerpo |

Para probar sin escribir secretos en la línea de comandos, abre Swagger, pulsa **Authorize** y escribe localmente la clave generada en `.env`. No compartas la clave ni capturas donde aparezca. Ejemplo de cuerpo POST en Swagger (datos de prueba):

```json
{
  "Season": "23/24", "Injury": "Knock", "Days": 5, "Games missed": 1,
  "injury_from_parsed": "2023-01-01", "injury_until_parsed": "2023-01-06",
  "player_name": "Jugador de prueba", "player_age": 25,
  "player_position": "Midfielder", "club": "Club de prueba", "league": "Liga de prueba"
}
```

`PUT` requiere todos los campos; `PATCH` acepta solo los cambios, pero ni cuerpo vacío ni nulos explícitos. Las fechas se validan contra el registro resultante. Las operaciones de escritura usan transacciones; PATCH serializa lectura-validación-escritura y PUT/DELETE comprueban filas afectadas. Respuestas esperadas: 401 si falta la clave o es incorrecta, 404 si no existe el recurso, 422 si una entrada no es válida, 503 si SQLite no está disponible.

## 5. Modelo predictivo y evaluación

KNN es regresión basada en ejemplos: no se entrena una red neuronal ni se consulta una IA generativa. Se filtra por lesión exacta y posición opcional, se excluyen episodios no terminados antes de la fecha de corte y se eligen hasta cinco vecinos por distancia absoluta de edad. Los empates priorizan el caso completado más reciente y su ID. Se requieren al menos tres casos. Las entradas son lesión, edad (16–60), posición opcional y fecha inicial hipotética opcional; días y partidos son variables objetivo, no características.

```mermaid
flowchart LR
    Q[Lesión + edad + posición opcional] --> F[Casos completados anteriores al corte]
    F --> N[3 a 5 vecinos por edad]
    N --> D[Media de días]
    N --> G[Media de partidos]
    N --> P[Fracciones históricas y rangos]
    D --> C[Fecha inicial + techo de días]
```

La fecha proyectada solo se calcula si se proporciona una fecha de inicio. Se suma el techo de la media estimada de días y no se presenta como fecha de alta. Las proporciones de vecinos con 30 o más días y 5 o más partidos describen casos observados, no probabilidades calibradas. Los mínimos y máximos son rangos observados, no intervalos de confianza. No estimamos riesgo de lesionarse ni recaída: faltan exposición deportiva y datos de periodos sin lesión.

Evaluación opcional, con la base seleccionada:

```bash
python evaluate_model.py
```

El script separa aproximadamente el último 20 % de casos por fecha de inicio (incluye empates en el corte); entrena solo con episodios finalizados antes del corte, compara KNN sin filtro de posición con una media por tipo de lesión y calcula MAE para días y partidos. Informa cuántos casos se pudieron evaluar. Sobre la muestra sintética incluida se obtuvieron 91 casos de entrenamiento, 24 casos de prueba evaluables, cobertura 100 %, MAE KNN de 3,24 días y 0,49 partidos, frente a 3,51 y 0,56 de la media histórica. Estos valores **no validan la precisión clínica ni el dataset real**. Repetir y documentar la evaluación con el CSV real autorizado, sin elegir el mejor algoritmo a posteriori sobre el mismo conjunto de prueba.

## 6. Seguridad, operación y copias

- `setup_local.py` genera una clave con `secrets.token_urlsafe(32)` si falta o es una clave de ejemplo. La aplicación rechaza valores de ejemplo y usa comparación segura de bytes.
- `INJURIES_DB` en el entorno del sistema tiene prioridad sobre `.env`; las rutas relativas se resuelven desde la raíz. `.env`, `data/` y `.venv/` no se versionan.
- SQL parametrizado para valores; nombres de columnas dinámicos provienen de listas internas. Los valores del dataset se insertan en el DOM como texto, no HTML ejecutable.
- Se registran plantilla de ruta, método, estado y latencia. Arrancar con `--no-access-log` evita duplicar URLs con parámetros o nombres en los logs de Uvicorn. Los proxies también deben configurar logs adecuados. No se muestran secretos ni rutas de almacenamiento en `/metadata`.
- SQLite usa WAL, espera de escritura de 5 s e índices; los filtros de subcadena con `%texto%` no aprovechan todos los índices. Una máquina es suficiente para la demo; no se declara alta disponibilidad.
- La lectura local es pública y la clave de administración es única. No existe control por usuario ni permisos granulares. Para acceso público real se requiere valorar privacidad, autenticación de lectura y HTTPS.

Copia consistente de la BD activa (incluye estado de ingesta y huellas):

```bash
python backup.py
```

Guarda una copia en `backups/` junto a la base activa. Para restaurar, detener Uvicorn y otras escrituras, verificar `PRAGMA integrity_check` en una copia de restauración y seleccionarla como otra ruta mediante `INJURIES_DB`; no sobrescribir la base activa con sus archivos WAL en uso. Conservar también originales y manifiestos. La planificación de copias y retención en AWS es teórica, no un servicio actualmente ejecutado.

## 7. Pruebas y revisión

```bash
python -m pytest -q
python -m pytest -q test_prediction.py
```

`conftest.py` crea una BD y clave temporales antes de la colección de tests, y las limpia al terminar. Las pruebas no necesitan descargar datos ni crear `.env` y no deben tocar la BD real. Las 73 pruebas originales pasaron antes de la revisión. La versión revisada tiene **89 pruebas superadas** en Python 3.13.5 (entorno Linux), incluyendo normalización BOM, fechas y unidades, duplicados, transacciones, aislamiento de datasets, idempotencia, backup previo, health check, procedencia, predicción y evaluación temporal. El navegador Chromium se comprobó en escritorio/móvil con el código de interfaz y un puente hacia TestClient; el entorno no permitía navegar directamente a localhost. Uvicorn arrancó y `/health` respondió por HTTP en una prueba independiente. El equipo debe repetir estos pasos en sus PC, comprobar el CSV real y revisar las dependencias y alertas de GitHub; no se ha realizado una auditoría de seguridad completa.

## 8. Estructura

```text
.
├── app.py                   # rutas REST, validación, autenticación y logs
├── db.py                    # esquema, conexión, importación incremental
├── ingest.py                # adquisición, normalización, raw y manifiesto
├── setup_local.py           # credenciales y selección de datos
├── backup.py                # copia consistente SQLite
├── prediction.py            # KNN y rutas de estimación
├── evaluate_model.py        # evaluación temporal y línea base
├── frontend/                # index.html, style.css, app.js
├── sample/demo.csv          # muestra sintética versionada
├── conftest.py              # aislamiento de pruebas
├── test_*.py                # API, ingesta, backup y predictor
├── .env.example
├── requirements.txt
├── .gitignore
├── docs/                    # instalación, AWS, rúbrica, desarrollo y memoria
└── data/                    # generado / local, no versionado
    ├── raw/lesiones_reales.csv  # aportado por el equipo
    ├── real/injuries.db
    └── demo/injuries.db
```
