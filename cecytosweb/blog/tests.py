from datetime import date
from decimal import Decimal
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import (Alumno, Asistencia, Calificacion, CrearComentario, Docente, Justificante,
                     Materia, Reporte, Retardo, Tutor)

CLAVE = 'Clave-Segura-2026'


class PaginasPublicasTests(TestCase):
    def test_cargan(self):
        for nombre in ('index', 'bienvenida', 'login', 'registro', 'registrar_alumno',
                       'registrar_docente', 'registrar_tutor'):
            with self.subTest(nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)


class RegistroTests(TestCase):
    def test_alumno_entra_a_su_panel(self):
        respuesta = self.client.post(reverse('registrar_alumno'), {
            'username': 'alumno1', 'password1': CLAVE, 'password2': CLAVE,
            'num_control_alumno': 'A001', 'nombre_alumno': 'Alumno Uno',
            'edad_alumno': 16, 'grado_alumno': 3, 'grupo_alumno': '306',
            'correo_alumno': 'alumno1@example.com',
        }, follow=True)
        self.assertTemplateUsed(respuesta, 'blog/panel_alumno.html')

    def test_docente_queda_pendiente(self):
        self.client.post(reverse('registrar_docente'), {
            'username': 'profe', 'password1': CLAVE, 'password2': CLAVE,
            'nombre_docente': 'Profe', 'correo_docente': 'profe@example.com',
        })
        self.assertFalse(User.objects.get(username='profe').is_active)


class PermisosTests(TestCase):
    def setUp(self):
        usuario = User.objects.create_user('profe', password=CLAVE)
        self.docente = Docente.objects.create(
            usuario=usuario, nombre_docente='Profe', correo_docente='profe@example.com')
        alumno = Alumno.objects.create(
            num_control_alumno='A001', nombre_alumno='Alumno Uno', edad_alumno=16,
            grado_alumno=3, grupo_alumno='306', correo_alumno='a1@example.com')
        self.reporte = Reporte.objects.create(
            titulo_reporte='Retardo', alumno_reporte=alumno,
            docente_reporte=self.docente, motivo_reporte='Llegó tarde')
        usuario_tutor = User.objects.create_user('tutor', password=CLAVE)
        self.tutor = Tutor.objects.create(
            usuario=usuario_tutor, nombre_tutor='Tutor', correo_tutor='t@example.com')

    def test_sin_sesion_va_al_login(self):
        respuesta = self.client.get(reverse('panel_admin'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('login'), respuesta.url)

    def test_docente_no_entra_a_administrativo(self):
        self.client.login(username='profe', password=CLAVE)
        self.assertEqual(self.client.get(reverse('panel_admin')).status_code, 403)

    def test_tutor_solo_ve_a_sus_alumnos(self):
        self.client.login(username='tutor', password=CLAVE)
        url = reverse('reporte_detalle', args=[self.reporte.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.tutor.alumnos.add(self.reporte.alumno_reporte)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_paneles_cargan(self):
        User.objects.create_superuser('jefe', password=CLAVE)
        for usuario, panel in (('profe', 'panel_maestro'), ('tutor', 'panel_tutor'),
                               ('jefe', 'panel_admin')):
            with self.subTest(panel):
                self.client.login(username=usuario, password=CLAVE)
                self.assertEqual(self.client.get(reverse(panel)).status_code, 200)


class FuncionesDeAsistenciaTests(TestCase):
    def setUp(self):
        self.usuario_alumno = User.objects.create_user('alu', password=CLAVE)
        self.alumno = Alumno.objects.create(
            usuario=self.usuario_alumno, num_control_alumno='A001', nombre_alumno='Alumno Uno',
            edad_alumno=16, grado_alumno=3, grupo_alumno='306', correo_alumno='a1@example.com')
        usuario_docente = User.objects.create_user('profe', password=CLAVE)
        self.docente = Docente.objects.create(
            usuario=usuario_docente, nombre_docente='Profe', correo_docente='profe@example.com')
        self.materia = Materia.objects.create(nombre='Inglés', semestre=3)

    def test_paginas_del_alumno_cargan(self):
        self.client.login(username='alu', password=CLAVE)
        for nombre in ('panel_alumno', 'calificaciones', 'notificaciones',
                       'calendario', 'perfil', 'perfil_editar',
                       'crear_comentario'):
            with self.subTest(nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)
        self.assertEqual(self.client.get(reverse('justificar_faltas')).status_code, 403)

    def test_alumno_envia_comentario_visible_para_admin(self):
        self.client.login(username='alu', password=CLAVE)
        respuesta = self.client.post(reverse('crear_comentario'), {
            'mensaje': 'Tengo una sugerencia.',
        }, follow=True)

        comentario = CrearComentario.objects.get()
        self.assertEqual(comentario.alumno, self.alumno)
        self.assertContains(respuesta, 'Tengo una sugerencia.')

        administrador = User.objects.create_superuser('jefe', password=CLAVE)
        self.client.force_login(administrador)
        respuesta_admin = self.client.get(reverse('panel_admin'))
        self.assertContains(respuesta_admin, 'Tengo una sugerencia.')
        self.assertContains(respuesta_admin, 'Alumno Uno')

    def test_docente_no_puede_enviar_comentarios_de_alumno(self):
        self.client.login(username='profe', password=CLAVE)
        self.assertEqual(self.client.get(reverse('crear_comentario')).status_code, 403)

    def test_paginas_del_docente_cargan(self):
        self.client.login(username='profe', password=CLAVE)
        for nombre in ('panel_maestro', 'alumnos', 'asistencia', 'avisos',
                       'crear_reporte', 'crear_retardo'):
            with self.subTest(nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)
        self.assertEqual(self.client.get(reverse('alumno_detalle', args=['A001'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('calificar_alumno', args=['A001'])).status_code, 200)

    def test_docente_registra_falta_y_se_notifica(self):
        self.client.login(username='profe', password=CLAVE)
        self.client.post(reverse('asistencia'), {
            'grupo': '306', 'materia': self.materia.pk, 'fecha': '2026-11-27', 'al_A001': 'falta',
        })
        self.assertEqual(Asistencia.objects.get().estado, 'falta')
        self.assertEqual(self.usuario_alumno.notificaciones.count(), 1)

    def test_docente_genera_retardo(self):
        self.client.login(username='profe', password=CLAVE)
        self.client.post(reverse('crear_retardo'), {
            'alumno': 'A001', 'hora_llegada': '08:15', 'motivo': 'Tráfico',
        })
        retardo = Retardo.objects.get()
        self.assertEqual(retardo.docente, self.docente)

    def test_docente_envia_justificante_con_comprobante(self):
        self.client.login(username='profe', password=CLAVE)
        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                respuesta = self.client.post(reverse('justificar_faltas'), {
                    'alumno': 'A001',
                    'fecha_falta': '2020-01-01',
                    'fecha_fin_falta': '',
                    'motivo': 'Enfermedad',
                    'comprobante': SimpleUploadedFile(
                        'comprobante.pdf', b'contenido de prueba', content_type='application/pdf'),
                })

        justificante = Justificante.objects.get()
        self.assertEqual(justificante.alumno, self.alumno)
        self.assertEqual(justificante.estado, Justificante.Estado.PENDIENTE)
        self.assertTrue(justificante.comprobante.name.endswith('comprobante.pdf'))
        self.assertRedirects(
            respuesta, reverse('alumno_detalle', args=[self.alumno.pk]), fetch_redirect_response=False)

    def test_tutor_no_puede_enviar_justificante(self):
        self.client.login(username='tutor', password=CLAVE)
        self.assertEqual(self.client.get(reverse('justificar_faltas')).status_code, 403)

    def test_alumno_no_genera_retardos_ni_reportes(self):
        self.client.login(username='alu', password=CLAVE)
        self.assertEqual(self.client.get(reverse('crear_retardo')).status_code, 403)
        self.assertEqual(self.client.get(reverse('crear_reporte')).status_code, 403)

    def test_docente_no_entra_a_materias(self):
        self.client.login(username='profe', password=CLAVE)
        self.assertEqual(self.client.get(reverse('materias')).status_code, 403)

    def test_tutor_se_vincula_con_numero_de_control(self):
        self.client.post(reverse('registrar_tutor'), {
            'username': 'tutor1', 'password1': CLAVE, 'password2': CLAVE,
            'nombre_tutor': 'Tutor Uno', 'correo_tutor': 't1@example.com',
            'num_control_hijo': 'A001',
        })
        self.assertTrue(Tutor.objects.get().alumnos.filter(pk='A001').exists())

    def test_tutor_con_numero_de_control_inexistente(self):
        respuesta = self.client.post(reverse('registrar_tutor'), {
            'username': 'tutor1', 'password1': CLAVE, 'password2': CLAVE,
            'nombre_tutor': 'Tutor Uno', 'correo_tutor': 't1@example.com',
            'num_control_hijo': 'NOEXISTE',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Tutor.objects.exists())

    def test_total_de_calificacion(self):
        c = Calificacion(parcial1=Decimal('8'), parcial2=Decimal('9'), parcial3=Decimal('10'))
        self.assertEqual(c.total, Decimal('9.0'))
        self.assertIsNone(Calificacion().total)

    def test_justificante_imprimible_solo_para_su_dueno(self):
        justificante = Justificante.objects.create(
            alumno=self.alumno, fecha_falta=date(2026, 11, 20), motivo='Enfermo')
        url = reverse('justificante_imprimir', args=[justificante.pk])
        self.client.login(username='alu', password=CLAVE)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        otro = User.objects.create_user('alu2', password=CLAVE)
        Alumno.objects.create(
            usuario=otro, num_control_alumno='A002', nombre_alumno='Alumno Dos', edad_alumno=16,
            grado_alumno=3, grupo_alumno='306', correo_alumno='a2@example.com')
        self.client.login(username='alu2', password=CLAVE)
        self.assertEqual(self.client.get(url).status_code, 403)
