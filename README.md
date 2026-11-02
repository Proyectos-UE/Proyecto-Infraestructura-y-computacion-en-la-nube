# Football Injuries API

API REST construida con **FastAPI** para consultar y gestionar datos de lesiones de jugadores de fútbol.

El proyecto utiliza un dataset en formato CSV con información sobre lesiones, clubes, ligas, temporadas y partidos perdidos. Incluye un proceso de ingesta para obtener, validar y actualizar datos desde una fuente externa.

## Características

- Consultar lesiones de fútbol.
- Filtrar por jugador, club, lesión, temporada, liga y posición.
- Paginación de resultados.
- Obtener una lesión por ID.
- Crear, actualizar y eliminar lesiones.
- Estadísticas generales, por jugador, club y temporada.
- Top 10 de las lesiones más comunes.
- Ingesta automatizada y validada desde una fuente externa simulada.
- Pruebas automatizadas para validar endpoints y seguridad.
- Autenticación mediante API key para operaciones de administración.
- Persistencia local de datos en CSV.

## Tecnologías

- Python
- FastAPI
- Pydantic
- Pandas
- Uvicorn
- python-dotenv
- httpx
- pytest

## Estructura del proyecto

```text
football-injuries-api/
├── data/
│   └── dataset_injuries.csv   # generado por ingest.py, no versionado
├── .env                       # tu clave, no versionado
├── .env.example               # plantilla a copiar
├── .gitignore
├── app.py
├── ingest.py
├── README.md
├── requirements.txt
└── test_app.py
```

## 1. Instalación y configuración

**Requisito:** Python 3.10 o superior. El código usa la sintaxis `X | None`,
que no existe en versiones anteriores. Verificado sobre Python 3.13.

```bash
python3 --version   # debe ser 3.10 o superior
```

Crea un entorno virtual e instala las dependencias:

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Mac/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Copia la plantilla de configuración y genera una clave:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Pega el valor en `.env`:

```env
ADMIN_API_KEY=<la-clave-generada>
```

**Importante:** `.env` está en `.gitignore` y no debe subirse al repositorio.
La API no arranca si `ADMIN_API_KEY` no está configurada: falla al iniciar con
un mensaje explícito, en lugar de rechazar en silencio toda operación de
escritura.

## 2. Ingesta de datos

> **Este paso es obligatorio la primera vez.** La carpeta `data/` está en
> `.gitignore`, así que un clon recién hecho no contiene el CSV. Si arrancas la
> API sin haber ejecutado la ingesta, falla al iniciar indicando que faltan los
> datos.

El proyecto incluye un proceso de ingesta (`ingest.py`) que obtiene datos de una fuente externa simulada en formato JSON, valida los registros y actualiza el CSV local.

El proceso se divide en tres pasos:

1. **Obtención de datos:** realiza una petición HTTP mediante `httpx`, con tiempos de espera configurados y control de errores HTTP.
2. **Validación:** utiliza Pydantic para comprobar los campos obligatorios, los tipos de datos, las restricciones de valores y el formato de las fechas. También rechaza registros duplicados y respuestas vacías.
3. **Actualización del CSV:** utiliza Pandas para generar el dataset y asignar identificadores. Los datos se escriben primero en un archivo temporal y, una vez completada la escritura, se sustituye el CSV original mediante `os.replace()`.

El proceso utiliza escritura atómica para evitar que el archivo original quede parcialmente escrito. Si falla la descarga o la validación, el CSV existente no se sobrescribe.

### Ejecutar la ingesta

```bash
python ingest.py
```

### Configuración opcional

Se puede personalizar la URL de origen y la ruta del archivo de salida mediante argumentos:

```bash
python ingest.py --url "https://ejemplo.com/injuries.json"
python ingest.py --output "data/dataset_injuries.csv"
```

También es posible especificar ambos argumentos:

```bash
python ingest.py --url "https://ejemplo.com/injuries.json" --output "data/dataset_injuries.csv"
```

Si no se especifican argumentos, el script utiliza la fuente externa y la ruta de salida configuradas por defecto.

Al finalizar, muestra el número de registros publicados y la ruta del archivo. Si ocurre un error, muestra un mensaje y termina con un código de salida distinto de cero.

**Importante:** cada ejecución reemplaza el contenido completo del CSV; no añade solamente los registros nuevos. La fuente utilizada es simulada y la ingesta se ejecuta manualmente, salvo que se configure una tarea programada.

## 3. Ejecutar la API

Inicia el servidor local con:

```bash
uvicorn app:app --reload
```

La ruta del CSV y la del `.env` se resuelven a partir de `app.py`, no del
directorio desde el que lances el comando, así que la API arranca igual desde
cualquier carpeta. Para apuntar a otro dataset, define `INJURIES_CSV`:

```bash
INJURIES_CSV=/ruta/a/otro.csv uvicorn app:app
```

La API estará disponible en:

- **API:** http://127.0.0.1:8000
- **Documentación interactiva (Swagger):** http://127.0.0.1:8000/docs

## 4. Pruebas automatizadas

Ejecuta las pruebas con:

```bash
pytest -v
```

La batería cubre los casos de éxito (`200`, `201`, `204`), los errores de
validación (`422`), los recursos inexistentes (`404`) y las peticiones sin
credencial o con una credencial incorrecta (`401`).

Las pruebas **no tocan el dataset del grupo**: antes de importar la aplicación
copian el CSV a un directorio temporal y apuntan ahí la variable
`INJURIES_CSV`. Una de las pruebas comprueba justamente eso, que el archivo
real queda byte a byte igual después de ejecutar escrituras.

## 5. Endpoints

### Endpoints públicos (lectura)

| Método | Endpoint | Descripción |
|---|---|---|
| GET | `/health` | Comprobar el estado de la API |
| GET | `/injuries` | Obtener lesiones con filtros y paginación |
| GET | `/injuries/{id}` | Obtener una lesión por ID |
| GET | `/stats` | Estadísticas generales |
| GET | `/stats/player/{player_name}` | Estadísticas de un jugador |
| GET | `/stats/club/{club}` | Estadísticas de un club |
| GET | `/stats/season/{season}` | Estadísticas de una temporada |
| GET | `/stats/injuries/top` | Top 10 de las lesiones más comunes |

### Endpoints de administración (escritura)

Las operaciones que modifican los datos requieren enviar la cabecera `api-key`.

| Método | Endpoint | Descripción |
|---|---|---|
| POST | `/injuries` | Crear una lesión |
| PUT | `/injuries/{id}` | Sustituir una lesión (representación completa) |
| PATCH | `/injuries/{id}` | Modificar campos concretos de una lesión |
| DELETE | `/injuries/{id}` | Eliminar una lesión |

#### PUT y PATCH no son intercambiables

- **`PUT`** sustituye el recurso. El cuerpo debe traer **todos** los campos del
  contrato; si falta alguno la respuesta es `422`. Un campo ausente no
  significa "déjalo como estaba". El `id` no se envía: lo fija la ruta.
- **`PATCH`** aplica solo los campos enviados y deja intactos los demás.
- Un campo **ausente** no es lo mismo que un campo enviado como **`null`**.
  Como ningún campo del contrato admite nulos, un `null` explícito se rechaza
  con `422` en lugar de corromper el registro.
- Un `PATCH` con el cuerpo vacío devuelve `422`: no hay nada que modificar.

## 6. Filtros y ejemplos de peticiones

El endpoint `/injuries` permite combinar paginación (`limit`, `offset`) con los siguientes filtros:

- `player`: jugador.
- `club`: club.
- `injury`: tipo de lesión.
- `season`: temporada.
- `league`: liga.
- `position`: posición.

### Consulta filtrada y paginada

```bash
curl -X GET "http://127.0.0.1:8000/injuries?club=Barcelona&season=23/24&limit=10"
```

### Crear una lesión

Requiere una API key válida:

```bash
curl -X POST "http://127.0.0.1:8000/injuries" \
  -H "api-key: tu-clave-secreta" \
  -H "Content-Type: application/json" \
  -d '{
    "Season": "23/24",
    "Injury": "Knock",
    "Days": 5,
    "Games missed": 1,
    "injury_from_parsed": "2023-01-01",
    "injury_until_parsed": "2023-01-06",
    "player_name": "Example Player",
    "player_age": 25,
    "player_position": "Midfielder",
    "club": "Barcelona",
    "league": "La Liga"
  }'
```

**Nota:** comprueba que los campos del ejemplo coincidan con el modelo que utiliza el endpoint de creación en `app.py`. El modelo de ingesta y el modelo de creación de lesiones pueden ser diferentes.

## 7. Seguridad

- Las operaciones de lectura son públicas.
- Las operaciones de escritura requieren una API key válida.
- La clave se configura mediante variables de entorno.
- El archivo `.env` no debe subirse al repositorio.
- Las peticiones de ingesta validan los datos antes de actualizar el CSV.

## 8. Limitaciones conocidas

Se documentan de forma explícita en lugar de aparentar que no existen.

- **El dataset vive en memoria.** `app.py` carga el CSV una sola vez al
  arrancar. Las escrituras modifican esa copia y la persisten en disco, pero un
  reinicio releé el archivo desde cero.
- **Un solo proceso.** Con `--reload` o con varios workers de Uvicorn, cada
  proceso mantiene su propio DataFrame y sus escrituras se pisan entre sí. Para
  desplegar en AWS con más de una instancia hace falta almacenamiento
  compartido (una base de datos u S3), no un CSV local.
- **Sin control de concurrencia.** Dos peticiones de escritura simultáneas
  pueden asignar el mismo `id`. La escritura del archivo sí es atómica
  (`os.replace`), de modo que el CSV nunca queda a medias, pero eso no
  serializa a los clientes.
- **La fuente de datos es un mock.** `ingest.py` apunta a un gist con dos
  registros de ejemplo. Sirve para reproducir el arranque, no como dataset
  real: sustituir la URL por una fuente de verdad es trabajo pendiente.
- **La ingesta reemplaza, no acumula.** Cada ejecución sobrescribe el CSV
  completo, de modo que pierde las altas hechas por `POST`.
- **Autenticación de una sola clave.** Hay una única API key de administración,
  sin usuarios, roles ni caducidad. No debe incrustarse en un frontend ni
  viajar en una URL.
