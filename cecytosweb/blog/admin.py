from django.contrib import admin

from .models import (Administrador, Alumno, Asistencia, Calificacion, CrearComentario,
                     Docente, Justificante, Materia, Notificacion, Reporte, Retardo, Tutor)


@admin.register(Alumno)
class AlumnoAdmin(admin.ModelAdmin):
    list_display = ('num_control_alumno', 'nombre_alumno', 'grado_alumno', 'grupo_alumno')
    search_fields = ('num_control_alumno', 'nombre_alumno')


@admin.register(Docente)
class DocenteAdmin(admin.ModelAdmin):
    list_display = ('nombre_docente', 'correo_docente', 'materia_docente')
    search_fields = ('nombre_docente',)


@admin.register(Tutor)
class TutorAdmin(admin.ModelAdmin):
    list_display = ('nombre_tutor', 'correo_tutor')
    search_fields = ('nombre_tutor',)
    filter_horizontal = ('alumnos',)  # Aquí se asignan los alumnos a cada tutor


@admin.register(Administrador)
class AdministradorAdmin(admin.ModelAdmin):
    list_display = ('nombre_administrador', 'correo_administrador', 'tipo_administrativo')


@admin.register(Reporte)
class ReporteAdmin(admin.ModelAdmin):
    list_display = ('num_reporte', 'titulo_reporte', 'alumno_reporte', 'fecha_reporte')
    search_fields = ('titulo_reporte', 'alumno_reporte__nombre_alumno')


@admin.register(Justificante)
class JustificanteAdmin(admin.ModelAdmin):
    list_display = ('alumno', 'fecha_falta', 'estado')
    list_filter = ('estado',)


@admin.register(Materia)
class MateriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'semestre')
    list_filter = ('semestre',)


@admin.register(Asistencia)
class AsistenciaAdmin(admin.ModelAdmin):
    list_display = ('alumno', 'materia', 'fecha', 'estado')
    list_filter = ('estado', 'fecha')


@admin.register(Calificacion)
class CalificacionAdmin(admin.ModelAdmin):
    list_display = ('alumno', 'materia', 'parcial1', 'parcial2', 'parcial3')


@admin.register(Retardo)
class RetardoAdmin(admin.ModelAdmin):
    list_display = ('alumno', 'fecha', 'hora_llegada', 'docente')


admin.site.register(Notificacion)


@admin.register(CrearComentario)
class CrearComentarioAdmin(admin.ModelAdmin):
    list_display = ('alumno', 'rol_autor', 'fecha', 'mensaje')
    list_filter = ('rol_autor', 'fecha',)
    search_fields = ('alumno__nombre_alumno', 'alumno__num_control_alumno', 'mensaje')
    readonly_fields = ('alumno', 'autor', 'rol_autor', 'mensaje', 'fecha')
