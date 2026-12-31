# Panel interno de nexud

## Diagnóstico

Identity ya autentica con sesiones opacas, cookies HttpOnly, expiración, revocación y CSRF. Gestión de cuentas ya revocaba sesiones al suspender y usaba la cola persistente de medios al borrar. Community ya almacenaba vinculaciones provisionales. Moderation guardaba reportes de publicaciones y comentarios y Social controlaba el ocultamiento. Existían listas operativas de correos y asignaciones de moderación sobre contenido. Esas listas impartían permisos distintos y el producto carecía de un panel común, una matriz de capacidades y un historial administrativo consolidado.

Los principales riesgos eran conceder acceso a partir de una vinculación, mostrar correos y datos de menores a personal sin autorización, abrir modos de acceso al contenido privado y permitir mutaciones sensibles desde una sesión desatendida.

## Acceso y roles

Ingresá con la sesión habitual y abrí **Seguridad → Abrir panel interno**. La ruta también se puede abrir con `/#interno`. Para habilitar mutaciones, confirmá tu contraseña desde el menú **Cuenta**. La autorización dura 15 minutos. «Volver a nexud» y abrir una publicación desde el buscador cancelan esa autorización antes de navegar. Cerrar la sesión de nexud revoca la misma sesión de Identity. El panel conserva la autorización de lectura según el rol vigente.

La configuración existente `ACCOUNT_ADMIN_EMAILS` inicia la superadministración para cuentas activas con correo confirmado. Para incorporar personal, buscá su cuenta en Usuarios, copiá el ID y asigná un rol desde Roles y permisos. Solo la superadministración modifica las asignaciones. Para rotar un superadministrador, coordiná el cambio de configuración del servicio y comprobá que la cuenta de reemplazo tenga acceso antes de retirar la anterior.

| Rol | Capacidades |
| --- | --- |
| Superadministración | Capacidades del panel, administración de roles, auditoría global, estado técnico, invitaciones y eliminación de cuentas |
| Administración | Estadísticas, datos básicos y correo de cuentas, gestión de cuentas, verificaciones, reportes ordinarios y sensibles y directorio de sectores |
| Moderación | Reportes ordinarios, datos básicos de cuentas, advertencias, restricciones de publicación y suspensiones de hasta siete días |
| Soporte | Consulta y búsqueda de datos básicos de cuentas |
| Verificación | Cola, fichas y decisiones de vinculación comunitaria provisional |
| Edición de contenido | Directorio de sectores y programación de la escritura del día a partir del catálogo existente |
| Análisis | Indicadores agregados y series temporales |

Los permisos se definen en código y el panel gestiona qué rol tiene cada cuenta. Las asignaciones son de plataforma. Para incorporar ámbitos en el futuro, se necesitará una migración que relacione asignaciones con unidades, una decisión sobre herencia y una comprobación de alcance por recurso antes de listar, buscar, mostrar medios o ejecutar acciones. Las asignaciones anteriores de moderación y revisión comunitaria siguen operando en sus flujos preexistentes.

## Funciones

- **Resumen.** Cuentas registradas y habilitadas, altas, vinculaciones abiertas, publicaciones, sectores activos y reportes visibles. Gráficos de registros, publicaciones y reportes recibidos o cerrados, con períodos de 7, 30 y 90 días o un intervalo de hasta 366 días. La gráfica de actividad usa la última marca de sesión por cuenta en UTC. Las cuentas autorizadas para gestionar usuarios ven actividad reciente con etiquetas y fechas.
- **Usuarios.** Busca por nombre, @usuario, ID y correo según el permiso. Filtra por estado, confirmación del correo y rango de registro. La ficha puede mostrar sanciones, reportes y acciones según el rol. Una suspensión temporal invalida sesiones y tokens de recuperación. Cuando vence, el próximo inicio de sesión válido restablece la cuenta. Una restricción impide crear y editar publicaciones, agregar imágenes y publicar comentarios. Las advertencias aparecen en Notificaciones del destinatario. Las eliminaciones confirmadas siguen el mecanismo existente, con historial en auditoría.
- **Verificaciones.** La cola admite pendiente, en revisión, información adicional, aprobada, rechazada y revocada. Los verificadores pueden registrar una observación, pedir una aclaración, aprobar o rechazar. El solicitante responde desde Mis vinculaciones. La aprobación conserva el significado provisional. El formulario recibe texto breve y desaconseja enviar documentos o números de miembro.
- **Moderación.** Reportes de publicaciones, comentarios, imágenes, perfiles y sectores. Permite revisar, esperar información, tomar o asignar casos, escalar, ocultar contenido y desestimar. Ocultar una imagen reportada oculta la publicación que la contiene. Los casos de riesgo para menores reciben prioridad sensible al crearse y se reservan para administración autorizada. Si ya existe un caso cerrado de la misma cuenta y para el mismo recurso, el nuevo aviso abre un caso independiente y conserva la resolución anterior. Abrir su contenido o imágenes requiere una confirmación reciente. Una denuncia sobre una cuenta enlaza a su ficha para que una persona decida qué medida aplicar. Los sectores se pueden reportar y el operador puede escalar o cerrar el caso.
- **Búsqueda.** Resultados por categoría para cuentas, verificaciones, reportes, sectores y publicaciones de Inicio visibles para miembros. Los fragmentos de publicaciones respetan la misma visibilidad y los mismos bloqueos que Inicio. Los permisos se vuelven a aplicar al abrir el resultado. Las búsquedas que pueden contener correos usan POST con CSRF y cuerpo JSON.
- **Avisos internos.** Cuenta pendientes de vinculación, respuestas recibidas, reportes prioritarios y casos asignados visibles. Los avisos se calculan a partir de registros vigentes. La bandeja social sigue siendo la vía de las advertencias a un usuario.
- **Operación.** El estado de PostgreSQL y Redis se comprueba al solicitar la página. El régimen de registro refleja la configuración real. Con el piloto por invitación habilitado, la superadministración puede emitir o revocar invitaciones.
- **Contenido público.** Los editores autorizados pueden programar la escritura del día usando una referencia existente, con fecha de Buenos Aires y motivo auditado.

## Arquitectura, datos y API

El módulo `apps/api/app/admin` contiene capacidades, consultas, acciones y auditoría. `apps/api/app/api/admin.py` adapta los contratos HTTP y valida autenticación, autorización y CSRF. `apps/web/src/features/admin` contiene navegación, vistas y cliente HTTP, con el mismo cliente de sesiones que nexud.

La migración `0036_admin_panel` agrega `admin_assignments` y `admin_audit_events`. Extiende las tablas de cuentas, sesiones, vinculaciones y reportes para atribuir sanciones y decisiones sin duplicar las entidades. El estado de avisos se calcula en consulta. La reversión exige preservar los registros administrativos y los tipos nuevos de reporte.

| Ruta bajo `/api/v1/admin` | Función |
| --- | --- |
| `GET /access` | Rol y capacidades de la sesión |
| `POST /session`, `DELETE /session` | Confirmar o cancelar autorización reciente |
| `GET /overview`, `GET /operations`, `GET /alerts` | Métricas, salud y avisos |
| `POST /accounts/search`, `GET /accounts/{id}`, `POST /accounts/{id}/actions` | Listar, consultar y aplicar medidas |
| `GET /verifications`, `GET /verifications/{id}`, `POST /verifications/{id}/actions` | Cola y decisiones de vinculación |
| `GET /reports`, `GET /reports/{id}`, `GET /reports/{id}/media/{media_id}`, `POST /reports/{id}/actions` | Cola, evidencia autorizada y decisiones |
| `GET /roles`, `PUT /roles/{id}`, `GET /audit` | Matriz de capacidades, asignaciones y auditoría |
| `POST /search`, `GET /catalog` | Búsqueda y directorio |
| `GET /daily`, `PUT /daily/{day}` | Programación de contenido espiritual público |

La API social añade el reporte de perfiles desde fuentes ya autorizadas, los destinos imagen y sector, la respuesta del solicitante en Community y las advertencias del titular en Notifications. [Contratos de API](../architecture/API_CONTRACTS.md)

## Seguridad y auditoría

Los endpoints verifican capacidades en backend. Las mutaciones del panel validan origen, CSRF y confirmación reciente por contraseña. La matriz se consulta de nuevo al operar y los cambios de asignación invalidan la confirmación anterior. Un moderador tiene límites adicionales sobre las sanciones. La superadministración y las cuentas con asignaciones vigentes están protegidas frente a medidas disciplinarias desde el panel. Los límites de búsqueda, mutación y confirmación usan los contadores persistentes de Identity. Las respuestas se sirven con `no-store` y `Vary: Cookie`.

Los eventos guardan responsable, evento, objeto, resultado, fecha y motivo mínimo. Se insertan en la transacción del cambio, y existe una consulta de auditoría sin rutas de edición ni borrado. Las rutas antiguas de revisión y de administración de cuentas también registran las nuevas operaciones. Los intentos de contraseña incorrecta quedan registrados sin la contraseña. No se conceden capacidades sobre mensajes, sesiones privadas, diarios, notas, bibliotecas o colecciones privadas. Los medios de un reporte se descargan de forma autenticada y se comprueba su pertenencia al destino.

## Límites y decisiones de producto

- Toda verificación operativa sigue siendo provisional. El método y la evidencia autorizada para acreditar membresía institucional requieren una decisión de producto y privacidad.
- Identity aún carece de MFA. La integración propuesta emplea WebAuthn con verificación de usuario, inscripción y recuperación auditadas y revalidación para superadministración. El segundo factor debe vincularse a la sesión actual de Identity.
- El historial de auditoría se conserva en base de datos. Antes de definir purgas de producción, hay que aprobar plazos por categoría y jurisdicción, excepciones para investigación y eliminación de respuestas de membresía. Las respuestas breves se limpian al resolver la solicitud. Evitá datos sensibles en los motivos y preservá trazabilidad con IDs internos.
- Los incidentes de infraestructura, el progreso de tareas programadas y el estado de integraciones externas carecen de una fuente confiable en el repositorio. Incorporar telemetría requiere definir fuentes y responsables. El flujo actual de eliminación de cuenta es inmediato con contraseña y deja un evento, por lo que el panel carece de una cola de solicitudes de eliminación.
- El panel permite ocultamiento reversible en datos y sanciones humanas. La retirada permanente de contenido y una acción de desactivación de sectores requieren definir restauración y efecto sobre las publicaciones y eventos del sector. Los operadores pueden escalar ese caso mientras se define la política.

## Desarrollo y verificación

Aplicá `alembic upgrade head`, configurá un correo de prueba autorizado en `ACCOUNT_ADMIN_EMAILS`, creá esa cuenta y verificá su correo. Luego abrí el panel desde Seguridad. Usá cuentas de prueba distintas para revisar accesos según el rol.

Las pruebas de API cubren autorización y revocación, CSRF, confirmación reciente, aislamiento de datos, sanciones, verificación, reportes sensibles y publicación programada. El pipeline aplica migraciones en PostgreSQL, ejecuta pruebas, compila el frontend y comprueba los contenedores.
