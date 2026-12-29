"""Configuración adaptable por cliente: identidad, branding y catálogos.

Todas las opciones se leen del entorno (`.env` o variables del contenedor) con
valores neutros por defecto, de modo que una instancia nueva no arrastra datos
de establecimientos anteriores. Para adaptar GESPARVU a un cliente basta:

1. Definir las variables en `.env` / `clients/<cliente>/.env.example`.
2. Reemplazar los archivos de `static/branding/` (si el cliente entrega logo o
   fotografías; si no, se usan los recursos referenciales incluidos).
3. Cargar salas y período inicial con `python manage.py bootstrap_cliente`.
"""
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_URL = os.getenv('STATIC_URL', 'static/').strip() or 'static/'


def _url_estatica(ruta):
    """Equivalente a {% static %} sin depender de apps cargadas (settings)."""
    return f"{STATIC_URL.rstrip('/')}/{ruta.lstrip('/')}"


def _texto(nombre, defecto=''):
    valor = os.getenv(nombre)
    return defecto if valor is None else valor.strip()


def _booleano(nombre, defecto=False):
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return defecto
    return valor.strip().lower() in ('1', 'true', 'yes', 'on')


def _pares(nombre, defecto):
    """Lee 'CODIGO:Etiqueta,CODIGO2:Etiqueta2' desde el entorno."""
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        return tuple(defecto)
    resultado = []
    for elemento in valor.split(','):
        if ':' not in elemento:
            continue
        codigo, etiqueta = elemento.split(':', 1)
        codigo = codigo.strip().upper()
        etiqueta = etiqueta.strip()
        if codigo and etiqueta:
            resultado.append((codigo, etiqueta))
    return tuple(resultado) or tuple(defecto)


# -----------------------------------------------------------------------------
# Identidad del establecimiento
NOMBRE_APP = _texto('NOMBRE_APP', 'GESPARVU') or 'GESPARVU'
NOMBRE_INSTITUCION = (
    _texto('NOMBRE_INSTITUCION', 'Guardería Infantil') or 'Guardería Infantil'
)
NOMBRE_MARCA = (
    _texto('NOMBRE_MARCA') or f'{NOMBRE_APP} {NOMBRE_INSTITUCION}'.strip()
)
LEMA = _texto(
    'LEMA',
    'Un lugar para crecer, jugar y aprender',
)
DESCRIPCION = _texto(
    'DESCRIPCION',
    'Somos un espacio educativo y de cuidado infantil que acompaña a niñas y '
    'niños en sus primeros años, promoviendo el juego, la exploración y el '
    'desarrollo integral en un ambiente seguro y afectuoso.',
)
DIRECCION = _texto('DIRECCION', 'Ingresa la dirección del establecimiento')
REFERENCIA = _texto('REFERENCIA', '')
TELEFONO = _texto('TELEFONO', '')
EMAIL_CONTACTO = _texto('EMAIL_CONTACTO', '')
HORARIO_SEMANA = _texto('HORARIO_SEMANA', 'Lunes a viernes')
HORARIO_EXTRA = _texto('HORARIO_EXTRA', '')
MAPA_EMBED_URL = _texto('MAPA_EMBED_URL', '')

# Localización y formatos institucionales
LANGUAGE_CODE = _texto('LANGUAGE_CODE', 'es-cl') or 'es-cl'
TIME_ZONE = _texto('TIME_ZONE', 'America/Santiago') or 'America/Santiago'
PREFIJO_TELEFONO = _texto('PREFIJO_TELEFONO', '+569')
ETIQUETA_IDENTIFICADOR = (
    _texto('ETIQUETA_IDENTIFICADOR', 'RUN') or 'RUN'
)

# -----------------------------------------------------------------------------
# Branding: color principal y recursos visuales
_COLOR_POR_DEFECTO = '#0d6efd'
COLOR_PRIMARY = _texto('COLOR_PRIMARY', _COLOR_POR_DEFECTO)
if not re.fullmatch(r'#[0-9a-fA-F]{6}', COLOR_PRIMARY):
    COLOR_PRIMARY = _COLOR_POR_DEFECTO
COLOR_PRIMARY_RGB = ', '.join(
    str(int(COLOR_PRIMARY[i:i + 2], 16)) for i in (1, 3, 5)
)


def _archivo_branding(nombre):
    """Devuelve la URL estática si el cliente colocó el archivo, si no ''."""
    ruta = BASE_DIR / 'static' / 'branding' / nombre
    return _url_estatica(f'branding/{nombre}') if ruta.is_file() else ''


_GALERIA_REFERENCIAL = (
    ('actividades.jpg', 'Sala de actividades'),
    ('patio.jpg', 'Patio de juegos'),
    ('comedores.jpg', 'Comedor y alimentación'),
    ('descanso.jpg', 'Sala de descanso'),
    ('educadoras.png', 'Equipo educativo'),
    ('instalaciones.jpg', 'Instalaciones'),
)


def _galeria():
    items = []
    for indice, (archivo, alt) in enumerate(_GALERIA_REFERENCIAL, start=1):
        url = _archivo_branding(f'galeria-{indice}.jpg')
        if not url:
            url = _archivo_branding(f'galeria-{indice}.png')
        if not url:
            url = _url_estatica(f'landing/{archivo}')
        items.append({'url': url, 'alt': alt})
    return items


BRANDING = {
    'logo': _archivo_branding('logo.png') or _archivo_branding('logo.svg'),
    'hero': _archivo_branding('hero.jpg') or _archivo_branding('hero.png'),
    'galeria': _galeria(),
}

# -----------------------------------------------------------------------------
# Catálogos configurables (sin cambios de esquema al modificarlos)
NIVELES_SALA = _pares('NIVELES_SALA', (
    ('SALA_CUNA', 'Sala Cuna'),
    ('NIVEL_MEDIO', 'Nivel Medio'),
    ('TRANSICION', 'Transición'),
))
NIVELES_POR_SALA = _pares('NIVELES_POR_SALA', (
    ('1', 'SALA_CUNA'),
    ('2', 'SALA_CUNA'),
    ('3', 'NIVEL_MEDIO'),
    ('4', 'NIVEL_MEDIO'),
    ('5', 'NIVEL_MEDIO'),
    ('6', 'NIVEL_MEDIO'),
    ('7', 'TRANSICION'),
    ('8', 'TRANSICION'),
    ('9', 'TRANSICION'),
    ('10', 'TRANSICION'),
))
# Flag: el soporte de DNI para nacionalidad extranjera se activa por cliente.
PERMITIR_DNI = _booleano('PERMITIR_DNI', False)

# -----------------------------------------------------------------------------
# Contexto compartido por todas las plantillas
INFO_GUARDERIA = {
    'nombre': NOMBRE_INSTITUCION,
    'marca': NOMBRE_MARCA,
    'nombre_app': NOMBRE_APP,
    'lema': LEMA,
    'descripcion': DESCRIPCION,
    'direccion': DIRECCION,
    'referencia': REFERENCIA,
    'telefono': TELEFONO,
    'email': EMAIL_CONTACTO,
    'horario_semana': HORARIO_SEMANA,
    'horario_extra': HORARIO_EXTRA,
    'mapa_embed_url': MAPA_EMBED_URL,
    'logo_url': BRANDING['logo'],
    'hero_url': BRANDING['hero'],
    'galeria': BRANDING['galeria'],
}
