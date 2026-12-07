from django.urls import path
from django.views.generic import RedirectView

from .views import (
    contactos,
    nosotros,
    planes,
    servicios,
    opcion_user,
    regis_alum,
    alumnos_reg,
    alumno_pag1,
    guardar_intereses,
    custom_login,
    logout_alumno,
)
from .reservas import (
    inscribir_clase,
    cancelar_inscripcion,
    reprogramar_inscripcion,
    listar_sesiones_disponibles,
    reservar_sesion,
)
from .webpay import comprar_paquete, comprar_videos_extra, confirmacion
from .views_clase_extra import horas_clase_extra, pedir_clase_extra
from .sala_virtual import (
    enviar_mensaje_sala, finalizar_directo, iniciar_directo, mensajes_sala, sala_virtual,
)
from .detalle_clase import detalle_clase
from .perfil_profesor import perfil_profesor
from .views_videos import ver_video, videos_alumno
from . import views_soporte_videos

urlpatterns = [
    path('profesores/<int:id_profesor>/', perfil_profesor, name='perfil_profesor'),
    path('sala-virtual/<int:clase_id>/', sala_virtual, name='sala_virtual'),
    path('clase/<int:pk>/', detalle_clase, name='detalle_clase'),
    path('sala-virtual/<int:clase_id>/iniciar/', iniciar_directo, name='iniciar_directo'),
    path('sala-virtual/<int:clase_id>/finalizar/', finalizar_directo, name='finalizar_directo'),
    path('sala-virtual/<int:clase_id>/chat/', mensajes_sala, name='sala_virtual_chat'),
    path('sala-virtual/<int:clase_id>/chat/enviar/', enviar_mensaje_sala, name='sala_virtual_chat_enviar'),
    # Sitio público
    # El home canónico vive en la raíz ('/') y se registra en lbwus/urls.py.
    # Aquí solo redirigimos para no romper enlaces antiguos a /alumnos/.
    path('', RedirectView.as_view(pattern_name='home', permanent=False), name='alumnos_index'),
    path('contactos', contactos, name='contactos'),
    path('nosotros', nosotros, name='nosotros'),
    path('planes', planes, name='planes'),
    path('servicios', servicios, name='servicios'),
    path('select', opcion_user, name='opcion_user'),

    # Alumno
    path('registro_alumno', regis_alum, name='regis_alum'),
    path('alumnos_reg', alumnos_reg, name='alumnos_reg'),
    path('alumno_home', alumno_pag1, name='alumno_pag1'),
    path('intereses/', guardar_intereses, name='guardar_intereses'),
    path('login/', custom_login, name='custom_login_alumno'),
    path('logout_alumno/', logout_alumno, name='logout_alumno'),

    # Funcionalidades del alumno
    path('inscribir_clase/', inscribir_clase, name='inscribir_clase'),
    path('sesiones-disponibles/', listar_sesiones_disponibles, name='sesiones_disponibles'),
    path('reservar-sesion/', reservar_sesion, name='reservar_sesion'),
    path('clase-extra/horas/', horas_clase_extra, name='clase_extra_horas'),
    path('clase-extra/pedir/', pedir_clase_extra, name='clase_extra_pedir'),
    path(
        'cancelar_inscripcion/<int:pk>/',
        cancelar_inscripcion,
        name='cancelar_inscripcion'
    ),
    path('reprogramar_inscripcion/<int:pk>/', reprogramar_inscripcion, name='reprogramar_inscripcion'),

    # Pago / Transbank
    path('confirmacion', confirmacion, name='confirmacion'),
    path('comprar-paquete/', comprar_paquete, name='comprar_paquete'),
    path('comprar-videos-extra/', comprar_videos_extra, name='comprar_videos_extra'),

    # Videos que el profesor le compartió (agregado de videos)
    path('mis-videos/', videos_alumno, name='videos_alumno'),
    path('mis-videos/<str:video_id>/ver/', ver_video, name='ver_video'),
    path('soporte/<int:id_ticket>/videos/<str:video_id>/ver/', views_soporte_videos.ver_video,
         name='soporte_ver_video'),
    path('soporte/<int:id_ticket>/videos/<str:video_id>/retirar/', views_soporte_videos.retirar_video,
         name='soporte_retirar_video'),
    path('soporte/<int:id_ticket>/videos/devolver/', views_soporte_videos.devolver_videos,
         name='soporte_devolver_videos'),
    path('soporte/<int:id_ticket>/videos/devoluciones/<int:id_devolucion>/hecha/', views_soporte_videos.devolucion_hecha,
         name='soporte_devolucion_hecha'),
    path('soporte/<int:id_ticket>/videos/devoluciones/<int:id_devolucion>/aprobacion/',
         views_soporte_videos.pedir_aprobacion_devolucion, name='soporte_pedir_aprobacion'),
    path('soporte/<int:id_ticket>/videos/devoluciones/<int:id_devolucion>/reintentar/',
         views_soporte_videos.reintentar_reembolso, name='soporte_reintentar_reembolso'),
]
