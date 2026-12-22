# nexud móvil

Primera versión de Android e iOS con Expo. Permite ingresar con una cuenta existente usando el correo o el usuario, consultar el feed de Inicio y ver el perfil propio. La sesión se restaura desde el almacenamiento seguro del dispositivo. El feed es de lectura y muestra el texto, las referencias de escrituras y los recuentos de reacciones y comentarios. Las fotos, el registro, la recuperación de contraseña y la edición del perfil se usan desde la web durante esta etapa.

## Probar en un teléfono

1. Instalá Node.js 24.22.3 y Expo Go compatible con el SDK 58.
2. Desde la raíz del repositorio, ejecutá:

   ```sh
   cd apps/mobile
   npm ci
   cp .env.example .env
   ```

3. Abrí `.env` y reemplazá el valor de `EXPO_PUBLIC_NEXUD_API_URL` por la URL HTTPS del servidor de nexud que quieras probar. Usá solo el origen, por ejemplo `https://nexud.example.org`. La app agrega `/api/v1` y la API debe tener ese origen en `CORS_ORIGINS` para aceptar el inicio y el cierre de sesión.
4. Ejecutá `npm start`. Con la computadora y el teléfono en la misma red, abrí el QR con Expo Go en Android o con la cámara en iOS.
5. Iniciá sesión con una cuenta existente, abrí Inicio y Mi perfil. Cerrá la app y volvé a abrirla para verificar que conserva la sesión. Cerrá sesión para verificar que vuelve al formulario.

Para probar con una API local, levantala escuchando en `0.0.0.0` y usá la IP de la computadora en la red, por ejemplo `http://192.168.1.40:8000`. Agregá ese mismo origen a `CORS_ORIGINS` de tu API local. Las compilaciones de distribución requieren HTTPS.

## Verificación local

Desde `apps/mobile`, ejecutá `npm run typecheck`, `npm test` y `npm run export`. La exportación comprueba los paquetes JavaScript para Android e iOS. La firma, la instalación de las compilaciones y la publicación en tiendas se gestionan por separado.

El CI móvil vive en `.github/workflows/mobile.yml`. Render sigue compilando la web y la API con su configuración existente.
