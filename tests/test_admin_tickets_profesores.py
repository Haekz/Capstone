"""El usuario admin puede revisar los tickets enviados por alumnos, profesores y apoderados/tutores."""

from django.test import TestCase
from django.urls import reverse

from alumnos.roles import PROFESOR
from apoderados.models import Apoderado
from soporte.models import Ticket
from soporte.tickets import abrir_reporte, agregar_mensaje, cerrar_tickets
from tests.test_apoderados import crear_apoderado
from tests.test_especialidad import crear_profesor
from tests.test_resenas import entrar
from tests.test_retiros import crear_admin, entrar_admin
from tests.test_soporte_reportes import crear_alumno_adulto


class AdminTicketsUsuariosTests(TestCase):

    def setUp(self):
        self.admin, self.tutor = crear_admin()
        self.profesor = crear_profesor('33333333-3', 'profe@demo.cl', None)
        self.alumno = crear_alumno_adulto('44444444-4')
        self.apoderado = crear_apoderado('55555555-5', Apoderado.VERIFICADO)
        self.ticket_prof = abrir_reporte(
            self.profesor.user,
            Ticket.HORARIO,
            'Cambio de horario semanal',
            'Necesito ajustar mis bloques de los jueves.',
        )
        self.ticket_alum = abrir_reporte(
            self.alumno.user,
            Ticket.PAGOS,
            'Cobro duplicado',
            'Detalle del alumno.',
        )
        self.ticket_apod = abrir_reporte(
            self.apoderado.user,
            Ticket.CLASES,
            'Consulta del tutor',
            'Duda sobre la clase de mi hijo.',
        )

    def test_solo_admin_accede_a_tickets(self):
        for url in (
            reverse('tickets_admin'),
            reverse('tickets_profesores'),
            reverse('ver_ticket_admin', args=[self.ticket_prof.pk]),
            reverse('ver_ticket_profesor', args=[self.ticket_prof.pk]),
        ):
            self.assertNotEqual(self.client.get(url).status_code, 200)

        entrar(self.client, self.profesor, PROFESOR)
        for url in (
            reverse('tickets_admin'),
            reverse('tickets_profesores'),
            reverse('ver_ticket_admin', args=[self.ticket_prof.pk]),
        ):
            self.assertNotEqual(self.client.get(url).status_code, 200)

    def test_admin_ve_tickets_separados_por_alumno_profesor_y_tutor(self):
        entrar_admin(self.client, self.admin, self.tutor)

        resp_todos = self.client.get(reverse('tickets_admin'))
        self.assertEqual(resp_todos.status_code, 200)
        self.assertContains(resp_todos, 'Cambio de horario semanal')
        self.assertContains(resp_todos, 'Cobro duplicado')
        self.assertContains(resp_todos, 'Consulta del tutor')

        resp_alum = self.client.get(reverse('tickets_admin'), {'tipo': 'alumno'})
        self.assertContains(resp_alum, 'Cobro duplicado')
        self.assertNotContains(resp_alum, 'Cambio de horario semanal')
        self.assertNotContains(resp_alum, 'Consulta del tutor')

        resp_prof = self.client.get(reverse('tickets_admin'), {'tipo': 'profesor'})
        self.assertContains(resp_prof, 'Cambio de horario semanal')
        self.assertNotContains(resp_prof, 'Cobro duplicado')
        self.assertNotContains(resp_prof, 'Consulta del tutor')

        resp_apod = self.client.get(reverse('tickets_admin'), {'tipo': 'apoderado'})
        self.assertContains(resp_apod, 'Consulta del tutor')
        self.assertNotContains(resp_apod, 'Cobro duplicado')
        self.assertNotContains(resp_apod, 'Cambio de horario semanal')

    def test_admin_filtra_por_estado_y_ve_detalle(self):
        cerrar_tickets(Ticket.objects.filter(pk=self.ticket_alum.pk))
        agregar_mensaje(self.ticket_prof, self.profesor.user, '¿Lo podemos ver hoy?', de_soporte=False)
        entrar_admin(self.client, self.admin, self.tutor)

        resp_abiertos = self.client.get(reverse('tickets_admin'), {'estado': 'abierto'})
        self.assertContains(resp_abiertos, 'Cambio de horario semanal')
        self.assertNotContains(resp_abiertos, 'Cobro duplicado')

        resp_cerrados = self.client.get(reverse('tickets_admin'), {'estado': 'cerrado'})
        self.assertContains(resp_cerrados, 'Cobro duplicado')
        self.assertNotContains(resp_cerrados, 'Cambio de horario semanal')

        for pk, texto in (
            (self.ticket_prof.pk, '¿Lo podemos ver hoy?'),
            (self.ticket_alum.pk, 'Detalle del alumno.'),
            (self.ticket_apod.pk, 'Duda sobre la clase de mi hijo.'),
        ):
            resp = self.client.get(reverse('ver_ticket_admin', args=[pk]))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, texto)

    def test_ruta_tickets_profesores_sigue_filtrando_solo_profesores(self):
        entrar_admin(self.client, self.admin, self.tutor)
        resp = self.client.get(reverse('tickets_profesores'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Cambio de horario semanal')
        self.assertNotContains(resp, 'Cobro duplicado')
        self.assertEqual(self.client.get(reverse('ver_ticket_profesor', args=[self.ticket_alum.pk])).status_code, 404)
