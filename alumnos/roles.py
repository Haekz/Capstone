"""Unica fuente de verdad para los roles del sistema.

El rol lo define el PERFIL asociado (Alumno, Profesor, Tutor, AgenteSoporte o Apoderado),
porque la sesion guarda el id de ese perfil. No se usa ``CustomUser.rol``: su
valor por defecto es 'alumno' y mandaria a ese portal a cuentas sin perfil.
Sin perfil no hay portal. El orden de ROLES es la precedencia si alguien tuviera dos.
"""

from dataclasses import dataclass

from django.shortcuts import redirect

from .utils import es_menor


@dataclass(frozen=True)
class Rol:
    clave: str          # identificador interno: 'alumno', 'profesor', 'admin'
    perfil: str         # related_name del OneToOne en CustomUser
    campo_id: str       # pk del perfil que se guarda en la sesion
    clave_sesion: str   # clave de sesion que marca el rol activo
    ruta_portal: str    # nombre de la URL del portal del rol
    ruta_logout: str
    etiqueta: str
    texto_panel: str


ALUMNO = Rol('alumno', 'perfil_alumno', 'id_alumno', 'alumno_id',
             'alumno_pag1', 'logout_alumno', 'Alumno', 'Mi portal')
PROFESOR = Rol('profesor', 'perfil_profesor', 'id_profesor', 'profesor_id',
               'panel_profesor', 'logout_prof', 'Profesor', 'Mi panel')
ADMIN = Rol('admin', 'perfil_tutor', 'id_tutor', 'admin_id',
            'dashboard_admin', 'logout_admin', 'Administrador', 'Panel admin')
# Equipo de soporte (app soporte): revisa verificaciones con documentos.
SOPORTE = Rol('soporte', 'perfil_soporte', 'id_agente', 'soporte_id',
              'panel_soporte', 'logout_soporte', 'Soporte', 'Panel soporte')
# Adulto responsable de menores (app apoderados). Ultimo: no gana a ningun otro
# rol, y su sesion no abre nada de los demas portales.
APODERADO = Rol('apoderado', 'perfil_apoderado', 'id_apoderado', 'apoderado_id',
                'portal_apoderado', 'logout_apoderado', 'Apoderado', 'Mi cuenta')

ROLES = (ALUMNO, PROFESOR, ADMIN, SOPORTE, APODERADO)
# Abren sus propios tickets de soporte (D10). El publico usa el formulario de contacto.
ROLES_CON_TICKETS = (ALUMNO, PROFESOR, APODERADO)


def abre_tickets(rol, user):
    """D10 y D18: alumno, profesor y apoderado abren tickets; el alumno menor no:
    los abre su apoderado por el."""
    return rol in ROLES_CON_TICKETS and not (rol == ALUMNO and es_menor(user))


def perfil_de(user, rol):
    """Perfil del usuario para ``rol`` o None.

    getattr con default es seguro: el descriptor de una OneToOne inversa
    lanza RelatedObjectDoesNotExist, que hereda de AttributeError.
    """
    return getattr(user, rol.perfil, None)


def resolver_rol(user):
    """Devuelve (rol, perfil) segun el perfil asociado, o (None, None)."""
    if user is None or not user.is_authenticated:
        return None, None
    for rol in ROLES:
        perfil = perfil_de(user, rol)
        if perfil is not None:
            return rol, perfil
    return None, None


def abrir_sesion_rol(request, rol, perfil):
    """Marca ``rol`` como el unico activo en la sesion.

    Se limpian las demas claves para que nunca convivan dos roles: eso era
    lo que mezclaba portales.
    """
    for otro in ROLES:
        request.session.pop(otro.clave_sesion, None)
    request.session[rol.clave_sesion] = getattr(perfil, rol.campo_id)
    if rol == PROFESOR and not perfil.puede_hacer_clases:
        request.session['aviso_titulo_pendiente'] = True
    else:
        request.session.pop('aviso_titulo_pendiente', None)
    if rol == APODERADO and (
        perfil.estado != perfil.VERIFICADO or perfil.vinculos.exclude(estado='verificado').exists()
    ):
        request.session['aviso_apoderado_pendiente'] = True
    else:
        request.session.pop('aviso_apoderado_pendiente', None)


def rol_en_sesion(request):
    """Rol activo segun la sesion, o None."""
    for rol in ROLES:
        if request.session.get(rol.clave_sesion):
            return rol
    return None


def redirigir_a_portal(rol):
    return redirect(rol.ruta_portal)
