
# Rúbrica de evaluación del proyecto final

## 1. Información del proyecto

- Asignatura: Infraestructura y Computación en la Nube.
- Proyecto: API REST de lesiones de jugadores de fútbol.
- Tecnologías: Python, FastAPI, SQLite, Pytest, Git, GitHub y AWS.

Este documento relaciona los criterios de evaluación del profesor con las funcionalidades y evidencias disponibles en el repositorio.

## 2. Presentación y defensa

| Criterio | Peso | Evidencia y preparación |
|---|---:|---|
| Contexto y objetivos | 10 % | Explicación del problema, utilidad de los datos de lesiones y objetivos de la API. |
| Arquitectura del sistema | 20 % | Arquitectura basada en FastAPI, SQLite, ingesta de datos y copias de seguridad. |
| Justificación de decisiones técnicas | 15 % | Explicación de la elección de Python, FastAPI, SQLite y Pytest, incluyendo sus ventajas y limitaciones. |
| Demostración funcional | 20 % | Demostración de consultas, filtros, estadísticas y operaciones administrativas. Pendiente de verificar la demostración desplegada. |
| Infraestructura y despliegue teórico en AWS | 15 % | Propuesta de infraestructura documentada en docs/AWS.md. |
| Claridad y calidad de la presentación | 10 % | Presentación ordenada de los componentes, funcionalidades y resultados del proyecto. |
| Defensa y dominio del proyecto | 10 % | Explicación de las decisiones técnicas y contribuciones de cada integrante durante la defensa. |
| Total | 100 % | |

## 3. Código y revisión técnica

### 3.1. Diseño y funcionamiento de la API REST (15 %)

Archivo principal: app.py.

- Endpoints de consulta de lesiones.
- Consulta por identificador.
- Filtrado y paginación.
- Operaciones GET, POST, PUT, PATCH y DELETE.
- Estadísticas por jugador, club y temporada.
- Documentación interactiva mediante Swagger y OpenAPI.
- Uso de códigos de estado HTTP.

### 3.2. Adquisición e ingesta de datos (15 %)

Archivos: ingest.py y test_ingest.py.

- Proceso de adquisición y tratamiento de datos.
- Limpieza y validación de registros.
- Gestión de errores durante la ingesta.
- Conservación de los datos originales.
- Pruebas automatizadas del proceso.

### 3.3. Almacenamiento y gestión de datos (10 %)

Archivos: db.py y backup.py.

- Almacenamiento mediante SQLite.
- Organización de los registros de lesiones.
- Separación entre la lógica de la API y el almacenamiento.
- Generación de copias de seguridad.
- Verificación de la integridad de las copias.
- Conservación de los datos originales.

### 3.4. Validación y gestión de errores (10 %)

Archivos: app.py, ingest.py y test_app.py.

- Validación de datos de entrada.
- Comprobación de fechas incorrectas.
- Rechazo de valores negativos.
- Gestión de recursos inexistentes.
- Control de peticiones incorrectas.
- Registro de errores de la aplicación.

### 3.5. Seguridad (10 %)

Archivos: app.py, .env.example, .gitignore y test_app.py.

- Protección de operaciones administrativas mediante API key.
- Configuración mediante variables de entorno.
- Separación de operaciones públicas y administrativas.
- Pruebas de acceso autorizado y no autorizado.
- Copias de seguridad para proteger la disponibilidad de los datos.

GitHub ha notificado una vulnerabilidad de dependencia de nivel moderado, pendiente de revisión.

### 3.6. Calidad y organización del código (10 %)

El proyecto separa las responsabilidades en diferentes archivos:

- app.py: funcionamiento de la API REST.
- db.py: almacenamiento y acceso a los datos.
- ingest.py: adquisición y tratamiento de datos.
- backup.py: generación de copias de seguridad.
- test_app.py: pruebas de la API.
- test_ingest.py: pruebas de ingesta.
- test_new.py: pruebas de copias de seguridad.
- setup_local.py: preparación del entorno local.

### 3.7. Pruebas y fiabilidad (10 %)

El proyecto incluye pruebas automatizadas mediante Pytest.

Para ejecutar las pruebas:

    python -m pytest -q

Resultado de la última ejecución local:

    68 passed, 2 warnings in 1.73s

- Pruebas superadas: 68.
- Pruebas fallidas: 0.
- Advertencias de dependencias: 2.

Las pruebas comprueban casos correctos, entradas incorrectas, operaciones administrativas, estadísticas, ingesta y copias de seguridad.

### 3.8. Documentación y reproducibilidad (5 %)

Archivos de referencia:

- README.md.
- requirements.txt.
- .env.example.
- docs/INSTALACION.md.
- docs/AWS.md.
- docs/RUBRICA.md.

Estos archivos sirven como referencia para la instalación, configuración, ejecución y revisión del proyecto.

### 3.9. Gestión del repositorio GitHub (5 %)

El desarrollo se organiza mediante Git y GitHub.

- Uso de ramas independientes.
- Commits descriptivos.
- Pull Requests.
- Integración de cambios en la rama main.
- Historial de contribuciones de los integrantes.

Entre las contribuciones realizadas se encuentran:

- Mejora de la validación y limpieza de datos.
- Implementación de copias de seguridad.
- Ampliación de las pruebas automatizadas.
- Actualización de la documentación final.

Pull Requests de referencia:

- #15: Copias de seguridad.
- #16: Pruebas adicionales.
- #17: Documentación final.

### 3.10. Análisis de recursos AWS (10 %)

La propuesta de infraestructura y despliegue se recoge en el archivo docs/AWS.md.

Este documento es la referencia para revisar los servicios seleccionados, su configuración y el procedimiento de despliegue.

La ejecución efectiva en AWS deberá comprobarse mediante la demostración correspondiente.

## 4. Resumen de la evaluación técnica

| Criterio | Peso |
|---|---:|
| Diseño y funcionamiento de la API REST | 15 % |
| Adquisición e ingesta de datos | 15 % |
| Almacenamiento y gestión de datos | 10 % |
| Validación y gestión de errores | 10 % |
| Seguridad | 10 % |
| Calidad y organización del código | 10 % |
| Pruebas y fiabilidad | 10 % |
| Documentación y reproducibilidad | 5 % |
| Gestión del repositorio GitHub | 5 % |
| Análisis de recursos AWS | 10 % |
| Total | 100 % |

## 5. Conclusión

El proyecto proporciona una API REST para consultar y gestionar datos de lesiones de jugadores de fútbol.

La solución incorpora almacenamiento persistente, validación de datos, controles de acceso, estadísticas, copias de seguridad y pruebas automatizadas.

La última ejecución local ha finalizado con 68 pruebas superadas y ningún fallo.

Este documento facilita la revisión del repositorio siguiendo los criterios oficiales de evaluación, sin sustituir la valoración del profesor ni la demostración funcional del equipo.
