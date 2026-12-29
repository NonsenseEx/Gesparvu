# Kit de adaptación por cliente

Esta carpeta es una plantilla sin datos reales. Para levantar un cliente nuevo:

1. Crear una instancia (BD y bucket propios) desde `main`.
2. Copiar `.env.example` de la raíz a `.env` y completar credenciales.
3. Copiar el contenido de `clients/_ejemplo/.env.example` al final de `.env`
   y reemplazar los datos ficticios (nombre, dirección, contacto, mapa, color,
   catálogo de niveles y, si aplica, `PERMITIR_DNI=True`).
4. Si el cliente entrega logo/fotos, copiarlos a `static/branding/` con los
   nombres indicados en `branding/README.md`.
5. Ejecutar `python manage.py migrate` y elegir uno de estos dos arranques:

## A) Arranque desde 0 (recomendado para cliente nuevo)

Deja 0 salas, un período escolar activo y solo la cuenta administradora:

```powershell
python manage.py bootstrap_cliente --desde-cero `
  --catalogo clients/_ejemplo/catalogo_vacio.json `
  --admin-run "admin1" --admin-password "ClaveSegura123!"
```

`--desde-cero` borra las 10 salas y los 4 períodos sembrados por las migraciones
**solo si la instancia no tiene datos operativos**; si hay usuarios adicionales,
apoderados, párvulos, importaciones o registros vinculados, aborta sin tocar nada.
Es idempotente: repetirlo con el mismo catálogo no duplica nada.

También puedes usar `--admin-run`/`--admin-password` con las variables
`ADMIN_INICIAL_RUN`/`ADMIN_INICIAL_PASSWORD` (si omites `--admin-run` y defines
la contraseña, se usa `admin1` por defecto). `createsuperuser` también crea un
ADMIN, pero `bootstrap_cliente --desde-cero` es el recomendado porque deja la
instancia limpia y lista.

Luego entra a **ADMIN → Salas** y crea cada sala con:

- **Número / código:** 1–10 caracteres (`A-Z`, `0-9`, `-`, `_`). Es el valor que
  se escribe en la columna `Sala` del Excel de carga masiva.
- **Nombre:** etiqueta libre de hasta 80 caracteres (solo descriptiva).
- **Nivel:** uno de los códigos de `NIVELES_SALA` configurados en `.env`.

## B) Arranque con catálogo inicial

Si ya definiste las salas del cliente, edita `catalogos.json` y ejecuta:

```powershell
python manage.py bootstrap_cliente --catalogo clients/_ejemplo/catalogos.json `
  --admin-run "admin1" --admin-password "ClaveSegura123!"
```

Sin `--desde-cero`, el comando hace *upsert* y conserva las salas sembradas por
las migraciones; puedes eliminarlas después desde **ADMIN → Salas**.

## Carga de datos

En **Personas → Usuarios → Importar Excel** se descarga la plantilla oficial y se
valida el archivo antes de aplicarlo. Para docentes y párvulos, la columna `Sala`
debe contener el **código** (`numero`) de una sala activa y `Nivel sala` un código
de `NIVELES_SALA`.

**Regla de integridad de salas:** no se puede desactivar ni eliminar una sala que
tenga párvulos activos; reasígnalos primero desde **Promoción de párvulos** o la
ficha del párvulo.
