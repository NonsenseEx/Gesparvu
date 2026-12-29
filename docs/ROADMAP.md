# Roadmap GESPARVU (base universal)

Estado al 2026-12-28. Esta rama `main` es un snapshot limpio (sin historial de clientes anteriores) del estado final de desarrollo (`a5deb20`).

## Objetivo

Cerrar GESPARVU como **versión base mantenible y desplegable**, adaptable a un nuevo cliente conservando todas las funciones. Modelo: **una instancia + una base de datos + un bucket por cliente** (no multi-tenant), por manejo de fotos/firmas de menores y datos sensibles (RUN/DNI).

## Estado de fases

| Fase | Objetivo | Estado | Referencia |
|---|---|---|---|
| 0 | Verificación/CI base (`check`, migraciones, tests) | ✅ Hecha | `347bb13` |
| 1 | Base adaptable por cliente: config/branding por `.env`, salas CRUD + nivel configurable, DNI opcional, kit `bootstrap_cliente` + `clients/_ejemplo` | ✅ Hecha | `2a446dd`, `240f177`, `cf8587d`, `8e0611d` |
| 1.1 | Arranque “desde cero”: 0 salas + 1 período activo + 1 admin, crear salas en panel y asignar por Excel | ✅ Hecha | `bfb76e6` |
| 2 | Cierre de alta limpia: `createsuperuser` crea `ADMIN` real, `admin1` por defecto, checklist de despliegue, BD local reiniciada | ✅ Hecha | `a7fd50e` |
| 3 | Validación de despliegue limpio en entorno de prueba (Supabase + Render + bucket + SMTP) | ⏳ Pendiente de ejecutar | ver `DESPLIEGUE.md` |
| 4 | Cierre documental + higiene de repo | ✅ Esta fase | este documento |

## Decisiones clave (no romper)

- **Aislamiento por cliente:** nunca compartir BD ni bucket `media` entre clientes.
- **Sin secretos en git:** `.env`, `db.sqlite3`, `media/`, `*.xlsx`, `pruebas/`/`Excel de prueba deploy/` quedan fuera (`.gitignore`).
- **Migraciones y catálogo base:** las migraciones siembran 10 salas (`1`..`10`) y 4 períodos por compatibilidad con instalaciones existentes. **No se cambian migraciones** para "vaciar" un cliente nuevo.
- **Cliente nuevo = arranque desde cero (runtime):**
  ```bash
  python manage.py migrate --noinput
  python manage.py bootstrap_cliente --desde-cero \
    --catalogo clients/_ejemplo/catalogo_vacio.json \
    --admin-run "admin1" --admin-password "<CLAVE_FUERTE>"
  ```
  Resultado: **0 salas, 1 período activo, 1 usuario `admin1` con rol `ADMIN`**. `--desde-cero` borra el catálogo sembrado **solo si no hay datos operativos**; si hay datos, aborta sin modificar nada. Es idempotente.
- **Administrador inicial:** la contraseña la define quien despliega (nunca hardcodear). Si se omite `--admin-run` y se entrega contraseña, se usa `admin1` por defecto. `createsuperuser` también crea un `ADMIN` confirmado, pero no limpia el catálogo sembrado (usar solo como ajuste puntual).
- **Salas:** se crean en **ADMIN → Salas**. Código (`numero`) de 1–10 chars alfanuméricos (es la clave que va en la columna `Sala` del Excel) + nombre libre + nivel. No se desactiva/elimina una sala con párvulos activos.
- **DNI/pasaporte:** opcional por entorno (`PERMITIR_DNI`); RUN chileno por defecto.

## Flujo oficial de alta de un cliente

1. Crear instancia (BD + bucket propios) desde `main`.
2. Configurar `.env` (base `.env.example` + `clients/_ejemplo/.env.example`) y branding opcional en `static/branding/`.
3. `migrate` + `bootstrap_cliente --desde-cero` (admin `admin1`, clave fuerte).
4. Login `admin1` → crear salas.
5. Importar Excel (plantilla oficial) → validar → confirmar → guardar contraseñas temporales.
6. Smoke funcional: docente (asistencia/observación), apoderado (ficha/aviso), recepción (retiro QR/manual), reportes/auditoría.
7. Verificación técnica: `makemigrations --check --dry-run`, `python manage.py check --deploy` (DEBUG=False), `python manage.py test`.

Detalle operativo: [../DESPLIEGUE.md](../DESPLIEGUE.md) (checklist oficial). Adaptación por cliente: [../clients/_ejemplo/README.md](../clients/_ejemplo/README.md).

## Pendiente para dar por cerrado el deploy real (Fase 3)

- Ejecutar el checklist anterior sobre un entorno limpio (Supabase nuevo + Render + bucket `media` privado + SMTP real).
- Confirmar fotos/firmas (SigV4), correos reales, 2FA (si aplica) y `check --deploy` en producción.
- Registrar evidencia/incidencias; cualquier brecha se atiende como Fase 3.1 sin cambiar modelo ni arquitectura.
