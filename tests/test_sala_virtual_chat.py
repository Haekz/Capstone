"""Pruebas del chat en tiempo real dentro de la sala virtual."""

import threading
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from alumnos import sala_virtual
from alumnos.management.commands.tareas_diarias import TAREAS
from alumnos.models import Asignatura, Clase, Genero, Inscripcion, MensajeSalaVirtual
from tests.test_especialidad import CLAVE, crear_profesor
from tests.test_filtros_clases import crear_sesion
from tests.test_progreso_alumno import crear_alumno

RUT_PROFE = '20000000-1'
RUT_ALUMNO = '11111111-1'
RUT_AJENO = '33333333-3'


class EscenarioSala(TestCase):

    @classmethod
    def setUpTestData(cls):
        genero = Genero.objects.create(descripcion='Otro')
        cls.alumno = crear_alumno(RUT_ALUMNO, 'Ana', genero)
        cls.ajeno = crear_alumno(RUT_AJENO, 'Pedro', genero)
        cls.profe = crear_profesor(RUT_PROFE, 'profe@lbwus.cl', None)
        cls.clase = Clase.objects.create(
            asignatura=Asignatura.objects.create(nombre='Álgebra'),
            modalidad='online',
            profesor=cls.profe,
        )
        sesion = crear_sesion(cls.clase, dias=2)
        Inscripcion.objects.create(
            alumno=cls.alumno,
            clase=cls.clase,
            sesion=sesion,
            estado=Inscripcion.ESTADO_CONFIRMADA,
        )

    def _login(self, rut):
        # Sin logout, el login con otra cuenta no cambia de usuario: la sesion anterior seguia abierta.
        self.client.logout()
        self.client.post(reverse('login'), {'username': rut, 'password': CLAVE})


class SalaVirtualChatTests(EscenarioSala):

    def test_anonimo_y_no_inscrito_no_acceden_al_chat(self):
        url_leer = reverse('sala_virtual_chat', args=[self.clase.id_clase])
        url_enviar = reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase])

        self.assertEqual(self.client.get(url_leer).status_code, 401)
        self.assertEqual(self.client.post(url_enviar, {'texto': 'hola'}).status_code, 401)

        self._login(RUT_AJENO)
        self.assertEqual(self.client.get(url_leer).status_code, 403)
        self.assertEqual(self.client.post(url_enviar, {'texto': 'hola'}).status_code, 403)

    def test_chat_requiere_videollamada_en_vivo(self):
        self._login(RUT_PROFE)
        r_get = self.client.get(reverse('sala_virtual_chat', args=[self.clase.id_clase]))
        self.assertEqual(r_get.status_code, 200)
        self.assertFalse(r_get.json()['en_vivo'])
        self.assertEqual(r_get.json()['mensajes'], [])

        r_post = self.client.post(
            reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase]),
            {'texto': 'Hola'},
        )
        self.assertEqual(r_post.status_code, 409)
        self.assertFalse(r_post.json()['success'])
        self.assertEqual(MensajeSalaVirtual.objects.count(), 0)

    def test_chat_en_tiempo_real_entre_profesor_y_alumno(self):
        self.clase.en_vivo = True
        self.clase.save(update_fields=['en_vivo'])

        url_leer = reverse('sala_virtual_chat', args=[self.clase.id_clase])
        url_enviar = reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase])

        # Profesor envia mensaje
        self._login(RUT_PROFE)
        r1 = self.client.post(url_enviar, {'texto': 'Bienvenidos a la clase'})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertTrue(d1['success'])
        self.assertTrue(d1['mensaje']['propio'])
        self.assertTrue(d1['mensaje']['es_profesor'])
        msg1_id = d1['mensaje']['id']

        # Alumno consulta mensajes nuevos y ve el del profesor
        self._login(RUT_ALUMNO)
        r_poll_1 = self.client.get(url_leer, {'despues': 0})
        self.assertEqual(r_poll_1.status_code, 200)
        mensajes = r_poll_1.json()['mensajes']
        self.assertEqual(len(mensajes), 1)
        self.assertEqual(mensajes[0]['texto'], 'Bienvenidos a la clase')
        self.assertFalse(mensajes[0]['propio'])
        self.assertTrue(mensajes[0]['es_profesor'])

        # Alumno responde
        r2 = self.client.post(url_enviar, {'texto': 'Hola profe!'})
        self.assertEqual(r2.status_code, 200)
        d2 = r2.json()
        self.assertTrue(d2['success'])
        self.assertTrue(d2['mensaje']['propio'])
        self.assertFalse(d2['mensaje']['es_profesor'])

        # Profesor consulta solo mensajes posteriores a msg1_id
        self._login(RUT_PROFE)
        r_poll_2 = self.client.get(url_leer, {'despues': msg1_id})
        self.assertEqual(r_poll_2.status_code, 200)
        nuevos = r_poll_2.json()['mensajes']
        self.assertEqual(len(nuevos), 1)
        self.assertEqual(nuevos[0]['texto'], 'Hola profe!')
        self.assertFalse(nuevos[0]['propio'])

    def test_validacion_texto_vacio_y_largo_maximo(self):
        self.clase.en_vivo = True
        self.clase.save(update_fields=['en_vivo'])
        self._login(RUT_ALUMNO)
        url_enviar = reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase])

        self.assertEqual(self.client.post(url_enviar, {'texto': '   '}).status_code, 400)
        self.assertEqual(self.client.post(url_enviar, {'texto': 'a' * 1001}).status_code, 400)

    def test_finalizar_e_iniciar_conservan_los_mensajes_pero_el_chat_nuevo_empieza_vacio(self):
        """Decidido por Benjamin (06-12): se conservan 30 dias, pero cada directo muestra solo los suyos."""
        url_leer = reverse('sala_virtual_chat', args=[self.clase.id_clase])
        self._login(RUT_PROFE)
        self.client.post(reverse('iniciar_directo', args=[self.clase.id_clase]))
        self.client.post(reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase]), {'texto': 'De la clase de ayer'})
        self.assertEqual(self.client.post(reverse('finalizar_directo', args=[self.clase.id_clase])).status_code, 200)
        self.assertEqual(MensajeSalaVirtual.objects.filter(clase=self.clase).count(), 1)

        self.client.post(reverse('iniciar_directo', args=[self.clase.id_clase]))
        self.assertEqual(MensajeSalaVirtual.objects.filter(clase=self.clase).count(), 1)  # sigue guardado
        self._login(RUT_ALUMNO)
        self.assertEqual(self.client.get(url_leer).json()['mensajes'], [])  # pero no se muestra
        self.assertNotContains(self.client.get(reverse('sala_virtual', args=[self.clase.id_clase])),
                               'De la clase de ayer')
        self.client.post(reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase]), {'texto': 'Hola de hoy'})
        self.assertEqual([m['texto'] for m in self.client.get(url_leer).json()['mensajes']], ['Hola de hoy'])


class SalaVirtualChatFiltroYLimiteTests(EscenarioSala):
    """Revision tiempo real (06-12-2026), C1 y C4: filtro de contacto y limite de envio."""

    def setUp(self):
        self.clase.en_vivo = True
        self.clase.save(update_fields=['en_vivo'])
        self.url_enviar = reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase])

    def test_bloquea_telefono_correo_red_social_y_direccion_sin_guardar(self):
        self._login(RUT_ALUMNO)
        for texto in ('mi número es +56 9 1234 5678', 'escríbeme a ana@correo.cl', 'búscame en instagram',
                      'vivo en calle los aromos 123'):
            with self.subTest(texto=texto):
                r = self.client.post(self.url_enviar, {'texto': texto})
                self.assertEqual(r.status_code, 400)
                self.assertFalse(r.json()['success'])
                self.assertNotIn(texto, r.json()['message'])  # el error no repite el texto
        self.assertEqual(MensajeSalaVirtual.objects.count(), 0)

    def test_tambien_bloquea_al_profesor(self):
        self._login(RUT_PROFE)
        r = self.client.post(self.url_enviar, {'texto': 'llámame al 987654321'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(MensajeSalaVirtual.objects.count(), 0)

    def test_numeros_normales_si_pasan(self):
        self._login(RUT_ALUMNO)
        r = self.client.post(self.url_enviar, {'texto': 'El ejercicio 3 da 1250 y la clase es a las 18:30'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(MensajeSalaVirtual.objects.count(), 1)

    def test_limite_de_envios_por_usuario_y_clase(self):
        self._login(RUT_ALUMNO)
        with mock.patch.object(sala_virtual, 'LIMITE_CHAT', 3):
            codigos = [self.client.post(self.url_enviar, {'texto': f'Mensaje {i}'}).status_code for i in range(4)]
        self.assertEqual(codigos, [200, 200, 200, 429])
        self.assertEqual(MensajeSalaVirtual.objects.count(), 3)

    def test_pasado_un_minuto_puede_volver_a_escribir_y_los_rechazos_no_alargan_el_bloqueo(self):
        self._login(RUT_ALUMNO)
        with mock.patch.object(sala_virtual, 'LIMITE_CHAT', 2):
            for i in range(2):
                self.assertEqual(self.client.post(self.url_enviar, {'texto': f'Mensaje {i}'}).status_code, 200)
            for _ in range(3):  # insistir no renueva el plazo
                self.assertEqual(self.client.post(self.url_enviar, {'texto': 'Otro'}).status_code, 429)
            MensajeSalaVirtual.objects.update(creado_en=timezone.now() - timedelta(seconds=61))
            self.assertEqual(self.client.post(self.url_enviar, {'texto': 'Ya puedo'}).status_code, 200)

    def test_el_limite_es_de_cada_usuario(self):
        with mock.patch.object(sala_virtual, 'LIMITE_CHAT', 1):
            self._login(RUT_ALUMNO)
            self.assertEqual(self.client.post(self.url_enviar, {'texto': 'Hola'}).status_code, 200)
            self.assertEqual(self.client.post(self.url_enviar, {'texto': 'Hola otra vez'}).status_code, 429)
            self._login(RUT_PROFE)
            self.assertEqual(self.client.post(self.url_enviar, {'texto': 'Hola a todos'}).status_code, 200)


class ConservacionDelChatTests(EscenarioSala):
    """Los mensajes de la sala se borran a los 30 dias, con la tarea diaria."""

    def test_la_tarea_diaria_borra_solo_los_de_mas_de_30_dias(self):
        viejo = MensajeSalaVirtual.objects.create(clase=self.clase, autor=self.profe.user, texto='Viejo')
        nuevo = MensajeSalaVirtual.objects.create(clase=self.clase, autor=self.profe.user, texto='Nuevo')
        MensajeSalaVirtual.objects.filter(pk=viejo.pk).update(creado_en=timezone.now() - timedelta(days=31))
        MensajeSalaVirtual.objects.filter(pk=nuevo.pk).update(creado_en=timezone.now() - timedelta(days=29))
        salida = StringIO()
        call_command('borrar_chat_sala_vencido', stdout=salida)
        self.assertEqual(list(MensajeSalaVirtual.objects.values_list('texto', flat=True)), ['Nuevo'])
        self.assertIn('borrados por vencidos: 1', salida.getvalue())
        self.assertNotIn('Viejo', salida.getvalue())  # solo cantidades

    def test_corre_con_las_tareas_diarias_y_lo_dice_la_privacidad(self):
        self.assertIn('borrar_chat_sala_vencido', TAREAS)
        self.assertContains(self.client.get(reverse('privacidad')), 'Chat de la sala virtual:</strong> se borra a los 30 días')


class ChatConcurrenteTests(TransactionTestCase):
    """Revision de Codex (06-12): con envios simultaneos, el conteo del limite y la insercion no se cruzan
    (la fila de la clase queda bloqueada hasta guardar el mensaje)."""

    def setUp(self):
        genero = Genero.objects.create(descripcion='Otro')
        self.alumno = crear_alumno(RUT_ALUMNO, 'Ana', genero)
        profe = crear_profesor(RUT_PROFE, 'profe@lbwus.cl', None)
        self.clase = Clase.objects.create(asignatura=Asignatura.objects.create(nombre='Álgebra'),
                                          modalidad='online', profesor=profe, en_vivo=True)
        Inscripcion.objects.create(alumno=self.alumno, clase=self.clase, sesion=crear_sesion(self.clase, dias=2),
                                   estado=Inscripcion.ESTADO_CONFIRMADA)

    def test_envios_simultaneos_no_pasan_el_limite(self):
        url = reverse('sala_virtual_chat_enviar', args=[self.clase.id_clase])
        clientes = []
        for _ in range(6):
            cliente = Client()
            cliente.force_login(self.alumno.user)
            clientes.append(cliente)
        codigos = []
        largada = threading.Barrier(len(clientes))

        def enviar(cliente, i):
            try:
                largada.wait()
                codigos.append(cliente.post(url, {'texto': f'Mensaje {i}'}).status_code)
            finally:
                connection.close()

        with mock.patch.object(sala_virtual, 'LIMITE_CHAT', 2):
            hilos = [threading.Thread(target=enviar, args=(c, i)) for i, c in enumerate(clientes)]
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join()
        self.assertEqual(sorted(codigos), [200, 200, 429, 429, 429, 429])
        self.assertEqual(MensajeSalaVirtual.objects.count(), 2)
