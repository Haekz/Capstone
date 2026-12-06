"""Sala virtual de una clase (Jitsi): quien entra y el profesor que inicia el directo."""

from datetime import timedelta

from django.db import transaction
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apoderados.permisos import clase_pagada_por_apoderado, debe_renovar_clave

from .decorators import profesor_required_json, sesion_iniciada_required
from .forms import MensajeSalaForm
from .models import Clase, Inscripcion, MensajeSalaVirtual, PaqueteClases
from .roles import PROFESOR, rol_en_sesion
from .utils import es_menor

# Limite del chat de la sala: mensajes por usuario y clase en los ultimos VENTANA_CHAT segundos.
LIMITE_CHAT = 20
VENTANA_CHAT = timedelta(seconds=60)


def es_profesor_habilitado_de(clase, user):
    """El titular de la clase, con su titulo aprobado (SCRUM-87)."""
    return clase.profesor.user_id == user.id and clase.profesor.puede_hacer_clases


def nombre_sala_jitsi(clase):
    """Nombre de la sala en meet.jit.si, imposible de adivinar sin SECRET_KEY.

    meet.jit.si es publico: con un nombre predecible ('lbwus-clase-privada-5')
    cualquiera entraba directo, sin pasar por ``sala_virtual``.
    """
    return 'lbwus-' + salted_hmac('lbwus.sala_virtual', str(clase.id_clase)).hexdigest()[:32]


def _acceso_sala(clase, user):
    """Indica si ``user`` puede entrar a la sala y si es el profesor titular habilitado."""
    es_profesor = es_profesor_habilitado_de(clase, user)
    menor = es_menor(user)
    es_alumno = not es_profesor and any(
        insc.puede_unirse and (not menor or clase_pagada_por_apoderado(insc))
        for insc in Inscripcion.objects.filter(alumno__user=user, clase=clase).select_related('sesion', 'alumno')
    )
    tiene_paquete_en_vivo = (
        not es_profesor
        and not es_alumno
        and clase.en_vivo
        and not menor
        and PaqueteClases.objects.vigentes().filter(
            alumno__user=user, profesor_id=clase.profesor_id
        ).exists()
    )
    return (es_profesor or es_alumno or tiene_paquete_en_vivo), es_profesor


def _autorizar_chat_json(request, clase):
    """Valida sesion activa y acceso a la sala para los endpoints JSON del chat."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or not user.is_active:
        return JsonResponse({'success': False, 'message': 'Sesión inválida.'}, status=401)
    if debe_renovar_clave(user):
        return JsonResponse(
            {'success': False, 'message': 'Debes definir tu propia contraseña antes de continuar.'},
            status=403,
        )
    permitido, _ = _acceso_sala(clase, user)
    if not permitido:
        return JsonResponse({'success': False, 'message': 'Acceso denegado.'}, status=403)
    return None


def _mensajes_del_directo(clase):
    """Los mensajes del directo actual: los de sesiones anteriores se conservan, pero no se muestran.
    Sin vivo_desde (directos iniciados antes de 0047) eran todos de esta sesion: se borraban al iniciar."""
    mensajes = MensajeSalaVirtual.objects.filter(clase=clase)
    return mensajes.filter(creado_en__gte=clase.vivo_desde) if clase.vivo_desde else mensajes


def _limite_chat_superado(user, clase):
    """Si ya envio LIMITE_CHAT mensajes en la clase en los ultimos VENTANA_CHAT (ventana deslizante).

    Se cuentan los mensajes guardados, no un contador en la cache: DatabaseCache.incr() reescribe la clave con el
    vencimiento por defecto (300 s, alargando el bloqueo con cada intento) y no es atomico entre hilos.
    """
    desde = timezone.now() - VENTANA_CHAT
    return MensajeSalaVirtual.objects.filter(clase=clase, autor=user, creado_en__gte=desde).count() >= LIMITE_CHAT


def _nombre_autor(user):
    nombre = (getattr(user, 'first_name', '') or '').strip()
    if nombre:
        return nombre
    return (user.get_full_name() or '').strip() or getattr(user, 'username', '') or 'Usuario'


def _serializar_mensaje(mensaje, user_id, profesor_user_id):
    return {
        'id': mensaje.pk,
        'autor': _nombre_autor(mensaje.autor),
        'es_profesor': mensaje.autor_id == profesor_user_id,
        'propio': mensaje.autor_id == user_id,
        'texto': mensaje.texto,
        'hora': timezone.localtime(mensaje.creado_en).strftime('%H:%M'),
    }


@never_cache
@sesion_iniciada_required
def sala_virtual(request, clase_id):
    clase = get_object_or_404(
        Clase.objects.select_related('asignatura', 'profesor', 'profesor__user', 'profesor__especialidad'),
        id_clase=clase_id
    )

    # Se decide por la cuenta (request.user), no por las claves de sesion:
    # 1. Profesor titular de la clase, con titulo aprobado.
    # 2. Alumno con una inscripcion que permita entrar (Inscripcion.puede_unirse).
    #    Menores: solo clases pagadas por su apoderado con vinculo vigente.
    # Nadie mas entra: ni administradores, ni staff, ni el campo ``rol`` (SCRUM-87).
    permitido, es_profesor = _acceso_sala(clase, request.user)
    if not permitido:
        return HttpResponseForbidden("Acceso denegado: debes estar inscrito activamente en la clase o ser el profesor asignado.")

    mensajes_iniciales = []
    if clase.en_vivo:
        ultimos = list(_mensajes_del_directo(clase).select_related('autor').order_by('-id')[:100])
        mensajes_iniciales = [
            _serializar_mensaje(m, request.user.id, clase.profesor.user_id)
            for m in reversed(ultimos)
        ]

    context = {
        'clase': clase,
        'es_profesor': es_profesor,
        # Iniciar el directo es un POST con @profesor_required_json: el boton
        # solo aparece con el rol profesor activo (los demas esperan el directo).
        'puede_iniciar': es_profesor and rol_en_sesion(request) is PROFESOR,
        'sala_jitsi': nombre_sala_jitsi(clase),
        'mensajes_iniciales': mensajes_iniciales,
    }
    return render(request, 'alumnos/sala_virtual.html', context)


@profesor_required_json
@require_POST
def iniciar_directo(request, clase_id):
    clase = get_object_or_404(Clase.objects.select_related('profesor'), id_clase=clase_id)

    # Solo el profesor titular de la clase, con titulo aprobado, puede iniciar
    if not es_profesor_habilitado_de(clase, request.user):
        return JsonResponse({'success': False, 'message': 'No tienes permiso.'}, status=403)

    descripcion = request.POST.get('descripcion_vivo', '').strip()[:2000]
    temas = request.POST.get('temas_vivo', '').strip()[:255]

    clase.descripcion_vivo = descripcion
    clase.temas_vivo = temas
    clase.en_vivo = True
    # Un chat nuevo: los mensajes anteriores no se borran (se conservan 30 dias), pero ya no se muestran.
    clase.vivo_desde = timezone.now()
    clase.save(update_fields=['descripcion_vivo', 'temas_vivo', 'en_vivo', 'vivo_desde'])

    return JsonResponse({'success': True})


@profesor_required_json
@require_POST
def finalizar_directo(request, clase_id):
    clase = get_object_or_404(Clase.objects.select_related('profesor'), id_clase=clase_id)
    if not es_profesor_habilitado_de(clase, request.user):
        return JsonResponse({'success': False, 'message': 'No tienes permiso.'}, status=403)
    clase.en_vivo = False
    clase.save(update_fields=['en_vivo'])  # los mensajes se conservan 30 dias (borrar_chat_sala_vencido)
    return JsonResponse({'success': True})


@never_cache
@require_GET
def mensajes_sala(request, clase_id):
    """Devuelve los mensajes nuevos del chat en vivo de la sala virtual."""
    clase = get_object_or_404(Clase.objects.select_related('profesor'), id_clase=clase_id)
    error = _autorizar_chat_json(request, clase)
    if error is not None:
        return error

    if not clase.en_vivo:
        return JsonResponse({'success': True, 'en_vivo': False, 'mensajes': []})

    despues = (request.GET.get('despues') or '').strip()
    qs = _mensajes_del_directo(clase).select_related('autor')
    if despues.isdigit():
        nuevos = list(qs.filter(id__gt=int(despues)).order_by('id')[:100])
    else:
        nuevos = list(qs.order_by('-id')[:100])[::-1]

    return JsonResponse({
        'success': True,
        'en_vivo': True,
        'mensajes': [_serializar_mensaje(m, request.user.id, clase.profesor.user_id) for m in nuevos],
    })


@require_POST
def enviar_mensaje_sala(request, clase_id):
    """Guarda y devuelve un mensaje del chat en vivo mientras dure la videollamada."""
    clase = get_object_or_404(Clase.objects.select_related('profesor'), id_clase=clase_id)
    error = _autorizar_chat_json(request, clase)
    if error is not None:
        return error

    form = MensajeSalaForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'success': False, 'message': form.errors['texto'][0]}, status=400)

    # Se bloquea la fila de la clase hasta guardar (revision de Codex, 06-12): el conteo del limite y la insercion
    # no se cruzan entre envios simultaneos, y un iniciar/finalizar directo espera a que el mensaje quede guardado,
    # asi que el mensaje no puede caer en el chat de la sesion siguiente (vivo_desde siempre queda despues).
    with transaction.atomic():
        clase = Clase.objects.select_for_update().select_related('profesor').get(pk=clase.pk)
        if not clase.en_vivo:
            return JsonResponse(
                {'success': False, 'en_vivo': False,
                 'message': 'El chat solo está disponible mientras dure la videollamada.'},
                status=409,
            )
        if _limite_chat_superado(request.user, clase):
            return JsonResponse(
                {'success': False, 'message': 'Estás enviando mensajes muy seguido. Espera un momento.'},
                status=429,
            )
        mensaje = MensajeSalaVirtual.objects.create(clase=clase, autor=request.user, texto=form.cleaned_data['texto'])
    return JsonResponse({
        'success': True,
        'en_vivo': True,
        'mensaje': _serializar_mensaje(mensaje, request.user.id, clase.profesor.user_id),
    })
