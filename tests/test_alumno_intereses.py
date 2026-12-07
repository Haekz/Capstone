"""Pruebas de persistencia de temas de interes del alumno."""

import json

from django.test import TestCase
from django.urls import reverse

from alumnos.models import Especialidad
from tests.test_apoderados import entrar
from tests.test_soporte_reportes import crear_alumno_adulto


class AlumnoInteresesTests(TestCase):

    def setUp(self):
        self.alumno = crear_alumno_adulto('17171717-1')
        self.mat = Especialidad.objects.create(nombre='Matemáticas')
        self.fis = Especialidad.objects.create(nombre='Física')
        entrar(self.client, self.alumno.user, alumno_id=self.alumno.id_alumno)

    def test_alumno_nuevo_inicia_sin_intereses_configurados(self):
        resp = self.client.get(reverse('alumno_pag1'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="intereses-configurados">false<')
        self.assertContains(resp, 'id="temas-interes-guardados">[]<')

    def test_guardar_intereses_persiste_en_bd_y_no_vuelve_a_pedirlos(self):
        resp = self.client.post(
            reverse('guardar_intereses'),
            data=json.dumps({'temas': ['Matemáticas', 'Inexistente', 'Matemáticas']}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertTrue(datos['success'])
        self.assertEqual(datos['temas'], ['Matemáticas'])

        self.alumno.refresh_from_db()
        self.assertTrue(self.alumno.intereses_configurados)
        self.assertEqual(self.alumno.temas_interes, ['Matemáticas'])

        panel = self.client.get(reverse('alumno_pag1'))
        self.assertContains(panel, 'id="intereses-configurados">true<')
        self.assertContains(panel, 'id="temas-interes-guardados">["Matem\\u00e1ticas"]<')
