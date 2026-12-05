"""Archivos de video en Cloudflare R2 (API compatible con S3). La ficha de cada video es la tabla Video (videoteca.py).

El alumno no descarga desde la web: tras revisar su acceso, la web lo redirige a un enlace firmado que vence
(enlace()) y R2 entrega el archivo, con Range para adelantar y retroceder. Asi el video no pasa por el servidor.

Sin las cuatro variables R2_* los videos quedan desactivados: _s3() lanza AlmacenNoConfigurado. Un solo cliente por
proceso, creado al primer uso (seguro con los workers de Gunicorn).
Regla: las claves nunca se escriben en logs, excepciones ni respuestas.
"""

from pathlib import Path
import re
import shutil
import threading

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.http import HttpResponse, StreamingHttpResponse

# Un video dura hasta 30 minutos: el enlace alcanza para verlo entero con pausas. Si vence igual, el reproductor
# pide otro a la web (videos_apoyo.html) y sigue desde el mismo segundo.
DURACION_ENLACE_SEG = 2 * 60 * 60

_cliente = None
_candado = threading.Lock()


class AlmacenNoConfigurado(Exception):
    """Faltan variables R2_*: los videos estan desactivados."""


ERRORES = (AlmacenNoConfigurado, BotoCoreError, ClientError)  # "R2 no esta disponible": lo que hay que atrapar


def _s3():
    global _cliente
    if _cliente is None:
        with _candado:
            if _cliente is None:
                if not settings.R2_CONFIGURADO:
                    raise AlmacenNoConfigurado('Faltan las variables R2_*.')
                _cliente = boto3.client(
                    's3',
                    endpoint_url=settings.R2_ENDPOINT,
                    aws_access_key_id=settings.R2_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
                    region_name='auto',  # R2 no tiene regiones; 'auto' es lo que pide Cloudflare
                    config=Config(signature_version='s3v4', retries={'max_attempts': 3, 'mode': 'standard'}),
                )
    return _cliente


def usar_cliente(cliente):
    """Inyecta un cliente (un R2 de mentira) en pruebas."""
    global _cliente
    with _candado:
        _cliente = cliente


def restablecer():
    """Vuelve al estado inicial: el proximo uso crea un cliente nuevo con los settings de ese momento."""
    usar_cliente(None)


def _usa_local():
    return _cliente is None and not settings.R2_CONFIGURADO and getattr(settings, 'VIDEOS_LOCAL', False)


def exigir_configurado():
    """AlmacenNoConfigurado si faltan las variables R2_* y no hay volumen local."""
    if _usa_local():
        return
    _s3()


def _clave(video_id):
    return f'videos/{video_id}.mp4'


def ruta_local(video_id):
    """Ruta en MEDIA_ROOT si el almacenamiento usa volumen local, o None si usa R2."""
    if not _usa_local():
        return None
    return Path(settings.MEDIA_ROOT) / 'videos' / f'{video_id}.mp4'


def guardar(video_id, archivo):
    """Sube el archivo a R2 o lo guarda en el volumen local (desde donde este su posicion actual)."""
    ruta = ruta_local(video_id)
    if ruta is not None:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, 'wb') as destino:
            if hasattr(archivo, 'chunks'):
                for trozo in archivo.chunks():
                    destino.write(trozo)
            else:
                shutil.copyfileobj(archivo, destino)
        return
    _s3().upload_fileobj(archivo, settings.R2_BUCKET, _clave(video_id), ExtraArgs={'ContentType': 'video/mp4'})


def enlace(video_id):
    """Enlace firmado para ver el video; vence en DURACION_ENLACE_SEG. Se firma aqui mismo: no consulta a R2."""
    return _s3().generate_presigned_url('get_object', Params={'Bucket': settings.R2_BUCKET, 'Key': _clave(video_id)},
                                        ExpiresIn=DURACION_ENLACE_SEG)


def borrar(video_id):
    ruta = ruta_local(video_id)
    if ruta is not None:
        ruta.unlink(missing_ok=True)
        return
    _s3().delete_object(Bucket=settings.R2_BUCKET, Key=_clave(video_id))


_TROZO_VIDEO = 256 * 1024
_RANGO_RE = re.compile(r'^bytes=(\d*)-(\d*)$')


def _rango_bytes(cabecera, total):
    """Parsea la cabecera Range: bytes=... y devuelve (desde, hasta), o None si pide todo.
    Lanza ValueError si el rango pedido esta fuera del archivo (416)."""
    if not cabecera or total <= 0:
        return None
    pedido = _RANGO_RE.match(cabecera.strip())
    if not pedido or (not pedido.group(1) and not pedido.group(2)):
        return None
    inicio, fin = pedido.groups()
    if not inicio:  # bytes=-N: los ultimos N bytes
        cantidad = int(fin)
        if cantidad == 0:
            raise ValueError
        return max(total - cantidad, 0), total - 1
    desde = int(inicio)
    if fin and int(fin) < desde:
        return None
    if desde >= total:
        raise ValueError
    return desde, min(int(fin), total - 1) if fin else total - 1


def _trozos_archivo(ruta, desde, hasta):
    lector = open(ruta, 'rb')
    try:
        lector.seek(desde)
        restante = hasta - desde + 1
        while restante > 0:
            dato = lector.read(min(_TROZO_VIDEO, restante))
            if not dato:
                break
            restante -= len(dato)
            yield dato
    finally:
        lector.close()


def responder_archivo_local(request, ruta):
    """Entrega un MP4 desde disco soportando HTTP Range (206 Partial Content) para poder adelantar y retroceder."""
    total = ruta.stat().st_size
    if total == 0:
        respuesta = HttpResponse(b'', content_type='video/mp4')
        respuesta['Content-Length'] = '0'
        respuesta['Accept-Ranges'] = 'bytes'
        respuesta['Cache-Control'] = 'no-store'
        return respuesta
    cabecera = request.headers.get('Range') if request is not None else None
    try:
        tramo = _rango_bytes(cabecera, total)
    except ValueError:
        respuesta = HttpResponse(status=416)
        respuesta['Content-Range'] = f'bytes */{total}'
        return respuesta
    desde, hasta = tramo or (0, total - 1)
    respuesta = StreamingHttpResponse(
        _trozos_archivo(ruta, desde, hasta),
        status=206 if tramo else 200,
        content_type='video/mp4',
    )
    respuesta['Content-Length'] = str(hasta - desde + 1)
    respuesta['Accept-Ranges'] = 'bytes'
    respuesta['Cache-Control'] = 'no-store'
    if tramo:
        respuesta['Content-Range'] = f'bytes {desde}-{hasta}/{total}'
    return respuesta
