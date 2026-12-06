"""Revisión de tickets enviados por usuarios (alumnos, profesores y apoderados/tutores) desde el portal admin."""

from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from alumnos.decorators import admin_required
from soporte.models import Ticket

TIPOS_TICKET = {
    'alumno': ('Alumnos', Q(autor__perfil_alumno__isnull=False)),
    'profesor': ('Profesores', Q(autor__perfil_profesor__isnull=False)),
    'apoderado': ('Tutores / Apoderados', Q(autor__perfil_apoderado__isnull=False)),
}


def _tickets_usuarios():
    """Tickets enviados por usuarios registrados (alumnos, profesores o apoderados/tutores)."""
    return Ticket.objects.filter(autor__isnull=False).select_related(
        'autor',
        'autor__perfil_alumno',
        'autor__perfil_profesor',
        'autor__perfil_apoderado',
        'estudiante__user',
        'asignado__user',
    )


def _tipo_de_ticket(ticket):
    if getattr(ticket.autor, 'perfil_profesor', None) is not None:
        return 'profesor', 'Profesor'
    if getattr(ticket.autor, 'perfil_apoderado', None) is not None:
        return 'apoderado', 'Tutor / Apoderado'
    if getattr(ticket.autor, 'perfil_alumno', None) is not None:
        return 'alumno', 'Alumno'
    return 'otro', 'Usuario'


@never_cache
@admin_required
def tickets_admin(request, tipo_fijo=None):
    tipo = tipo_fijo or request.GET.get('tipo', '')
    if tipo not in TIPOS_TICKET:
        tipo = ''

    estado = request.GET.get('estado', '')
    if estado not in (Ticket.ABIERTO, Ticket.CERRADO):
        estado = ''

    base = _tickets_usuarios()
    filtrados = base.filter(TIPOS_TICKET[tipo][1]) if tipo else base
    if estado:
        filtrados = filtrados.filter(estado=estado)
    tickets = list(filtrados.order_by('-creado', '-id'))
    for t in tickets:
        t.tipo_clave, t.tipo_etiqueta = _tipo_de_ticket(t)

    return render(request, 'admin_portal/tickets_profesores.html', {
        'tickets': tickets,
        'tipo_filtro': tipo,
        'estado_filtro': estado,
        'total_todos': base.count(),
        'total_alumnos': base.filter(TIPOS_TICKET['alumno'][1]).count(),
        'total_profesores': base.filter(TIPOS_TICKET['profesor'][1]).count(),
        'total_apoderados': base.filter(TIPOS_TICKET['apoderado'][1]).count(),
        'total_abiertos': (base.filter(TIPOS_TICKET[tipo][1]) if tipo else base).filter(estado=Ticket.ABIERTO).count(),
        'total_cerrados': (base.filter(TIPOS_TICKET[tipo][1]) if tipo else base).filter(estado=Ticket.CERRADO).count(),
    })


@never_cache
@admin_required
def tickets_profesores(request):
    return tickets_admin(request, tipo_fijo='profesor')


def _render_detalle_ticket(request, queryset, pk):
    ticket = get_object_or_404(queryset, pk=pk)
    ticket.tipo_clave, ticket.tipo_etiqueta = _tipo_de_ticket(ticket)
    return render(request, 'admin_portal/ticket_profesor_detalle.html', {
        'ticket': ticket,
        'mensajes': ticket.mensajes.select_related('autor'),
        'escalamientos': ticket.escalamientos.select_related('autor', 'indicado_por'),
    })


@never_cache
@admin_required
def ver_ticket_admin(request, pk):
    return _render_detalle_ticket(request, _tickets_usuarios(), pk)


@never_cache
@admin_required
def ver_ticket_profesor(request, pk):
    return _render_detalle_ticket(
        request, _tickets_usuarios().filter(autor__perfil_profesor__isnull=False), pk
    )
