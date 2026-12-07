"""Pruebas de tiempo real (AJAX y polling) para tickets de soporte y usuarios."""

from django.test import TestCase
from django.urls import reverse

from alumnos.roles import PROFESOR
from soporte.models import Ticket
from soporte.tickets import abrir_reporte, agregar_mensaje
from tests.test_apoderados import crear_agente, entrar, entrar_soporte
from tests.test_especialidad import crear_profesor
from tests.test_resenas import entrar as entrar_rol
from tests.test_soporte_reportes import crear_alumno_adulto

AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}


class TicketsTiempoRealTests(TestCase):

    def setUp(self):
        self.agente = crear_agente('10101010-1', *Ticket.DE_USUARIOS)
        self.otro_agente = crear_agente('12121212-1', *Ticket.DE_USUARIOS)
        self.lider = crear_agente('20202020-2', lider=True)
        self.alumno = crear_alumno_adulto('18181818-1')
        self.otro_alumno = crear_alumno_adulto('19191919-1')
        self.profesor = crear_profesor('33333333-3', 'profe@demo.cl', None)
        self.ticket = abrir_reporte(self.alumno.user, Ticket.PAGOS, 'Cobro duplicado', 'Detalle inicial.')

    def test_usuario_responde_por_ajax_y_soporte_recibe_por_polling(self):
        entrar(self.client, self.alumno.user, alumno_id=self.alumno.id_alumno)
        url_usuario = reverse('mi_ticket', args=[self.ticket.pk])
        resp = self.client.post(url_usuario, {'texto': 'Adjunto comprobante'}, **AJAX)
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertTrue(datos['success'])
        self.assertEqual(datos['mensaje']['texto'], 'Adjunto comprobante')
        self.assertEqual(datos['mensaje']['autor'], 'Tú')
        msg_id = datos['mensaje']['id']

        # Soporte consulta actualizaciones
        entrar_soporte(self.client, self.agente)
        url_act = reverse('soporte_reporte_actualizaciones', args=[self.ticket.pk])
        poll_todo = self.client.get(url_act, **AJAX)
        self.assertEqual(poll_todo.status_code, 200)
        self.assertEqual(len(poll_todo.json()['mensajes']), 1)
        self.assertEqual(poll_todo.json()['mensajes'][0]['texto'], 'Adjunto comprobante')

        # Con despues=msg_id ya no repite el mensaje
        poll_vacio = self.client.get(url_act, {'despues': msg_id}, **AJAX)
        self.assertEqual(poll_vacio.json()['mensajes'], [])

    def test_soporte_responde_cambia_estado_y_cierra_por_ajax(self):
        entrar_soporte(self.client, self.agente)
        url_estado = reverse('soporte_cambiar_estado', args=[self.ticket.pk])
        resp_estado = self.client.post(url_estado, {'estado_gestion': Ticket.EN_PROGRESO}, **AJAX)
        self.assertEqual(resp_estado.status_code, 200)
        self.assertEqual(resp_estado.json()['estado_gestion'], Ticket.EN_PROGRESO)
        self.assertEqual(resp_estado.json()['estado_display'], 'En progreso')

        # El usuario ve el cambio de estado y la nueva respuesta por polling
        url_soporte = reverse('soporte_reporte', args=[self.ticket.pk])
        resp_msg = self.client.post(url_soporte, {'texto': 'Ya lo corregimos.', 'cerrar': 'on'}, **AJAX)
        self.assertEqual(resp_msg.status_code, 200)
        datos_msg = resp_msg.json()
        self.assertTrue(datos_msg['success'])
        self.assertFalse(datos_msg['abierto'])
        self.assertEqual(datos_msg['estado_display'], 'Solucionado')

        entrar(self.client, self.alumno.user, alumno_id=self.alumno.id_alumno)
        poll_usr = self.client.get(reverse('mi_ticket_actualizaciones', args=[self.ticket.pk]), **AJAX)
        self.assertEqual(poll_usr.status_code, 200)
        datos_usr = poll_usr.json()
        self.assertFalse(datos_usr['abierto'])
        self.assertEqual(datos_usr['estado_display'], 'Solucionado')
        self.assertEqual(datos_usr['mensajes'][0]['autor'], 'Equipo de soporte LBWUS')

    def test_permisos_en_actualizaciones(self):
        entrar(self.client, self.otro_alumno.user, alumno_id=self.otro_alumno.id_alumno)
        resp = self.client.get(reverse('mi_ticket_actualizaciones', args=[self.ticket.pk]), **AJAX)
        self.assertEqual(resp.status_code, 404)

    def test_panel_soporte_y_mis_tickets_actualizaciones_con_version(self):
        entrar_soporte(self.client, self.lider)
        url_panel = reverse('panel_soporte_actualizaciones')
        r1 = self.client.get(url_panel, **AJAX)
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertTrue(d1['cambio'])
        self.assertIn('Cobro duplicado', d1['abiertos_html'])

        # Misma version -> cambio=False
        r2 = self.client.get(url_panel, {'v': d1['v']}, **AJAX)
        self.assertFalse(r2.json()['cambio'])

        # Reasignacion por AJAX cambia version
        r_reasignar = self.client.post(
            reverse('soporte_reasignar', args=[self.ticket.pk]),
            {'agente': self.otro_agente.pk},
            **AJAX,
        )
        self.assertEqual(r_reasignar.status_code, 200)
        self.assertTrue(r_reasignar.json()['success'])

        r3 = self.client.get(url_panel, {'v': d1['v']}, **AJAX)
        self.assertTrue(r3.json()['cambio'])

        # Mis tickets del profesor tambien detectan cambios con version
        t_prof = abrir_reporte(self.profesor.user, Ticket.CLASES, 'Live caido', 'Ayuda')
        entrar_rol(self.client, self.profesor, PROFESOR)
        url_mis = reverse('mis_tickets_actualizaciones')
        m1 = self.client.get(url_mis, **AJAX).json()
        self.assertTrue(m1['cambio'])
        self.assertIn('Live caido', m1['html'])
        m2 = self.client.get(url_mis, {'v': m1['v']}, **AJAX).json()
        self.assertFalse(m2['cambio'])

        agregar_mensaje(t_prof, self.agente.user, 'Revisado', de_soporte=True)
        m3 = self.client.get(url_mis, {'v': m1['v']}, **AJAX).json()
        self.assertTrue(m3['cambio'])

        # Una segunda respuesta tambien cambia la version aunque respondido ya estuviera marcado
        agregar_mensaje(t_prof, self.agente.user, 'Seguimiento', de_soporte=True)
        m4 = self.client.get(url_mis, {'v': m3['v']}, **AJAX).json()
        self.assertTrue(m4['cambio'])

    def test_profesor_ve_respuestas_y_estado_en_mi_ticket_actualizaciones(self):
        t_prof = abrir_reporte(self.profesor.user, Ticket.CLASES, 'Conducta en clase', 'Detalle')
        entrar_rol(self.client, self.profesor, PROFESOR)

        url_act = reverse('mi_ticket_actualizaciones', args=[t_prof.pk])
        r0 = self.client.get(url_act, {'despues': 0}, **AJAX)
        self.assertEqual(r0.status_code, 200)
        self.assertEqual(r0.json()['mensajes'], [])

        agregar_mensaje(t_prof, self.agente.user, 'Estamos revisando el caso', de_soporte=True)
        r1 = self.client.get(url_act, {'despues': 0}, **AJAX)
        self.assertEqual(r1.status_code, 200)
        datos = r1.json()
        self.assertEqual(len(datos['mensajes']), 1)
        self.assertEqual(datos['mensajes'][0]['texto'], 'Estamos revisando el caso')
        self.assertEqual(datos['mensajes'][0]['autor'], 'Equipo de soporte LBWUS')


class NombreDelAgenteTests(TestCase):
    """Revision tiempo real (06-12-2026), C3: el usuario ve "Equipo de soporte LBWUS", tampoco el JSON trae al agente."""

    def setUp(self):
        self.agente = crear_agente('10101010-1', *Ticket.DE_USUARIOS)
        self.alumno = crear_alumno_adulto('18181818-1')
        self.ticket = abrir_reporte(self.alumno.user, Ticket.PAGOS, 'Cobro duplicado', 'Detalle inicial.')
        self.ticket.asignado = self.agente
        self.ticket.save(update_fields=['asignado'])

    def test_el_usuario_no_recibe_el_nombre_del_agente(self):
        entrar(self.client, self.alumno.user, alumno_id=self.alumno.id_alumno)
        sondeo = self.client.get(reverse('mi_ticket_actualizaciones', args=[self.ticket.pk]), **AJAX)
        respuesta = self.client.post(reverse('mi_ticket', args=[self.ticket.pk]), {'texto': 'Sigo esperando'}, **AJAX)
        for r in (sondeo, respuesta):
            with self.subTest(url=r.request['PATH_INFO']):
                self.assertEqual(r.status_code, 200)
                self.assertNotIn('asignado', r.json())
                self.assertNotIn(self.agente.nombre, r.content.decode())

    def test_soporte_si_recibe_el_nombre_del_agente(self):
        entrar_soporte(self.client, self.agente)
        r = self.client.get(reverse('soporte_reporte_actualizaciones', args=[self.ticket.pk]), **AJAX)
        self.assertEqual(r.json()['asignado'], self.agente.nombre)
