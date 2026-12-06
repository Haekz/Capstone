from django.urls import path
from .views import (
    menu, home_adm, planes_adm, nosotros_adm,
    crud, alumnos_del,
    dashboard_admin, ajustes_admin, logout_admin,
    aprobar_retiro, rechazar_retiro, marcar_pagado_retiro
)
from .asignaturas import asignaturas_adm, crear_asignatura, eliminar_asignatura, renombrar_asignatura
from .escalados import aprobar_devolucion_manual, casos_escalados, crear_asignatura_pedida, indicar_escalado
from .tickets import tickets_admin, tickets_profesores, ver_ticket_admin, ver_ticket_profesor
from .titulos import (titulos_adm, ver_titulo, resolver_titulo, ver_especializacion, resolver_especializacion,
                      pedir_asignatura)

urlpatterns = [
    # esta parte es de las rutas del portal del administrador
    path('menu', menu, name='menu'),
    path('dashboard/', dashboard_admin, name='dashboard_admin'),
    path('ajustes/', ajustes_admin, name='ajustes_admin'),
    path('reporte_alumnos', crud, name='reporte_alumnos'),  # ruta antigua: la misma redireccion que crud
    path('home_adm', home_adm, name='home_adm'),
    path('planes_adm', planes_adm, name='planes_adm'),
    path('nosotros_adm', nosotros_adm, name='nosotros_adm'),
    # Las clases ya no se crean ni eliminan aqui: las crea soporte al aprobar (fase 3).
    path('aprobar_retiro/<int:pk>/', aprobar_retiro, name='aprobar_retiro'),
    path('rechazar_retiro/<int:pk>/', rechazar_retiro, name='rechazar_retiro'),
    path('pagar_retiro/<int:pk>/', marcar_pagado_retiro, name='marcar_pagado_retiro'),

    # Casos graves que escala el lider de soporte (D5, revisada 05-nov)
    path('casos-escalados/', casos_escalados, name='casos_escalados'),
    path('tickets/', tickets_admin, name='tickets_admin'),
    path('tickets/<int:pk>/', ver_ticket_admin, name='ver_ticket_admin'),
    path('tickets-profesores/', tickets_profesores, name='tickets_profesores'),
    path('tickets-profesores/<int:pk>/', ver_ticket_profesor, name='ver_ticket_profesor'),
    path('asignaturas/', asignaturas_adm, name='asignaturas_adm'),
    path('asignaturas/crear/', crear_asignatura, name='crear_asignatura'),
    path('asignaturas/<int:pk>/renombrar/', renombrar_asignatura, name='renombrar_asignatura'),
    path('asignaturas/<int:pk>/eliminar/', eliminar_asignatura, name='eliminar_asignatura'),
    path('casos-escalados/<int:pk>/indicar/', indicar_escalado, name='indicar_escalado'),
    path('casos-escalados/<int:pk>/aprobar-devolucion/', aprobar_devolucion_manual, name='aprobar_devolucion_manual'),
    path('casos-escalados/<int:pk>/crear-asignatura/', crear_asignatura_pedida, name='crear_asignatura_pedida'),

    # Titulos profesionales de profesores
    path('titulos/', titulos_adm, name='titulos_adm'),
    path('titulos/<int:pk>/archivo/', ver_titulo, name='ver_titulo'),
    path('titulos/<int:pk>/resolver/', resolver_titulo, name='resolver_titulo'),
    path('especializaciones/<int:pk>/archivo/', ver_especializacion, name='ver_especializacion'),
    path('especializaciones/<int:pk>/resolver/', resolver_especializacion, name='resolver_especializacion'),
    path('especializaciones/<int:pk>/pedir-asignatura/', pedir_asignatura, name='pedir_asignatura'),

    # esta parte es de las rutas CRUD de alumnos
    path('crud/', crud, name='crud'),
    path('alumnos_del/<int:pk>/', alumnos_del, name='alumnos_del'),
    path('logout_admin/', logout_admin, name='logout_admin'),
]
