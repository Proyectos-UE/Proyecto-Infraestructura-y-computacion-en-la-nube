# Desarrollo, decisiones y uso de IA

## Objetivo y evolución

El grupo eligió una API de lesiones de fútbol para practicar el paso de un dataset local a un servicio conectado. La historia de desarrollo que se puede documentar con el código y la conversación es la siguiente; las fechas exactas y autores de los commits deben contrastarse con el historial del repositorio GitHub.

| Fase | Decisión y evidencia |
|---|---|
| Servicio REST | Se definen recursos de lesión, filtros, paginación, estadísticas y CRUD; FastAPI ofrece OpenAPI. |
| Persistencia y seguridad | SQLite con índices/WAL, clave de administración fuera del código, validación Pydantic y logs. |
| Adquisición y trazabilidad | Cliente HTTP y CSV, timeouts, reintentos, conservación de bytes y SHA-256, manifiesto. |
| Reproducibilidad | Entorno virtual, dependencias fijadas, muestra sintética de 120 casos y `setup_local.py`. Pablo comprobó una versión anterior en Windows/Git Bash. |
| Primera interfaz y modelo | HTML/CSS/JS y KNN básico para estimar días de baja. Se añadieron tests del frontend/predictor y backups. |
| Revisión final | Se adapta el CSV real declarado, se separan conjuntos de datos, se hace incremental la ingesta, se mejora la seguridad y la fiabilidad, se amplían predicciones, se rediseña el frontend y se revisa la documentación. |
| AWS | La documentación original del grupo describía una arquitectura distribuida ECS/RDS. Se conserva como evolución y se propone EC2/EBS/S3 para ejecutar sin migrar SQLite. |

En el reparto inicialmente acordado del trabajo nuevo: Pablo 10 % (instalación y reproducibilidad), Lucas 45 % (frontend/predicciones), Hugo 10 % (AWS) y Chavi 35 % (backend, datos, pruebas y documentación). Son asignaciones acordadas, no una auditoría de autoría. El grupo debe verificar qué hizo realmente cada persona y qué cambios revisó o integró. No se crean commits bajo identidades ajenas.

## Decisiones principales

- REST frente a leer directamente el CSV desde el navegador: el contrato desacopla al cliente de los datos; se filtra y valida en el servidor.
- SQLite frente a un servidor SQL externo: facilita replicar el proyecto, mantiene transacciones e índices y es adecuado para una demostración de una sola máquina. El límite es la escritura serializada y el nodo único.
- Ingesta incremental frente a reemplazo implícito: se conservan modificaciones e IDs; se registran huellas exactas. No hay una identidad estable de episodio en el CSV recibido por referencia, así que las correcciones de un episodio no se concilian automáticamente. Reemplazo solo explícito con copia previa.
- Dos BD en vez de mezclar datasets: evita presentar estadísticas y predicciones sintéticas como reales. La fuente real no está incluida en el ZIP revisado. Se necesita comprobar licencia, procedencia, cobertura, sesgos y distribución autorizada.
- KNN frente a una IA grande: permite estimaciones con pocos cálculos, explicabilidad y ejecución local. Se añade una evaluación temporal con línea base. No se atribuye capacidad clínica al modelo.
- Frontend estático servido por FastAPI: una dirección y mismas reglas HTTP; sin Node.js ni servicios externos. La accesibilidad, estados de error y diseño responsive forman parte de la interfaz.
- EC2/EBS frente a migrar antes de entregar: ejecuta el código actual en una VM; la evolución distribuida es justificable cuando haya carga y requisitos reales de disponibilidad.

## Cómo se utilizó IA durante el desarrollo

**IA generativa de asistencia:** ChatGPT se utilizó durante las conversaciones de trabajo para revisar ZIPs y errores de consola, localizar problemas, proponer una organización del trabajo, elaborar scripts de instalación, sugerir y generar cambios en código de ingesta, validación, persistencia, predicciones, HTML/CSS/JavaScript, pruebas, documentación, explicaciones de Git y diagramas. En la revisión final la asistencia generó directamente modificaciones y esta memoria; no se presentan como íntegramente escritas a mano por los estudiantes. El equipo debe leerlas, probarlas, corregirlas y aprobarlas. Las tareas y commits deben reflejar aportaciones reales.

**IA integrada en la aplicación:** KNN es un algoritmo de aprendizaje supervisado por ejemplos para regresión. Utiliza únicamente datos de SQLite, filtra por tipo de lesión y opcionalmente posición, selecciona 3–5 casos previos por distancia de edad y calcula medias de días y partidos, rangos observados y proporciones históricas. No hay llamadas a ChatGPT ni a otro modelo generativo desde la aplicación, ni generación de lesiones reales. El script de evaluación usa un corte temporal y MAE; su resultado sintético no garantiza validez clínica ni precisión real.

**Verificación humana y técnica:** el grupo debe comprobar las sugerencias de IA, las dependencias, la fuente real, los resultados y la arquitectura. Durante esta revisión se ejecutaron 73 pruebas en el código recibido y 89 en el código modificado; se comprobaron setup, copia y evaluación de la muestra. El frontend se ejecutó en Chromium con TestClient como puente de solicitudes porque el acceso del navegador a localhost estaba bloqueado. Uvicorn y `/health` se verificaron por separado. La licencia, todas las filas reales, el funcionamiento en Windows de esta nueva versión, el historial GitHub y AWS no se verificaron aquí.

## Evidencias que debe completar el equipo antes de entregar

- Enlace y versión de la fuente real, licencia/condiciones de acceso y atribución; no subir un CSV no autorizado.
- Resultado de importación: recuento de filas de origen, válidas, duplicados omitidos, inserciones y SHA-256.
- Resultado real de `pytest`, `evaluate_model.py` y demo visual en los PC del equipo.
- PR/commits y revisiones de quienes realmente implementaron y comprobaron cada parte.
- Si otros integrantes usaron herramientas de IA, anotar qué herramienta, para qué tarea, qué se aceptó/corrigió y cómo se verificó. La asistencia aquí documentada no demuestra usos individuales no comunicados.
- Confirmar con el profesor si requiere despliegue efectivo en AWS y preparar una demo; no afirmar disponibilidad remota hasta comprobarla.
