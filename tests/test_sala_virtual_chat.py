"""Pruebas del chat en tiempo real dentro de la sala virtual."""

from django.test import TestCase
from django.urls import reverse

from alumnos.models import Asignatura, Clase, Genero, Inscripcion, MensajeSalaVirtual
from tests.test_especialidad import CLAVE, crear_profesor
from tests.test_filtros_clases import crear_sesion
from tests.test_progreso_alumno import crear_alumno

RUT_PROFE = '20000000-1'
RUT_ALUMNO = '11111111-1'
RUT_AJENO = '33333333-3'


class SalaVirtualChatTests(TestCase):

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
        self.client.post(reverse('login'), {'username': rut, 'password': CLAVE})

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

    def test_finalizar_e_iniciar_limpian_mensajes_de_la_llamada(self):
        self.clase.en_vivo = True
        self.clase.save(update_fields=['en_vivo'])
        MensajeSalaVirtual.objects.create(clase=self.clase, autor=self.profe.user, texto='Mensaje temporal')
        self.assertEqual(MensajeSalaVirtual.objects.filter(clase=self.clase).count(), 1)

        self._login(RUT_PROFE)
        r_fin = self.client.post(reverse('finalizar_directo', args=[self.clase.id_clase]))
        self.assertEqual(r_fin.status_code, 200)
        self.assertEqual(MensajeSalaVirtual.objects.filter(clase=self.clase).count(), 0)
