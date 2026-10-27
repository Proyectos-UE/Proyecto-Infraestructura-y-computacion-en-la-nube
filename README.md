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
│   └── dataset_injuries.csv
├── .env
├── .gitignore
├── app.py
├── ingest.py
├── README.md
└── test_app.py
```

## 1. Instalación y configuración

Crea un entorno virtual e instala las dependencias:

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Mac/Linux
source .venv/bin/activate

pip install fastapi uvicorn pandas pydantic python-dotenv pytest httpx
```

Crea un archivo `.env` en la raíz del proyecto:

```env
ADMIN_API_KEY=tu-clave-secreta
```

**Importante:** no subas el archivo `.env` al repositorio. Asegúrate de que está incluido en `.gitignore`.

## 2. Ingesta de datos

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

La API estará disponible en:

- **API:** http://127.0.0.1:8000
- **Documentación interactiva (Swagger):** http://127.0.0.1:8000/docs

## 4. Pruebas automatizadas

Ejecuta las pruebas con:

```bash
pytest -v
```

Las pruebas deben comprobar los casos de éxito (`200`, `201`), los errores de validación (`422`), los recursos inexistentes (`404`) y las peticiones sin autorización (`401`).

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
| PUT | `/injuries/{id}` | Actualizar una lesión |
| DELETE | `/injuries/{id}` | Eliminar una lesión |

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
