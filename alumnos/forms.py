from django import forms
from django.contrib.auth import get_user_model

from mensajes.filtro import exigir_sin_contacto

from .models import Alumno, Especialidad, Genero, MensajeSalaVirtual, Profesor


class FiltroClasesForm(forms.Form):
    """Filtros del catalogo del portal del alumno (GET).

    Las opciones salen de la base (Especialidad), no de valores fijos en el HTML. Un valor invalido no
    rompe la pagina: ese campo queda fuera de cleaned_data y simplemente no filtra.
    """
    especialidad = forms.ModelChoiceField(
        queryset=Especialidad.objects.order_by('nombre'), required=False,
        empty_label='Todas', label='Especialidad',
        widget=forms.Select(attrs={'class': 'catalog-filter-input'}),
    )
    disponible = forms.BooleanField(
        required=False, label='Solo con horarios y cupos disponibles',
    )
    # "Ver horarios" de un profesor: va oculto y solo acepta profesores con titulo aprobado (como el resto del catalogo).
    profesor = forms.ModelChoiceField(
        queryset=Profesor.objects.habilitados(), required=False, widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('auto_id', 'filtro-%s')
        kwargs.setdefault('label_suffix', '')
        super().__init__(*args, **kwargs)

class AlumnoForm(forms.ModelForm):
    # Campos de CustomUser
    nombre = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre Completo'}), label='Nombre Completo')
    rut = forms.CharField(max_length=12, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'RUT (ej: 12.345.678-9)'}), label='RUT')
    direccion = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Dirección'}), label='Dirección')
    fecha_nacimiento = forms.DateField(widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}), label='Fecha de Nacimiento')
    correo_electronico = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'correo@ejemplo.com'}), label='Correo Electrónico')
    telefono = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '987654321'}), label='Teléfono', required=False)
    genero = forms.ModelChoiceField(queryset=Genero.objects.all(), widget=forms.Select(attrs={'class': 'form-control'}), label='Género', required=False)
    
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Contraseña'}),
        label='Contraseña',
        min_length=6
    )
    confirm_password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Confirmar Contraseña'}),
        label='Confirmar Contraseña',
        min_length=6
    )

    class Meta:
        model = Alumno
        fields = ['nivel_educacion']
        widgets = {
            'nivel_educacion': forms.Select(attrs={'class': 'form-control'}),
        }
        labels = {
            'nivel_educacion': 'Nivel de Educación',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Texto guia en vez de '---------' en los selects.
        nivel = self.fields['nivel_educacion']
        nivel.choices = [('', 'Selecciona tu nivel')] + [c for c in nivel.choices if c[0]]
        self.fields['genero'].empty_label = 'Selecciona tu género'

    def clean_fecha_nacimiento(self):
        fecha = self.cleaned_data.get('fecha_nacimiento')
        if fecha:
            from .utils import error_fecha_nacimiento
            error = error_fecha_nacimiento(fecha)
            if error:
                raise forms.ValidationError(error)
        return fecha

    def clean_rut(self):
        rut = (self.cleaned_data.get('rut') or '').strip()
        if rut:
            from .backends import normalizar_rut_canonico
            from .utils import validar_rut_chileno
            if not validar_rut_chileno(rut):
                raise forms.ValidationError("El RUT ingresado no es válido.")
            return normalizar_rut_canonico(rut)
        return rut

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError({"confirm_password": "Las contraseñas no coinciden."})

        rut = cleaned_data.get("rut")
        correo = cleaned_data.get("correo_electronico")

        # Aqui y no en clean_password: hace falta el RUT y el correo (Seg-3).
        if password:
            from .utils import validar_clave_nueva
            try:
                validar_clave_nueva(password, rut, correo, cleaned_data.get('nombre', ''))
            except forms.ValidationError as error:
                self.add_error('password', error)

        if rut and correo:
            from .utils import usuario_existe
            error_msg = usuario_existe(rut, correo)
            if error_msg:
                raise forms.ValidationError(error_msg)

        return cleaned_data

    def save(self, commit=True):
        from django.db import transaction
        alumno = super().save(commit=False)
        password = self.cleaned_data.get('password')
        rut = self.cleaned_data.get('rut')
        correo = self.cleaned_data.get('correo_electronico')
        nombre = self.cleaned_data.get('nombre')

        User = get_user_model()
        with transaction.atomic():
            user = User.objects.create_user(
                username=rut,
                rut=rut,
                email=correo,
                rol='alumno',
                password=password,
                first_name=nombre,
                telefono=self.cleaned_data.get('telefono', ''),
                direccion=self.cleaned_data.get('direccion', ''),
                fecha_nacimiento=self.cleaned_data.get('fecha_nacimiento'),
                genero=self.cleaned_data.get('genero')
            )
            alumno.user = user
            if commit:
                alumno.save()
        return alumno


class MensajeSalaForm(forms.Form):
    """Mensaje del chat de la sala virtual: no vacio, con largo maximo y sin datos de contacto (hay menores)."""

    texto = forms.CharField(
        max_length=MensajeSalaVirtual.LARGO_MAX,
        error_messages={
            'required': 'Escribe un mensaje antes de enviar.',
            'max_length': f'El mensaje no puede superar los {MensajeSalaVirtual.LARGO_MAX} caracteres.',
        },
    )

    def clean_texto(self):
        texto = self.cleaned_data['texto']
        exigir_sin_contacto(texto)  # mensajes/filtro.py: el error no repite el texto del usuario
        return texto
