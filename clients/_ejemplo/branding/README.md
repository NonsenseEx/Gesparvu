# Branding del cliente

Los archivos de esta carpeta se copian a `static/branding/` en la instancia del
cliente. Son opcionales: si faltan, la aplicación usa los recursos referenciales
incluidos en `static/landing/`.

| Archivo | Uso |
|---|---|
| `logo.png` o `logo.svg` | Barra lateral, landing y encabezado administrativo |
| `hero.jpg` o `hero.png` | Imagen de fondo de la portada |
| `galeria-1.jpg` … `galeria-6.jpg` (o `.png`) | Galería referencial de la landing (en orden) |

El color principal se define con `COLOR_PRIMARY=#RRGGBB` en `.env` y se aplica
a todo el sistema mediante `--bs-primary` y `--bs-primary-rgb`.

El nombre, lema, dirección, teléfono, correo, horarios y enlace del mapa se
definen en `.env` (ver `.env.example` de esta carpeta).
