from django.contrib.auth.decorators import login_required
from django.db.models import OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from alumnos.portales import contexto_de_marco
from alumnos.roles import ALUMNO, APODERADO, PROFESOR, SOPORTE, rol_en_sesion
from apoderados.permisos import debe_renovar_clave

from .models import Notificacion

MAX_VISIBLES = 50


@never_cache
@login_required
def mis_notificaciones(request):
    """Las ultimas del usuario. Al abrir la pagina quedan leidas (el contador vuelve a 0)."""
    if not request.user.is_active:
        from django.contrib.auth import logout
        logout(request)
        return redirect('login')
    if debe_renovar_clave(request.user):
        return redirect('nueva_clave_estudiante')
    notificaciones = request.user.notificaciones.all()
    visibles = list(notificaciones[:MAX_VISIBLES])  # se evalua antes de marcarlas: se ven las nuevas
    ids_visibles = [n.pk for n in visibles]
    if ids_visibles:
        notificaciones.filter(pk__in=ids_visibles, leida=False).update(leida=True)
    return render(request, 'notificaciones/lista.html', {'notificaciones': visibles, **contexto_de_marco(request)})


def _contadores_chat(request, user):
    """Cuenta tickets respondidos y conversaciones de buzon sin leer segun el rol activo."""
    from mensajes.models import Conversacion
    from soporte.models import Mensaje as MensajeTicket, Ticket
    from soporte.permisos import tickets_del_agente

    rol = rol_en_sesion(request)
    ultimo_es_soporte = Subquery(
        MensajeTicket.objects.filter(ticket=OuterRef('pk')).order_by('-fecha', '-pk').values('de_soporte')[:1]
    )

    if rol is SOPORTE:
        tickets_respondidos = (
            tickets_del_agente(request)
            .annotate(ultimo_es_soporte=ultimo_es_soporte)
            .filter(Q(ultimo_es_soporte=False) | Q(ultimo_es_soporte__isnull=True, respondido__isnull=True))
            .count()
        )
    else:
        tickets_respondidos = (
            Ticket.objects.filter(Q(autor=user) | Q(profesor__user=user), estado=Ticket.ABIERTO)
            .annotate(ultimo_es_soporte=ultimo_es_soporte)
            .filter(ultimo_es_soporte=True)
            .count()
        )

    if rol is PROFESOR:
        buzon_sin_leer = (
            Conversacion.objects.visibles()
            .filter(profesor__user=user)
            .bandeja(user, 'visto_profesor')
            .filter(sin_leer=True)
            .count()
        )
    elif rol in (ALUMNO, APODERADO):
        buzon_sin_leer = (
            Conversacion.objects.visibles()
            .filter(cliente=user)
            .bandeja(user, 'visto_cliente')
            .filter(sin_leer=True)
            .count()
        )
    else:
        buzon_sin_leer = 0

    return tickets_respondidos, buzon_sin_leer


@never_cache
@require_GET
def notificaciones_sin_leer(request):
    """Contador y ultimas notificaciones del usuario para actualizar la campanita en tiempo real."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or not user.is_active:
        return JsonResponse({'sin_leer': 0, 'ultimas': [], 'tickets_respondidos': 0, 'buzon_sin_leer': 0}, status=401)
    if debe_renovar_clave(user):
        return JsonResponse({'sin_leer': 0, 'ultimas': [], 'tickets_respondidos': 0, 'buzon_sin_leer': 0}, status=403)
    qs = Notificacion.objects.filter(usuario=user)
    sin_leer = qs.filter(leida=False).count()
    ultimas = [
        {
            'id': n.pk,
            'texto': n.texto,
            'enlace': n.enlace,
            'leida': n.leida,
            'creada': timezone.localtime(n.creada).strftime('%d-%m-%Y %H:%M'),
        }
        for n in qs[:10]
    ]
    tickets_respondidos, buzon_sin_leer = _contadores_chat(request, user)
    return JsonResponse({
        'sin_leer': sin_leer,
        'ultimas': ultimas,
        'tickets_respondidos': tickets_respondidos,
        'buzon_sin_leer': buzon_sin_leer,
    })


@require_POST
def notificaciones_marcar_leidas(request):
    """Marca como leidas las notificaciones del usuario (p. ej. al abrir el cajon de soporte/admin)."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or not user.is_active:
        return JsonResponse({'success': False}, status=401)
    if debe_renovar_clave(user):
        return JsonResponse({'success': False}, status=403)
    Notificacion.objects.filter(usuario=user, leida=False).update(leida=True)
    return JsonResponse({'success': True, 'sin_leer': 0})
