# Infraestructura y arquitectura en AWS

Propuesta de despliegue de la Football Injuries API en AWS. El documento parte
del código que hay en este repositorio, no de una arquitectura genérica: cada
servicio responde a una limitación concreta descrita en el README o visible en
`app.py`, `db.py` e `ingest.py`.

Región principal: `eu-west-1` (Irlanda). Los registros incluyen nombre, edad,
posición y club de jugadores reales, que son datos personales, de modo que la
residencia del dato debe quedar dentro de la UE. `eu-south-2` (Zaragoza) es la
alternativa si se exige territorio español.

## 1. Punto de partida

| Pieza actual | Dónde está | Limitación que impide desplegarla tal cual |
| --- | --- | --- |
| API FastAPI servida por Uvicorn | `app.py` | Proceso único en una máquina. Sin reinicio automático ni balanceo |
| SQLite en disco local | `db.py` | Fichero local. Dos instancias en máquinas distintas no lo comparten |
| Ingesta manual | `ingest.py` | Se ejecuta a mano. No hay planificación ni reintentos gestionados |
| Clave de administración en `.env` | `app.py` | El secreto vive en el disco de la máquina y se gestiona a mano |
| Copia cruda y manifiesto en `data/raw/` | `ingest.py` | Almacenamiento efímero. Se pierde con la instancia |
| Logs por `stdout` | middleware de `app.py` | Sin retención ni consulta centralizada |

La arquitectura siguiente resuelve estos seis puntos y nada más. No se añade
ningún servicio que el proyecto no necesite.

## 2. Diagrama de arquitectura

```mermaid
flowchart TB
    user([Cliente HTTP])
    admin([Administrador])

    subgraph edge [Entrada]
        r53[Route 53<br/>zona DNS]
        acm[ACM<br/>certificado TLS]
        alb[Application Load Balancer<br/>HTTPS 443, subredes públicas]
    end

    subgraph vpc [VPC 10.0.0.0/16, dos zonas de disponibilidad]
        subgraph private [Subredes privadas]
            ecs1[ECS Fargate<br/>tarea API, AZ-a]
            ecs2[ECS Fargate<br/>tarea API, AZ-b]
            ingest[ECS Fargate<br/>tarea de ingesta]
        end
        subgraph data [Subredes privadas de datos]
            rds[(RDS PostgreSQL<br/>Multi-AZ)]
        end
    end

    subgraph managed [Servicios gestionados]
        s3[(S3<br/>zona raw versionada)]
        sm[Secrets Manager<br/>ADMIN_API_KEY y credencial RDS]
        ecr[ECR<br/>imagen del contenedor]
        cw[CloudWatch<br/>logs, métricas y alarmas]
        eb[EventBridge Scheduler<br/>ingesta diaria]
    end

    src([Fuente externa<br/>JSON de lesiones])

    user --> r53 --> alb
    admin --> r53
    acm -.certificado.-> alb
    alb --> ecs1
    alb --> ecs2
    ecs1 --> rds
    ecs2 --> rds
    ecs1 -.lee secreto.-> sm
    ecs2 -.lee secreto.-> sm
    eb --> ingest
    src --> ingest
    ingest --> s3
    ingest --> rds
    ecr -.imagen.-> ecs1
    ecr -.imagen.-> ecs2
    ecr -.imagen.-> ingest
    ecs1 --> cw
    ecs2 --> cw
    ingest --> cw
```

Tres decisiones se leen directamente en el diagrama:

1. Nada que guarde estado vive dentro del contenedor. Las tareas de ECS son
   reemplazables.
2. La base de datos y las tareas están en subredes privadas. Solo el
   balanceador tiene interfaz pública.
3. La ingesta es un proceso aparte de la API, con su propio ciclo de vida. Un
   fallo de ingesta no deja la API caída, y una ingesta larga no consume el
   tiempo de respuesta de ningún cliente.

## 3. Servicios y justificación

### 3.1 Resumen

| Capa | Servicio | Qué sustituye | Alternativa descartada |
| --- | --- | --- | --- |
| DNS y TLS | Route 53 y ACM | `localhost:8000` | Certificado manual en la instancia |
| Entrada | Application Load Balancer | Uvicorn expuesto directo | Exponer la tarea con IP pública |
| Cómputo | ECS sobre Fargate | `uvicorn app:app` | EC2 autogestionado, Lambda |
| Datos | RDS PostgreSQL Multi-AZ | SQLite en `data/injuries.db` | DynamoDB, EFS compartido |
| Zona raw | S3 con versionado | `data/raw/` y `manifest.json` | Guardar el crudo en la base de datos |
| Secretos | Secrets Manager | Fichero `.env` | Variable de entorno en la definición de tarea |
| Imagen | ECR | Instalación con `pip` en la máquina | Docker Hub público |
| Planificación | EventBridge Scheduler | Ejecutar `ingest.py` a mano | `cron` dentro del contenedor de la API |
| Observabilidad | CloudWatch | Logs por `stdout` | Sin logs persistidos |

### 3.2 Cómputo: ECS sobre Fargate

**Decisión.** Un servicio de ECS en Fargate con dos tareas, una por zona de
disponibilidad, detrás del balanceador.

**Motivo.** La aplicación ya es un proceso sin estado una vez que la base de
datos sale del disco local. Fargate ejecuta el contenedor sin que el equipo
administre instancias, parches ni escalado de nodos. El balanceador comprueba
`GET /health`, que el proyecto ya expone en `app.py`, y retira de rotación la
tarea que no responde.

**Coste aceptado.** Fargate cuesta más por hora de cómputo que una instancia
EC2 equivalente reservada, y el arranque de una tarea nueva tarda alrededor de
un minuto, de modo que no absorbe un pico instantáneo.

**Alternativas descartadas.**

- **EC2 autogestionado.** Más barato con carga constante, pero devuelve al
  equipo el parcheo del sistema, la rotación de instancias y la recuperación
  tras un fallo. El README ya documenta que el proyecto se ejecuta como un
  proceso que muere con la sesión, que es exactamente el problema que no
  conviene arrastrar.
- **Lambda con adaptador ASGI.** Encaja con un tráfico muy irregular, pero
  añade arranque en frío en la primera petición y obliga a resolver el acceso a
  RDS con un proxy de conexiones. Para una API consultada de forma continua no
  compensa.

### 3.3 Datos: RDS PostgreSQL Multi-AZ

**Decisión.** Sustituir SQLite por PostgreSQL gestionado, `db.t4g.micro` con
20 GB de `gp3`, Multi-AZ y copias automáticas de siete días.

**Motivo.** Es la limitación que el propio README señala como bloqueante: una
base de datos en fichero local no la comparten dos instancias en máquinas
distintas. Además, las consultas del proyecto son relacionales, con filtros
combinados y agregaciones por jugador, club y temporada, que es justo lo que
resuelve un motor SQL. El esquema de `db.py` migra casi literal, con
`SERIAL`/`IDENTITY` en lugar de `AUTOINCREMENT` y los mismos seis índices sobre
los campos filtrables.

**Coste aceptado.** Multi-AZ duplica el precio de la instancia y añade latencia
a cada escritura, porque la confirmación espera a la réplica síncrona. Se acepta
porque permite que una zona caída no deje la API sin base de datos.

**Alternativas descartadas.**

- **DynamoDB.** Obligaría a rediseñar el acceso en torno a una clave de
  partición y a mantener índices secundarios para cada filtro. Los endpoints de
  estadísticas agregan sobre toda la tabla, que es el patrón que peor encaja.
- **SQLite sobre EFS.** Comparte el fichero, pero SQLite admite un solo
  escritor y el bloqueo sobre un sistema de ficheros en red es frágil. Conserva
  todos los inconvenientes y añade uno nuevo.

**Trabajo que implica.** `db.py` concentra todo el SQL en un módulo, así que el
cambio de motor queda contenido ahí. Hay que sustituir los marcadores `?` por
los de `psycopg`, añadir un grupo de conexiones y repetir la suite de
`test_app.py` contra el motor nuevo.

### 3.4 Zona raw: S3

**Decisión.** Publicar en un bucket privado, con versionado activado, la copia
cruda que `save_raw()` guarda hoy en `data/raw/<sha256>.json` junto con el
`manifest.json` que escribe `save_manifest()`. Prefijo por fecha de ingesta.

**Motivo.** El proyecto ya guarda el fichero original con su suma SHA-256 y un
manifiesto con origen, fecha, número de registros y fichero crudo asociado. Esa
información es la que permite reprocesar y auditar, y pierde todo su valor si
vive en el disco de un contenedor que se destruye. El bucket cumple la función
de zona raw inmutable: la ingesta solo añade objetos, nunca los sobrescribe.

**Coste aceptado.** Céntimos al mes, y una regla de ciclo de vida que mueva a
`Glacier Instant Retrieval` lo que supere los 90 días si el histórico crece.

### 3.5 Secretos: Secrets Manager

**Decisión.** `ADMIN_API_KEY` y la credencial de RDS en Secrets Manager. La
definición de tarea de ECS las inyecta por referencia, no por valor.

**Motivo.** Hoy la clave vive en un `.env` en el disco. Con Secrets Manager el
valor no aparece en el repositorio, ni en la definición de tarea, ni en las
variables que muestra la consola, y la credencial de RDS admite rotación
automática. El rol de la tarea concede permiso de lectura solo sobre esos dos
secretos.

**Comprobación que ya existe.** `app.py` aborta el arranque si `ADMIN_API_KEY`
no está configurada, de modo que un fallo de inyección se detecta en el
despliegue y no en la primera escritura.

### 3.6 Ingesta planificada: EventBridge Scheduler

**Decisión.** Una regla diaria que lanza una tarea de ECS con el mismo
contenedor y el comando `python ingest.py`.

**Motivo.** La ingesta es un trabajo por lotes, no parte del ciclo de petición
y respuesta. Separarla permite tres cosas: que su fallo no afecte a la
disponibilidad de la API, que los reintentos los gestione el planificador, y
que el perfil de permisos sea distinto, porque la ingesta necesita escribir en
S3 y en la tabla, mientras que la API solo necesita la tabla.

**Lo que ya está resuelto en el código.** `fetch_all()` reintenta hasta tres
veces con espera creciente y solo ante errores transitorios, `429` y `503`, y
propaga el resto sin repetir. `validate()` rechaza el lote entero si hay un
registro inválido o duplicado, y `replace_all()` publica dentro de una
transacción, de modo que un fallo a mitad deja intacto el contenido anterior.
La arquitectura no necesita añadir nada a eso.

**Lo que falta.** Una alarma sobre la salida de la tarea. Una ingesta que
falla en silencio deja datos viejos sirviéndose como si fueran actuales.

### 3.7 Observabilidad: CloudWatch

**Decisión.** Grupo de logs por servicio con 30 días de retención, métricas del
balanceador y de RDS, y cuatro alarmas.

| Alarma | Condición | Qué indica |
| --- | --- | --- |
| Errores de servidor | `HTTPCode_Target_5XX` por encima de 1 % en 5 minutos | Fallo en la aplicación |
| Latencia | `TargetResponseTime` p95 por encima de 1 s | Consultas sin índice o saturación |
| Tareas sanas | `HealthyHostCount` menor que 2 | Una zona sin servicio |
| Ingesta | La tarea diaria termina con código distinto de 0 | Datos sin actualizar |

El middleware de `app.py` ya registra método, ruta, código y duración de cada
petición, y eleva a `WARNING` lo que devuelve 400 o más. Ese formato alimenta
las alarmas sin tocar el código.

## 4. Recorrido de una petición

**Lectura pública.** Cliente, Route 53, balanceador con terminación TLS,
tarea de ECS en una subred privada, consulta a RDS, respuesta. La paginación
de `GET /injuries` limita cada respuesta a 100 registros como máximo, de modo
que ninguna consulta puede devolver la tabla entera.

**Escritura de administración.** Igual hasta la tarea, que valida la cabecera
`X-API-Key` contra el secreto leído de Secrets Manager con comparación en
tiempo constante, como ya hace `verify_admin_api_key()`. Sin clave responde
401 y la operación no llega a la base de datos.

**Ingesta diaria.** EventBridge lanza la tarea, que descarga el JSON de la
fuente, lo valida completo, escribe el crudo y el manifiesto en S3 y reemplaza
la tabla en una transacción. Si cualquier paso falla, la tabla conserva el
contenido anterior y la alarma avisa.

## 5. Seguridad

**Red.** Tres niveles de subred. Pública solo para el balanceador. Privada para
las tareas. Privada aislada para RDS. Los grupos de seguridad se referencian
entre ellos en lugar de abrir rangos de direcciones: el de las tareas admite el
puerto 8000 solo desde el grupo del balanceador, y el de RDS admite el 5432
solo desde el grupo de las tareas. La base de datos no tiene acceso público.

**Identidad.** Un rol por componente, con el permiso mínimo:

| Rol | Permisos |
| --- | --- |
| Rol de ejecución de ECS | Descargar la imagen de ECR y escribir en CloudWatch Logs |
| Rol de la tarea de API | Leer los dos secretos. Nada sobre S3 |
| Rol de la tarea de ingesta | `s3:PutObject` solo sobre el prefijo raw del bucket. Leer el secreto de RDS |

La API no puede escribir en la zona raw y la ingesta no puede leer la clave de
administración. Separar los roles es lo que impide que un fallo en un
componente alcance a los demás.

**Cifrado.** TLS entre el cliente y el balanceador y entre el balanceador y la
tarea. Cifrado en reposo en RDS con KMS, en S3 y en los grupos de logs.

**Datos personales.** El dataset contiene nombres de jugadores. En consecuencia
la región es europea, los accesos quedan registrados, la retención de logs es
finita y el bucket raw está cerrado a todo acceso público.

**Lo que no cubre esta arquitectura.** La autenticación sigue siendo una sola
clave sin usuarios, roles ni caducidad, tal como documenta el README. La nube
no arregla eso: hace falta cambiar el modelo de autenticación en la aplicación,
con tokens de vida corta y permisos por usuario.

## 6. Escalabilidad

**Lectura.** Autoescalado del servicio de ECS entre 2 y 6 tareas con un objetivo
del 60 % de uso de CPU. Es el eje que crece, porque todos los endpoints salvo
cuatro son de lectura.

**Escritura.** La escritura va a una sola instancia primaria de RDS. No es un
problema con este volumen, porque las escrituras son altas manuales y una
ingesta diaria.

**Si el tráfico de lectura creciera.** Añadir réplicas de lectura y dirigir a
ellas las consultas de estadísticas. Hay que contar entonces con el retraso de
replicación: un registro creado por `POST` puede tardar en verse si la lectura
siguiente cae en una réplica. Para la consulta inmediatamente posterior a una
escritura conviene mantener la primaria.

**Caché.** Las estadísticas de `/stats` y `/stats/injuries/top` recorren toda la
tabla y cambian poco. Son las candidatas a caché, con un TTL de unos minutos.
No se cachea nada que dependa de la clave de administración.

**Cuello de botella real.** Ninguno de los dos anteriores, sino que la ingesta
reemplaza la tabla completa en cada ejecución. Con un dataset grande esa
transacción se vuelve larga y bloquea escrituras. La solución es pasar a
actualización incremental por clave de negocio en lugar de borrar e insertar.

## 7. Costes

Estimación mensual en `eu-west-1`, precios bajo demanda y tráfico bajo. Son
cifras de referencia para comparar opciones, no un presupuesto: conviene
recalcularlas con la calculadora de AWS antes de contratar nada.

| Servicio | Configuración | Estimación |
| --- | --- | --- |
| ECS Fargate | 2 tareas de 0,5 vCPU y 1 GB, continuas | 36 USD |
| RDS PostgreSQL | `db.t4g.micro` Multi-AZ, 20 GB `gp3` | 26 USD |
| Application Load Balancer | 1 balanceador, carga baja | 20 USD |
| NAT Gateway | 1 pasarela, tráfico bajo | 35 USD |
| CloudWatch | Logs, métricas y 4 alarmas | 5 USD |
| S3 | Menos de 1 GB con versionado | 1 USD |
| Secrets Manager | 2 secretos | 1 USD |
| ECR y Route 53 | Imagen pequeña, una zona | 1 USD |
| **Total** | | **125 USD** |

**Dónde está el dinero.** Las tres partidas fijas, balanceador, NAT y Multi-AZ,
suman más que el cómputo. Son el precio de la alta disponibilidad, no del
tráfico, y se pagan aunque la API no reciba ni una petición.

**Variante económica, en torno a 45 USD.** Una sola tarea, RDS en una sola zona
de disponibilidad y los puntos de enlace de VPC para S3, ECR, Secrets Manager y
CloudWatch Logs en lugar de la pasarela NAT. La pasarela desaparece de la
factura y el tráfico hacia esos servicios no sale a internet, lo que además
mejora la postura de seguridad. Se pierde la tolerancia a la caída de una zona.

**Variante mínima, en torno a 25 USD.** App Runner con una base de datos
`db.t4g.micro` en una zona. No hay VPC que administrar ni balanceador que
pagar. Es la opción sensata para una entrega académica o una demostración, y
deja de serlo en cuanto haya usuarios reales.

**Control del gasto.** Presupuesto de AWS Budgets con aviso al 80 %, etiquetas
`project` y `env` en todos los recursos para repartir el coste, y apagado del
entorno de pruebas fuera de horario.

## 8. Recuperación

| Medida | Valor |
| --- | --- |
| RPO de la base de datos | 5 minutos, por recuperación a un punto en el tiempo de RDS |
| RTO ante caída de zona | Automático con Multi-AZ, del orden de minutos |
| RTO ante pérdida total de la base | Horas: restaurar la copia o reconstruir desde la zona raw de S3 |
| Retención de copias | 7 días automáticas, más una copia mensual conservada un año |

La zona raw hace de segunda red de seguridad: aunque se pierdan las copias de
RDS, el crudo original y su manifiesto permiten volver a ejecutar la ingesta y
reconstruir la tabla.

Una copia sin prueba de restauración no es una capacidad, sino una suposición.
La restauración debe ensayarse en un entorno aparte y medirse el tiempo real,
porque el RTO de la tabla anterior solo vale cuando alguien lo ha cronometrado.

## 9. Trabajo pendiente

1. Migrar `db.py` de SQLite a PostgreSQL y repetir la suite de pruebas contra
   el motor nuevo.
2. Añadir un `Dockerfile` y una canalización que construya la imagen, ejecute
   `pytest` y publique en ECR.
3. Describir la infraestructura como código, con Terraform o CDK, en lugar de
   crearla a mano en la consola.
4. Sustituir la fuente simulada de `ingest.py` por una fuente real.
5. Cambiar la ingesta de reemplazo total a actualización incremental.
6. Sustituir la clave única de administración por un modelo con usuarios y
   permisos.
