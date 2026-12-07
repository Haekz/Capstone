from django.urls import path

from . import views

urlpatterns = [
    path('', views.mis_notificaciones, name='mis_notificaciones'),
    path('sin-leer/', views.notificaciones_sin_leer, name='notificaciones_sin_leer'),
    path('marcar-leidas/', views.notificaciones_marcar_leidas, name='notificaciones_marcar_leidas'),
]
