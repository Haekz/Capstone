from django.db import migrations


def limpiar_mensajes(apps, schema_editor):
    Mensaje = apps.get_model('mensajes', 'Mensaje')
    Conversacion = apps.get_model('mensajes', 'Conversacion')
    Mensaje.objects.all().delete()
    Conversacion.objects.update(
        visto_cliente=None,
        visto_profesor=None,
        avisado_cliente=None,
        avisado_profesor=None,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('mensajes', '0005_decision_retencion'),
    ]

    operations = [
        migrations.RunPython(limpiar_mensajes, migrations.RunPython.noop),
    ]
