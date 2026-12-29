"""Servicios de gestión del catálogo de salas (alta, edición, renumeración y baja).

Regla de integridad: una sala con párvulos activos no puede desactivarse ni
eliminarse; primero deben reasignarse esos párvulos a otra sala. Renumerar sí
está permitido y reasigna automáticamente las referencias en una transacción,
conservando los snapshots de asistencia, observaciones y retiros.
"""
import re

from django.conf import settings
from django.db import transaction
from django.db.models import Count

from apoderado.models import Apoderado  # noqa: F401 (mantiene orden de carga de modelos)
from docente.models import Parvulo

from .models import EmergenciaPISE, EventoAuditoria, Sala, Usuario


class SalasError(ValueError):
    """Error de validación de negocio al gestionar salas."""


def _numero_valido(valor):
    numero = str(valor or '').strip().upper()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,10}', numero):
        raise SalasError(
            'El número de sala debe tener entre 1 y 10 caracteres '
            '(letras, números, guion o guion bajo).'
        )
    return numero


def _nivel_valido(valor):
    nivel = str(valor or '').strip().upper()
    if nivel not in dict(settings.NIVELES_SALA):
        raise SalasError('Selecciona un nivel de sala válido.')
    return nivel


def _capacidad_valida(valor):
    if valor in (None, ''):
        return None
    try:
        capacidad = int(valor)
    except (TypeError, ValueError):
        raise SalasError('La capacidad debe ser un número entero.')
    if capacidad < 1:
        raise SalasError('La capacidad debe ser mayor que cero.')
    return capacidad


def _orden_valido(valor):
    try:
        orden = int(valor or 0)
    except (TypeError, ValueError):
        raise SalasError('El orden debe ser un número entero.')
    return max(orden, 0)


def activos_en_sala(sala):
    """Cantidad de párvulos activos asignados a la sala."""
    return Parvulo.objects.filter(sala=sala, activo=True).count()


def puede_dar_de_baja(sala):
    return activos_en_sala(sala) == 0


def registrar_evento(usuario, accion, detalle, request=None):
    if usuario is None or not getattr(usuario, 'is_authenticated', False):
        return
    ip = None
    if request is not None:
        cabecera = request.META.get('HTTP_X_FORWARDED_FOR', '')
        ip = (
            cabecera.split(',', 1)[0].strip()
            if cabecera
            else request.META.get('REMOTE_ADDR')
        )
    EventoAuditoria.objects.create(
        usuario=usuario, accion=accion, detalle=detalle, ip=ip or None,
    )


def detalle_salas():
    """Devuelve el catálogo enriquecido para el panel visual de salas."""
    etiquetas_nivel = dict(settings.NIVELES_SALA)
    activos_por_sala = {
        fila['sala_id']: fila['total']
        for fila in Parvulo.objects.filter(activo=True)
        .exclude(sala_id=None)
        .values('sala_id')
        .annotate(total=Count('pk'))
    }
    docentes_por_sala = {
        fila['sala_id']: fila['total']
        for fila in Usuario.objects.visibles()
        .filter(rol=Usuario.Roles.DOCENTE)
        .exclude(sala_id=None)
        .values('sala_id')
        .annotate(total=Count('pk'))
    }
    resultados = []
    for sala in Sala.objects.all().order_by('orden', 'pk'):
        activos = activos_por_sala.get(sala.pk, 0)
        capacidad = sala.capacidad
        resultados.append({
            'sala': sala,
            'nivel_etiqueta': etiquetas_nivel.get(sala.nivel, sala.nivel),
            'activos': activos,
            'docentes': docentes_por_sala.get(sala.pk, 0),
            'porcentaje': (
                min(100, round(activos * 100 / capacidad))
                if capacidad and activos else 0
            ),
            'puede_baja': activos == 0,
        })
    return resultados


@transaction.atomic
def crear_sala(*, numero, nombre, nivel, capacidad=None, orden=0, activa=True,
               usuario=None, request=None):
    numero = _numero_valido(numero)
    nombre = str(nombre or '').strip()
    if not nombre:
        raise SalasError('El nombre de la sala es obligatorio.')
    nivel = _nivel_valido(nivel)
    capacidad = _capacidad_valida(capacidad)
    orden = _orden_valido(orden)
    if Sala.objects.filter(pk=numero).exists():
        raise SalasError(f'Ya existe una sala con el número "{numero}".')

    sala = Sala.objects.create(
        pk=numero, nombre=nombre, nivel=nivel, capacidad=capacidad,
        orden=orden, activa=bool(activa),
    )
    registrar_evento(
        usuario, 'SALA_CREAR',
        f'Sala {sala.pk} creada: {sala.nombre} ({sala.nivel})', request,
    )
    return sala


@transaction.atomic
def actualizar_sala(sala, *, numero, nombre, nivel, capacidad=None, orden=0,
                    activa=True, usuario=None, request=None):
    numero = _numero_valido(numero)
    nombre = str(nombre or '').strip()
    if not nombre:
        raise SalasError('El nombre de la sala es obligatorio.')
    nivel = _nivel_valido(nivel)
    capacidad = _capacidad_valida(capacidad)
    orden = _orden_valido(orden)
    activa = bool(activa)
    if not activa and not puede_dar_de_baja(sala):
        raise SalasError(
            f'No se puede desactivar la sala {sala.pk}: tiene '
            f'{activos_en_sala(sala)} párvulos activos. Reasígnalos primero.'
        )
    anterior = sala.pk

    if numero != anterior and Sala.objects.filter(pk=numero).exists():
        raise SalasError(f'Ya existe una sala con el número "{numero}".')

    if numero != anterior:
        # El PK de Sala es el número: se crea la nueva fila y se reasignan
        # todas las referencias antes de borrar la anterior, en una transacción.
        nueva = Sala.objects.create(
            pk=numero, nombre=nombre, nivel=nivel, capacidad=capacidad,
            orden=orden, activa=bool(activa),
        )
        Parvulo.objects.filter(sala_id=anterior).update(sala=nueva)
        Usuario.objects.filter(sala_id=anterior).update(sala=nueva)
        EmergenciaPISE.objects.filter(sala_id=anterior).update(sala=nueva)
        sala.delete()
        sala = nueva
        detalle = f'Sala {anterior} renumerada a {numero}: {nombre} ({nivel})'
    else:
        sala.nombre = nombre
        sala.nivel = nivel
        sala.capacidad = capacidad
        sala.orden = orden
        sala.activa = bool(activa)
        sala.save()
        detalle = f'Sala {sala.pk} actualizada: {nombre} ({nivel})'

    registrar_evento(usuario, 'SALA_EDITAR', detalle, request)
    return sala


@transaction.atomic
def cambiar_estado_sala(sala, *, activa, usuario=None, request=None):
    activa = bool(activa)
    if not activa and not puede_dar_de_baja(sala):
        raise SalasError(
            f'No se puede desactivar la sala {sala.pk}: tiene '
            f'{activos_en_sala(sala)} párvulos activos. Reasígnalos primero.'
        )
    sala.activa = activa
    sala.save(update_fields=['activa'])
    registrar_evento(
        usuario, 'SALA_ESTADO',
        f'Sala {sala.pk} {"activada" if activa else "desactivada"}', request,
    )
    return sala


@transaction.atomic
def eliminar_sala(sala, *, usuario=None, request=None):
    if not puede_dar_de_baja(sala):
        raise SalasError(
            f'No se puede eliminar la sala {sala.pk}: tiene '
            f'{activos_en_sala(sala)} párvulos activos. Reasígnalos primero.'
        )
    numero, nombre = sala.pk, sala.nombre
    sala.delete()
    registrar_evento(
        usuario, 'SALA_ELIMINAR',
        f'Sala {numero} eliminada: {nombre}', request,
    )
