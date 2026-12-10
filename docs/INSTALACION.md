# Instalación reproducible

El proyecto se ejecuta en una máquina con Python, sin servidor de bases de datos adicional. La muestra versionada permite probar sin disponer de los datos reales. Para revisar el conjunto real es necesario que el equipo facilite el CSV autorizado. Trabaja siempre desde la raíz del proyecto.

## Primera instalación

Descarga el repositorio desde GitHub (Code → Download ZIP o `git clone URL_DEL_REPOSITORIO`). Abre la carpeta descomprimida, comprueba `python --version` (3.12/3.13 recomendadas) y crea un entorno virtual.

**Windows — Git Bash**

```bash
python -m venv .venv
source .venv/Scripts/activate
```

**Windows — PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Windows — CMD**

```bat
python -m venv .venv
.venv\Scripts\activate.bat
```

**Linux y macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

A continuación, en cualquiera de las terminales:

```bash
python -m pip install -r requirements.txt
python -m pip check
python setup_local.py --demo
python -m uvicorn app:app --no-access-log
```

Abre http://127.0.0.1:8000/ y comprueba la etiqueta «Demostración · datos sintéticos». También puedes usar `/docs` y `/health`. `setup_local.py` genera la clave si falta y selecciona la BD en `.env`. Repetirlo conserva datos y clave.

## Usar el CSV real

1. Detén la API (`Ctrl+C`). Crea `data/raw/` si no existe (Git Bash: `mkdir -p data/raw`; PowerShell: `New-Item -ItemType Directory -Force data/raw`).
2. Copia el CSV autorizado con el nombre exacto `data/raw/lesiones_reales.csv`. No lo abras y vuelvas a guardar en Excel para cambiar las fechas: el adaptador se ocupa del formato.
3. Ejecuta:

```bash
python setup_local.py --real
python -m uvicorn app:app --no-access-log
```

La nueva BD está en `data/real/injuries.db`. Si deseas importar un archivo actualizado, detén la API y usa `python setup_local.py --real --refresh`. `--refresh` añade registros no vistos; no borra los existentes ni modifica episodios anteriores. Si quieres volver al conjunto demo, detén la API y ejecuta `python setup_local.py --demo`.

El CSV real está fuera de Git. Una instalación nueva sin argumentos lo prioriza si está disponible y no hay una ruta configurada; si no, usa la muestra. Nunca se mezclan las dos bases automáticamente. Si falta el CSV real y no hay una BD real preparada, `--real` falla con una explicación. Un antiguo `data/injuries.db` se conserva en disco; para usarlo manualmente configura su ruta y revisa su origen. No borres bases de datos para resolver un error de instalación.

## Sesiones posteriores

Activa el entorno virtual existente y ejecuta `python -m uvicorn app:app --no-access-log`. Si hay cambios de código en GitHub, detén el servidor, actualiza tu rama con `git pull` según corresponda y repite la instalación de dependencias si han cambiado. No es necesario reinstalar en cada arranque.

## Problemas habituales

| Síntoma | Solución |
|---|---|
| `ModuleNotFoundError: dotenv` | La instalación no terminó o el Python activo es otro. Comprueba `python -m pip --version`, repite `python -m pip install -r requirements.txt`. |
| `bash: ... command not found` al activar | En Git Bash utiliza `source .venv/Scripts/activate`, no barras invertidas de PowerShell. |
| PowerShell impide activar | Usa `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` y ese ejecutable para los demás comandos. No necesitas cambiar políticas del equipo. |
| `ADMIN_API_KEY` no configurada o de ejemplo | Ejecuta `python setup_local.py`. Si hay una variable de entorno externa con un valor de ejemplo, elimina o corrige esa variable y repite. |
| Sigue apareciendo la muestra | Detén Uvicorn y ejecuta `python setup_local.py --real` tras copiar el CSV. Comprueba `/metadata`; si hay una variable `INJURIES_DB` en la terminal, esta prevalece sobre `.env`. |
| Error de validación CSV | Revisa la línea/campo indicados. Se aceptan BOM, fechas ISO y M/D/YYYY y unidades conocidas. No se aceptan fechas desconocidas, nulos o columnas nuevas sin adaptar el esquema. La BD anterior se mantiene. |
| Puerto 8000 ocupado | Detén el otro Uvicorn, o usa `python -m uvicorn app:app --port 8001 --no-access-log` y abre ese puerto. |
| Predicción 422 | Selecciona un tipo existente y edad 16–60. Si hay menos de tres casos completados, elimina el filtro de posición o cambia la fecha. |
| Health 503 | Comprueba que la BD seleccionada existe y que se puede leer. No crees un archivo vacío a mano. |

## Comprobaciones antes de compartir

```bash
python -m pytest -q
python evaluate_model.py
python backup.py
```

En el navegador: resumen con recuento correcto; búsqueda y limpieza; página siguiente/anterior; ficha de lesión; estadísticas por club y temporada; estimación válida y error controlado con un tipo inventado. Prueba también el móvil o las herramientas de diseño adaptable. Si se usa CSV real, registra su número de filas y registros válidos, el hash y el resultado de evaluación, sin compartir el secreto ni archivos privados.

Evidencias históricas facilitadas: Pablo comprobó Windows/Git Bash con 41 tests en 2,01 s en una versión anterior. La revisión de la nueva versión sobre Linux/Python 3.13.5 pasó de 73 a 89 tests y verificó la instalación demo, el arranque y el frontend mediante un puente de pruebas. No se afirma que la versión actual haya sido probada en todos los sistemas ni que se haya validado el CSV real completo.
