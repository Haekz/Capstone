"""python manage.py crear_cuentas_prueba [--permitir-produccion]

Crea cuentas de prueba para verificar el sistema:
  - tutor_prueba   (rol admin + perfil Tutor, con acceso a /admin/ y /admin_portal/)
  - profe_prueba   (profesor con titulo aprobado, clase de Algebra y 4 sesiones futuras)
  - alumno_prueba  (alumno mayor de edad con paquete Intensivo activo sin validar pago)

Es idempotente. Por seguridad exige DEBUG=True salvo que se pase --permitir-produccion.
"""

from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from alumnos import paquetes
from alumnos.models import (
    Alumno, Asignatura, Clase, Especialidad, Genero, Inscripcion, PaqueteClases, Profesor, SesionClase, Tutor,
)
from apoderados.forms import VERSION_DECLARACION, VERSION_DECLARACION_VINCULO
from apoderados.models import Apoderado, ClaveDelApoderado, CompraApoderado, Vinculo
from soporte.models import AgenteSoporte, Habilitacion, Ticket

BUY_ORDER_PRUEBA = 'PRUEBA-SIN-PAGO-001'
BUY_ORDER_MENOR = 'PRUEBA-MENOR-001'
PLAN_PRUEBA = 'intensivo'


class Command(BaseCommand):
    help = 'Crea cuentas de prueba (tutor_prueba, profe_prueba y alumno_prueba) sin validar pago.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--permitir-produccion',
            action='store_true',
            help='Permite ejecutar el comando aunque DEBUG=False (para pruebas temporales en Railway).',
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options['permitir_produccion']:
            raise CommandError(
                'Este comando solo se puede ejecutar con DEBUG=True (o pasando --permitir-produccion).'
            )

        User = get_user_model()
        ahora = timezone.now()

        with transaction.atomic():
            genero, _ = Genero.objects.get_or_create(descripcion='Otro')
            especialidad, _ = Especialidad.objects.get_or_create(nombre='Matemáticas')
            asignatura, _ = Asignatura.objects.get_or_create(nombre='Álgebra')

            # 1. Tutor (Administrador del portal + acceso a /admin/)
            u_tutor, creado_tutor = User.objects.get_or_create(
                username='tutor_prueba',
                defaults={
                    'rut': '17.777.777-7',
                    'email': 'tutor.prueba@lbwus.cl',
                    'first_name': 'Marcos',
                    'last_name': 'Tutor',
                    'rol': 'admin',
                    'is_staff': True,
                    'is_superuser': True,
                    'telefono': '911112222',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': date(1988, 7, 20),
                    'genero': genero,
                },
            )
            if creado_tutor:
                u_tutor.set_password('Tutor1234!')
                u_tutor.save()
            Tutor.objects.get_or_create(user=u_tutor)

            # 2. Profesor habilitado con clase y sesiones futuras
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

            # 3. Alumno mayor de edad con paquete activo sin validar pago
            u_alum, creado_alum = User.objects.get_or_create(
                username='alumno_prueba',
                defaults={
                    'rut': '18.888.888-8',
                    'email': 'alumno.prueba@lbwus.cl',
                    'first_name': 'Franco',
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
            elif u_alum.first_name != 'Franco':
                u_alum.first_name = 'Franco'
                u_alum.save(update_fields=['first_name'])

            alumno, _ = Alumno.objects.get_or_create(
                user=u_alum,
                defaults={'nivel_educacion': 'superior'},
            )

            plan = paquetes.POR_CODIGO[PLAN_PRUEBA]
            paquete, creado_paquete = PaqueteClases.objects.get_or_create(
                buy_order=BUY_ORDER_PRUEBA,
                defaults={
                    'alumno': alumno,
                    'profesor': profesor,
                    'plan': plan.codigo,
                    'clases': plan.clases,
                    'tarifa': paquetes.TARIFA,
                    'monto': paquetes.precio(plan),
                    'videos': plan.videos,
                    'monto_videos': paquetes.precio_agregado(plan),
                    'dias': plan.vigencia_dias,
                    'estado': PaqueteClases.ESTADO_ACTIVA,
                    'fecha_fin': ahora + timedelta(days=plan.vigencia_dias),
                },
            )
            if not creado_paquete:
                cambios = []
                if paquete.alumno_id != alumno.pk:
                    paquete.alumno = alumno
                    cambios.append('alumno')
                if paquete.profesor_id != profesor.pk:
                    paquete.profesor = profesor
                    cambios.append('profesor')
                if not paquete.videos:
                    paquete.videos = plan.videos
                    paquete.monto_videos = paquetes.precio_agregado(plan)
                    cambios.extend(['videos', 'monto_videos'])
                if paquete.estado != PaqueteClases.ESTADO_ACTIVA:
                    paquete.estado = PaqueteClases.ESTADO_ACTIVA
                    cambios.append('estado')
                if not paquete.fecha_fin or paquete.fecha_fin <= ahora:
                    paquete.fecha_fin = ahora + timedelta(days=plan.vigencia_dias)
                    cambios.append('fecha_fin')
                if cambios:
                    paquete.save(update_fields=cambios)

            # 4. Inscribir al alumno en la primera sesion futura para que pueda entrar directo a la sala virtual
            sesion_activa = (
                clase.sesiones.filter(estado=SesionClase.ESTADO_PROGRAMADA, fecha_hora_fin__gt=ahora)
                .order_by('fecha_hora_inicio')
                .first()
            )
            if sesion_activa and not Inscripcion.objects.filter(
                alumno=alumno, clase=clase, estado=Inscripcion.ESTADO_CONFIRMADA, sesion__fecha_hora_fin__gt=ahora,
            ).exists():
                Inscripcion.objects.create(
                    alumno=alumno,
                    clase=clase,
                    sesion=sesion_activa,
                    estado=Inscripcion.ESTADO_CONFIRMADA,
                    paquete=paquete,
                )

            # 5. Apoderado (tutor legal) y alumno menor de edad vinculado
            u_apod, creado_apod = User.objects.get_or_create(
                username='apoderado_prueba',
                defaults={
                    'rut': '14.444.444-4',
                    'email': 'apoderado.prueba@lbwus.cl',
                    'first_name': 'Patricia',
                    'last_name': 'Apoderada',
                    'rol': 'apoderado',
                    'telefono': '955554444',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': date(1985, 4, 12),
                    'genero': genero,
                },
            )
            if creado_apod:
                u_apod.set_password('Apoderado1234!')
                u_apod.save()

            apoderado, _ = Apoderado.objects.get_or_create(
                user=u_apod,
                defaults={
                    'estado': Apoderado.VERIFICADO,
                    'correo_verificado': ahora,
                    'version_declaracion': VERSION_DECLARACION,
                    'declaracion_aceptada': ahora,
                },
            )

            hoy = date.today()
            try:
                nacimiento_menor = hoy.replace(year=hoy.year - 12)
            except ValueError:
                nacimiento_menor = hoy.replace(year=hoy.year - 12, day=28)

            u_menor, creado_menor = User.objects.get_or_create(
                username='menor_prueba',
                defaults={
                    'rut': '21.111.111-1',
                    'email': 'menor.prueba@lbwus.cl',
                    'first_name': 'Lucas',
                    'last_name': 'Menor',
                    'rol': 'alumno',
                    'telefono': '944443333',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': nacimiento_menor,
                    'genero': genero,
                },
            )
            if creado_menor:
                u_menor.set_password('Menor1234!')
                u_menor.save()

            menor, _ = Alumno.objects.get_or_create(
                user=u_menor,
                defaults={'nivel_educacion': 'basica'},
            )
            vinculo, _ = Vinculo.objects.get_or_create(
                apoderado=apoderado,
                alumno=menor,
                defaults={
                    'parentesco': 'madre',
                    'estado': Vinculo.VERIFICADO,
                    'version_declaracion': VERSION_DECLARACION_VINCULO,
                    'declaracion_aceptada': ahora,
                },
            )
            ClaveDelApoderado.objects.get_or_create(user=u_menor)

            paquete_menor, _ = PaqueteClases.objects.get_or_create(
                buy_order=BUY_ORDER_MENOR,
                defaults={
                    'alumno': menor,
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
            CompraApoderado.objects.get_or_create(
                paquete=paquete_menor,
                defaults={'apoderado': apoderado, 'vinculo': vinculo},
            )
            if sesion_activa and not Inscripcion.objects.filter(
                alumno=menor, clase=clase, estado=Inscripcion.ESTADO_CONFIRMADA, sesion__fecha_hora_fin__gt=ahora,
            ).exists():
                Inscripcion.objects.create(
                    alumno=menor,
                    clase=clase,
                    sesion=sesion_activa,
                    estado=Inscripcion.ESTADO_CONFIRMADA,
                    paquete=paquete_menor,
                )

            # 6. Agente / Lider de soporte habilitado en todas las categorias
            u_soporte, creado_soporte = User.objects.get_or_create(
                username='soporte_prueba',
                defaults={
                    'rut': '13.333.333-3',
                    'email': 'soporte.prueba@lbwus.cl',
                    'first_name': 'Sara',
                    'last_name': 'Soporte',
                    'rol': 'soporte',
                    'telefono': '933332222',
                    'direccion': 'Santiago',
                    'fecha_nacimiento': date(1992, 8, 25),
                    'genero': genero,
                },
            )
            if creado_soporte:
                u_soporte.set_password('Soporte1234!')
                u_soporte.save()

            agente, creado_agente = AgenteSoporte.objects.get_or_create(
                user=u_soporte,
                defaults={'es_lider': True},
            )
            if creado_agente:
                Habilitacion.objects.bulk_create(
                    [Habilitacion(agente=agente, categoria=categoria) for categoria, _ in Ticket.CATEGORIAS]
                )

        self.stdout.write(self.style.SUCCESS(
            f'Cuentas listas: tutor={u_tutor.username}, profesor={u_prof.username} (clase={clase.id_clase}), '
            f'alumno={u_alum.username} (paquete={paquete.plan}, disponibles={paquete.clases_disponibles}), '
            f'apoderado={u_apod.username}, menor={u_menor.username}, soporte={u_soporte.username}'
        ))
