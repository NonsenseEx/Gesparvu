"""Inicializa una instancia nueva de GESPARVU para un cliente.

Crea (o actualiza) el catálogo de salas, el período escolar inicial y,
opcionalmente, una cuenta administradora a partir de un JSON de catálogo.
Es idempotente: ejecutarlo dos veces no duplica registros ni borra salas con
párvulos activos. No crea párvulos ni apoderados: esos llegan por el Excel
de carga masiva o desde el panel.

Con ``--desde-cero`` elimina primero el catálogo de salas y los períodos
sembrados por las migraciones, siempre que la instancia no tenga datos
operativos. Permite arrancar con 0 salas y solo el administrador inicial.
"""
import json
import os
from datetime import date
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.utils import timezone

from apoderado.models import Apoderado, AutorizacionRetiro

from ...models import (
    EventoAuditoria,
    ImportacionUsuarios,
    PeriodoEscolar,
    Sala,
    Usuario,
)
from ...periodos import activar_periodo
from ...salas import SalasError, crear_sala, registrar_evento

CATALOGO_POR_DEFECTO = Path('clients/_ejemplo/catalogos.json')
DETALLE_ADMIN_INICIAL = 'Administrador inicial creado'


def _modelos_con_fk_a(modelo_destino):
    """Devuelve (modelo, campo) para cada FK entrante al modelo indicado."""
    for modelo in apps.get_models():
        for campo in modelo._meta.get_fields():
            if (
                isinstance(campo, models.ForeignKey)
                and campo.related_model is modelo_destino
            ):
                yield modelo, campo.name


def _validar_limpieza_desde_cero(run):
    """Comprueba que la instancia esté virgen y devuelve los eventos del bootstrap previo."""
    admin_existente = (
        Usuario.objects.filter(
            username=run, rol=Usuario.Roles.ADMINISTRADOR
        ).first()
        if run else None
    )
    otros_usuarios = (
        Usuario.objects.exclude(pk=admin_existente.pk)
        if admin_existente else Usuario.objects.all()
    )
    if otros_usuarios.exists():
        raise CommandError(
            '--desde-cero requiere una instancia sin otros usuarios; '
            'no se modificaron datos.'
        )
    if (
        Apoderado.objects.exists()
        or AutorizacionRetiro.objects.exists()
        or ImportacionUsuarios.objects.exists()
    ):
        raise CommandError(
            '--desde-cero abortado: ya existen apoderados, autorizaciones '
            'o importaciones masivas; no se modificaron datos.'
        )

    eventos_bootstrap = EventoAuditoria.objects.none()
    for modelo, _campo in _modelos_con_fk_a(PeriodoEscolar):
        consulta = modelo.objects.all()
        if modelo is EventoAuditoria and admin_existente is not None:
            propios = consulta.filter(
                usuario=admin_existente,
                accion='CUENTA_CONFIRMADA',
                detalle=DETALLE_ADMIN_INICIAL,
            )
            eventos_bootstrap = propios
            consulta = consulta.exclude(
                pk__in=propios.values_list('pk', flat=True)
            )
        if consulta.exists():
            raise CommandError(
                '--desde-cero abortado: existen registros de '
                f'{modelo.__name__} vinculados a períodos; '
                'no se modificaron datos.'
            )

    for modelo, campo in _modelos_con_fk_a(Sala):
        consulta = modelo.objects.all()
        if modelo is Usuario:
            consulta = consulta.exclude(**{f'{campo}__isnull': True})
        if consulta.exists():
            raise CommandError(
                '--desde-cero abortado: existen registros de '
                f'{modelo.__name__} vinculados a salas; '
                'no se modificaron datos.'
            )
    return eventos_bootstrap


class Command(BaseCommand):
    help = 'Configura salas, período inicial y administrador de un cliente nuevo.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--catalogo',
            default=str(CATALOGO_POR_DEFECTO),
            help='Ruta al JSON con salas y período inicial.',
        )
        parser.add_argument(
            '--admin-run',
            default='',
            help='RUN o identificador del administrador inicial '
                 '(o variable ADMIN_INICIAL_RUN).',
        )
        parser.add_argument(
            '--admin-password',
            default='',
            help='Contraseña del administrador inicial '
                 '(o ADMIN_INICIAL_PASSWORD).',
        )
        parser.add_argument(
            '--desde-cero',
            action='store_true',
            help='Elimina las salas y períodos sembrados por las migraciones '
                 'antes de aplicar el catálogo, solo si no hay datos operativos.',
        )

    def _cargar_catalogo(self, ruta):
        archivo = Path(ruta)
        if not archivo.is_file():
            raise CommandError(
                f'No se encontró el catálogo "{archivo}". Copia clients/_ejemplo/ '
                'o indica --catalogo con la ruta correcta.'
            )
        try:
            datos = json.loads(archivo.read_text(encoding='utf-8'))
        except (ValueError, UnicodeDecodeError) as error:
            raise CommandError(f'El catálogo no es JSON válido: {error}')
        if not isinstance(datos, dict):
            raise CommandError('El catálogo debe ser un objeto JSON.')
        return datos

    @transaction.atomic
    def handle(self, *args, **options):
        run = options['admin_run'] or os.getenv('ADMIN_INICIAL_RUN', '').strip()
        clave = options['admin_password'] or os.getenv('ADMIN_INICIAL_PASSWORD', '').strip()
        if not run and clave:
            run = 'admin1'
        if bool(run) != bool(clave):
            raise CommandError(
                'Debes indicar --admin-run y --admin-password juntos '
                '(o ninguno de los dos).'
            )

        if options['desde_cero']:
            eventos_bootstrap = _validar_limpieza_desde_cero(run)
            eventos_bootstrap.update(periodo=None)
            Sala.objects.all().delete()
            PeriodoEscolar.objects.all().delete()
            self.stdout.write('Instancia en blanco: catálogo sembrado eliminado.')

        datos = self._cargar_catalogo(options['catalogo'])
        niveles_validos = dict(settings.NIVELES_SALA)
        salas_creadas = 0
        salas_actualizadas = 0

        for fila in datos.get('salas', []):
            numero = str(fila.get('numero', '')).strip().upper()
            nombre = str(fila.get('nombre', '')).strip()
            nivel = str(fila.get('nivel', '')).strip().upper()
            capacidad = fila.get('capacidad')
            orden = fila.get('orden', 0)
            activa = bool(fila.get('activa', True))

            if nivel not in niveles_validos:
                raise CommandError(
                    f'Nivel "{nivel}" de la sala {numero} no está en NIVELES_SALA.'
                )

            existente = Sala.objects.filter(pk=numero).first()
            if existente is not None:
                if not activa and existente.parvulos.filter(activo=True).exists():
                    self.stdout.write(
                        self.style.WARNING(
                            f'Sala {numero} no se desactivó: tiene párvulos activos.'
                        )
                    )
                    continue
                existente.nombre = nombre or existente.nombre
                existente.nivel = nivel
                existente.capacidad = capacidad
                existente.orden = orden
                existente.activa = activa
                existente.save()
                salas_actualizadas += 1
            else:
                try:
                    crear_sala(
                        numero=numero,
                        nombre=nombre,
                        nivel=nivel,
                        capacidad=capacidad,
                        orden=orden,
                        activa=activa,
                    )
                except SalasError as error:
                    raise CommandError(str(error))
                salas_creadas += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Salas: {salas_creadas} creadas, {salas_actualizadas} actualizadas.'
            )
        )

        periodo_datos = datos.get('periodo_inicial') or {}
        anio = periodo_datos.get('anio')
        semestre = periodo_datos.get('semestre')
        if anio and semestre:
            anio = int(anio)
            semestre = int(semestre)
            inicio = date(anio, 1 if semestre == 1 else 7, 1)
            fin = date(anio, 6, 30) if semestre == 1 else date(anio, 12, 31)
            periodo, creado = PeriodoEscolar.objects.get_or_create(
                anio=anio,
                semestre=semestre,
                defaults={'fecha_inicio': inicio, 'fecha_fin': fin},
            )
            activar_periodo(periodo)
            self.stdout.write(
                self.style.SUCCESS(
                    f'Período {periodo.etiqueta} '
                    f'{"creado" if creado else "existente"} y activado.'
                )
            )

        if run and clave:
            if Usuario.objects.filter(username=run).exists():
                self.stdout.write('El administrador inicial ya existe; se omite.')
            else:
                admin = Usuario.objects.create_user(
                    username=run,
                    rut=run,
                    rol=Usuario.Roles.ADMINISTRADOR,
                    password=clave,
                    first_name='Administrador',
                    last_name='Inicial',
                    email=settings.INFO_GUARDERIA.get('email', ''),
                    ultima_confirmacion=timezone.now(),
                )
                registrar_evento(admin, 'CUENTA_CONFIRMADA', DETALLE_ADMIN_INICIAL)
                self.stdout.write(self.style.SUCCESS(f'Administrador {run} creado.'))

        self.stdout.write(
            self.style.SUCCESS('Instancia lista. Revisa el panel ADMIN -> Salas.')
        )
