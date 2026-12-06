"""Revisión de tickets enviados por profesores desde el portal de administración."""

from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from alumnos.decorators import admin_required
from soporte.models import Ticket


def _tickets_profesores():
    """Tickets abiertos por usuarios con perfil de profesor."""
    return Ticket.objects.filter(autor__perfil_profesor__isnull=False).select_related(
        'autor', 'autor__perfil_profesor', 'asignado__user'
    )


@never_cache
@admin_required
def tickets_profesores(request):
    estado = request.GET.get('estado', '')
    if estado not in (Ticket.ABIERTO, Ticket.CERRADO):
        estado = ''

    base = _tickets_profesores()
    tickets = base.filter(estado=estado) if estado else base
    tickets = tickets.order_by('-creado', '-id')

    return render(request, 'admin_portal/tickets_profesores.html', {
        'tickets': tickets,
        'estado_filtro': estado,
        'total_todos': base.count(),
        'total_abiertos': base.filter(estado=Ticket.ABIERTO).count(),
        'total_cerrados': base.filter(estado=Ticket.CERRADO).count(),
    })


@never_cache
@admin_required
def ver_ticket_profesor(request, pk):
    ticket = get_object_or_404(_tickets_profesores(), pk=pk)
    mensajes = ticket.mensajes.select_related('autor')
    escalamientos = ticket.escalamientos.select_related('autor', 'indicado_por')
    return render(request, 'admin_portal/ticket_profesor_detalle.html', {
        'ticket': ticket,
        'mensajes': mensajes,
        'escalamientos': escalamientos,
    })
