"""Modelos de la app alumnos, separados por tema. Se reexportan aqui para que Django los registre
y para que ``from alumnos.models import X`` siga funcionando en todo el proyecto."""

from .usuarios import Alumno, CustomUser, Especialidad, FotoPerfil, Genero, Profesor, ProfesorQuerySet, Tutor
from .clases import (
    Asignatura, Clase, ClaseQuerySet, Inscripcion, InscripcionQuerySet, MensajeSalaVirtual, SesionClase,
    SesionClaseManager, SesionClaseQuerySet,
)
from .pagos import PaqueteClases, PaqueteClasesQuerySet, Suscripcion, SuscripcionQuerySet
from .videos import CompraVideosExtra, DevolucionVideos, ReembolsoTransbank, Video, VideoCompartido
from .especializaciones import Especializacion
from .reportes import Reporte
from .retiros import TIPOS_CUENTA, Banco, CuentaBancaria, SolicitudRetiro
from .clase_extra import SolicitudClaseExtra
from .aceptacion import AceptacionLegal

__all__ = [
    'Alumno', 'CustomUser', 'Especialidad', 'FotoPerfil', 'Genero', 'Profesor', 'ProfesorQuerySet', 'Tutor',
    'Asignatura', 'Clase', 'ClaseQuerySet', 'Inscripcion', 'InscripcionQuerySet', 'MensajeSalaVirtual', 'SesionClase',
    'SesionClaseManager', 'SesionClaseQuerySet',
    'PaqueteClases', 'PaqueteClasesQuerySet', 'Suscripcion', 'SuscripcionQuerySet', 'Video', 'VideoCompartido',
    'CompraVideosExtra',
    'Especializacion',
    'Reporte',
    'TIPOS_CUENTA', 'Banco', 'CuentaBancaria', 'SolicitudRetiro',
    'SolicitudClaseExtra',
    'AceptacionLegal',
]
