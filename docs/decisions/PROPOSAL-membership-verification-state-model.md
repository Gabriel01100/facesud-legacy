# Propuesta: separar aprobación provisional y membresía verificada

**Estado:** propuesta técnica pendiente de aprobación del propietario.  
**Alcance:** modelo de estados, autorización y migración futura. Este documento no cambia el comportamiento de la aplicación.

## Problema actual

La API marca todas las respuestas de vinculación con `provisional=true`, pero el estado persistido `approved` se utiliza como autorización efectiva en perfiles, feed, comentarios, reacciones e imágenes. Un revisor incluido en una allowlist puede aprobar una solicitud y, con ello, habilitar el acceso social. Esa aprobación administrativa local no demuestra que la persona tenga una cédula de miembro ni que se haya completado el procedimiento de verificación exigido por D-018.

El booleano `provisional` en la respuesta no es una frontera de seguridad: no se persiste ni participa en las consultas de autorización.

## Modelo propuesto

Separar explícitamente dos hechos distintos:

1. **Revisión administrativa local:** determina si la solicitud corresponde a la unidad declarada y si puede avanzar en el proceso.
2. **Verificación de elegibilidad comunitaria:** determina si la persona cumple el requisito de membresía establecido por D-018.

Estados propuestos para la vinculación:

- `pending`: solicitud recibida, aún no revisada.
- `provisional`: revisión administrativa favorable, todavía sin verificación de elegibilidad.
- `verified`: elegibilidad verificada mediante un procedimiento aprobado.
- `rejected`: solicitud rechazada.
- `revoked`: vinculación retirada o invalidada.

Transiciones permitidas:

- `pending -> provisional` por revisión administrativa autorizada.
- `pending -> rejected` por revisión administrativa autorizada.
- `provisional -> verified` únicamente por el proceso de verificación que se apruebe e implemente.
- `provisional -> rejected` o `provisional -> revoked` por un procedimiento autorizado.
- `verified -> revoked` por revocación autorizada.

No permitir que el mismo acto de revisión local marque la vinculación como `verified`. No crear un endpoint de verificación manual hasta definir quién puede verificar, qué evidencia mínima se acepta, cómo se audita y cómo se apela.

## Regla de autorización propuesta

- Solo `verified` habilita perfiles ajenos, feed, publicaciones, comentarios, reacciones y medios comunitarios.
- `pending` y `provisional` permiten al titular consultar el estado de su solicitud y usar las funciones privadas de su propia cuenta, pero no acceder a recursos comunitarios de terceros.
- `rejected` y `revoked` no habilitan acceso comunitario.
- La autorización debe comprobarse en backend para lector y autor, en todas las rutas y consultas, incluidas imágenes y resúmenes de interacción.
- La identidad de cuenta permanece separada de la vinculación; no guardar ni exponer número de cédula ni imágenes de documentos por defecto.

## Migración y compatibilidad

La migración futura debe convertir las vinculaciones actualmente `approved` en `provisional`, nunca en `verified`: no existe evidencia persistida que permita afirmar que fueron verificadas. Las solicitudes pendientes, rechazadas y revocadas deben conservar su significado.

**Impacto operativo:** al aplicar esa migración, los usuarios que hoy tienen `approved` perderían el acceso al feed y a las interacciones hasta que exista un proceso legítimo de verificación y sean verificados. Esto es un cambio visible y deliberado de seguridad, no debe desplegarse sin aceptación explícita y un plan de comunicación/operación.

No se debe migrar automáticamente ningún registro a `verified`, ni inferir verificación a partir de la allowlist de revisores, del correo confirmado, del nombre de unidad o de la aprobación administrativa.

## Decisiones necesarias antes de implementar

1. ¿Se acepta que solo `verified` habilite funciones comunitarias y que las aprobaciones actuales dejen de conceder acceso hasta verificarse?
2. ¿Quién tendrá autoridad para verificar y revocar, y cómo se gestionará una apelación?
3. ¿Qué evidencia mínima y procedimiento autorizado se utilizarán, sin almacenar el número de cédula ni documentos salvo una decisión de privacidad posterior?
4. ¿La primera etapa de verificación será manual y externa a FaceSud, o se esperará a una integración autorizada?

Hasta responder estas preguntas, mantener la implementación actual identificada como provisional, no añadir nuevos mecanismos que simulen una verificación real y no afirmar que la aprobación local acredita membresía.
