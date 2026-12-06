"""Vistas del profesor para su biblioteca de videos (agregado de videos, fase 1). La lógica está en videoteca.py.

Si R2 no está configurado o no responde, contestan {'disponible': False} y el panel lo avisa.
"""

from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from alumnos.decorators import profesor_required, profesor_required_json

from . import almacen_videos, entregas, videoteca


def _no_disponible():
    return JsonResponse({'success': False, 'disponible': False,
                         'message': 'Los videos no están disponibles por ahora. Intenta más tarde.'})


@require_GET
@profesor_required_json
def videos_profesor(request):
    profesor_id = request.session['profesor_id']
    try:
        videos = videoteca.listar(profesor_id)
    except videoteca.ERRORES:
        return _no_disponible()
    return JsonResponse({'success': True, 'disponible': True, 'videos': videos,
                         'asignaturas': videoteca.materias(profesor_id),
                         'entregas': entregas.pendientes(profesor_id)})


@require_POST
@profesor_required_json
def subir_video(request):
    try:
        videoteca.subir(request.session['profesor_id'], request.POST.get('asignatura'),
                        request.POST.get('titulo'), request.FILES.get('archivo'))
    except ValidationError as e:
        return JsonResponse({'success': False, 'disponible': True, 'message': e.messages[0]})
    except videoteca.ERRORES:
        return _no_disponible()
    return JsonResponse({'success': True, 'disponible': True, 'message': 'Video publicado en tu biblioteca.'})


@require_POST
@profesor_required_json
def compartir_video(request):
    try:
        entregas.compartir(request.session['profesor_id'], request.POST.get('paquete'), request.POST.get('video'))
    except ValidationError as e:
        return JsonResponse({'success': False, 'disponible': True, 'message': e.messages[0]})
    except videoteca.ERRORES:
        return _no_disponible()
    return JsonResponse({'success': True, 'disponible': True, 'message': 'Video compartido con tu alumno.'})


@require_POST
@profesor_required_json
def eliminar_video(request, video_id):
    try:
        borrado = videoteca.eliminar(request.session['profesor_id'], video_id)
    except ValidationError as e:
        return JsonResponse({'success': False, 'disponible': True, 'message': e.messages[0]})
    except videoteca.ERRORES:
        return _no_disponible()
    if not borrado:
        return JsonResponse({'success': False, 'disponible': True, 'message': 'No encontramos ese video en tu biblioteca.'})
    return JsonResponse({'success': True, 'disponible': True, 'message': 'Video eliminado.'})


@require_GET
@profesor_required
def ver_video_profesor(request, video_id):
    # Primero si existe y es suyo (404), y despues el almacen (503): sin R2, un id inexistente daba 503.
    if not videoteca.es_del_profesor(video_id, request.session['profesor_id']):
        raise Http404
    try:
        ficha = videoteca.ficha(video_id)
        if not ficha:
            raise Http404
        ruta = almacen_videos.ruta_local(ficha.pk)
        if ruta is not None:
            if not ruta.is_file():
                raise Http404
            return almacen_videos.responder_archivo_local(request, ruta)
        respuesta = HttpResponseRedirect(videoteca.enlace(ficha))
        respuesta['Cache-Control'] = 'no-store'
        return respuesta
    except videoteca.ERRORES:
        return HttpResponse(status=503)
