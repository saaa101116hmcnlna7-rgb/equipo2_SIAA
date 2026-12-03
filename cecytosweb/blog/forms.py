from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import (Alumno, Calificacion, CrearComentario, Docente, Justificante, Materia,
                     Reporte, Retardo, Tutor)


class BootstrapMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.Select):
                clase = 'form-select'
            elif isinstance(campo.widget, forms.CheckboxInput):
                clase = 'form-check-input'
            else:
                clase = 'form-control'
            campo.widget.attrs['class'] = clase


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


class RegistroUsuarioForm(BootstrapMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ['username']


class AlumnoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Alumno
        fields = [
            'num_control_alumno', 'nombre_alumno', 'edad_alumno', 'fecha_nacimiento_alumno',
            'grado_alumno', 'grupo_alumno', 'turno_alumno', 'carrera_alumno', 'curp_alumno',
            'correo_alumno', 'telefono_alumno', 'direccion_alumno',
        ]
        labels = {
            'num_control_alumno': 'Número de control',
            'nombre_alumno': 'Nombre completo',
            'edad_alumno': 'Edad',
            'fecha_nacimiento_alumno': 'Fecha de nacimiento',
            'grado_alumno': 'Grado (semestre)',
            'grupo_alumno': 'Grupo',
            'turno_alumno': 'Turno',
            'carrera_alumno': 'Carrera',
            'curp_alumno': 'CURP',
            'correo_alumno': 'Correo electrónico',
            'telefono_alumno': 'Teléfono',
            'direccion_alumno': 'Dirección',
        }
        widgets = {
            'fecha_nacimiento_alumno': forms.DateInput(attrs={'type': 'date'}),
            'direccion_alumno': forms.Textarea(attrs={'rows': 2}),
        }


class DocenteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Docente
        fields = [
            'nombre_docente', 'edad_docente', 'curp_docente', 'correo_docente',
            'telefono_docente', 'materia_docente', 'carrera_docente',
        ]
        labels = {
            'nombre_docente': 'Nombre completo',
            'edad_docente': 'Edad',
            'curp_docente': 'CURP',
            'correo_docente': 'Correo electrónico',
            'telefono_docente': 'Teléfono',
            'materia_docente': 'Materia',
            'carrera_docente': 'Carrera',
        }


class TutorForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Tutor
        fields = ['nombre_tutor', 'edad_tutor', 'curp_tutor', 'correo_tutor', 'telefono_tutor']
        labels = {
            'nombre_tutor': 'Nombre completo',
            'edad_tutor': 'Edad',
            'curp_tutor': 'CURP',
            'correo_tutor': 'Correo electrónico',
            'telefono_tutor': 'Teléfono',
        }

    num_control_hijo = forms.CharField(
        max_length=20, label='Número de control del alumno',
        help_text='Se vincula tu cuenta con este alumno para que veas su información.',
    )

    def clean_num_control_hijo(self):
        numero = self.cleaned_data['num_control_hijo'].strip()
        if not Alumno.objects.filter(pk=numero).exists():
            raise forms.ValidationError('No existe ningún alumno registrado con ese número de control.')
        return numero


class ReporteForm(BootstrapMixin, forms.ModelForm):
    
    class Meta:
        model = Reporte
        fields = [
            'titulo_reporte', 'alumno_reporte', 'motivo_reporte', 'sancion_reporte',
            'observaciones_reporte', 'firma_orientadora_reporte', 'firma_alumno_reporte',
        ]
        labels = {
            'titulo_reporte': 'Título',
            'alumno_reporte': 'Alumno',
            'motivo_reporte': 'Motivo',
            'sancion_reporte': 'Sanción',
            'observaciones_reporte': 'Observaciones',
            'firma_orientadora_reporte': 'Firma de la orientadora (imagen)',
            'firma_alumno_reporte': 'Firma del alumno (imagen)',
        }
        widgets = {
            'motivo_reporte': forms.Textarea(attrs={'rows': 3}),
            'sancion_reporte': forms.Textarea(attrs={'rows': 2}),
            'observaciones_reporte': forms.Textarea(attrs={'rows': 2}),
        }


def etiqueta_alumno(alumno):
    return f"{alumno.nombre_alumno} — {alumno.num_control_alumno} (grupo {alumno.grupo_alumno})"


class JustificanteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Justificante
        fields = ['alumno', 'fecha_falta', 'fecha_fin_falta', 'motivo', 'comprobante']
        labels = {
            'alumno': 'Alumno',
            'fecha_falta': 'Fecha de la falta (o primer día)',
            'fecha_fin_falta': 'Último día de falta (si faltó varios días)',
            'motivo': 'Motivo',
            'comprobante': 'Comprobante (PDF o imagen, opcional)',
        }
        widgets = {
            'fecha_falta': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'fecha_fin_falta': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'motivo': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['alumno'].queryset = Alumno.objects.order_by('grupo_alumno', 'nombre_alumno')
        self.fields['alumno'].label_from_instance = etiqueta_alumno

    def clean_fecha_fin_falta(self):
        fecha = self.cleaned_data['fecha_fin_falta']
        if fecha and fecha > timezone.localdate():
            raise forms.ValidationError('La fecha no puede ser futura.')
        return fecha

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get('fecha_falta'), datos.get('fecha_fin_falta')
        if inicio and fin and fin < inicio:
            self.add_error('fecha_fin_falta', 'El último día no puede ser anterior al primero.')
        return datos

    def clean_fecha_falta(self):
        fecha = self.cleaned_data['fecha_falta']
        if fecha > timezone.localdate():
            raise forms.ValidationError('La fecha de la falta no puede ser futura.')
        return fecha


class ComentarioForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = CrearComentario
        fields = ['mensaje']
        labels = {'mensaje': 'Tu comentario'}
        widgets = {'mensaje': forms.Textarea(attrs={'rows': 4})}


class RetardoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Retardo
        fields = ['alumno', 'hora_llegada', 'motivo']
        labels = {
            'alumno': 'Alumno',
            'hora_llegada': 'Hora de llegada',
            'motivo': 'Motivo por el cual llegó tarde',
        }
        widgets = {
            'hora_llegada': forms.TimeInput(attrs={'type': 'time'}),
            'motivo': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['alumno'].queryset = Alumno.objects.order_by('grupo_alumno', 'nombre_alumno')
        self.fields['alumno'].label_from_instance = etiqueta_alumno


class CalificacionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Calificacion
        fields = ['materia', 'parcial1', 'parcial2', 'parcial3']
        labels = {'materia': 'Materia', 'parcial1': 'Parcial 1', 'parcial2': 'Parcial 2',
                  'parcial3': 'Parcial 3'}
        widgets = {
            nombre: forms.NumberInput(attrs={'min': 0, 'max': 10, 'step': '0.1'})
            for nombre in ('parcial1', 'parcial2', 'parcial3')
        }

    def clean(self):
        datos = super().clean()
        for campo in ('parcial1', 'parcial2', 'parcial3'):
            valor = datos.get(campo)
            if valor is not None and not (0 <= valor <= 10):
                self.add_error(campo, 'La calificación debe estar entre 0 y 10.')
        return datos


class SeleccionAsistenciaForm(BootstrapMixin, forms.Form):
    grupo = forms.CharField(max_length=10, label='Grupo')
    materia = forms.ModelChoiceField(queryset=Materia.objects.all(), required=False,
                                     empty_label='(sin materia)', label='Materia')
    fecha = forms.DateField(label='Fecha',
                            widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))


class MateriaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Materia
        fields = ['nombre', 'semestre']
        labels = {'nombre': 'Nombre de la materia', 'semestre': 'Semestre'}


class AvisoForm(BootstrapMixin, forms.Form):
    DESTINOS = (
        ('todos', 'Todos (alumnos y tutores)'),
        ('grupo', 'Un grupo en específico'),
    )
    destino = forms.ChoiceField(choices=DESTINOS, label='Destinatarios')
    grupo = forms.CharField(max_length=10, required=False, label='Grupo',
                            help_text='Solo si el destino es un grupo.')
    mensaje = forms.CharField(max_length=255, label='Mensaje', widget=forms.Textarea(attrs={'rows': 3}))

    def clean(self):
        datos = super().clean()
        if datos.get('destino') == 'grupo' and not datos.get('grupo'):
            self.add_error('grupo', 'Indica el grupo.')
        return datos


class PerfilAlumnoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Alumno
        fields = ['localidad_alumno', 'fecha_nacimiento_alumno', 'estado_nacimiento_alumno',
                  'sexo_alumno', 'enfermedades_alumno', 'telefono_alumno', 'direccion_alumno']
        labels = {
            'localidad_alumno': 'Localidad',
            'fecha_nacimiento_alumno': 'Fecha de nacimiento',
            'estado_nacimiento_alumno': 'Estado de nacimiento',
            'sexo_alumno': 'Sexo',
            'enfermedades_alumno': 'Enfermedades',
            'telefono_alumno': 'Teléfono',
            'direccion_alumno': 'Dirección',
        }
        widgets = {
            'fecha_nacimiento_alumno': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'enfermedades_alumno': forms.Textarea(attrs={'rows': 2}),
            'direccion_alumno': forms.Textarea(attrs={'rows': 2}),
        }
