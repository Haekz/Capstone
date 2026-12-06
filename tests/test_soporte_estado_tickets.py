"""Tickets sin asignar en Mis tickets de soporte, cambio de estado y visibilidad para el usuario."""

from django.test import TestCase
from django.urls import reverse

from alumnos.roles import PROFESOR
from apoderados.models import Apoderado
from soporte.models import Ticket
from soporte.tickets import abrir_reporte
from tests.test_apoderados import crear_agente, crear_apoderado, entrar_soporte
from tests.test_especialidad import crear_profesor
from tests.test_resenas import entrar
from tests.test_soporte_reportes import crear_alumno_adulto


class SoporteEstadoYMisTicketsTests(TestCase):

    def setUp(self):
        self.profesor = crear_profesor('33333333-3', 'profe@demo.cl', None)
        self.alumno = crear_alumno_adulto('44444444-4')
        self.apoderado = crear_apoderado('55555555-5', Apoderado.VERIFICADO)

        # Tickets creados antes de que exista el agente de soporte -> quedan Sin asignar
        self.t_prof = abrir_reporte(self.profesor.user, Ticket.CLASES, 'Problema live', 'No inicia.')
        self.t_alum = abrir_reporte(self.alumno.user, Ticket.PAGOS, 'Cobro doble', 'Detalle.')
        self.t_apod = abrir_reporte(self.apoderado.user, Ticket.OTRO, 'Consulta tutor', 'Ayuda.')

        self.lider = crear_agente('20202020-2', lider=True)

    def test_tickets_sin_asignar_aparecen_en_mis_tickets_de_soporte_y_puede_responder(self):
        entrar_soporte(self.client, self.lider)
        panel = self.client.get(reverse('panel_soporte'))
        self.assertContains(panel, 'Problema live')
        self.assertContains(panel, 'Cobro doble')
        self.assertContains(panel, 'Consulta tutor')

        # Soporte puede entrar y responder al ticket del profesor aunque estuviera sin asignar
        url_reporte = reverse('soporte_reporte', args=[self.t_prof.pk])
        self.assertEqual(self.client.get(url_reporte).status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url_reporte, {'texto': 'Ya lo estamos revisando.'})

        self.t_prof.refresh_from_db()
        self.assertEqual(self.t_prof.asignado, self.lider)
        self.assertTrue(self.t_prof.mensajes.filter(texto='Ya lo estamos revisando.', de_soporte=True).exists())

    def test_soporte_cambia_estado_y_usuario_lo_ve_en_su_ticket(self):
        entrar_soporte(self.client, self.lider)
        url_estado = reverse('soporte_cambiar_estado', args=[self.t_prof.pk])

        # Cambiar a En progreso
        self.client.post(url_estado, {'estado_gestion': Ticket.EN_PROGRESO})
        self.t_prof.refresh_from_db()
        self.assertEqual(self.t_prof.estado_revision, Ticket.EN_PROGRESO)
        self.assertEqual(self.t_prof.estado, Ticket.ABIERTO)

        entrar(self.client, self.profesor, PROFESOR)
        self.assertContains(self.client.get(reverse('mis_tickets')), 'En progreso')
        self.assertContains(self.client.get(reverse('mi_ticket', args=[self.t_prof.pk])), 'En progreso')

        # Cambiar a Solucionado
        entrar_soporte(self.client, self.lider)
        self.client.post(url_estado, {'estado_gestion': Ticket.SOLUCIONADO})
        self.t_prof.refresh_from_db()
        self.assertEqual(self.t_prof.estado_revision, Ticket.SOLUCIONADO)
        self.assertEqual(self.t_prof.estado, Ticket.CERRADO)

        entrar(self.client, self.profesor, PROFESOR)
        self.assertContains(self.client.get(reverse('mis_tickets')), 'Solucionado')
        self.assertContains(self.client.get(reverse('mi_ticket', args=[self.t_prof.pk])), 'Solucionado')

        # Volver a Pendiente
        entrar_soporte(self.client, self.lider)
        self.client.post(url_estado, {'estado_gestion': Ticket.PENDIENTE})
        self.t_prof.refresh_from_db()
        self.assertEqual(self.t_prof.estado_revision, Ticket.PENDIENTE)
        self.assertEqual(self.t_prof.estado, Ticket.ABIERTO)

        entrar(self.client, self.profesor, PROFESOR)
        self.assertContains(self.client.get(reverse('mi_ticket', args=[self.t_prof.pk])), 'Pendiente')
