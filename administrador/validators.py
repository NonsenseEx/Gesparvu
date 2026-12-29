"""
Validadores reutilizables del Proyecto Guarderia  (GESPARVU).
"""
from django.conf import settings
from django.core.exceptions import ValidationError
import re


def formatear_rut(rut: str) -> str:
    """Normaliza un RUT a formato 12345678-9 (sin puntos, con guion)."""
    limpio = re.sub(r"[^0-9kK]", "", rut or "").upper()
    if len(limpio) < 2:
        return limpio
    return f"{limpio[:-1]}-{limpio[-1]}"


def calcular_dv(cuerpo: str) -> str:
    """Calcula el Dígito Verificador (módulo 11) del cuerpo del RUT."""
    suma, multiplo = 0, 2
    for c in reversed(cuerpo):
        suma += int(c) * multiplo
        multiplo = 2 if multiplo == 7 else multiplo + 1
    resto = 11 - (suma % 11)
    if resto == 11:
        return "0"
    if resto == 10:
        return "K"
    return str(resto)


def validar_rut_chileno(value: str) -> None:
    """
    Valida un RUT chileno completo (cuerpo + DV) con módulo 11.
    Acepta con o sin puntos y guion. Lanza ValidationError si no es válido.
    """
    rut_normalizado = formatear_rut(value)
    if "-" not in rut_normalizado:
        raise ValidationError("El RUT debe incluir cuerpo y dígito verificador.")

    cuerpo, dv = rut_normalizado.split("-")
    if not cuerpo.isdigit() or len(cuerpo) < 7 or len(cuerpo) > 8:
        raise ValidationError("El cuerpo del RUT debe tener entre 7 y 8 dígitos.")

    if calcular_dv(cuerpo) != dv:
        raise ValidationError("El dígito verificador del RUT no es válido.")


_NACIONALIDADES_CHILENAS = {'CHILENA', 'NO_INFORMADA', ''}
_PATRON_RUN = r'(?:\.?[0-9]{1,3}\.?[0-9]{3}\.?[0-9]{3}|[0-9]{7,8})-?[0-9K]'


def es_nacionalidad_extranjera(nacionalidad):
    """True cuando el registro declara explícitamente una nacionalidad_no chilena."""
    return (
        str(nacionalidad or '').strip().upper() not in _NACIONALIDADES_CHILENAS
    )


def normalizar_identificador(valor):
    """Normaliza RUN chileno a 12345678-9; con PERMITIR_DNI conserva DNI alfanumérico."""
    texto = re.sub(r'\s+', '', str(valor or '').upper())
    if re.fullmatch(_PATRON_RUN, texto):
        return formatear_rut(texto)
    return re.sub(r'[^A-Z0-9]', '', texto) if settings.PERMITIR_DNI else formatear_rut(texto)


def validar_identificador(valor, nacionalidad=None):
    """Valida RUN chileno o, si PERMITIR_DNI y nacionalidad extranjera, DNI/pasaporte.

    El valor se guarda en `rut` (campo identifier/username) para conservar la
    estructura y todas las relaciones; no se agrega ninguna columna nueva.
    """
    if settings.PERMITIR_DNI and es_nacionalidad_extranjera(nacionalidad):
        texto = normalizar_identificador(valor)
        if not re.fullmatch(r'[A-Z0-9]{5,32}', texto):
            raise ValidationError(
                'El DNI o pasaporte debe tener entre 5 y 32 caracteres '
                'alfanuméricos (sin espacios).'
            )
        return texto
    rut = formatear_rut(valor)
    validar_rut_chileno(rut)
    return rut


MAX_IMAGEN_MB = 5
FORMATOS_IMAGEN_PERMITIDOS = {'image/jpeg', 'image/png', 'image/webp'}


def validar_imagen_perfil(imagen) -> None:
    """Valida tamaño y formato de una imagen de perfil (JPG, PNG o WEBP)."""
    if not imagen:
        return
    limite = MAX_IMAGEN_MB * 1024 * 1024
    if imagen.size > limite:
        raise ValidationError(f"La imagen no puede superar los {MAX_IMAGEN_MB} MB.")
    formato = (getattr(imagen, 'content_type', '') or '').lower()
    if formato and formato not in FORMATOS_IMAGEN_PERMITIDOS:
        raise ValidationError("Formato no permitido. Usa una imagen JPG, PNG o WEBP.")
