# Piloto de nexud por invitación

La imagen de producción compila React y sirve la web y FastAPI desde la misma URL HTTPS. El navegador llama a la API usando el dominio de la app. El arranque aplica las migraciones de Alembic y Render comprueba la conexión con PostgreSQL y Redis antes de enviar tráfico al servicio.

## Servicios para el piloto

Para ampliar el piloto, consultá la [arquitectura de seguridad y capacidad](SECURITY_AND_CAPACITY.md) y sus criterios de verificación en preproducción.

| Servicio | Configuración |
| --- | --- |
| [Render Free](https://render.com/docs/free) | Web Service Docker definido en `render.yaml`. Render entrega la URL HTTPS `onrender.com`. El servicio se suspende por inactividad y la primera visita puede tardar alrededor de un minuto. |
| [Neon Free](https://neon.com/pricing) | Proyecto PostgreSQL 17 y base de datos nueva para el piloto. Usá la conexión directa con TLS para que las migraciones corran sobre la misma base que la app. |
| [Upstash Redis Free](https://upstash.com/pricing/redis) | Base Redis con TLS. Usá el URI de Redis que comienza con `rediss://`. |
| [Backblaze B2](https://www.backblaze.com/cloud-storage/pricing) | Bucket privado dedicado al piloto. Creá una clave de aplicación restringida al bucket con permiso para leer, subir y eliminar objetos. Mantené el consumo dentro de la cuota gratuita y configurá los [límites de uso disponibles](https://help.backblaze.com/hc/en-us/articles/217931138-How-to-use-B2-data-caps-alerts). |
| [Mailjet Free](https://documentation.mailjet.com/hc/en-us/articles/19154256993051-Understanding-Mailjet-Free-Plan-Limits) | Correo transaccional real. Usá `in-v3.mailjet.com`, puerto `2525`, STARTTLS y un [remitente validado](https://documentation.mailjet.com/hc/en-us/articles/360042759253-How-to-add-a-sender-address). Comprobá la entrega de verificación y recuperación antes de invitar al interesado. Algunos proveedores pueden filtrar o rechazar correo enviado desde direcciones gratuitas. Si ya tenés un dominio, autenticá el remitente con SPF y DKIM. |

Mantené las cuentas en los planes gratuitos. Usá la URL incluida por Render y guardá todas las credenciales en el panel del servicio. Las fotos viven en el bucket y los datos de la app en PostgreSQL, por lo que sobreviven a los reinicios de Render. Para el piloto usá una base nueva con datos de demostración y guardá copias privadas si necesitás conservar el contenido.

## Configuración del servicio

Creá un Blueprint en Render con este repositorio y la rama que contiene `render.yaml`. El Blueprint deja desactivado el despliegue automático para que puedas elegir cada versión. Completá las variables en el panel de Render.

| Variable | Valor esperado |
| --- | --- |
| `DATABASE_URL` | Cadena PostgreSQL directa de Neon. Cambiá el esquema a `postgresql+psycopg://` y conservá `sslmode=require` y los demás parámetros que proporcione Neon. |
| `REDIS_URL` | Cadena de conexión TLS de Upstash con su contraseña. |
| `SMTP_HOST` | `in-v3.mailjet.com` si usás Mailjet. El Blueprint ya fija el puerto `2525`. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Clave API y clave secreta SMTP en Mailjet. |
| `EMAIL_FROM` | Dirección validada en el proveedor SMTP. Podés incluir el nombre visible `nexud`. |
| `MEDIA_S3_BUCKET`, `MEDIA_S3_REGION`, `MEDIA_S3_ENDPOINT_URL` | Nombre, región y endpoint S3 HTTPS del bucket. El endpoint se configura sin el nombre del bucket al final. |
| `MEDIA_S3_ACCESS_KEY_ID`, `MEDIA_S3_SECRET_ACCESS_KEY` | Clave de aplicación restringida al bucket. En B2 corresponden a `keyID` y `applicationKey`. |
| `ACCOUNT_ADMIN_EMAILS` | Correo del anfitrión. Una cuenta configurada aquí puede registrarse desde la portada, verificar el correo y generar invitaciones desde Seguridad. Si hay varias cuentas de administración, separá los correos con comas. |
| `COMMUNITY_REVIEWER_EMAILS` | Correos autorizados a crear unidades y aprobar solicitudes comunitarias. Para la demostración, incluí el correo del anfitrión. |

El contenedor toma `FRONTEND_BASE_URL` de `RENDER_EXTERNAL_URL` y usa esa URL como origen permitido. Para un dominio propio, actualizá `FRONTEND_BASE_URL` y `CORS_ORIGINS` con la nueva URL HTTPS. Si administrás el contenedor en otro proveedor, configurá `FRONTEND_BASE_URL` directamente y conservá `TRUST_RENDER_EDGE_CLIENT_IP` desactivado. El Blueprint usa el [encabezado de IP que reemplaza el proxy público de Render](https://render.com/articles/host-pocketbase-on-render) para limitar los intentos de autenticación por cliente.

## Configurar el correo real

Creá una cuenta Mailjet Free y validá el remitente que usará nexud. En Render cargá `SMTP_HOST=in-v3.mailjet.com`, la clave API como `SMTP_USERNAME`, la clave secreta como `SMTP_PASSWORD` y el remitente validado como `EMAIL_FROM`. El Blueprint usa el puerto `2525` y la app exige STARTTLS en producción. Probá con el correo del anfitrión antes de invitar a alguien.

## Generar y compartir una invitación

1. Abrí la URL HTTPS de nexud. Creá tu cuenta con el correo configurado en `ACCOUNT_ADMIN_EMAILS`, abrí el enlace de verificación y después iniciá sesión.
2. Entrá en **Seguridad → Invitaciones al piloto → Generar enlace**. Copiá el enlace que aparece y compartilo por privado por el canal que ya usás para hablar con la persona.
3. El invitado abre el enlace desde su dispositivo, completa el formulario con su propio correo y un @usuario único y confirma ese correo desde su buzón. Con la cuenta activa ya puede publicar en **Inicio**. Para acceder al contenido comunitario, solicita la vinculación y el anfitrión la aprueba desde **Comunidad**.

Cada enlace vence a los 7 días y se consume cuando se crea la cuenta pendiente y el proveedor SMTP acepta el correo de verificación. Si el envío falla en ese momento, se puede reintentar con el mismo enlace. Después de crear la cuenta, el formulario de verificación permite reenviar el correo. El enlace completo solo se muestra al generarlo. Podés revocar uno que siga pendiente y generar otro. Para revocar el acceso de una cuenta ya creada, usá la suspensión en administración de cuentas.

## Prueba antes de compartir el enlace

1. Abrí el enlace HTTPS en un navegador móvil o una ventana privada. Confirmá que `/api/v1/health/ready` devuelve HTTP 200 y que cargan la portada y el favicon.
2. Creá una invitación de prueba y usala con un segundo buzón que controles. Abrí el enlace que llega al buzón real, iniciá sesión, completá el perfil y verificá el restablecimiento de contraseña.
3. Probá reutilizar el enlace en una ventana privada con un correo distinto. Verificá también que una dirección común que se registra desde la portada queda fuera del piloto.
4. Con la cuenta del anfitrión, creá la unidad de demostración y aprobá la solicitud de la cuenta de prueba desde Comunidad.
5. Publicá una foto, revisá su visibilidad desde la segunda cuenta con acceso y comprobá que sigue disponible después de reiniciar el servicio. Verificá que el bucket permanezca privado.
