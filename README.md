# Football Injuries API

API REST construida con **FastAPI** para consultar y gestionar datos de lesiones de jugadores de fútbol.

El proyecto utiliza un dataset en formato CSV con información sobre lesiones, clubes, ligas, temporadas y partidos perdidos, e incluye un sistema automatizado para actualizar datos externos.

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

Clona el repositorio e instala las dependencias en un entorno virtual:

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

**Importante:** no subas el archivo `.env` al repositorio.

## 2. Ingesta de datos

El sistema separa la lectura de datos de su adquisición. Para simular el consumo de una API externa, validar los datos y actualizar el CSV local, ejecuta:

```bash
python ingest.py
```

El script valida los datos con Pydantic y reemplaza el archivo original de forma atómica. Si ocurre un error de conexión o de formato, el proceso se aborta sin destruir los datos existentes.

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
pytest test_app.py
```

Las pruebas comprueban los casos de éxito (`200`, `201`), el manejo de errores (`404`, `422`) y el bloqueo de peticiones sin autorización (`401`).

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
    "injury_from_parsed": "2023-01-01"
  }'
```

**Nota:** el ejemplo utiliza los campos disponibles en el dataset. Ajusta el JSON a los campos y tipos definidos en el modelo de datos de la API.

## Seguridad

- Las operaciones de lectura son públicas.
- Las operaciones de escritura requieren una API key.
- La clave se configura mediante variables de entorno.
- El archivo `.env` no debe subirse al repositorio.

