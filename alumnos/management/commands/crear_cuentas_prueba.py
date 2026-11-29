"""python manage.py crear_cuentas_prueba

Crea un profesor habilitado (con clase y sesiones futuras) y un alumno mayor de edad
con un paquete de clases ya activo (sin necesidad de validar pago en Webpay) para
probar reservas, sala virtual y demás funcionalidades.

Es idempotente y solo corre con DEBUG=True.
"""

from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from alumnos import paquetes
from alumnos.models import (
    Alumno, Asignatura, Clase, Especialidad, Genero, PaqueteClases, Profesor, SesionClase,
)

BUY_ORDER_PRUEBA = 'PRUEBA-SIN-PAGO-001'
PLAN_PRUEBA = 'intensivo'


class Command(BaseCommand):
    help = 'Crea cuentas de prueba (profe_prueba y alumno_prueba) con paquete activo sin validar pago.'

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Este comando solo se puede ejecutar con DEBUG=True.')

        User = get_user_model()
        ahora = timezone.now()

        with transaction.atomic():
            genero, _ = Genero.objects.get_or_create(descripcion='Otro')
            especialidad, _ = Especialidad.objects.get_or_create(nombre='Matemáticas')
            asignatura, _ = Asignatura.objects.get_or_create(nombre='Álgebra')

            u_prof, creado_prof = User.objects.get_or_create(
                username='profe_prueba',
                defaults={
                    'rut': '16.666.666-6',
                    'email': 'profe.prueba@lbwus.cl',
                    'first_name': 'Carlos',
                    'last_name': 'Profesor',
                    'rol': 'profesor',
                    'telefono': '912345678',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': date(1990, 3, 10),
                    'genero': genero,
                },
            )
            if creado_prof:
                u_prof.set_password('Profe1234!')
                u_prof.save()

            profesor, _ = Profesor.objects.get_or_create(
                user=u_prof,
                defaults={'especialidad': especialidad, 'titulo_estado': Profesor.TITULO_APROBADO},
            )

            clase, _ = Clase.objects.get_or_create(
                asignatura=asignatura,
                profesor=profesor,
                defaults={'modalidad': 'online'},
            )

            if not clase.sesiones.filter(estado=SesionClase.ESTADO_PROGRAMADA, fecha_hora_inicio__gt=ahora).exists():
                for delta in (timedelta(hours=1), timedelta(days=1), timedelta(days=2), timedelta(days=5)):
                    inicio = (ahora + delta).replace(minute=0, second=0, microsecond=0)
                    if inicio <= ahora:
                        inicio += timedelta(hours=1)
                    SesionClase.objects.create(
                        clase=clase,
                        fecha_hora_inicio=inicio,
                        fecha_hora_fin=inicio + timedelta(hours=1),
                        cupo_maximo=5,
                        estado=SesionClase.ESTADO_PROGRAMADA,
                    )

            u_alum, creado_alum = User.objects.get_or_create(
                username='alumno_prueba',
                defaults={
                    'rut': '18.888.888-8',
                    'email': 'alumno.prueba@lbwus.cl',
                    'first_name': 'Sofía',
                    'last_name': 'Alumna',
                    'rol': 'alumno',
                    'telefono': '987654321',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': date(2000, 5, 15),
                    'genero': genero,
                },
            )
            if creado_alum:
                u_alum.set_password('Alumno1234!')
                u_alum.save()

            alumno, _ = Alumno.objects.get_or_create(
                user=u_alum,
                defaults={'nivel_educacion': 'superior'},
            )

            plan = paquetes.POR_CODIGO[PLAN_PRUEBA]
            paquete, _ = PaqueteClases.objects.get_or_create(
                buy_order=BUY_ORDER_PRUEBA,
                defaults={
                    'alumno': alumno,
                    'profesor': profesor,
                    'plan': plan.codigo,
                    'clases': plan.clases,
                    'tarifa': paquetes.TARIFA,
                    'monto': paquetes.precio(plan),
                    'dias': plan.vigencia_dias,
                    'estado': PaqueteClases.ESTADO_ACTIVA,
                    'fecha_fin': ahora + timedelta(days=plan.vigencia_dias),
                },
            )

        self.stdout.write(self.style.SUCCESS(
            f'Cuentas listas: profesor={u_prof.username} (clase={clase.id_clase}), '
            f'alumno={u_alum.username} (paquete={paquete.plan}, disponibles={paquete.clases_disponibles})'
        ))
