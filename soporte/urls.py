from django.urls import path

from . import escalamientos, reportes, views

urlpatterns = [
    path('', views.panel, name='panel_soporte'),
    path('actualizaciones/', views.panel_actualizaciones, name='panel_soporte_actualizaciones'),
    path('tickets/<int:id_ticket>/', reportes.ver_reporte, name='soporte_reporte'),
    path('tickets/<int:id_ticket>/actualizaciones/', reportes.ver_reporte_actualizaciones, name='soporte_reporte_actualizaciones'),
    path('tickets/<int:id_ticket>/estado/', reportes.cambiar_estado, name='soporte_cambiar_estado'),
    path('tickets/<int:id_ticket>/reasignar/', views.reasignar_ticket, name='soporte_reasignar'),
    path('tickets/<int:id_ticket>/escalar/', escalamientos.escalar_ticket, name='soporte_escalar'),
    path('mis-tickets/', reportes.mis_tickets, name='mis_tickets'),
    path('mis-tickets/actualizaciones/', reportes.mis_tickets_actualizaciones, name='mis_tickets_actualizaciones'),
    path('mis-tickets/nuevo/', reportes.nuevo_ticket, name='nuevo_ticket'),
    path('mis-tickets/<int:id_ticket>/', reportes.mi_ticket, name='mi_ticket'),
    path('mis-tickets/<int:id_ticket>/actualizaciones/', reportes.mi_ticket_actualizaciones, name='mi_ticket_actualizaciones'),
    path('salir/', views.logout_soporte, name='logout_soporte'),
]
