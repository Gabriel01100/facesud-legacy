# Desarrollo local

## Requisitos
- Docker Engine o Docker Desktop con Docker Compose v2.
- Git.
- Navegador web moderno.

No es necesario instalar Python, Node.js, PostgreSQL ni Redis en el host para levantar el entorno Compose.

## Inicio
Desde la raíz del repositorio:

```bash
cp .env.example .env
docker compose up --build
```

En Windows PowerShell:
```powershell
Copy-Item .env.example .env
docker compose up --build
```

## Servicios
| Servicio | URL / acceso | Función |
|---|---|---|
| Web | http://localhost:5173 | Interfaz React/Vite |
| API | http://localhost:8000 | API FastAPI |
| OpenAPI | http://localhost:8000/docs | Documentación interactiva |
| PostgreSQL | Red interna `db:5432` | Persistencia |
| Redis | Red interna `redis:6379` | Infraestructura y comprobación de disponibilidad |
| Imágenes | Volumen Docker `media_data` | Archivos WebP privados de publicaciones |

PostgreSQL y Redis no publican puertos en el host. Las imágenes locales se guardan en `media_data`; `docker compose down` conserva el volumen y `docker compose down -v` también lo elimina.

## Comprobaciones
```bash
curl http://localhost:8000/api/v1/health
curl http://localhost:8000/api/v1/health/ready
docker compose ps
```

La migración inicial se ejecuta al iniciar el contenedor API mediante `alembic upgrade head`.

## Detener
```bash
docker compose down
```

Para eliminar también los datos persistidos de desarrollo:
```bash
docker compose down -v
```
El segundo comando es destructivo para los volúmenes locales.

## Administración inicial de Community

Para habilitar revisión comunitaria en desarrollo, agregá en el archivo `.env` el correo de una cuenta que ya hayas registrado y verificado:

```dotenv
COMMUNITY_REVIEWER_EMAILS=responsable@tu-correo.com
```

Reiniciá el servicio API. Esa cuenta podrá crear unidades y aprobar o rechazar solicitudes de otras cuentas. Al crear una unidad, el revisor queda vinculado provisionalmente a ella y conserva sus otras vinculaciones. La creación y la revisión están en Comunidad → Administración. La creación de unidades previas a este cambio no genera vinculaciones retroactivas. Dejá la variable vacía si todavía no designaste responsables. No uses una dirección compartida ni un correo que no controles.

## Imágenes privadas

El entorno local usa `MEDIA_STORAGE_BACKEND=local`; no hace falta configurar credenciales. Los archivos de publicaciones y fotografías de perfil se escriben en el volumen Docker `media_data`, no dentro del repositorio ni en `apps/web/public`. Las fotografías de perfil solo se entregan al titular mediante la API autenticada.

Los videos de publicaciones se guardan en el mismo almacenamiento privado. Los contenedores incluyen FFmpeg y ffprobe. Para desarrollar o ejecutar las pruebas de video fuera de Docker, instalá ambos binarios y verificá que estén en el `PATH`.

En producción se requiere un bucket S3-compatible privado con `MEDIA_STORAGE_BACKEND=s3`, `MEDIA_S3_BUCKET`, `MEDIA_S3_REGION`, `MEDIA_S3_ACCESS_KEY_ID` y `MEDIA_S3_SECRET_ACCESS_KEY`. `MEDIA_S3_ENDPOINT_URL` es opcional y, si se usa en producción, debe ser HTTPS. El bucket debe bloquear acceso público y las credenciales deben inyectarse desde un gestor de secretos.

Límites iniciales: 5 MiB por archivo, 20 megapíxeles y cuatro imágenes por publicación. Solo JPEG, PNG y WebP estáticos; el servidor recodifica a WebP y elimina metadatos EXIF.

## Variables de entorno
Copiar `.env.example` a `.env` y ajustar los valores para desarrollo. Los valores de ejemplo son exclusivamente locales y deben rechazarse en producción. No subir `.env` al repositorio.

## Desarrollo sin Compose
Backend: desde `apps/api`, crear un entorno virtual e instalar `pip install -e ".[dev]"`; configurar `DATABASE_URL`, `REDIS_URL` y `CORS_ORIGINS`; ejecutar `alembic upgrade head`, `uvicorn app.main:app --reload` y `pytest`.

Frontend: desde `apps/web`, ejecutar `npm install`, configurar `VITE_API_BASE_URL` y ejecutar `npm run dev` o `npm run build`.

## Moderación de contenido en el piloto

Configurá `MODERATION_UNIT_ACCOUNTS` en `.env` como un objeto JSON. Cada clave es el UUID de una unidad y su valor es la lista de UUID de cuentas autorizadas. Por ejemplo, con identificadores ficticios:

```dotenv
MODERATION_UNIT_ACCOUNTS={"00000000-0000-0000-0000-000000000001":["00000000-0000-0000-0000-000000000002"]}
```

Podés obtener el UUID de unidad desde `GET /api/v1/community/units` y el UUID de la cuenta de moderación desde su propia sesión con `GET /api/v1/auth/me`. La cuenta debe tener una vinculación aprobada a esa unidad activa. Recreá el servicio con `docker compose up -d api` para aplicar los cambios de configuración. Con `{}` la revisión queda deshabilitada para todas las cuentas. Para retirar una autorización, eliminá la asignación y volvé a recrear el servicio.

### Administración de cuentas y borrado de medios

Configurá `ACCOUNT_ADMIN_EMAILS` con los correos verificados de las cuentas que administran usuarios, separados por comas. Docker Compose transmite el valor al servicio API. `COMMUNITY_REVIEWER_EMAILS` administra la revisión y la edición de comunidades por separado. Aplicá `alembic upgrade head` para instalar `0026_community_accounts`.

Al eliminar una cuenta se encolan las claves de sus imágenes privadas y se intenta purgar un lote después de confirmar el borrado de base de datos. Reintentá lotes pendientes desde el mismo despliegue con `docker compose exec api python -m app.media.account_cleanup`. Cada ejecución procesa hasta 100 objetos y conserva las claves si el almacenamiento falla. Vaciá la cola antes de revertir `0026_community_accounts`. La reversión mantiene deshabilitadas las cuentas suspendidas, y las publicaciones y eventos sectoriales pasan a Comunidad general de su propia unidad.

### Panel interno de nexud

Usá una cuenta local verificada cuyo correo figure en `ACCOUNT_ADMIN_EMAILS`. Desde Seguridad, abrí el panel y confirmá la contraseña para aplicar cambios. Asigná otros roles a cuentas existentes desde Roles y permisos. Ver [roles y operación](../product/ADMIN_PANEL.md#acceso-y-roles).
