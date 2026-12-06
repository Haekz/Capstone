"""Panel del equipo de soporte: tickets propios y, para el lider, todos los abiertos.

Las revisiones en si (documentos y decisiones) siguen en su pantalla de siempre
(apoderados_revision, titulos_adm), filtradas por los tickets del agente.
"""

import hashlib

from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from alumnos.decorators import soporte_required

from .forms import ReasignarForm
from .models import AgenteSoporte, Asignacion, Ticket
from .permisos import agente_en_sesion, lider_required, tickets_del_agente
from .tickets import agentes_habilitados, reasignar

TICKET_RELACIONADOS = ('asignado__user', 'apoderado__user', 'vinculo__apoderado__user',
                       'vinculo__alumno__user', 'profesor__user', 'autor', 'contacto')


def _para_la_tabla(tickets):
    """Con lo que muestra cada fila del panel, sin una consulta por ticket."""
    return tickets.select_related(*TICKET_RELACIONADOS).annotate(escalados=Count('escalamientos'))


def _supervision():
    """Lo que solo ve el lider: todos los abiertos, la carga del equipo y las asignaciones."""
    candidatos = {categoria: list(agentes_habilitados(categoria).select_related('user'))
                  for categoria, _ in Ticket.CATEGORIAS}
    abiertos = list(_para_la_tabla(Ticket.objects.filter(estado=Ticket.ABIERTO)))
    for ticket in abiertos:
        ticket.candidatos = candidatos[ticket.categoria]
    return {
        'abiertos': abiertos,
        'equipo': (AgenteSoporte.objects.select_related('user').prefetch_related('habilitaciones')
                   .annotate(carga=Count('tickets', filter=Q(tickets__estado=Ticket.ABIERTO)))),
        'asignaciones': Asignacion.objects.select_related('agente__user', 'autor', 'ticket')[:50],
    }


@never_cache
@soporte_required
def panel(request):
    agente = agente_en_sesion(request)
    contexto = {'agente': agente, 'mis_tickets': _para_la_tabla(tickets_del_agente(request))}
    if agente.es_lider:
        contexto.update(_supervision())
    return render(request, 'soporte/panel.html', contexto)


def _firma_panel(mis_tickets, abiertos=None, asignaciones=None):
    partes = [
        f'M:{t.pk}:{t.estado_gestion}:{t.asignado_id}:{t.escalados}:{int(bool(t.respondido))}'
        for t in mis_tickets
    ]
    if abiertos is not None:
        partes.extend(
            f'A:{t.pk}:{t.estado_gestion}:{t.asignado_id}:{t.escalados}:{int(bool(t.respondido))}'
            for t in abiertos
        )
    if asignaciones is not None:
        partes.extend(f'S:{s.pk}' for s in asignaciones)
    return hashlib.sha256('|'.join(partes).encode()).hexdigest()[:16]


@never_cache
@require_GET
@soporte_required
def panel_actualizaciones(request):
    agente = agente_en_sesion(request)
    mis_tickets = list(_para_la_tabla(tickets_del_agente(request)))
    supervision = _supervision() if agente.es_lider else {}
    version = _firma_panel(
        mis_tickets,
        supervision.get('abiertos'),
        supervision.get('asignaciones'),
    )
    if request.GET.get('v') == version:
        return JsonResponse({'cambio': False, 'v': version})

    datos = {
        'cambio': True,
        'v': version,
        'mis_tickets_count': len(mis_tickets),
        'mis_tickets_html': render_to_string(
            'soporte/_panel_filas_mias.html',
            {'mis_tickets': mis_tickets},
            request=request,
        ),
    }
    if agente.es_lider:
        abiertos = supervision['abiertos']
        datos['abiertos_count'] = len(abiertos)
        datos['abiertos_html'] = render_to_string(
            'soporte/_panel_filas_equipo.html',
            {'abiertos': abiertos},
            request=request,
        )
        datos['equipo_html'] = render_to_string(
            'soporte/_panel_equipo.html',
            {'equipo': supervision['equipo']},
            request=request,
        )
        datos['asignaciones_html'] = render_to_string(
            'soporte/_panel_asignaciones.html',
            {'asignaciones': supervision['asignaciones']},
            request=request,
        )
    return JsonResponse(datos)


@require_POST
@lider_required
def reasignar_ticket(request, id_ticket):
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    ticket = get_object_or_404(Ticket, pk=id_ticket)
    form = ReasignarForm(request.POST)
    if not form.is_valid():
        error = next(iter(form.errors.values()))[0]
        if es_ajax:
            return JsonResponse({'success': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect('panel_soporte')
    agente = form.cleaned_data['agente']
    try:
        reasignar(ticket, agente, request.user)
    except ValidationError as error:
        if es_ajax:
            return JsonResponse({'success': False, 'error': error.messages[0]}, status=400)
        messages.error(request, error.messages[0])
    else:
        if es_ajax:
            return JsonResponse({
                'success': True,
                'ticket_id': ticket.pk,
                'asignado': agente.nombre,
                'asignado_id': agente.pk,
            })
        messages.success(request, f'Ticket #{ticket.pk} asignado a {agente.nombre}.')
    return redirect('panel_soporte')


@never_cache
@require_POST
def logout_soporte(request):
    auth_logout(request)
    return redirect('home')
