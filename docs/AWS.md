# Propuesta de despliegue en AWS

**Estado: diseño teórico, no infraestructura desplegada ni facturada.**

El documento anterior del equipo planteaba ECS/Fargate y RDS PostgreSQL Multi-AZ. Esa propuesta tiene sentido para una evolución distribuida, pero exige cambiar las conexiones y consultas de SQLite, empaquetar el servicio y probar la migración. Para ejecutar el código actual sin reescribirlo, proponemos un primer despliegue IaaS en EC2 con almacenamiento persistente. El grupo debe confirmar si la demostración de la API exigida por la rúbrica puede hacerse localmente; si exige una URL pública AWS, el despliegue y la comprobación real quedan pendientes.

## 1. Arquitectura objetivo

```mermaid
flowchart TB
    U[Usuario / navegador] -->|HTTPS 443| IGW[Internet Gateway]
    subgraph AWS[Nube AWS - región europea]
      subgraph VPC[VPC - subred pública]
        SG[Security Group: 443 y administración restringida]
        subgraph EC2[Una instancia EC2 Linux]
          P[Nginx: TLS y proxy inverso] -->|HTTP 127.0.0.1:8000| A[Uvicorn / FastAPI + HTML CSS JS + KNN]
          I[Ingesta manual o cron] -->|Transacción| E[(EBS cifrado: SQLite / raw / manifiesto)]
          A <-->|SQL local| E
          E --> B[backup.py: copia consistente]
        end
        SG --> P
      end
      B -->|HTTPS, rol IAM| S3[(S3 privado: copias y originales)]
      A -->|Agente / logs| CW[CloudWatch opcional]
      I --> CW
      IAM[IAM: mínimo privilegio] -.-> EC2
    end
    IGW --> SG
    SRC[CSV autorizado o API externa] --> I
```

En producción solo publicar el dataset real si el grupo ha verificado licencia, base jurídica, atribución y medidas de protección. Mientras no estén verificadas, usar la muestra sintética o limitar el servicio al equipo. HTTPS protege el tránsito, no autoriza la publicación de datos.

## 2. Servicios y configuración propuesta

| Componente | Configuración inicial | Justificación / límite |
|---|---|---|
| EC2 | Linux (p. ej. Ubuntu 24.04), instancia pequeña de 2 vCPU/2 GiB como punto de partida; ajustar tras medir | Mantener Python, SQLite y frontend sin migración; un solo nodo y una AZ |
| EBS | Volumen gp3 cifrado, inicialmente 10–20 GiB; montado en `data/`; conservar al terminar instancia según política | Persistencia de SQLite, archivos raw y copias locales. No es almacenamiento compartido multiescritor |
| VPC | Subred pública con ruta hacia Internet Gateway | Entrada HTTPS y salida a fuentes/paquetes; no se expone el puerto de aplicación |
| Security Group | Entrada 443; 80 solo para validación/redirect TLS; SSH restringido a IP administrativa o Session Manager | No abrir 8000, bases de datos ni SSH a todo Internet |
| Nginx + TLS | Certificado válido para dominio; proxy a `127.0.0.1:8000` | Terminar HTTPS y gestionar acceso. No entregar claves por HTTP |
| IAM | Rol de instancia con acceso limitado a prefijos del bucket; sin claves AWS estáticas en `.env` | Mínimo privilegio para subir y restaurar copias |
| S3 | Bucket privado, bloqueo de acceso público, cifrado, versionado y ciclo de vida | Copias y originales recuperables fuera de la instancia |
| CloudWatch | Agente configurado para enviar logs de servicio y métricas necesarias; retención finita | Observabilidad opcional; no existe solo por crear la instancia |

La clave de administración se genera en `.env` con permisos de archivo restrictivos; para un entorno de mayor alcance se usaría un gestor de secretos y rotación. La elección de región debe atender latencia, normativa, disponibilidad y coste, no solo cercanía. No se presupone que una región concreta o un tipo de instancia esté disponible o sea gratuito.

## 3. Procedimiento reproducible previsto

1. Crear la VPC/subred, tabla de rutas e Internet Gateway en una región seleccionada. Crear el Security Group con reglas anteriores. Asociar un rol IAM restringido al bucket de copias y lanzar EC2 con volumen cifrado. Usar SSH desde una IP autorizada o un canal de administración gestionado.
2. Preparar un usuario de servicio no privilegiado y clonar el repositorio en `/opt/football-injuries` con permisos adecuados. Instalar Git, Python 3, `python3-venv` y Nginx. Configurar el volumen EBS persistente bajo `/opt/football-injuries/data`, verificar el dispositivo y montarlo por UUID de forma persistente. No formatear un volumen que contenga datos; probar el montaje tras reiniciar. Este paso depende de la imagen Linux y del dispositivo asignado.
3. Como usuario de servicio, ejecutar:

```bash
cd /opt/football-injuries
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_local.py --demo
chmod 600 .env
python -m pytest -q
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-access-log
```

Para usar datos reales autorizados, copiar `lesiones_reales.csv` a `data/raw/` en el volumen y ejecutar `python setup_local.py --real`. Comprobar `curl -f http://127.0.0.1:8000/health` en EC2. El volumen no debe desaparecer al recrear la aplicación.

4. Gestionar el proceso con systemd (ejemplo de unidad `/etc/systemd/system/football-injuries.service`; adaptar usuario/rutas):

```ini
[Unit]
Description=Football Injuries API
After=network.target
RequiresMountsFor=/opt/football-injuries/data

[Service]
User=football
WorkingDirectory=/opt/football-injuries
ExecStart=/opt/football-injuries/.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-access-log
Restart=on-failure
UMask=0077

[Install]
WantedBy=multi-user.target
```

Crear previamente el usuario `football`, asegurar que puede leer el código y escribir en `data/`, que `.env` es accesible únicamente por él y que el montaje existe. Habilitar e iniciar con `systemctl daemon-reload` y `systemctl enable --now football-injuries`; comprobar `systemctl status` y `journalctl -u football-injuries`. Los comandos de administración necesitan permisos apropiados.

5. Configurar DNS hacia la IP pública estable (si se necesita URL persistente), obtener un certificado TLS válido mediante el procedimiento de la autoridad certificadora y configurar Nginx. Esquema de servidor **después de obtener el certificado**:

```nginx
server {
    listen 443 ssl;
    server_name dominio-del-equipo.example;
    ssl_certificate /ruta/al/fullchain.pem;
    ssl_certificate_key /ruta/al/privkey.pem;
    access_log off;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

El dominio y las rutas son marcadores que se sustituyen por valores reales. Verificar `nginx -t`, recargar Nginx y comprobar renovación de certificado. Usar redirección HTTP a HTTPS si se abre 80. Restringir acceso según la política de datos; no basta la clave de escritura si la lectura no debe ser pública.

6. Desde otro equipo, comprobar la URL HTTPS, `/health`, `/docs`, filtros y predicciones. Validar que el certificado es válido, que no se puede acceder al puerto 8000 desde Internet y que una escritura sin clave devuelve 401. Verificar que reiniciar el servicio no pierde datos. Registrar resultados y no incluir claves en capturas. No dar por ejecutados estos pasos hasta tener evidencia.

## 4. Ingesta, copias, monitorización y recuperación

La ingesta puede ejecutarse manualmente o mediante un cron/systemd timer en EC2 usando `python setup_local.py --real --refresh` cuando el equipo entregue un CSV actualizado. Para consumir una fuente HTTP real habría que conocer su contrato, permisos y política de actualización. No programar el Gist simulado como si fuera un proveedor real.

El script `python backup.py` usa la API de backup de SQLite y escribe la copia junto a la BD. Configurar el AWS CLI con el rol de instancia (no con credenciales en el repositorio), subir las copias autorizadas y los raw/manifiestos a un bucket privado, por ejemplo `aws s3 cp data/real/backups/ s3://BUCKET-PRIVADO/backups/ --recursive`. Sustituir `BUCKET-PRIVADO`; probar permisos mínimos. Separar prefijos real/demo y no dar permisos de escritura al navegador.

Plan inicial: copia diaria, conservar 7 diarias y una semanal durante 30 días según permisos/retención acordados. El RPO objetivo es hasta 24 h si todas las copias diarias tienen éxito; el RTO debe medirse restaurando a una ruta separada, verificando integridad, recuentos, `/health` y una consulta antes de cambiar el servicio. Las copias en EBS y S3 complementan el backup lógico, no sustituyen una prueba de recuperación. Si la fuente se corrige, conservar raw y estado de ingesta para auditoría; restaurar también las modificaciones administrativas mediante la copia SQLite.

CloudWatch puede recoger CPU, uso de disco (con agente), errores de servicio y alertas; usar retención limitada y logs sin credenciales ni nombres innecesarios. Configurar Budgets y etiquetas de coste, revisar alarmas y desmontar/eliminar recursos de demo que ya no se necesitan siguiendo una copia verificada.

## 5. Escalabilidad, coste y evolución distribuida

El código actual utiliza un único nodo y una única BD SQLite. WAL permite lecturas mientras hay escrituras, pero serializa escritores. Un fallo de instancia puede causar interrupción; un fallo de zona requiere restaurar en otra. No se pretende demostrar elasticidad real con una sola EC2.

Primero medir latencia, concurrencia, CPU, memoria, I/O y tiempos de ingesta. Aumentar recursos de EC2 si el coste lo justifica (escalado vertical). Si el sistema necesita varios nodos, migrar a PostgreSQL gestionado (RDS), adaptar `db.py` y las consultas específicas de SQLite, probar transacciones, convertir datos, construir contenedores y desplegar tareas ECS/Fargate detrás de un ALB. En esa arquitectura, separar subredes de aplicación y BD, usar TLS y roles IAM, RDS Multi-AZ si la disponibilidad requerida lo justifica, S3 como zona raw y EventBridge Scheduler para ejecutar la ingesta. Las réplicas de lectura pueden ir retrasadas; dirigir escrituras y lecturas consistentes a la primaria. No montar un mismo archivo SQLite sobre S3 ni tratarlo como un servidor SQL distribuido.

El coste depende de región, horas de EC2, almacenamiento EBS, snapshots, S3, IPv4 público, transferencia, dominio y logs; no se ofrece un presupuesto no verificado. Estimar con la calculadora de AWS antes de contratar, incluir recursos fijos y revisar si se generan cargos aunque no haya usuarios. El diseño no requiere activar ningún servicio de pago para la evaluación local.

## 6. Temas de clase que se justifican

La elección de IaaS permite explicar responsabilidad compartida: AWS gestiona infraestructura física y el grupo administra SO, aplicación, permisos y datos. El almacenamiento raw representa originales recuperables; SQL sirve consultas operativas; las agregaciones y KNN son procesamiento analítico local. Replicación, particionado, CAP, caché y procesamiento distribuido son opciones de evolución, no prestaciones implementadas. Una caché de estadísticas requeriría invalidación tras escrituras; Spark/MapReduce solo si el lote excediera razonablemente un único nodo. Polling, webhooks, colas y streaming requieren una fuente que los justifique; no se introduce un broker sin necesidad.

Referencias: Fundamentos de infraestructura (Unidad 1); API REST y seguridad (Unidad 2); Adquisición y transmisión de datos (Unidad 3); Almacenamiento y procesamiento distribuido (Unidad 4); EvaluacionProyectoFinal.pdf, pp. 1–4. Para confirmar los pasos y precios actuales, consultar la documentación oficial de EC2, EBS, VPC, IAM, S3 y CloudWatch y la calculadora de precios de AWS antes de ejecutar el diseño.
