"""Borra los mensajes del chat de la sala virtual con mas de MensajeSalaVirtual.DIAS_CONSERVACION dias (30).

Corre con tareas_diarias. Se conservan ese plazo por si hay que revisar algo que recibio un menor (decidido 06-12);
pasado el plazo no hay razon para guardarlos. Solo informa la cantidad, nunca el texto.
"""

from django.core.management.base import BaseCommand

from alumnos.models import MensajeSalaVirtual


class Command(BaseCommand):
    help = 'Borra los mensajes del chat de la sala virtual con mas de 30 dias.'

    def handle(self, *args, **options):
        borrados, _ = MensajeSalaVirtual.objects.vencidos().delete()
        self.stdout.write(f'Mensajes del chat de la sala borrados por vencidos: {borrados}')
