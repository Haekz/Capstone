"""El usuario admin puede revisar los tickets enviados por profesores."""

from django.test import TestCase
from django.urls import reverse

from alumnos.roles import ADMIN, PROFESOR
from soporte.models import Ticket
from soporte.tickets import abrir_reporte, agregar_mensaje, cerrar_tickets
from tests.test_especialidad import crear_profesor
from tests.test_resenas import entrar
from tests.test_retiros import crear_admin, entrar_admin
from tests.test_soporte_reportes import crear_alumno_adulto


class AdminTicketsProfesoresTests(TestCase):

    def setUp(self):
        self.admin, self.tutor = crear_admin()
        self.profesor = crear_profesor('33333333-3', 'profe@demo.cl', None)
        self.alumno = crear_alumno_adulto('44444444-4')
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
            'Detalle privado del alumno.',
        )

    def test_solo_admin_accede_a_tickets_profesores(self):
        url_lista = reverse('tickets_profesores')
        url_detalle = reverse('ver_ticket_profesor', args=[self.ticket_prof.pk])
        for url in (url_lista, url_detalle):
            resp = self.client.get(url)
            self.assertNotEqual(resp.status_code, 200)

        entrar(self.client, self.profesor, PROFESOR)
        for url in (url_lista, url_detalle):
            resp = self.client.get(url)
            self.assertNotEqual(resp.status_code, 200)

    def test_admin_lista_y_filtra_tickets_de_profesores(self):
        cerrado = abrir_reporte(self.profesor.user, Ticket.TECNICO, 'Audio cortado', 'Ya se resolvió.')
        cerrar_tickets(Ticket.objects.filter(pk=cerrado.pk))

        entrar_admin(self.client, self.admin, self.tutor)
        resp = self.client.get(reverse('tickets_profesores'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Cambio de horario semanal')
        self.assertContains(resp, 'Audio cortado')
        self.assertNotContains(resp, 'Cobro duplicado')

        resp_abiertos = self.client.get(reverse('tickets_profesores'), {'estado': 'abierto'})
        self.assertContains(resp_abiertos, 'Cambio de horario semanal')
        self.assertNotContains(resp_abiertos, 'Audio cortado')

        resp_cerrados = self.client.get(reverse('tickets_profesores'), {'estado': 'cerrado'})
        self.assertContains(resp_cerrados, 'Audio cortado')
        self.assertNotContains(resp_cerrados, 'Cambio de horario semanal')

    def test_admin_ve_detalle_y_conversacion_de_ticket_profesor(self):
        agregar_mensaje(self.ticket_prof, self.profesor.user, '¿Lo podemos ver hoy?', de_soporte=False)
        entrar_admin(self.client, self.admin, self.tutor)

        resp = self.client.get(reverse('ver_ticket_profesor', args=[self.ticket_prof.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Cambio de horario semanal')
        self.assertContains(resp, 'Necesito ajustar mis bloques de los jueves.')
        self.assertContains(resp, '¿Lo podemos ver hoy?')

    def test_admin_no_puede_ver_ticket_de_alumno_por_esta_vista(self):
        entrar_admin(self.client, self.admin, self.tutor)
        resp = self.client.get(reverse('ver_ticket_profesor', args=[self.ticket_alum.pk]))
        self.assertEqual(resp.status_code, 404)
