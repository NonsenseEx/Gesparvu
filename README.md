# GESPARVU

Sistema web de gestión de guardería / jardín infantil (Django 5.2 + Channels/Daphne):
usuarios por rol, párvulos y apoderados, asistencia, retiros con QR y firma,
importación masiva desde Excel, mensajería interna, reportes y módulo de emergencia PISE.

Esta rama (`main`) es la **base limpia para adaptar el sistema a un
nuevo cliente**: no incluye Excel de prueba ni datos de establecimientos anteriores.
El histórico de desarrollo interno no se incluye en este repositorio público.

> **Estado:** Fase 0–2 cerradas (arranque desde cero + admin por defecto + checklist). Ver [docs/ROADMAP.md](docs/ROADMAP.md) y el [checklist oficial de alta](DESPLIEGUE.md#4-checklist-de-alta-limpia-fase-2-oficial).

## Requisitos

- Python 3.12
- PostgreSQL (Supabase recomendado) para producción; SQLite funciona en local
- Cuenta de almacenamiento S3 compatible (Supabase Storage) para fotos/firmas en producción
- SMTP real para confirmación de cuentas y recuperación de contraseña en producción

## Inicio rápido (local)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# Editar .env: DEBUG=True, SECRET_KEY (opcional en local), sin DATABASE_URL = SQLite

python manage.py migrate
python manage.py bootstrap_cliente --desde-cero `
  --catalogo clients/_ejemplo/catalogo_vacio.json `
  --admin-run "admin1" --admin-password "ClaveSegura123!"
python manage.py runserver
```

Abrir `http://127.0.0.1:8000/`.

Comandos útiles:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py collectstatic --noinput
```

## Estructura

| App | Responsabilidad |
|---|---|
| `administrador` | Usuarios/roles, salas, períodos escolares, dashboard, auditoría, importación Excel, emergencias, 2FA |
| `docente` | Párvulos, asistencia, observaciones y ficha de sala |
| `apoderado` | Portal del titular, autorizados, avisos de retiro, QR e historial |
| `recepcion` | Retiros (QR/manual), lista del día, registro de asistencia |
| `notificaciones` | Mensajería interna (WebSocket) e inbox |
| `reportes` | Consultas y exportación Excel |
| `guarderiaV1` | Settings, URLs, ASGI/WSGI, raíz y configuración por cliente (`config.py`) |

## Adaptación por cliente (Fase 1)

La instancia se personaliza por entorno/`.env` sin tocar código:

- Identidad y contacto: `NOMBRE_APP`, `NOMBRE_INSTITUCION`, `DIRECCION`, `TELEFONO`,
  `EMAIL_CONTACTO`, horarios y `MAPA_EMBED_URL`.
- Branding: `COLOR_PRIMARY` (aplica a `--bs-primary`) y archivos opcionales en
  `static/branding/` (`logo.*`, `hero.*`, `galeria-1..6.*`); si faltan se usan
  recursos referenciales.
- Catálogo: `NIVELES_SALA`, `NIVELES_POR_SALA` y `PERMITIR_DNI` (DNI/pasaporte solo
  para nacionalidad extranjera; por defecto `False`, RUN chileno con módulo 11).

Kit de arranque: [`clients/_ejemplo/`](clients/_ejemplo/README.md).

```powershell
python manage.py migrate
python manage.py bootstrap_cliente --catalogo clients/_ejemplo/catalogos.json
```

**Política de salas iniciales:** las migraciones siembran 10 salas (`1`..`10`) y
4 períodos escolares para conservar compatibilidad con instalaciones existentes.
Para levantar un cliente **desde 0** (0 salas, solo el administrador inicial):

```powershell
python manage.py bootstrap_cliente --desde-cero `
  --catalogo clients/_ejemplo/catalogo_vacio.json `
  --admin-run "admin1" --admin-password "ClaveSegura123!"
```

`--desde-cero` elimina el catálogo y los períodos sembrados **solo si no hay
datos operativos** (usuarios adicionales, apoderados, párvulos, importaciones,
eventos o registros vinculados); de lo contrario aborta sin modificar nada.
Luego crea las salas en **ADMIN → Salas** (código de 1–10 caracteres alfanuméricos
para el Excel + nombre libre; no se puede desactivar ni eliminar una sala con
párvulos activos). Para el primer acceso usa `bootstrap_cliente` (recomendado:
deja la instancia limpia y lista) o `createsuperuser` (también crea un `ADMIN`).

## Carga de datos

En el panel **Personas → Usuarios → Importar Excel** se descarga la plantilla oficial
y se valida el archivo antes de aplicarlo. Columnas: `RUN`, `Nombres`, `Apellidos`,
`Email`, `Teléfono`, `Rol`, `Nivel sala`, `Sala`, `Estado`, `Motivo de baja`,
`Clave temporal` (opcional) y `Nacionalidad` (opcional), además de las hojas
`Párvulos` y `Autorizados`.

El instructivo detallado para uso local está en [`COMANDOS.md`](COMANDOS.md).

## Configuración y despliegue

Toda la configuración sensible se lee del entorno (ver [`.env.example`](.env.example)).
El procedimiento de producción (Supabase + Docker + Render) está en
[`DESPLIEGUE.md`](DESPLIEGUE.md).

**Regla de oro:** nunca versionar `.env`, `db.sqlite3`, `media/`, `*.xlsx` ni `pruebas/`.
Cada cliente se despliega en su propia instancia con su propia base de datos y bucket.

## Tests e integración continua

La suite completa (`python manage.py test`) cubre más de 300 pruebas. El workflow
`.github/workflows/ci.yml` ejecuta `check --deploy`, `makemigrations --check --dry-run`
y la suite en cada push/PR.
