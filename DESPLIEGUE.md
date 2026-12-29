# Despliegue de GESPARVU (Supabase + Docker + Render)

Arquitectura recomendada: **una instancia por cliente**, con base de datos y
almacenamiento aislados. Render ejecuta el `Dockerfile` definido en `render.yaml`.

- **Aplicación**: Docker (`python:3.12-slim`) + Daphne (HTTP + WebSocket)
- **Base de datos**: PostgreSQL de Supabase vía `DATABASE_URL`
- **Archivos** (fotos de perfil, firmas): Supabase Storage (S3 compatible, bucket privado)
- **Migraciones**: paso de *release* único (`releaseCommand`), **no** en el arranque de cada réplica
- **Estáticos**: `collectstatic` en build + WhiteNoise
- **Correo**: SMTP real obligatorio en producción

## 1. Supabase

### Base de datos
1. Crear proyecto en Supabase.
2. Copiar la cadena **Session pooler (puerto 5432)** con `?sslmode=require`:
   ```
   postgresql://postgres.<PROJECT-REF>:<PASSWORD-URL-ENCODED>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
   ```
   **No usar el Transaction pooler (6543)** para `manage.py migrate`.
   Si la contraseña contiene `@ # : / % ? &`, codificarla en URL (`@` → `%40`, `#` → `%23`, `%` → `%25`).
3. Probar localmente antes de desplegar:
   ```powershell
   $env:DATABASE_URL="postgresql://..."
   python manage.py check
   python manage.py migrate
   python manage.py bootstrap_cliente --desde-cero `
     --catalogo clients/_ejemplo/catalogo_vacio.json `
     --admin-run "admin1" --admin-password "ClaveSegura123!"
   ```

### Almacenamiento (fotos y firmas)
Render tiene disco efímero: sin S3 las fotos y firmas se pierden en cada redeploy.

1. En Supabase → **Storage** → crear bucket privado `media`.
2. En **Storage → S3 Access Keys** → generar Access Key.
3. Configurar en Render:
   - `SUPABASE_S3_ENDPOINT=https://<PROJECT-REF>.supabase.co/storage/v1/s3`
   - `SUPABASE_S3_REGION=<REGION>` (ej. `sa-east-1`)
   - `SUPABASE_STORAGE_BUCKET=media`
   - `SUPABASE_S3_ACCESS_KEY_ID`
   - `SUPABASE_S3_SECRET_ACCESS_KEY`

`guarderiaV1/settings.py` ya usa `s3v4`, `addressing_style=path` y URLs firmadas
(`querystring_auth=True`) para que las imágenes privadas carguen sin 403.

## 2. Render

El archivo [`render.yaml`](render.yaml) define el servicio web:

- `runtime: docker`, `dockerfilePath: ./Dockerfile`
- `releaseCommand: python manage.py migrate --noinput` (una vez por deploy)
- `healthCheckPath: /`
- `DEBUG=False`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` ya fijados

Pasos:
1. Conectar el repositorio y seleccionar la rama `main`.
2. **New → Blueprint** (detecta `render.yaml`) o **Web Service → Docker**.
3. Completar las variables marcadas `sync: false` en el panel:
   `SECRET_KEY`, `DATABASE_URL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
   `DEFAULT_FROM_EMAIL`, `SUPABASE_S3_*` (y `REDIS_URL` solo si escalas).
   Generar `SECRET_KEY` con:
   ```powershell
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```
4. Desplegar y revisar los logs: debe aparecer `Applying ... OK` o
   `No migrations to apply` en la etapa de release, y luego Daphne escuchando en `$PORT`.

> Si ya existía un servicio configurado con `migrate` en el comando de arranque,
> actualízalo para que **no** corra migraciones al levantar Daphne.

## 3. Correo (obligatorio en producción)

Sin `EMAIL_HOST_USER` o `EMAIL_HOST_PASSWORD`, Django usa el backend de **consola**:
los correos de confirmación de cuenta y recuperación de contraseña se imprimen en
los logs y **el usuario no los recibe**.

Configurar un SMTP (Gmail con contraseña de aplicación u otro proveedor):
```
EMAIL_HOST_USER=...
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=no-reply@tu-dominio.cl
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
```

## 4. Checklist de alta limpia (Fase 2) (oficial)

Para levantar un cliente nuevo sin arrastrar salas ni datos anteriores:

1. **BD y bucket propios** del cliente (nunca compartir entre clientes).
2. **Configurar `.env`** desde `.env.example` + `clients/_ejemplo/.env.example`
   (identidad, `NIVELES_SALA`, `COLOR_PRIMARY`, branding opcional en `static/branding/`).
3. **Migrar e inicializar en blanco** (la contraseña la define quien despliega;
   omitiendo `--admin-run` se usa `admin1` por defecto):
   ```powershell
   python manage.py migrate --noinput
   python manage.py bootstrap_cliente --desde-cero `
     --catalogo clients/_ejemplo/catalogo_vacio.json `
     --admin-run "admin1" --admin-password "<clave-fuerte>"
   ```
   Resultado esperado: **0 salas, 1 período activo, 1 administrador `ADMIN`**.
   `--desde-cero` aborta sin modificar nada si ya hay datos operativos.
4. **Ingresar con `admin1`** y crear las salas en **ADMIN → Salas**:
   código de 1–10 caracteres para la columna `Sala` del Excel + nombre libre + nivel.
   (También se puede usar `createsuperuser`: crea un `ADMIN` confirmado, pero sin
   limpiar el catálogo sembrado.)
5. **Cargar el Excel** desde **Personas → Usuarios → Importar Excel**:
   descargar plantilla → validar → confirmar → guardar contraseñas temporales.
   Verificar que docentes y párvulos quedaron en la sala correcta.
6. **Smoke funcional**: docente registra asistencia/observación; apoderado ve su
   ficha; recepción registra un retiro (QR/manual); revisar auditoría y reportes.
7. **Validación técnica**: `python manage.py check --deploy` (con `DEBUG=False`),
   `makemigrations --check --dry-run` y `python manage.py test` sin errores.
8. **Despliegue**: `collectstatic`, `migrate --noinput`, SMTP y bucket `media` activos.

Criterio de listo: los pasos 1–7 se completan sin tocar código ni editar la BD a mano.

## 5. Verificación posterior al deploy

1. Abrir `/` (landing) y `/admin/` o el login de la app.
2. Iniciar sesión con el administrador creado por `bootstrap_cliente` (recomendado)
   o por `createsuperuser` (ambos crean rol `ADMIN`).
3. Descargar la plantilla desde **Personas → Usuarios → Importar Excel**, validar y aplicar el Excel del cliente.
4. Verificar que las fotos/firmas cargan (bucket privado + SigV4) y que el retiro con QR funciona.
5. Revisar **Personas → Auditoría** y el panel de emergencia.
6. Si se usa 2FA, activar `HABILITAR_2FA=True` y verificar el emisor `OTP_TOTP_ISSUER`.

## 6. Escalado

- **Más réplicas**: definir `REDIS_URL` (Upstash/Redis) para compartir el canal de
  chat entre instancias. `settings.py` ya cambia automáticamente a `channels_redis`.
  La caché de throttles sigue en memoria local; moverla a Redis es un paso siguiente.
- **Más volumen de datos**: agregar índices en tablas de asistencia/observaciones y
  paginar los listados que hoy no tienen paginación (mejora futura).
- **Nunca compartir BD ni bucket entre clientes**: la arquitectura es una instancia
  aislada por cliente.

## 7. Respaldo y restauración

- **Base de datos**: `pg_dump` programado de Supabase (o copias automáticas del proveedor).
- **Archivos**: copia del bucket `media` (S3).
- **Restauración**: restaurar el dump en la BD del cliente y mantener el mismo bucket;
  ejecutar `python manage.py migrate --noinput` y verificar con `python manage.py check`.

## 8. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `migrate` falla al conectar | Transaction pooler (6543) o contraseña sin URL-encode | Usar Session pooler (5432) + `sslmode=require` |
| Fotos devuelven 403 | Bucket público/privado mal configurado o SigV2 | Bucket privado + `signature_version=s3v4` (ya configurado) |
| POST da 403 CSRF | Falta origen en `CSRF_TRUSTED_ORIGINS` | Agregar `https://<dominio>` |
| No llegan correos de activación/reset | Sin SMTP (backend consola) | Configurar `EMAIL_HOST_*` |
| Estáticos 404 | `collectstatic` no se ejecutó en build | Verificar el paso de build del Dockerfile |
| Dos réplicas compiten al iniciar | `migrate` dentro de `CMD` | Usar `releaseCommand` de `render.yaml` |
