# Línea base de seguridad y privacidad

La afiliación religiosa y los datos que revelen pertenencia a una comunidad religiosa requieren protección reforzada. Minimizar recolección, finalidad, acceso y retención.

## Datos
No almacenar número de miembro, documentos ni pruebas documentales en el MVP. No exponer datos internos en perfiles, logs, analítica ni notificaciones.

## Autenticación y autorización
- Hash moderno de contraseñas (Argon2id recomendado).
- Secretos fuera de Git; tokens revocables y de corta duración.
- Rate limits en login, registro y recuperación.
- Denegar por defecto y autorizar cada recurso en backend.
- No confiar en IDs, roles ni estados enviados por el cliente.
- Prevenir IDOR; respuestas de recuperación sin enumeración de cuentas.

## Perfiles
- Los perfiles son privados por defecto. En el piloto, una cuenta con vinculación provisional aprobada puede consultar la ficha básica de un autor a través de contenido que tenga permiso de ver según la comunidad donde se publicó.
- La ficha devuelve solo el nombre y usuario ya visibles en el feed. El servidor revisa unidad, vigencia de vinculaciones, moderación y bloqueos. El acceso parte de un identificador de contenido.
- Las respuestas de perfil deben ser no cacheables y variar por cookie de sesión.
- Las fotografías se almacenan fuera del webroot en almacenamiento privado, se normalizan en el servidor y solo se entregan al titular mediante una ruta autenticada; no se publican URLs ni rutas de almacenamiento.
- Mantener separados identidad de cuenta, atributos de perfil y vinculación comunitaria.

## API y archivos
Validar entrada/salida; DTOs explícitos; CORS limitado; consultas parametrizadas; paginación y límites. Validar tipo real y tamaño de archivos, renombrar, almacenar fuera del webroot y usar URLs controladas. No confiar en Content-Type del cliente.

## Comunidad
Reportar, bloquear y moderar; auditar acciones administrativas; preparar respuesta a incidentes. Aplicar la edad mínima declarada de 12 años y reevaluar la compatibilidad de edades en cada operación de mensajes. La evaluación legal y las salvaguardas operativas siguen pendientes.

## Operación
Dependencias actualizadas, escaneo de secretos, backups cifrados y pruebas de restauración, TLS, monitoreo y revisión de permisos. No lanzar con secretos de ejemplo, endpoints sin autorización o cargas inseguras.

## Panel interno

Aplicar capacidades por operación y denegar ámbitos externos. Las acciones del panel requieren confirmar la contraseña sobre la sesión de Identity, con una ventana corta y revocación al cerrar el panel. Tratar reportes de riesgos para menores como sensibles. La auditoría conserva identificadores internos, decisiones y motivos mínimos. El panel carece de acceso a estudio, mensajes y colecciones privadas. Ver [seguridad del panel](../product/ADMIN_PANEL.md#seguridad-y-auditoría).
