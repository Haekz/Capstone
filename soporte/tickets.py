"""Abrir, cerrar, reasignar y escalar tickets. Unico lugar que cambia su estado o su agente.

Los correos salen al confirmar la transaccion: nunca avisan de un ticket que se deshizo.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from notificaciones.models import notificar

from .correo import (avisar_asignacion, avisar_conducta, avisar_contestacion, avisar_escalamiento_admin,
                     avisar_indicacion, avisar_respuesta, avisar_sin_asignar, lideres)
from .models import AgenteSoporte, Asignacion, Escalamiento, Mensaje, Ticket
from .plazos import vencimiento


def agentes_habilitados(categoria):
    """Agentes con cuenta activa que reciben tickets de ``categoria``."""
    return AgenteSoporte.objects.filter(user__is_active=True, habilitaciones__categoria=categoria)


def _con_menos_carga(agentes):
    """De ``agentes``, el con menos tickets abiertos; empate: el mas antiguo. None si no hay."""
    return (agentes.annotate(abiertos=Count('tickets', filter=Q(tickets__estado=Ticket.ABIERTO)))
            .order_by('abiertos', 'id_agente').first())


def _agente_con_menos_carga(categoria):
    return _con_menos_carga(agentes_habilitados(categoria))


def abrir_ticket(categoria, **revisado):
    """Abre el ticket de ``revisado`` (apoderado=, vinculo= o profesor=) si no tiene
    uno abierto en esa categoria, con su plazo, y lo asigna solo. Sin agente habilitado
    queda sin asignar y se avisa a los lideres."""
    with transaction.atomic():
        if Ticket.objects.filter(estado=Ticket.ABIERTO, categoria=categoria, **revisado).exists():
            return
        _crear(categoria, **revisado)


def abrir_reporte(autor, categoria, titulo, descripcion, estudiante=None):
    """Ticket que abre un usuario (D10). Puede tener varios abiertos a la vez.
    ``estudiante``: si lo abre un apoderado por uno de sus estudiantes."""
    with transaction.atomic():
        return _crear(categoria, autor=autor, titulo=titulo, descripcion=descripcion, estudiante=estudiante)


def abrir_contacto(mensaje):
    """Guarda el ``MensajeContacto`` (sin guardar) del formulario publico y abre su ticket (H14):
    los dos o ninguno."""
    with transaction.atomic():
        mensaje.save()
        return _crear(Ticket.CONTACTO, contacto=mensaje)


def _destinatario_ticket(ticket):
    """Usuario dueño del ticket que recibe avisos en su campanita."""
    if ticket.autor_id:
        return ticket.autor
    if ticket.profesor_id:
        return ticket.profesor.user
    return None


def _enlace_soporte_ticket(ticket):
    if ticket.autor_id or ticket.contacto_id:
        return reverse('soporte_reporte', args=[ticket.pk])
    return reverse('panel_soporte')


def _notificar_ticket(usuario, texto, enlace):
    if usuario is not None and getattr(usuario, 'is_active', False):
        notificar(usuario, texto, enlace)


def _crear(categoria, **campos):
    """Crea el ticket con su plazo y lo asigna al agente con menos carga. Conducta:
    los lideres se enteran siempre (N5), y ese aviso ya dice si quedo sin asignar."""
    agente = _agente_con_menos_carga(categoria)
    ticket = Ticket.objects.create(categoria=categoria, asignado=agente,
                                   vence=vencimiento(timezone.now(), Ticket.DIAS_HABILES[categoria]),
                                   **campos)
    enlace = _enlace_soporte_ticket(ticket)
    if agente is not None:
        _notificar_ticket(
            agente.user,
            f'Nuevo ticket #{ticket.pk}: {ticket.get_categoria_display()}',
            enlace,
        )
    if categoria == Ticket.CONDUCTA or agente is None:
        for lider in lideres().select_related('user'):
            if agente is None or lider.pk != agente.pk:
                _notificar_ticket(
                    lider.user,
                    f'Nuevo ticket #{ticket.pk}: {ticket.get_categoria_display()}',
                    enlace,
                )
    if categoria == Ticket.CONDUCTA:
        transaction.on_commit(lambda: avisar_conducta(ticket))
    elif agente is None:
        transaction.on_commit(lambda: avisar_sin_asignar(ticket))
    if agente is not None:
        Asignacion.objects.create(ticket=ticket, agente=agente)
        transaction.on_commit(lambda: avisar_asignacion(ticket))
    return ticket


def cerrar_tickets(tickets):
    """Cierra los tickets abiertos de un related manager (``revisado.tickets``)."""
    tickets.filter(estado=Ticket.ABIERTO).update(
        estado=Ticket.CERRADO,
        estado_gestion=Ticket.SOLUCIONADO,
        cerrado=timezone.now(),
    )


def tomar_si_sin_asignar(ticket, agente):
    """Asigna el ticket al agente si estaba sin asignar y registra la asignación."""
    if ticket.asignado_id is None and agente is not None:
        ticket.asignado = agente
        ticket.save(update_fields=['asignado'])
        Asignacion.objects.create(ticket=ticket, agente=agente, autor=agente.user)


def cambiar_estado_gestion(ticket, nuevo_estado, agente=None):
    """Cambia el estado de gestión del ticket (pendiente, en_progreso, solucionado)."""
    if nuevo_estado not in (Ticket.PENDIENTE, Ticket.EN_PROGRESO, Ticket.SOLUCIONADO):
        raise ValidationError('Estado no válido.')
    estado_anterior = ticket.estado_gestion
    with transaction.atomic():
        tomar_si_sin_asignar(ticket, agente)
        ahora = timezone.now()
        if nuevo_estado == Ticket.SOLUCIONADO:
            ticket.estado = Ticket.CERRADO
            ticket.estado_gestion = Ticket.SOLUCIONADO
            ticket.cerrado = ticket.cerrado or ahora
            ticket.respondido = ticket.respondido or ahora
        else:
            ticket.estado = Ticket.ABIERTO
            ticket.estado_gestion = nuevo_estado
            ticket.cerrado = None
        ticket.save(update_fields=['estado', 'estado_gestion', 'cerrado', 'respondido'])
        if agente is not None and nuevo_estado != estado_anterior:
            dest = _destinatario_ticket(ticket)
            if dest is not None:
                _notificar_ticket(
                    dest,
                    f'Tu ticket #{ticket.pk} pasó a «{ticket.estado_revision_display}»',
                    reverse('mi_ticket', args=[ticket.pk]),
                )
    return ticket


def resolver(ticket):
    """Cierra el ticket porque una accion de soporte lo resolvio (no un mensaje); cumple el plazo."""
    Ticket.objects.filter(pk=ticket.pk, respondido__isnull=True).update(respondido=timezone.now())
    cerrar_tickets(Ticket.objects.filter(pk=ticket.pk))


def _exigir_abierto(ticket):
    if ticket.estado != Ticket.ABIERTO:
        raise ValidationError('Ese ticket ya está cerrado.')


def cerrar_sin_respuesta(ticket):
    """Contacto que no necesita respuesta (spam, repetido): se cierra sin correo y cumple el plazo."""
    _exigir_abierto(ticket)
    resolver(ticket)


def agregar_mensaje(ticket, autor, texto, de_soporte, cerrar=False):
    """Respuesta en un ticket de usuario abierto. Soporte puede cerrarlo con ella, y su
    primera respuesta cumple el plazo. Avisa a la otra parte; al visitante de Contactanos,
    con el texto, porque no tiene donde leerlo (soporte/correo.avisar_respuesta)."""
    _exigir_abierto(ticket)
    with transaction.atomic():
        mensaje = Mensaje.objects.create(ticket=ticket, autor=autor, texto=texto, de_soporte=de_soporte)
        if de_soporte:
            Ticket.objects.filter(pk=ticket.pk, respondido__isnull=True).update(respondido=timezone.now())
        if cerrar:
            cerrar_tickets(Ticket.objects.filter(pk=ticket.pk))
        ticket.refresh_from_db()
        if de_soporte:
            dest = _destinatario_ticket(ticket)
            if dest is not None:
                _notificar_ticket(
                    dest,
                    f'Nueva respuesta en tu ticket #{ticket.pk}',
                    reverse('mi_ticket', args=[ticket.pk]),
                )
            transaction.on_commit(lambda: avisar_respuesta(ticket, texto))
        else:
            enlace_soporte = _enlace_soporte_ticket(ticket)
            if ticket.asignado_id:
                _notificar_ticket(
                    ticket.asignado.user,
                    f'Nueva respuesta en el ticket #{ticket.pk}',
                    enlace_soporte,
                )
                transaction.on_commit(lambda: avisar_contestacion(ticket))
            else:
                for lider in lideres().select_related('user'):
                    _notificar_ticket(
                        lider.user,
                        f'Nueva respuesta en el ticket #{ticket.pk}',
                        enlace_soporte,
                    )
        return mensaje


def reasignar(ticket, agente, autor):
    """El lider pasa un ticket abierto a otro agente habilitado en su categoria.
    El plazo no cambia."""
    _exigir_abierto(ticket)
    if not agentes_habilitados(ticket.categoria).filter(pk=agente.pk).exists():
        raise ValidationError('Ese agente no atiende tickets de esta categoría.')
    with transaction.atomic():
        ticket.asignado = agente
        ticket.save(update_fields=['asignado'])
        Asignacion.objects.create(ticket=ticket, agente=agente, autor=autor)
        _notificar_ticket(
            agente.user,
            f'Te asignaron el ticket #{ticket.pk}',
            _enlace_soporte_ticket(ticket),
        )
        transaction.on_commit(lambda: avisar_asignacion(ticket))


def escalar(ticket, agente, motivo, asignatura_pedida=''):
    """Caso grave: un agente lo pasa al lider con menos carga, que lo toma como suyo (aunque no
    atienda la categoria); un lider lo lleva a los administradores, y el ticket sigue en soporte.
    El plazo no cambia. Devuelve el Escalamiento.

    ``asignatura_pedida`` (fase 4): el lider le pide al admin crear esa asignatura; el agente no puede."""
    _exigir_abierto(ticket)
    if asignatura_pedida and not agente.es_lider:
        raise ValidationError('Solo el líder de soporte puede pedirle una asignatura al administrador.')
    if agente.es_lider:
        return _escalar_al_admin(ticket, agente.user, motivo, asignatura_pedida)
    lider = _con_menos_carga(lideres())
    if lider is None:
        raise ValidationError('No hay un líder de soporte activo a quien escalarlo.')
    with transaction.atomic():
        escalamiento = Escalamiento.objects.create(ticket=ticket, destino=Escalamiento.AL_LIDER,
                                                   autor=agente.user, motivo=motivo)
        ticket.asignado = lider
        ticket.save(update_fields=['asignado'])
        Asignacion.objects.create(ticket=ticket, agente=lider, autor=agente.user)
        _notificar_ticket(
            lider.user,
            f'Ticket #{ticket.pk} escalado para revisión',
            _enlace_soporte_ticket(ticket),
        )
        transaction.on_commit(lambda: avisar_asignacion(ticket, escalado=True))
    return escalamiento


def escalar_al_admin(ticket, autor, motivo):
    """Un caso que solo un administrador puede aprobar (p. ej. transferir dinero a mano): va directo a el, sin pasar por el
    lider, con un motivo que arma el sistema. Mismas reglas que ``escalar`` al admin. Devuelve el Escalamiento."""
    _exigir_abierto(ticket)
    return _escalar_al_admin(ticket, autor, motivo)


def _escalar_al_admin(ticket, autor, motivo, asignatura_pedida=''):
    try:
        with transaction.atomic():
            escalamiento = Escalamiento.objects.create(ticket=ticket, destino=Escalamiento.AL_ADMIN, autor=autor,
                                                       motivo=motivo, asignatura_pedida=asignatura_pedida)
    except IntegrityError:  # un_escalamiento_al_admin_pendiente
        raise ValidationError('Ese ticket ya está escalado: espera la indicación del administrador.')
    transaction.on_commit(lambda: avisar_escalamiento_admin(escalamiento))
    return escalamiento


def indicar(escalamiento, admin, indicacion):
    """El administrador responde un caso que le escalaron; soporte la ejecuta."""
    with transaction.atomic():
        actualizados = (Escalamiento.objects
                        .filter(pk=escalamiento.pk, destino=Escalamiento.AL_ADMIN, indicado__isnull=True)
                        .update(indicacion=indicacion, indicado_por=admin, indicado=timezone.now()))
        if not actualizados:  # otro admin respondio primero
            raise ValidationError('Ese caso ya tiene una indicación.')
        escalamiento.refresh_from_db()
        transaction.on_commit(lambda: avisar_indicacion(escalamiento))
