"""Tests del kit de arranque por cliente (bootstrap_cliente)."""
import json
import tempfile
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook
from django.core.files.uploadedfile import SimpleUploadedFile

from apoderado.models import Apoderado
from docente.models import Parvulo

from .models import EventoAuditoria, ImportacionUsuarios, PeriodoEscolar, Sala, Usuario
from .services.importacion_usuarios import (
    AUTORIZADOS_HEADERS,
    PARVULOS_HEADERS,
    USUARIOS_HEADERS,
)
from .validators import calcular_dv, formatear_rut

ADMIN_RUN = 'admin1'
ADMIN_CLAVE = 'Admin1635*'


def _rut(cuerpo):
    return formatear_rut(cuerpo + calcular_dv(cuerpo))


class BootstrapClienteTest(TestCase):
    """Arranque desde cero, idempotencia y protección de datos existentes."""

    def _catalogo(self, datos):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        ruta = Path(temporal.name) / 'catalogo.json'
        ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
        return str(ruta)

    def _ejecutar(self, **opciones):
        parametros = {'stdout': StringIO()}
        parametros.update(opciones)
        return call_command('bootstrap_cliente', **parametros)

    def test_entorno_migrado_siembra_catalogo_base(self):
        self.assertEqual(Sala.objects.count(), 10)
        self.assertEqual(PeriodoEscolar.objects.count(), 4)
        self.assertEqual(Usuario.objects.count(), 0)

    def test_desde_cero_con_catalogo_vacio_deja_cero_salas_y_solo_admin(self):
        catalogo = self._catalogo({
            'salas': [],
            'periodo_inicial': {'anio': 2026, 'semestre': 2},
        })
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )

        self.assertEqual(Sala.objects.count(), 0)
        self.assertEqual(PeriodoEscolar.objects.count(), 1)
        periodo = PeriodoEscolar.objects.get()
        self.assertEqual((periodo.anio, periodo.semestre, periodo.activo), (2026, 2, True))
        self.assertEqual(Usuario.objects.count(), 1)
        admin = Usuario.objects.get(username=ADMIN_RUN)
        self.assertEqual(admin.rol, Usuario.Roles.ADMINISTRADOR)
        self.assertTrue(admin.check_password(ADMIN_CLAVE))
        self.assertTrue(admin.is_active)

        # El administrador ingresa directo al panel (sin 2FA ni confirmación).
        self.assertTrue(self.client.login(username=ADMIN_RUN, password=ADMIN_CLAVE))
        panel = self.client.get(reverse('administrador:salas'))
        self.assertEqual(panel.status_code, 200)
        self.assertEqual(panel.context['total_salas'], 0)
        self.assertEqual(self.client.get(reverse('administrador:dashboard')).status_code, 200)

        # Segunda ejecución: idempotente.
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )
        self.assertEqual(Sala.objects.count(), 0)
        self.assertEqual(PeriodoEscolar.objects.count(), 1)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_desde_cero_crea_salas_con_codigos_y_nombres_personalizados(self):
        catalogo = self._catalogo({
            'salas': [
                {
                    'numero': 'CUNA-A', 'nombre': 'Sala Cuna Manzanas',
                    'nivel': 'SALA_CUNA', 'capacidad': 12, 'orden': 1,
                },
                {
                    'numero': 'MEDIO-B', 'nombre': 'Nivel Medio Robles',
                    'nivel': 'NIVEL_MEDIO', 'capacidad': 16, 'orden': 2,
                },
            ],
            'periodo_inicial': {'anio': 2027, 'semestre': 1},
        })
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )

        self.assertEqual(Sala.objects.count(), 2)
        cuna = Sala.objects.get(pk='CUNA-A')
        self.assertEqual(cuna.nombre, 'Sala Cuna Manzanas')
        self.assertEqual(cuna.nivel, 'SALA_CUNA')
        self.assertEqual(Sala.objects.get(pk='MEDIO-B').nombre, 'Nivel Medio Robles')
        self.assertEqual(PeriodoEscolar.objects.count(), 1)
        self.assertTrue(PeriodoEscolar.objects.get(anio=2027, semestre=1).activo)

        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )
        self.assertEqual(Sala.objects.count(), 2)
        self.assertEqual(PeriodoEscolar.objects.count(), 1)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_desde_cero_se_rechaza_con_usuarios_adicionales(self):
        catalogo = self._catalogo({'salas': [], 'periodo_inicial': {'anio': 2026, 'semestre': 2}})
        Usuario.objects.create_user(
            username=_rut('97000012'), rut=_rut('97000012'),
            rol=Usuario.Roles.DOCENTE, password='ClaveSegura123!',
        )
        with self.assertRaises(CommandError) as contexto:
            self._ejecutar(
                desde_cero=True, catalogo=catalogo,
                admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
            )
        self.assertIn('sin otros usuarios', str(contexto.exception))
        self.assertEqual(Sala.objects.count(), 10)
        self.assertEqual(PeriodoEscolar.objects.count(), 4)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_desde_cero_se_rechaza_con_apoderados_y_parvulos(self):
        catalogo = self._catalogo({'salas': [], 'periodo_inicial': {'anio': 2026, 'semestre': 2}})
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )
        Apoderado.objects.create(
            rut=_rut('97000013'), nombres='Ana', apellidos='Pérez',
            telefono_contacto='+56911111111',
        )
        with self.assertRaises(CommandError) as contexto:
            self._ejecutar(
                desde_cero=True, catalogo=catalogo,
                admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
            )
        self.assertIn('apoderados', str(contexto.exception))
        self.assertEqual(Sala.objects.count(), 0)
        self.assertEqual(Apoderado.objects.count(), 1)

    def test_desde_cero_se_rechaza_con_importaciones_o_eventos_operativos(self):
        catalogo = self._catalogo({'salas': [], 'periodo_inicial': {'anio': 2026, 'semestre': 2}})
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )
        admin = Usuario.objects.get(username=ADMIN_RUN)
        ImportacionUsuarios.objects.create(
            token='token-prueba', administrador=admin,
            archivo_nombre='carga.xlsx', payload={},
        )
        with self.assertRaises(CommandError) as contexto:
            self._ejecutar(
                desde_cero=True, catalogo=catalogo,
                admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
            )
        self.assertIn('importaciones masivas', str(contexto.exception))
        self.assertEqual(Sala.objects.count(), 0)
        self.assertEqual(ImportacionUsuarios.objects.count(), 1)

        ImportacionUsuarios.objects.all().delete()
        EventoAuditoria.objects.create(usuario=admin, accion='LOGIN', detalle='Acceso')
        with self.assertRaises(CommandError) as contexto:
            self._ejecutar(
                desde_cero=True, catalogo=catalogo,
                admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
            )
        self.assertIn('EventoAuditoria', str(contexto.exception))
        self.assertEqual(EventoAuditoria.objects.count(), 2)

    def test_desde_cero_rechaza_catalogo_con_nivel_invalido_sin_borrar_nada(self):
        catalogo = self._catalogo({
            'salas': [{'numero': 'A1', 'nombre': 'A', 'nivel': 'NO_EXISTE'}],
            'periodo_inicial': {'anio': 2026, 'semestre': 2},
        })
        with self.assertRaises(CommandError) as contexto:
            self._ejecutar(desde_cero=True, catalogo=catalogo)
        self.assertIn('NO_EXISTE', str(contexto.exception))
        self.assertEqual(Sala.objects.count(), 10)
        self.assertEqual(PeriodoEscolar.objects.count(), 4)

    def test_sin_desde_cero_hace_upsert_y_conserva_salas_sembradas(self):
        catalogo = self._catalogo({
            'salas': [
                {'numero': 'A1', 'nombre': 'Sala Cuna Menores', 'nivel': 'SALA_CUNA'},
                {'numero': 'A2', 'nombre': 'Sala Cuna Mayores', 'nivel': 'SALA_CUNA'},
                {'numero': 'B1', 'nombre': 'Nivel Medio', 'nivel': 'NIVEL_MEDIO'},
            ],
            'periodo_inicial': {'anio': 2026, 'semestre': 2},
        })
        self._ejecutar(catalogo=catalogo)
        self.assertEqual(Sala.objects.count(), 13)
        self.assertEqual(PeriodoEscolar.objects.count(), 4)
        self._ejecutar(catalogo=catalogo)
        self.assertEqual(Sala.objects.count(), 13)

    def test_no_desactiva_sala_con_parvulos_activos(self):
        apoderado = Apoderado.objects.create(
            rut=_rut('97000013'), nombres='Ana', apellidos='Pérez',
            telefono_contacto='+56911111111',
        )
        Parvulo.objects.create(
            rut=_rut('97000015'), nombre='Marta', apellido='Titular',
            fecha_nacimiento=date(2020, 5, 1), sala_nivel='NIVEL_MEDIO',
            sala=Sala.objects.get(pk='3'), apoderado_titular=apoderado,
        )
        catalogo = self._catalogo({
            'salas': [{'numero': '3', 'nombre': 'Cambiada', 'nivel': 'NIVEL_MEDIO', 'activa': False}],
        })
        salida = StringIO()
        call_command('bootstrap_cliente', catalogo=catalogo, stdout=salida)
        self.assertIn('no se desactiv', salida.getvalue())
        self.assertTrue(Sala.objects.get(pk='3').activa)
        self.assertEqual(Sala.objects.get(pk='3').nombre, 'Sala 3 · Nivel Medio')

    def test_admin_requiere_run_y_clave_juntos(self):
        catalogo = self._catalogo({'salas': []})
        with self.assertRaises(CommandError):
            self._ejecutar(catalogo=catalogo, admin_run=ADMIN_RUN)
        self.assertFalse(Usuario.objects.exists())

    def test_createsuperuser_crea_admin_confirmado(self):
        admin = Usuario.objects.create_superuser(
            username='admin2', email='a@b.cl', password='ClaveSegura123!'
        )
        self.assertEqual(admin.rol, Usuario.Roles.ADMINISTRADOR)
        self.assertEqual(admin.rut, 'admin2')
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_active)
        self.assertIsNotNone(admin.ultima_confirmacion)
        self.assertFalse(admin.password_temporal)

    def test_createsuperuser_puede_ingresar_al_panel_admin(self):
        Usuario.objects.create_superuser(
            username='admin2', email='a@b.cl', password='ClaveSegura123!'
        )
        self.assertTrue(self.client.login(username='admin2', password='ClaveSegura123!'))
        self.assertEqual(
            self.client.get(reverse('administrador:salas')).status_code, 200
        )

    def test_bootstrap_usa_admin1_por_defecto_cuando_solo_se_da_clave(self):
        catalogo = self._catalogo({'salas': [], 'periodo_inicial': {'anio': 2026, 'semestre': 2}})
        self._ejecutar(
            desde_cero=True, catalogo=catalogo, admin_password=ADMIN_CLAVE
        )
        admin = Usuario.objects.get(username=ADMIN_RUN)
        self.assertEqual(admin.rol, Usuario.Roles.ADMINISTRADOR)
        self.assertEqual(admin.rut, ADMIN_RUN)
        self.assertTrue(self.client.login(username=ADMIN_RUN, password=ADMIN_CLAVE))

    def test_catalogo_inexistente_o_json_invalido_falla(self):
        with self.assertRaises(CommandError):
            self._ejecutar(catalogo='no/existe.json')
        catalogo = self._catalogo({'salas': []})
        Path(catalogo).write_text('{no json', encoding='utf-8')
        with self.assertRaises(CommandError):
            self._ejecutar(catalogo=catalogo)

    def test_carga_masiva_asigna_salas_creadas_desde_cero(self):
        catalogo = self._catalogo({
            'salas': [
                {'numero': 'CUNA-A', 'nombre': 'Sala Cuna Manzanas', 'nivel': 'SALA_CUNA'},
                {'numero': 'MEDIO-B', 'nombre': 'Nivel Medio Robles', 'nivel': 'NIVEL_MEDIO'},
            ],
            'periodo_inicial': {'anio': 2026, 'semestre': 2},
        })
        self._ejecutar(
            desde_cero=True, catalogo=catalogo,
            admin_run=ADMIN_RUN, admin_password=ADMIN_CLAVE,
        )
        self.assertTrue(self.client.login(username=ADMIN_RUN, password=ADMIN_CLAVE))

        docente = _rut('97000012')
        titular = _rut('97000013')
        parvulo = _rut('97000015')
        libro = Workbook()
        libro.remove(libro.active)
        hoja_usuarios = libro.create_sheet('Usuarios')
        hoja_usuarios.append(USUARIOS_HEADERS)
        hoja_usuarios.append([
            docente, 'Rosa', 'Soto', '', '+56911111111',
            'DOCENTE', 'NIVEL_MEDIO', 'MEDIO-B',
        ])
        hoja_usuarios.append([
            titular, 'Ana', 'Pérez', '', '+56922222222',
            'APODERADO', '', '',
        ])
        hoja_parvulos = libro.create_sheet('Párvulos')
        hoja_parvulos.append(PARVULOS_HEADERS)
        hoja_parvulos.append([
            parvulo, 'Marta', 'Pérez', '2020-05-01',
            'SALA_CUNA', 'CUNA-A', titular, '', '', '', '',
        ])
        libro.create_sheet('Autorizados').append(AUTORIZADOS_HEADERS)
        buffer = BytesIO()
        libro.save(buffer)
        archivo = SimpleUploadedFile(
            'carga.xlsx', buffer.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )

        respuesta = self.client.post(
            reverse('administrador:importar_usuarios'), {'archivo': archivo}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('importacion', respuesta.context)
        importacion = ImportacionUsuarios.objects.latest('pk')
        confirmacion = self.client.post(
            reverse('administrador:importar_usuarios_confirmar', args=[importacion.token])
        )
        self.assertEqual(confirmacion.status_code, 302)
        self.assertEqual(Usuario.objects.get(rut=docente).sala_id, 'MEDIO-B')
        self.assertEqual(Parvulo.objects.get(rut=parvulo).sala_id, 'CUNA-A')

    @override_settings(
        NOMBRE_APP='GESPARVU PRUEBA',
        NOMBRE_INSTITUCION='Jardín Las Estrellas',
        NOMBRE_MARCA='GESPARVU PRUEBA Jardín Las Estrellas',
        COLOR_PRIMARY='#2a9d8f',
        COLOR_PRIMARY_RGB='42, 157, 143',
        INFO_GUARDERIA={
            'nombre': 'Jardín Las Estrellas',
            'marca': 'GESPARVU PRUEBA Jardín Las Estrellas',
            'nombre_app': 'GESPARVU PRUEBA',
            'lema': 'Crecemos juntos',
            'descripcion': 'Establecimiento ficticio de pruebas.',
            'direccion': 'Calle Ficticia 123',
            'referencia': '',
            'telefono': '+56900000000',
            'email': 'contacto@ejemplo.test',
            'horario_semana': 'Lunes a viernes',
            'horario_extra': '',
            'mapa_embed_url': '',
            'logo_url': '',
            'hero_url': '',
            'galeria': [],
        },
    )
    def test_perfil_ficticio_se_refleja_en_landing_y_login(self):
        landing = self.client.get(reverse('administrador:landing'))
        login = self.client.get(reverse('administrador:login'))
        for respuesta in (landing, login):
            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, 'Jardín Las Estrellas')
            self.assertNotContains(respuesta, 'Peumay')
        landing_html = landing.content.decode('utf-8', errors='ignore')
        self.assertIn('#2a9d8f', landing_html)
