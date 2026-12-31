# Guías de frontend — FaceSud

## Stack
- React y React DOM con versiones exactas en `apps/web/package.json`.
- TypeScript estricto.
- Vite como servidor de desarrollo y herramienta de build.

## Estructura
- `src/main.tsx`: punto de entrada.
- `src/App.tsx`: composición de vistas y flujos de autenticación/workspace.
- `src/api/client.ts`: único punto de acceso HTTP para la API y gestión CSRF.
- `src/features/<feature>/`: componentes, tipos y adaptadores API cohesivos por funcionalidad.
- `src/styles.css`: estilos globales, tokens visuales y responsive.

## Sistema visual FaceSud v1.0
Usar los tokens CSS `--fs-*` definidos en `src/styles.css`; evitar repetir valores hexadecimales en nuevos componentes.

| Token | Valor |
|---|---|
| Primario | `#167A99` |
| Primario suave | `#DCEFF2` |
| Azul marino | `#172F43` |
| Fondo | `#F5F7F8` |
| Superficie | `#FFFFFF` |
| Texto secundario | `#647582` |
| Bordes | `#E5EAED` |

La interfaz debe ser minimalista, clara y consistente con los mockups aprobados. No introducir gradientes, sombras intensas ni colores de marca alternativos sin una decisión de diseño explícita.

## Convenciones
- Mantener las llamadas HTTP en adaptadores de `src/features/<feature>/api.ts`, usando el cliente centralizado de `src/api/client.ts`.
- Usar variables de entorno `VITE_*` solo para configuración pública. Nunca colocar secretos en variables expuestas al navegador.
- Representar explícitamente carga, éxito y error en operaciones asíncronas.
- Mantener interfaz responsive y accesible: HTML semántico, labels asociados, estados anunciados y foco visible.
- Respetar `prefers-reduced-motion`.
- Los controles deben tener una acción real y un estado accesible. No representar funcionalidades pendientes como botones activos o enlaces ficticios.
- El frontend puede validar para mejorar la experiencia, pero nunca será autoridad de permisos o validaciones de negocio.
- No almacenar credenciales de sesión ni tokens CSRF persistentes en `localStorage` o `sessionStorage`.

## Estado funcional
La aplicación incluye registro, login, verificación de correo, reenvío de verificación, recuperación de contraseña y cambio de contraseña. El login acepta correo o @usuario. El acceso utiliza cookies de sesión HttpOnly y el cliente HTTP centralizado gestiona CSRF.

El inicio de sesión y el registro comparten el fondo del templo. En pantallas angostas el registro prioriza el formulario y conserva el desplazamiento cuando el contenido supera la altura disponible.

El módulo Profiles permite al titular consultar y editar nombre visible, username y biografía. En el feed o desde la lista de amistades se puede abrir una vista de perfil en el espacio autenticado. La fecha de creación se muestra como dato de solo lectura. La fotografía de perfil se carga y visualiza mediante solicitudes autenticadas y URLs de objeto locales; el titular puede consultarla y la ficha comunitaria la muestra junto con el nombre, el usuario y la biografía tras autorizar el contenido de origen. La navegación de cuenta reutiliza esa identidad propia (nombre visible y fotografía) y se actualiza al editar el perfil; nunca consulta ni representa fotografías de otros usuarios. La unidad comunitaria se deriva de una vinculación aprobada.

## Dependencias
No incorporar librerías de UI, iconos, estado global, routing o formularios sin una necesidad concreta, evaluación de mantenimiento y versiones fijadas. Preferir componentes pequeños y nativos mientras el alcance lo permita.

## Pruebas
Cada flujo visual debe cubrir estados de carga, error y éxito. Los formularios deben poder operarse con teclado. Incorporar pruebas de navegador para los primeros flujos de producto.

## Navegación del espacio autenticado

Inicio contiene el feed y la moderación de contenido. El encabezado fijo ofrece Amistades y Notificaciones desde cualquier sección. La barra de navegación muestra íconos y nombres al inicio de la página. Al desplazarse se compacta y muestra el nombre de cada ícono al pasar el puntero o enfocar con el teclado. En pantallas angostas, la barra se ubica fija al pie. Comunidad contiene la vinculación y la administración de unidades. Configuración contiene el perfil propio. Seguridad reúne el cambio de contraseña y la lista de bloqueos. Las vistas usan anclas de navegación y admiten historial del navegador.

Las publicaciones usan el 75 % del ancho de su lista cuando esta dispone de al menos 600 px. Las fotos conservan su proporción y el marco de ampliación coincide con la imagen visible. Los videos solicitan la vista previa al acercarse al área visible y mantienen el reproductor sin reproducción automática.

Los enlaces de video en el texto se pueden reproducir dentro de la publicación si el servicio lo admite. El reproductor externo muestra una vista previa al acercarse al área visible. La reproducción se inicia desde los controles del video. Cada enlace se puede abrir en el sitio original.

El feed consulta cambios de comentarios y reacciones cada cinco segundos en una pestaña visible. Consulta conteos en lotes y actualiza el hilo de las publicaciones con comentarios abiertos. Las consultas en segundo plano no renuevan la inactividad de la sesión.

Los indicadores de notificaciones, amistades y mensajes se actualizan cada 12 segundos. La bandeja abierta vuelve a consultar las páginas cargadas, con un intervalo proporcional a la cantidad de páginas. Los chats abiertos consultan mensajes nuevos en segundo plano. El panel de Inicio consulta las amistades conectadas cada 20 segundos. Las consultas periódicas se pausan mientras la pestaña está oculta y se reanudan al volver. Las bandejas conservan la última lista cargada si una consulta posterior falla.

El chat grande y el compacto comparten el grabador de notas de voz. El permiso del micrófono se solicita al pulsar Grabar audio. La vista previa es local y requiere confirmar el envío. El reproductor consulta el archivo privado al reproducirlo. Las notas enviadas muestran reproducción y posición en la tarjeta. El menú de tres puntos reúne velocidad, volumen, silencio y descarga.

Amistades y Buscar personas comparten las sugerencias de amigos. Cada tarjeta abre el perfil del directorio y permite enviar una solicitud mediante la operación de contacto existente. La tarjeta se retira cuando ya existe una relación o solicitud con esa cuenta.

Espiritualidad agrupa escritura del día, exploración, favoritos, colecciones y publicaciones espirituales propias. Las referencias usan el mismo componente visual en Espiritualidad, el feed y la cola de moderación. El enlace abre la Biblioteca del Evangelio y la reflexión del autor tiene una etiqueta propia.

Inicio reutiliza la escritura del día de Espiritualidad con acceso rápido para guardar y compartir. La portada usa el texto, la edición y la fecha que entrega la API, con una imagen panorámica decorativa. El compositor admite publicaciones con texto, imágenes o ambos y conserva el borrador si la carga falla.

El tema de las pantallas interiores vive en `src/workspaceTheme.css`. Sus tokens reúnen la paleta de nexud, la tipografía editorial de los títulos y las superficies cálidas. El tema se aplica al espacio autenticado. El acceso usa sus estilos propios y Mi diario conserva su paleta y tipografía. La barra superior reutiliza el logo `public/nexud-n.svg` y da acceso a las secciones de cuenta desde el menú del avatar.

Mensajes conserva una sola conversación abierta. Desde la vista completa, «Ventana pequeña» la fija sobre el espacio autenticado y conserva el borrador al navegar o volver a ampliarla. La hora permanece visible y la fecha aparece al mantener el puntero un segundo sobre el mensaje. La descarga de la foto del interlocutor es privada y está ligada a la conversación aceptada.
