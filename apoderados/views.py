"""Apoderados: registro, confirmacion de correo y vinculos con estudiantes.

Permisos con los decoradores de rol existentes. El portal del apoderado solo
muestra su cuenta y sus vinculos: no abre nada de alumnos, profesores ni admin.
Las revisiones son de soporte y estan en views_revision.py.
"""

import hashlib
import time

from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from alumnos.decorators import alumno_required, alumno_sesion_required, apoderado_required
from alumnos.exceptions import InscripcionError
from alumnos.models import Inscripcion, PaqueteClases, SesionClase
from alumnos.portales import contexto_apoderado
from alumnos.roles import ALUMNO, APODERADO, abrir_sesion_rol, redirigir_a_portal, rol_en_sesion
from alumnos.services import InscripcionService
from alumnos.utils import es_menor
from alumnos.webpay import iniciar_compra_paquete, iniciar_compra_videos_extra  # unico inicio de Webpay de cada compra
from observaciones import panel as observaciones_panel
from soporte.permisos import agente_en_sesion, lider_required

from .correo import (avisar_revocacion, enviar_confirmacion, enviar_confirmacion_adolescente,
                     enviar_invitacion)
from .forms import (VERSION_DECLARACION_VINCULO, AceptarInvitacionForm, CarnetForm, ClaveEstudianteForm,
                    DocumentoVinculoForm, InvitacionForm, NuevaClaveForm, RegistroAdolescenteForm,
                    RegistroApoderadoForm, RegistroEstudianteForm, RevocarVinculoForm)
from .models import Apoderado, CompraApoderado, Documento, SolicitudAdolescente, Vinculo
from .permisos import debe_renovar_clave, vinculo_contratable
from .tokens import invitacion_vigente, token_correo, token_correo_adolescente, user_id_de_uid

ESPERA_REENVIO = 60  # segundos entre correos de confirmacion
CLAVE_ENVIO = 'apoderado_correo_enviado'
CLAVE_INVITACION = 'invitacion_pendiente'  # enlace guardado mientras el apoderado entra o se registra
BACKEND = 'alumnos.backends.RutOrEmailBackend'
# Sin documentos ya sea porque se registro antes de que se pidieran o porque vencieron: el texto dice ambas cosas.
SIN_CARNET = ('Aún no tenemos las fotos de tu carnet: o nunca las subiste, o vencieron sin revisión y las borramos '
              'por seguridad.')
SIN_DOCUMENTO = ('Aún no tenemos el documento del vínculo: o nunca lo subiste, o venció sin revisión y lo borramos '
                 'por seguridad.')
# Quien fue rechazado puede intentarlo de nuevo (decidido 03-nov): soporte borra el documento al decidir.
REINTENTO_CARNET = ('Soporte rechazó la verificación de tu identidad y borró las fotos. Si quieres intentarlo de nuevo, '
                    'sube tu carnet por ambos lados y lo revisarán otra vez.')
REINTENTO_DOCUMENTO = ('Soporte rechazó el vínculo y borró el documento. Si quieres intentarlo de nuevo, sube otro '
                       'documento y lo revisarán otra vez.')
# Panel "Cómo funciona" de Registrar estudiante: (paso, explicación). Lo pinta formulario.html si la vista pasa ``pasos``.
PASOS_REGISTRO = (
    ('Completa sus datos', 'El estudiante entrará con su RUT y la contraseña que definas aquí.'),
    ('Adjunta el documento', 'El certificado de nacimiento o la resolución del tribunal que acredita tu vínculo.'),
    ('Verificamos el vínculo', 'Hasta que lo verifiquemos con el documento, el estudiante solo podrá ver el catálogo.'),
)


def _apoderado_en_sesion(request):
    return get_object_or_404(Apoderado.objects.select_related('user'),
                             id_apoderado=request.session[APODERADO.clave_sesion])


def _solicitud_en_sesion(request):
    return get_object_or_404(SolicitudAdolescente.objects.select_related('alumno__user'),
                             alumno_id=request.session[ALUMNO.clave_sesion])


def _formulario(request, form, seccion='cuenta', **textos):
    # contexto_apoderado: vacio salvo que quien mira sea apoderado; entonces el formulario va dentro de su portal
    return render(request, 'apoderados/formulario.html', {'form': form, **contexto_apoderado(request, seccion), **textos})


def redirigir_si_no_verificado(request, apoderado):
    """Si su identidad aun no esta verificada: aviso y vuelta al portal. Si lo esta, None."""
    if apoderado.estado != Apoderado.VERIFICADO:
        messages.error(request, 'Podrás registrar estudiantes cuando tu identidad esté verificada.')
        return redirect(APODERADO.ruta_portal)
    return None


def _segundos_para_reenviar(request):
    falta = ESPERA_REENVIO - (time.time() - request.session.get(CLAVE_ENVIO, 0))
    return max(0, int(falta))


def _avisar_envio(request, enviado, correo):
    if enviado:
        request.session[CLAVE_ENVIO] = time.time()
        messages.success(request, f'Te enviamos un enlace a {correo} para confirmar tu correo.')
    else:
        messages.error(request, 'No pudimos enviar el correo de confirmación. Inténtalo de nuevo en unos minutos.')


def _con_token_valido(perfiles, campo_user, uidb64, token, generador):
    """El perfil (con ``.user``) del enlace de confirmacion, o None si el enlace no sirve."""
    user_id = user_id_de_uid(uidb64)
    perfil = perfiles.filter(**{campo_user: user_id}).first() if user_id else None
    return perfil if perfil is not None and generador.check_token(perfil.user, token) else None


def _ip_cliente(request):
    if hasattr(request, 'META'):
        xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if xff:
            return xff.split(',')[-1].strip()
        return request.META.get('REMOTE_ADDR', '0.0.0.0')
    return '0.0.0.0'


def _limite_registro_ip(request, prefijo, limite=15, ventana=900):
    ip_hash = hashlib.sha256(_ip_cliente(request).encode('utf-8')).hexdigest()[:32]
    clave = f'{prefijo}_{ip_hash}'
    actual = cache.get(clave, 0)
    if actual >= limite:
        return True
    if not cache.add(clave, 1, ventana):
        try:
            cache.incr(clave)
        except ValueError:
            cache.set(clave, actual + 1, ventana)
    return False


@sensitive_post_parameters('password', 'confirmar_password')
@never_cache
def registro(request):
    rol = rol_en_sesion(request)
    if rol is not None:
        return redirigir_a_portal(rol)
    if request.method == 'POST' and _limite_registro_ip(request, 'reg_apoderado'):
        messages.error(request, 'Demasiados intentos desde tu conexión. Espera unos minutos e intenta de nuevo.')
        form = RegistroApoderadoForm()
    else:
        form = RegistroApoderadoForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        apoderado = form.save()
        auth_login(request, apoderado.user, backend=BACKEND)
        abrir_sesion_rol(request, APODERADO, apoderado)
        _avisar_envio(request, enviar_confirmacion(request, apoderado), apoderado.user.email)
        return redirect(APODERADO.ruta_portal)
    return _formulario(
        request, form, titulo='Crea tu cuenta de apoderado', subtitulo='Tus datos', boton='Crear cuenta',
        volver_url=reverse('opcion_user'),
        intro=('Para madres, padres y tutores legales de estudiantes menores de edad. Antes de habilitar tu '
               'cuenta confirmaremos tu correo y nuestro equipo de soporte revisará tu identidad con una foto de tu '
               'carnet por ambos lados.'),
    )


@never_cache
def confirmar_correo(request, uidb64, token):
    apoderado = _con_token_valido(Apoderado.objects.select_related('user'), 'user_id',
                                  uidb64, token, token_correo)
    if apoderado is None:
        return render(request, 'apoderados/enlace_invalido.html', status=400)
    apoderado.confirmar_correo()
    messages.success(request, 'Correo confirmado. Ahora nuestro equipo de soporte revisará tu identidad.')
    return redirect(APODERADO.ruta_portal if request.session.get(APODERADO.clave_sesion) else 'login')


@never_cache
@apoderado_required
def portal(request):
    apoderado = _apoderado_en_sesion(request)
    token = request.session.get(CLAVE_INVITACION)
    vinculos = list(
        apoderado.vinculos.select_related('alumno__user')
        .prefetch_related('revisiones', 'compras__paquete__profesor__user')
    )
    pendiente_verificacion = apoderado.estado != Apoderado.VERIFICADO or any(
        v.estado != Vinculo.VERIFICADO for v in vinculos
    )
    return render(request, 'apoderados/portal.html', {
        'apoderado': apoderado,
        'seccion_menu': 'cuenta',
        'revision': apoderado.ultima_revision,
        'espera': _segundos_para_reenviar(request),
        'vinculos': vinculos,
        'invitacion': invitacion_vigente(token) if token else None,
        'token_invitacion': token,
        'sin_carnet': SIN_CARNET,
        'sin_documento': SIN_DOCUMENTO,
        'reintento_carnet': REINTENTO_CARNET,
        'reintento_documento': REINTENTO_DOCUMENTO,
        'mostrar_aviso_apoderado': bool(
            request.session.pop('aviso_apoderado_pendiente', False) and pendiente_verificacion
        ),
    })


@require_POST
@apoderado_required
def reenviar(request):
    apoderado = _apoderado_en_sesion(request)
    if apoderado.estado != Apoderado.CORREO_PENDIENTE:
        messages.info(request, 'Tu correo ya está confirmado.')
    elif _segundos_para_reenviar(request):
        messages.error(request, 'Espera un minuto antes de pedir otro enlace.')
    else:
        _avisar_envio(request, enviar_confirmacion(request, apoderado), apoderado.user.email)
    return redirect(APODERADO.ruta_portal)


@sensitive_post_parameters('password', 'confirmar_password')
@never_cache
@apoderado_required
def registrar_estudiante(request):
    apoderado = _apoderado_en_sesion(request)
    sin_verificar = redirigir_si_no_verificado(request, apoderado)
    if sin_verificar:
        return sin_verificar
    form = RegistroEstudianteForm(request.POST or None, request.FILES or None, apoderado=apoderado)
    if request.method == 'POST' and form.is_valid():
        vinculo = form.save()
        messages.success(request, f'Registramos a {vinculo.alumno.user.first_name}. Nuestro equipo de soporte '
                                  'revisará el documento que adjuntaste para verificar el vínculo.')
        return redirect(APODERADO.ruta_portal)
    return _formulario(
        request, form, seccion='registrar', titulo='Registrar a un estudiante', subtitulo='Datos del estudiante',
        subtitulo_barra='Crea su cuenta y pide verificar tu vínculo',
        boton='Registrar estudiante', volver_url=reverse(APODERADO.ruta_portal), pasos=PASOS_REGISTRO,
        intro=('El estudiante entrará con su RUT y la contraseña que definas aquí. Hasta que verifiquemos '
               'el vínculo con el documento que adjuntes, solo podrá ver el catálogo.'),
    )


@sensitive_post_parameters('new_password1', 'new_password2')
@never_cache
@apoderado_required
def clave_estudiante(request, id_vinculo):
    # Solo vinculos propios y no rechazados; ademas, solo quien creo la cuenta del estudiante
    # (Vinculo.apoderado_define_clave). Lo demas responde 404.
    vinculo = get_object_or_404(
        Vinculo.objects.select_related('alumno__user'), pk=id_vinculo,
        apoderado_id=request.session[APODERADO.clave_sesion],
        estado__in=[Vinculo.PENDIENTE, Vinculo.VERIFICADO],
    )
    if not vinculo.apoderado_define_clave:
        raise Http404
    estudiante = vinculo.alumno.user
    if not es_menor(estudiante):  # a los 18 la contrasena es solo suya
        raise Http404
    form = ClaveEstudianteForm(estudiante, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Actualizamos la contraseña de {estudiante.first_name}.')
        return redirect(APODERADO.ruta_portal)
    return _formulario(
        request, form, titulo=f'Contraseña de {estudiante.first_name}', subtitulo='Nueva contraseña',
        boton='Guardar contraseña', volver_url=reverse(APODERADO.ruta_portal),
        intro=f'{estudiante.first_name} entra con su RUT ({estudiante.rut}) y esta contraseña.',
    )


# --- Documentos que vencieron sin revisar: se vuelven a subir y se abre un ticket nuevo ---

@never_cache
@apoderado_required
def subir_carnet(request):
    apoderado = _apoderado_en_sesion(request)
    if not apoderado.puede_subir_carnet:
        raise Http404
    form = CarnetForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.guardar_carnet(apoderado)
            apoderado.volver_a_revision()  # si estaba rechazado, vuelve a la cola de soporte
            apoderado.abrir_ticket_si_revisable()
        messages.success(request, 'Recibimos tu carnet. Nuestro equipo de soporte lo revisará.')
        return redirect(APODERADO.ruta_portal)
    return _formulario(request, form, titulo='Sube tu carnet', subtitulo='Carnet por ambos lados',
                       boton='Subir carnet', volver_url=reverse(APODERADO.ruta_portal),
                       intro=REINTENTO_CARNET if apoderado.estado == Apoderado.RECHAZADO else SIN_CARNET)


@never_cache
@apoderado_required
def subir_documento_vinculo(request, id_vinculo):
    vinculo = get_object_or_404(Vinculo.objects.select_related('alumno__user', 'apoderado'), pk=id_vinculo,
                                apoderado_id=request.session[APODERADO.clave_sesion],
                                estado__in=[Vinculo.PENDIENTE, Vinculo.RECHAZADO])
    if not vinculo.puede_subir_documento:
        raise Http404
    form = DocumentoVinculoForm(request.POST or None, request.FILES or None)
    form.fields['documento'].label = dict(Documento.TIPOS)[vinculo.documento_requerido]
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.guardar_documento(vinculo)
            vinculo.volver_a_revision()  # si estaba rechazado, vuelve a pendiente
            vinculo.abrir_ticket_si_revisable()
        messages.success(request, 'Recibimos el documento. Nuestro equipo de soporte lo revisará.')
        return redirect(APODERADO.ruta_portal)
    return _formulario(request, form, titulo=f'Vínculo con {vinculo.nombre_visible}',
                       subtitulo='Sube el documento', boton='Subir documento',
                       volver_url=reverse(APODERADO.ruta_portal),
                       intro=REINTENTO_DOCUMENTO if vinculo.estado == Vinculo.RECHAZADO else SIN_DOCUMENTO)


# --- El apoderado contrata y reserva por su estudiante ---

def _vinculo_o_404(request, id_vinculo):
    vinculo = vinculo_contratable(request, id_vinculo)
    if vinculo is None:
        raise Http404
    return vinculo


@require_POST
@apoderado_required
def comprar_paquete(request, id_vinculo):
    """Mismo Webpay que el alumno; el paquete queda a nombre del estudiante."""
    vinculo = _vinculo_o_404(request, id_vinculo)
    return iniciar_compra_paquete(request, vinculo.alumno_id, vinculo=vinculo, al_crear=lambda paquete: (
        CompraApoderado.objects.create(paquete=paquete, apoderado=vinculo.apoderado, vinculo=vinculo)))


@require_POST
@apoderado_required
def comprar_videos_extra(request, id_vinculo):
    """Mismo Webpay que el alumno, para un paquete de su estudiante; queda registrado quien pago (fase 6c)."""
    vinculo = _vinculo_o_404(request, id_vinculo)

    def registrar_quien_pago(compra):
        compra.apoderado, compra.vinculo = vinculo.apoderado, vinculo
        compra.save(update_fields=['apoderado', 'vinculo'])

    return iniciar_compra_videos_extra(request, vinculo.alumno_id, vinculo=vinculo, al_crear=registrar_quien_pago,
                                       volver=reverse('apoderado_clases_estudiante', args=[vinculo.pk]))


@never_cache
@apoderado_required
def clases_estudiante(request, id_vinculo):
    vinculo = _vinculo_o_404(request, id_vinculo)
    alumno = vinculo.alumno
    paquetes = list(PaqueteClases.objects.vigentes().filter(alumno=alumno).select_related('profesor__user'))
    reservas = list(Inscripcion.objects.proximas().filter(alumno=alumno)
                    .select_related('clase__asignatura', 'clase__profesor__user', 'sesion'))
    con_clases = [p for p in paquetes if p.clases_disponibles]
    # Sesiones que el servicio aceptaria: de profesores con clases libres y dentro de la vigencia.
    sesiones = (SesionClase.objects.disponibles()
                .filter(clase__profesor_id__in={p.profesor_id for p in con_clases},
                        fecha_hora_inicio__lte=max(p.fecha_fin for p in con_clases))
                .exclude(pk__in=[r.sesion_id for r in reservas if r.sesion_id])
                .select_related('clase__asignatura', 'clase__profesor__user')
                .order_by('fecha_hora_inicio')[:30]) if con_clases else []
    return render(request, 'apoderados/clases.html', {
        'vinculo': vinculo, 'paquetes': paquetes, 'reservas': reservas, 'sesiones': sesiones,
        **contexto_apoderado(request, 'clases'), 'vinculo_activo': vinculo.pk,  # la barra marca a este estudiante
        'observaciones': observaciones_panel.del_alumno(alumno),  # las mismas que lee el menor en su Mi Progreso
    })


def _operar(request, id_vinculo, operacion):
    """Reserva, cancela o reprograma por el estudiante. Los avisos a sus apoderados salen de InscripcionService."""
    vinculo = _vinculo_o_404(request, id_vinculo)
    try:
        operacion(vinculo)
    except ValueError:
        messages.error(request, 'Elige una sesión válida.')
    except InscripcionError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'Cambio guardado. Avisamos por correo a los apoderados del estudiante.')
    return redirect('apoderado_clases_estudiante', vinculo.pk)


def _sesion_del_post(request):
    return int(request.POST.get('id_sesion', ''))


@require_POST
@apoderado_required
def reservar_clase(request, id_vinculo):
    return _operar(request, id_vinculo, lambda v: InscripcionService.inscribir_alumno_en_sesion(
        v.alumno, _sesion_del_post(request), vinculo=v))


@require_POST
@apoderado_required
def cancelar_clase(request, id_vinculo, id_inscripcion):
    return _operar(request, id_vinculo, lambda v: InscripcionService.cancelar_inscripcion(
        v.alumno, id_inscripcion, vinculo=v))


@require_POST
@apoderado_required
def reprogramar_clase(request, id_vinculo, id_inscripcion):
    return _operar(request, id_vinculo, lambda v: InscripcionService.reprogramar_inscripcion(
        v.alumno, id_inscripcion, _sesion_del_post(request), vinculo=v))


# --- Revocar el vinculo y contrasena propia al cumplir 18 ---

def _revocar(request, vinculo, estudiante, volver, motivo_obligatorio, **marco):
    form = RevocarVinculoForm(request.POST or None, motivo_obligatorio=motivo_obligatorio)
    if request.method == 'POST' and form.is_valid():
        era_verificado = vinculo.estado == Vinculo.VERIFICADO
        canceladas = vinculo.revocar(request.user, form.cleaned_data['motivo'])
        avisar_revocacion(vinculo, era_verificado, canceladas)
        messages.success(request, f'Revocamos el vínculo de {vinculo.apoderado.nombre} con {estudiante}. '
                                  f'Clases futuras canceladas: {canceladas}.')
        return redirect(volver)
    return _formulario(
        request, form, titulo=f'Revocar el vínculo con {estudiante}', subtitulo='Confirma la revocación',
        boton='Revocar vínculo', volver_url=reverse(volver),
        intro=(f'{vinculo.apoderado.nombre} dejará de poder reservar, contratar o cambiar la contraseña de '
               f'{estudiante}. Las clases futuras pagadas con este vínculo se cancelan y vuelven al paquete.'),
        **marco,
    )


@never_cache
@apoderado_required
def revocar_vinculo(request, id_vinculo):
    vinculo = get_object_or_404(Vinculo.objects.select_related('apoderado', 'alumno__user'), pk=id_vinculo,
                                apoderado_id=request.session[APODERADO.clave_sesion],
                                estado__in=Vinculo.REVOCABLES)
    if not es_menor(vinculo.alumno.user):
        raise Http404
    return _revocar(request, vinculo, vinculo.nombre_visible, APODERADO.ruta_portal, motivo_obligatorio=False)


@never_cache
@lider_required
def revocar_vinculo_admin(request, id_vinculo):
    vinculo = get_object_or_404(Vinculo.objects.select_related('apoderado', 'alumno__user'), pk=id_vinculo,
                                estado__in=Vinculo.REVOCABLES)
    if not es_menor(vinculo.alumno.user):
        raise Http404
    # Dentro del portal de soporte, como apoderados/revision/ (la barra lateral usa ``agente``).
    return _revocar(request, vinculo, vinculo.alumno.user.first_name, 'apoderados_revision', motivo_obligatorio=True,
                    base='soporte/base_soporte.html', agente=agente_en_sesion(request), titulo_en_barra=True)


@sensitive_post_parameters('new_password1', 'new_password2')
@never_cache
@alumno_sesion_required
def nueva_clave_estudiante(request):
    if not debe_renovar_clave(request.user):
        return redirect(ALUMNO.ruta_portal)
    form = NuevaClaveForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        update_session_auth_hash(request, form.save())  # sigue con la sesion abierta
        messages.success(request, 'Listo: tu cuenta ahora tiene una contraseña que solo tú conoces.')
        return redirect(ALUMNO.ruta_portal)
    return _formulario(
        request, form, titulo='Define tu nueva contraseña', subtitulo='Ya cumpliste 18 años',
        boton='Guardar contraseña', volver_url=None,
        intro=('Tu apoderado definió tu contraseña actual. Desde ahora tu cuenta es solo tuya: '
               'elige una nueva que solo tú conozcas para seguir.'),
    )


# --- El adolescente de 14 a 17 invita a su madre o padre ---

@sensitive_post_parameters('password', 'confirmar_password')
@never_cache
def registro_adolescente(request):
    rol = rol_en_sesion(request)
    if rol is not None:
        return redirigir_a_portal(rol)
    if request.method == 'POST' and _limite_registro_ip(request, 'reg_adolescente'):
        messages.error(request, 'Demasiados intentos desde tu conexión. Espera unos minutos e intenta de nuevo.')
        form = RegistroAdolescenteForm()
    else:
        form = RegistroAdolescenteForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        alumno = form.save()
        auth_login(request, alumno.user, backend=BACKEND)
        abrir_sesion_rol(request, ALUMNO, alumno)
        _avisar_envio(request, enviar_confirmacion_adolescente(request, alumno.user), alumno.user.email)
        return redirect('adolescente_solicitud')
    return _formulario(
        request, form, titulo='Crea tu cuenta de estudiante', subtitulo='Tus datos', boton='Crear cuenta',
        volver_url=reverse('opcion_user'),
        intro=('Para estudiantes de 14 a 17 años. Cuando confirmes tu correo, invitaremos a tu madre o a tu '
               'padre a ser tu apoderado. Hasta que verifiquemos el vínculo, solo podrás ver el catálogo.'),
    )


@never_cache
def confirmar_correo_adolescente(request, uidb64, token):
    solicitud = _con_token_valido(SolicitudAdolescente.objects.select_related('alumno__user'),
                                  'alumno__user_id', uidb64, token, token_correo_adolescente)
    if solicitud is None:
        return render(request, 'apoderados/enlace_invalido.html', status=400)
    if solicitud.confirmar_correo():
        _enviar_invitacion(request, solicitud, solicitud.correo_apoderado)
    return redirect('adolescente_solicitud' if request.session.get(ALUMNO.clave_sesion) else 'login')


def _enviar_invitacion(request, solicitud, correo):
    if enviar_invitacion(request, solicitud.invitar(correo)):
        messages.success(request, f'Enviamos la invitación a {correo}.')
    else:
        messages.error(request, 'No pudimos enviar la invitación. Inténtalo de nuevo en unos minutos.')


@never_cache
@alumno_required
def solicitud_adolescente(request):
    solicitud = _solicitud_en_sesion(request)
    return render(request, 'apoderados/solicitud.html', {
        'solicitud': solicitud,
        'invitacion': solicitud.ultima_invitacion,
        'vinculos': solicitud.alumno.vinculos_apoderado.select_related('apoderado__user'),
        'form': InvitacionForm(solicitud=solicitud),
        'espera': _segundos_para_reenviar(request),
    })


@require_POST
@alumno_required
def reenviar_correo_adolescente(request):
    solicitud = _solicitud_en_sesion(request)
    if solicitud.correo_confirmado:
        messages.info(request, 'Tu correo ya está confirmado.')
    elif _segundos_para_reenviar(request):
        messages.error(request, 'Espera un minuto antes de pedir otro enlace.')
    else:
        user = solicitud.alumno.user
        _avisar_envio(request, enviar_confirmacion_adolescente(request, user), user.email)
    return redirect('adolescente_solicitud')


@require_POST
@alumno_required
def invitar(request):
    solicitud = _solicitud_en_sesion(request)
    form = InvitacionForm(request.POST, solicitud=solicitud)
    if solicitud.correo_confirmado is None:
        messages.error(request, 'Primero confirma tu correo.')
    elif form.is_valid():
        _enviar_invitacion(request, solicitud, form.cleaned_data['correo_apoderado'])
    else:
        messages.error(request, next(iter(form.errors.values()))[0])
    return redirect('adolescente_solicitud')


@never_cache
def invitacion(request, token):
    pendiente = invitacion_vigente(token)
    if pendiente is None:
        return render(request, 'apoderados/enlace_invalido.html', status=400, context={
            'detalle': 'Pídele al estudiante que te envíe una invitación nueva desde su cuenta.'})
    estudiante = pendiente.solicitud.alumno
    rol = rol_en_sesion(request)
    if rol is not APODERADO:
        # Se guarda el enlace: al entrar o registrarse, el portal ofrece aceptarlo.
        request.session[CLAVE_INVITACION] = token
        return render(request, 'apoderados/invitacion.html', {
            'nombre': estudiante.user.first_name, 'otra_sesion': rol is not None})

    apoderado = _apoderado_en_sesion(request)
    if apoderado.estado == Apoderado.RECHAZADO:
        messages.error(request, 'No puedes aceptar invitaciones porque tu verificación fue rechazada.')
        return redirect(APODERADO.ruta_portal)
    if apoderado.vinculos.filter(alumno=estudiante).exists():
        request.session.pop(CLAVE_INVITACION, None)
        messages.info(request, f'Ya tienes un vínculo con {estudiante.user.first_name}.')
        return redirect(APODERADO.ruta_portal)
    form = AceptarInvitacionForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                vinculo = pendiente.aceptar(apoderado, form.cleaned_data['parentesco'], VERSION_DECLARACION_VINCULO)
                form.guardar_documento(vinculo)
                vinculo.abrir_ticket_si_revisable()
        except ValidationError as error:  # otra pestaña la acepto primero (aceptar() la bloquea y la revisa)
            request.session.pop(CLAVE_INVITACION, None)
            messages.error(request, error.messages[0])
            return redirect(APODERADO.ruta_portal)
        request.session.pop(CLAVE_INVITACION, None)
        messages.success(request, f'Aceptaste la invitación de {estudiante.user.first_name}. Nuestro equipo de soporte '
                                  'revisará el documento que adjuntaste para verificar el vínculo.')
        return redirect(APODERADO.ruta_portal)
    return _formulario(
        request, form, titulo=f'Invitación de {estudiante.user.first_name}', subtitulo='Confirma el vínculo',
        boton='Aceptar invitación', volver_url=reverse(APODERADO.ruta_portal),
        intro=('Si eres su madre o su padre, acepta la invitación y adjunta su certificado de nacimiento. Nuestro '
               'equipo de soporte revisará tu identidad y ese documento antes de verificar el vínculo.'),
    )


@never_cache
@require_POST
def logout_apoderado(request):
    auth_logout(request)
    return redirect('home')
