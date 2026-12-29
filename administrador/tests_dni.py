"""Pruebas del soporte opcional de DNI/pasaporte para nacionalidad extranjera."""
from datetime import date
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from PIL import Image

from apoderado.models import Apoderado
from docente.models import Parvulo

from .forms import ParvuloAdminForm, RegistroApoderadoForm
from .services.importacion_usuarios import (
    generar_plantilla,
    parsear_archivo,
    validar_filas,
)
from .models import Sala, Usuario
from .validators import validar_identificador


def _foto_png():
    buffer = BytesIO()
    Image.new('RGB', (1, 1), 'white').save(buffer, format='PNG')
    return SimpleUploadedFile('foto.png', buffer.getvalue(), content_type='image/png')


class IdentificadorExtranjeroTest(TestCase):
    """PERMITIR_DNI=False conserva módulo 11; True habilita DNI solo para extranjeros."""

    def test_por_defecto_se_rechaza_dni_aun_con_nacionalidad_extranjera(self):
        with self.assertRaises(ValidationError):
            validar_identificador('AB1234567', 'VENEZOLANA')

    @override_settings(PERMITIR_DNI=True)
    def test_dni_acepta_nacionalidad_extranjera_explicita(self):
        self.assertEqual(
            validar_identificador(' ab-1234567 ', 'VENEZOLANA'),
            'AB1234567',
        )

    @override_settings(PERMITIR_DNI=True)
    def test_chilena_y_no_informada_siguen_exigiendo_run_valido(self):
        for nacionalidad in ('CHILENA', 'NO_INFORMADA', None):
            with self.subTest(nacionalidad=nacionalidad):
                with self.assertRaises(ValidationError):
                    validar_identificador('AB1234567', nacionalidad)

    @override_settings(PERMITIR_DNI=True)
    def test_registro_de_apoderado_extranjero_con_dni(self):
        formulario = RegistroApoderadoForm(data={
            'rut': 'AB1234567',
            'first_name': 'María',
            'last_name': 'Rojas',
            'email': 'maria@ejemplo.cl',
            'telefono': '+56912345678',
            'password1': 'ClaveSegura123!',
            'password2': 'ClaveSegura123!',
            'nacionalidad': 'VENEZOLANA',
        }, files={'foto': _foto_png()})
        self.assertTrue(formulario.is_valid(), formulario.errors)
        usuario = formulario.save()
        self.assertEqual(usuario.rut, 'AB1234567')
        self.assertEqual(usuario.username, 'AB1234567')
        perfil = Apoderado.objects.get(usuario=usuario)
        self.assertEqual(perfil.rut, 'AB1234567')
        self.assertEqual(perfil.nacionalidad, 'VENEZOLANA')

    @override_settings(PERMITIR_DNI=True)
    def test_ingreso_con_dni_y_normalizacion_de_espacios(self):
        admin = Usuario.objects.create_user(
            username='admin-dni', rut='11111111-1',
            rol=Usuario.Roles.ADMINISTRADOR, password='ClaveSegura123!',
        )
        usuario_dni = Usuario.objects.create_user(
            username='AB1234567', rut='AB1234567',
            rol=Usuario.Roles.APODERADO, password='ClaveSegura123!',
            ultima_confirmacion=timezone.now(),
        )
        self.client.force_login(admin)
        self.client.logout()
        respuesta = self.client.post(reverse('administrador:login'), {
            'username': 'AB1234567', 'password': 'ClaveSegura123!',
        })
        self.assertRedirects(
            respuesta, reverse('apoderado:dashboard'), fetch_redirect_response=False
        )
        self.assertEqual(int(self.client.session['_auth_user_id']), usuario_dni.pk)

    @override_settings(PERMITIR_DNI=True)
    def test_parvulo_extranjero_con_dni_en_formulario_admin(self):
        usuario_apoderado = Usuario.objects.create_user(
            username='22222222-2', rut='22222222-2',
            rol=Usuario.Roles.APODERADO, password='ClaveSegura123!',
        )
        apoderado = Apoderado.objects.create(
            usuario=usuario_apoderado,
            rut='22222222-2', nombres='Ana', apellidos='Pérez',
            telefono_contacto='+56912345678', es_titular=True,
        )
        formulario = ParvuloAdminForm(data={
            'rut': 'DNI987654',
            'nombre': 'Sofía',
            'apellido': 'Rojas',
            'fecha_nacimiento': '2021-03-10',
            'nacionalidad': 'VENEZOLANA',
            'sala_nivel': 'NIVEL_MEDIO',
            'sala': Sala.objects.get(pk='3').pk,
            'estado_actual': Parvulo.Estados.AUSENTE,
            'apoderado_titular': apoderado.pk,
        })
        self.assertTrue(formulario.is_valid(), formulario.errors)
        parvulo = formulario.save()
        self.assertEqual(parvulo.rut, 'DNI987654')
        self.assertEqual(parvulo.nacionalidad, 'VENEZOLANA')

    @override_settings(PERMITIR_DNI=True)
    def test_importacion_excel_acepta_dni_con_nacionalidad_extranjera(self):
        libro = load_workbook(generar_plantilla())
        usuarios = libro['Usuarios']
        usuarios.delete_rows(2, usuarios.max_row - 1)
        usuarios.append([
            'AB1234567', 'María', 'Rojas', 'maria@ejemplo.cl', '+56912345678',
            'APODERADO', '', '', 'ACTIVA', '', 'Apoderado123!', 'Venezolana',
        ])
        parvulos = libro['Párvulos']
        parvulos.delete_rows(2, parvulos.max_row - 1)
        parvulos.append([
            'DNI987654', 'Sofía', 'Rojas', '2021-03-10', 'NIVEL_MEDIO', '3',
            'AB1234567', '', '', '', '', 'Venezolana',
        ])
        autorizados = libro['Autorizados']
        autorizados.delete_rows(2, autorizados.max_row - 1)
        archivo = BytesIO()
        libro.save(archivo)
        archivo.seek(0)

        payload, errores_parseo = parsear_archivo(archivo)
        self.assertEqual(errores_parseo, [])
        payload_validado, errores = validar_filas(payload)
        self.assertEqual(errores, [])
        self.assertEqual(payload_validado['usuarios'][0]['run'], 'AB1234567')
        self.assertEqual(payload_validado['parvulos'][0]['run'], 'DNI987654')
