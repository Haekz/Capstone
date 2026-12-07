"""Tickets que abren los usuarios (D10): alumno, profesor y apoderado; y los mensajes de
Contactanos de visitantes sin cuenta (H14).

El usuario ve solo los suyos y contesta mientras esten abiertos. Del lado de soporte,
el detalle lo ve el agente que tiene el ticket abierto o un lider (que supervisa
todos); responde y cierra solo el agente asignado.
"""

import hashlib

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Exists, F, Max, OuterRef, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from alumnos.decorators import soporte_required
from alumnos.models import PaqueteClases, VideoCompartido
from alumnos.portales import contexto_de_marco
from alumnos.roles import PROFESOR, perfil_de

from .forms import MensajeForm, ReporteForm, RespuestaContactoForm, RespuestaForm
from .models import Mensaje, Ticket
from .permisos import (agente_en_sesion, categorias_que_reporta, estudiantes_que_reporta, reporta_required,
                       tickets_del_agente, tickets_visibles)
from .tickets import abrir_reporte, agregar_mensaje, cambiar_estado_gestion, cerrar_sin_respuesta, tomar_si_sin_asignar


def _es_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def _serializar_mensaje(mensaje, soporte_ve=False):
    if soporte_ve:
        autor = (f'{mensaje.autor.first_name or "Soporte"} (soporte)' if mensaje.de_soporte
                 else (mensaje.autor.first_name if mensaje.autor_id and mensaje.autor.first_name else 'Usuario'))
    else:
        autor = 'Equipo de soporte LBWUS' if mensaje.de_soporte else 'Tú'
    return {
        'id': mensaje.pk,
        'texto': mensaje.texto,
        'hora': timezone.localtime(mensaje.fecha).strftime('%d-%m-%Y %H:%M'),
        'autor': autor,
        'de_soporte': mensaje.de_soporte,
    }


def _serializar_estado_ticket(ticket, propio=None, para_soporte=False):
    """Estado del ticket para el tiempo real. El nombre del agente va solo a soporte: el usuario ve
    "Equipo de soporte LBWUS", y su JSON tampoco debe traerlo."""
    datos = {
        'estado': ticket.estado,
        'estado_gestion': ticket.estado_revision,
        'estado_display': ticket.estado_revision_display,
        'abierto': ticket.estado == Ticket.ABIERTO,
        'respondido': bool(ticket.respondido),
    }
    if para_soporte:
        datos['asignado'] = ticket.asignado.nombre if ticket.asignado_id else None
    if propio is not None:
        datos['propio'] = propio
    return datos


def _primer_error_form(form):
    for errores in form.errors.values():
        if errores:
            return errores[0]
    return 'Revisa los datos del formulario.'


def _guardar_respuesta(ticket, user, form, de_soporte):
    """Guarda la respuesta de un formulario valido. Devuelve (mensaje, error)."""
    datos = form.cleaned_data
    try:
        if datos.get('sin_respuesta'):
            cerrar_sin_respuesta(ticket)
            return None, None
        mensaje = agregar_mensaje(ticket, user, datos['texto'], de_soporte, cerrar=datos.get('cerrar', False))
        return mensaje, None
    except ValidationError as error:
        return None, error.messages[0]


def _publicar(request, ticket, form, de_soporte):
    """Guarda la respuesta de un formulario enviado y valido. True si hubo envio."""
    if request.method != 'POST' or form is None or not form.is_valid():
        return False
    _, error = _guardar_respuesta(ticket, request.user, form, de_soporte)
    if error:  # se cerro mientras escribia
        messages.error(request, error)
    else:
        messages.success(request, 'Ticket cerrado sin respuesta.' if form.cleaned_data.get('sin_respuesta')
                         else 'Respuesta enviada.')
    return True


def _contexto(ticket, form, **extra):
    return {'ticket': ticket, 'form': form, 'mensajes': ticket.mensajes.select_related('autor'), **extra}


def _tickets_del_usuario(request):
    filtro = Q(autor=request.user)
    profesor = perfil_de(request.user, PROFESOR)
    if profesor is not None:
        filtro |= Q(profesor=profesor)
    return Ticket.objects.filter(filtro)


def _tickets_del_usuario_lista(request):
    sin_leer = Mensaje.objects.filter(
        ticket=OuterRef('pk'),
        de_soporte=True,
    ).filter(
        Q(ticket__visto_usuario__isnull=True) | Q(fecha__gt=F('ticket__visto_usuario'))
    )
    return (
        _tickets_del_usuario(request)
        .annotate(sin_leer_usuario=Exists(sin_leer))
        .order_by('-creado', '-id')
    )


@never_cache
@reporta_required
def mis_tickets(request):
    tickets = _tickets_del_usuario_lista(request)
    return render(request, 'soporte/mis_tickets.html',
                  {'tickets': tickets, **contexto_de_marco(request, seccion='ayuda')})


@never_cache
@require_GET
@reporta_required
def mis_tickets_actualizaciones(request):
    tickets = list(
        _tickets_del_usuario_lista(request)
        .annotate(ultimo_msg_id=Max('mensajes__id'))
    )
    marco = contexto_de_marco(request, seccion='ayuda')
    firma = '|'.join(
        f'{t.pk}:{t.estado}:{t.estado_gestion}:{int(bool(t.respondido))}:{int(t.tiene_respuesta_sin_leer)}:{t.asignado_id or 0}:{t.ultimo_msg_id or 0}:{t.titulo}:{t.vence.isoformat()}'
        for t in tickets
    )
    version = hashlib.sha256(firma.encode()).hexdigest()[:16]
    if request.GET.get('v') == version:
        return JsonResponse({'cambio': False, 'v': version})
    html = render_to_string(
        'soporte/_mis_tickets_lista.html',
        {'tickets': tickets, **marco},
        request=request,
    )
    return JsonResponse({
        'cambio': True,
        'v': version,
        'count': len(tickets),
        'html': html,
    })


@never_cache
@reporta_required
def nuevo_ticket(request):
    categorias = categorias_que_reporta(request)
    if 'pago' in request.GET:
        inicial = _inicial_de_pago(request, request.GET['pago'])
    elif 'video' in request.GET:
        inicial = _inicial_de_video(request, request.GET['video'])
    else:  # un enlace puede elegir el tema ("Pedir ayuda con mi horario"); el formulario solo ofrece los suyos
        inicial = {'categoria': request.GET['categoria']} if 'categoria' in request.GET else None
    form = ReporteForm(request.POST or None, initial=inicial, categorias=categorias,
                       estudiantes=estudiantes_que_reporta(request))
    if request.method == 'POST' and form.is_valid():
        ticket = abrir_reporte(request.user, **form.cleaned_data)
        plazo = timezone.localtime(ticket.vence)
        messages.success(request, f'Abrimos el ticket #{ticket.pk}. Te responderemos a más tardar el '
                                  f'{plazo:%d-%m-%Y} a las {plazo:%H:%M}.')
        return redirect('mis_tickets')
    marco = contexto_de_marco(request, seccion='ayuda')
    rapidas = f"Pagos, clases{', horario' if Ticket.HORARIO in categorias else ''}, conducta y videos"
    para_apoderado = marco.get('es_apoderado', False)  # su copia trae la lista de plazos y un subtitulo en la barra
    return render(request, 'apoderados/formulario.html', {
        'form': form, 'titulo': 'Abrir un ticket', 'subtitulo': 'Cuéntanos qué pasó', 'boton': 'Enviar',
        'volver_url': reverse('mis_tickets'),
        # El formulario generico toma el diseño de tickets solo si es este formulario y quien lo abre es un alumno
        'diseno_tickets': marco.get('titulo_en_barra', False),
        'plazos': {c: Ticket.DIAS_HABILES[c] for c in categorias},  # los lee el script: el plazo prometido es el real
        'plazos_filas': [(rapidas, Ticket.DIAS_HABILES[Ticket.PAGOS]),
                         ('Problemas técnicos y otros', Ticket.DIAS_HABILES[Ticket.TECNICO])] if para_apoderado else None,
        'subtitulo_barra': 'Cuéntanos qué pasó y te respondemos por escrito' if para_apoderado else None,
        'intro': f'{rapidas}: respondemos en 2 días hábiles. Lo demás, en 5 días hábiles.',
        **marco,
    })


def _inicial_de_pago(request, orden):
    """Boton "Reportar problema con este pago" (6e): precarga un ticket de Pagos. La orden
    llega por la URL: se usa solo si es de un paquete del usuario o de su estudiante."""
    inicial = {'categoria': Ticket.PAGOS}
    paquete = PaqueteClases.objects.filter(
        Q(alumno__user=request.user) | Q(alumno__in=estudiantes_que_reporta(request)),
        buy_order=orden).select_related('alumno').first() if orden else None
    if paquete:
        inicial.update(titulo=f'Problema con el pago {orden}', descripcion=f'Orden de compra: {orden}\n\n')
        if paquete.alumno.user_id != request.user.pk:  # el apoderado reporta por su estudiante
            inicial['estudiante'] = paquete.alumno.pk
    return inicial


def _inicial_de_video(request, video_id):
    """"Reportar este video" (fase 5b, politica seccion 12): precarga un ticket de Videos. Como el del pago: el video
    se usa solo si se le compartio al usuario o a su estudiante; si no, solo se elige el tema."""
    inicial = {'categoria': Ticket.VIDEOS}
    compartido = (VideoCompartido.objects.filter(
        Q(paquete__alumno__user=request.user) | Q(paquete__alumno__in=estudiantes_que_reporta(request)),
        video_id=video_id).select_related('paquete__alumno', 'paquete__profesor__user').first())
    if compartido:
        profesor = compartido.paquete.profesor
        inicial.update(titulo='Problema con un video de apoyo', descripcion=(
            f'Video: {video_id}\nProfesor: {profesor.nombre if profesor else "-"}\n\n'
            '¿No corresponde a la materia o tiene contenido inapropiado? Cuéntanos qué pasó:\n'))
        if compartido.paquete.alumno.user_id != request.user.pk:  # el apoderado reporta por su estudiante
            inicial['estudiante'] = compartido.paquete.alumno.pk
    return inicial


@never_cache
@reporta_required
def mi_ticket(request, id_ticket):
    ticket = get_object_or_404(_tickets_del_usuario(request), pk=id_ticket)
    puede_responder = ticket.estado == Ticket.ABIERTO and ticket.autor_id == request.user.pk
    form = MensajeForm(request.POST or None) if puede_responder else None
    if form is not None:
        form.fields['texto'].widget.attrs['placeholder'] = 'Agrega información o responde al equipo de soporte'
    if request.method == 'POST' and _es_ajax(request):
        if form is None:
            return JsonResponse({'success': False, 'error': 'Este ticket ya está cerrado.'}, status=400)
        if not form.is_valid():
            return JsonResponse({'success': False, 'error': _primer_error_form(form)}, status=400)
        mensaje, error = _guardar_respuesta(ticket, request.user, form, de_soporte=False)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
        ticket.refresh_from_db()
        return JsonResponse({
            'success': True,
            'mensaje': _serializar_mensaje(mensaje, soporte_ve=False) if mensaje else None,
            **_serializar_estado_ticket(ticket),
            'puede_responder': ticket.estado == Ticket.ABIERTO and ticket.autor_id == request.user.pk,
        })
    if _publicar(request, ticket, form, de_soporte=False):
        Ticket.objects.filter(pk=ticket.pk).update(visto_usuario=timezone.now())
        return redirect('mi_ticket', ticket.pk)
    Ticket.objects.filter(pk=ticket.pk).update(visto_usuario=timezone.now())
    return render(request, 'soporte/mi_ticket.html',
                  _contexto(ticket, form, **contexto_de_marco(request, seccion='ayuda')))


@never_cache
@require_GET
@reporta_required
def mi_ticket_actualizaciones(request, id_ticket):
    ticket = get_object_or_404(_tickets_del_usuario(request).select_related('asignado__user'), pk=id_ticket)
    despues = (request.GET.get('despues') or '').strip()
    qs = ticket.mensajes.select_related('autor')
    if despues.isdigit():
        nuevos = list(qs.filter(pk__gt=int(despues)).order_by('fecha', 'pk')[:100])
    else:
        nuevos = list(qs.order_by('fecha', 'pk')[:100])
    if any(m.de_soporte for m in nuevos):
        Ticket.objects.filter(pk=ticket.pk).update(visto_usuario=timezone.now())
    return JsonResponse({
        'mensajes': [_serializar_mensaje(m, soporte_ve=False) for m in nuevos],
        **_serializar_estado_ticket(ticket),
        'puede_responder': ticket.estado == Ticket.ABIERTO and ticket.autor_id == request.user.pk,
    })


@never_cache
@soporte_required
def ver_reporte(request, id_ticket):
    agente = agente_en_sesion(request)
    ticket = get_object_or_404(tickets_visibles(request).select_related('autor', 'contacto', 'asignado__user'),
                               Q(autor__isnull=False) | Q(contacto__isnull=False), pk=id_ticket)
    # Responde solo quien lo tiene asignado; el lider, reasignandoselo antes.
    propio = tickets_del_agente(request).filter(pk=ticket.pk).exists()
    formulario = RespuestaContactoForm if ticket.contacto_id else RespuestaForm
    form = formulario(request.POST or None) if propio else None
    if request.method == 'POST' and _es_ajax(request):
        if form is None:
            return JsonResponse({'success': False, 'error': 'Solo el agente asignado puede responder este ticket.'}, status=403)
        if not form.is_valid():
            return JsonResponse({'success': False, 'error': _primer_error_form(form)}, status=400)
        tomar_si_sin_asignar(ticket, agente)
        mensaje, error = _guardar_respuesta(ticket, request.user, form, de_soporte=True)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
        ticket.refresh_from_db()
        propio_actual = tickets_del_agente(request).filter(pk=ticket.pk).exists()
        return JsonResponse({
            'success': True,
            'mensaje': _serializar_mensaje(mensaje, soporte_ve=True) if mensaje else None,
            **_serializar_estado_ticket(ticket, propio=propio_actual, para_soporte=True),
        })
    if request.method == 'POST' and form is not None and form.is_valid():
        tomar_si_sin_asignar(ticket, agente)
    if _publicar(request, ticket, form, de_soporte=True):
        # Cerrado ya no es del agente: vuelve a su panel en vez de un 404.
        return redirect('soporte_reporte', ticket.pk) if ticket.estado == Ticket.ABIERTO else redirect('panel_soporte')
    return render(request, 'soporte/reporte.html', _contexto(ticket, form, agente=agente, propio=propio))


@never_cache
@require_GET
@soporte_required
def ver_reporte_actualizaciones(request, id_ticket):
    ticket = get_object_or_404(tickets_visibles(request).select_related('asignado__user'),
                               Q(autor__isnull=False) | Q(contacto__isnull=False), pk=id_ticket)
    despues = (request.GET.get('despues') or '').strip()
    qs = ticket.mensajes.select_related('autor')
    if despues.isdigit():
        nuevos = list(qs.filter(pk__gt=int(despues)).order_by('fecha', 'pk')[:100])
    else:
        nuevos = list(qs.order_by('fecha', 'pk')[:100])
    propio = tickets_del_agente(request).filter(pk=ticket.pk).exists()
    return JsonResponse({
        'mensajes': [_serializar_mensaje(m, soporte_ve=True) for m in nuevos],
        **_serializar_estado_ticket(ticket, propio=propio, para_soporte=True),
    })


@require_POST
@soporte_required
def cambiar_estado(request, id_ticket):
    agente = agente_en_sesion(request)
    ticket = get_object_or_404(tickets_visibles(request), Q(autor__isnull=False) | Q(contacto__isnull=False), pk=id_ticket)
    propio = tickets_del_agente(request).filter(pk=ticket.pk).exists()
    if not (propio or agente.es_lider):
        if _es_ajax(request):
            return JsonResponse({'success': False, 'error': 'No tienes permiso para cambiar el estado.'}, status=403)
        return redirect('soporte_reporte', ticket.pk)
    try:
        cambiar_estado_gestion(ticket, request.POST.get('estado_gestion', ''), agente=agente)
    except ValidationError as error:
        if _es_ajax(request):
            return JsonResponse({'success': False, 'error': error.messages[0]}, status=400)
        messages.error(request, error.messages[0])
    else:
        if _es_ajax(request):
            ticket.refresh_from_db()
            propio_actual = tickets_del_agente(request).filter(pk=ticket.pk).exists()
            return JsonResponse({'success': True, **_serializar_estado_ticket(ticket, propio=propio_actual, para_soporte=True)})
        messages.success(request, f'Ticket #{ticket.pk} marcado como «{ticket.estado_revision_display}».')
    return redirect('soporte_reporte', ticket.pk) if (ticket.estado == Ticket.ABIERTO or agente.es_lider) else redirect('panel_soporte')
