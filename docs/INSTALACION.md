
# Instalación y ejecución local

## Requisitos

- Python 3.12 o 3.13 recomendado.
- Git.
- Conexión a Internet para instalar dependencias.
- Navegador web.

## Crear el entorno virtual

    python -m venv .venv

## Activar el entorno virtual

Windows (Git Bash):

    source .venv/Scripts/activate

Windows (PowerShell):

    .\.venv\Scripts\Activate.ps1

Linux y macOS:

    source .venv/bin/activate

## Instalar dependencias

    python -m pip install -r requirements.txt

## Preparar el proyecto

    python setup_local.py

Este script genera las credenciales de administrador
e inicializa la base de datos SQLite con los datos
de demostración si todavía no existe.

## Arrancar la aplicación

    python -m uvicorn app:app

Documentación de la API:
http://127.0.0.1:8000/docs

## Ejecutar las pruebas

    python -m pytest -q

## Datos de demostración

El archivo sample/demo.csv contiene datos sintéticos
que permiten probar la aplicación sin depender
de servicios externos.

## Seguridad

No se deben subir a GitHub los archivos .env,
el entorno virtual ni la base de datos generada.

## Verificación de funcionamiento

- Responsable: Pablo.
- Sistema operativo: Windows.
- Terminal: Git Bash.
- Instalación de dependencias: correcta.
- Arranque de FastAPI: correcto.
- Swagger y OpenAPI: HTTP 200 OK.
- Tests superados: 41.
- Tests fallidos: 0.
- Tiempo de ejecución: 2,01 segundos.
- Advertencias: 1 deprecación interna de Starlette/AnyIO.
