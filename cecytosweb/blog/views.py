from datetime import datetime, time
from functools import wraps
from pathlib import Path

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (AlumnoForm, AvisoForm, CalificacionForm, ComentarioForm, DocenteForm,
                    JustificanteForm, MateriaForm, PerfilAlumnoForm, RegistroUsuarioForm,
                    ReporteForm, RetardoForm, SeleccionAsistenciaForm, TutorForm)
from .models import (Alumno, Asistencia, Calificacion, CrearComentario, Docente, Justificante,
                     Materia, Notificacion, Reporte, Retardo)
from .roles import requiere_rol, rol_de

PERSONAL = ('docente', 'admin')  

PANELES = {
    'admin': 'panel_admin',
    'docente': 'panel_maestro',
    'tutor': 'panel_tutor',
    'alumno': 'panel_alumno',
}




def index(request):
    return render(request, 'blog/index.html')


def bienvenida(request):
    return render(request, 'blog/bienvenida.html')


@login_required
def panel(request):
    
    destino = PANELES.get(rol_de(request.user))
    if destino:
        return redirect(destino)
    messages.warning(request, 'Tu cuenta no tiene un perfil asignado.')
    return redirect('index')




def registro_view(request):
    return render(request, 'inicio_secion/tipo_usuario.html')


def _registrar(request, clase_form, plantilla, campo_correo, requiere_aprobacion=False, despues=None):
    datos = request.POST if request.method == 'POST' else None
    usuario_form = RegistroUsuarioForm(datos)
    perfil_form = clase_form(datos)

    if request.method == 'POST':
      
        validos = [usuario_form.is_valid(), perfil_form.is_valid()]
        if all(validos):
            with transaction.atomic():
                usuario = usuario_form.save(commit=False)
                usuario.email = perfil_form.cleaned_data[campo_correo]
                usuario.is_active = not requiere_aprobacion
                usuario.save()
                perfil = perfil_form.save(commit=False)
                perfil.usuario = usuario
                perfil.save()
                if despues:
                    despues(perfil, perfil_form)

            if requiere_aprobacion:
                messages.info(request, 'Cuenta creada. Un administrador debe aprobarla '
                                       'antes de que puedas iniciar sesión.')
                return redirect('login')

            login(request, usuario)
            messages.success(request, 'Tu cuenta se creó correctamente.')
            return redirect('panel')

    return render(request, plantilla, {'usuario_form': usuario_form, 'perfil_form': perfil_form})


def registrar_alumno(request):
    return _registrar(request, AlumnoForm, 'inicio_secion/nuevo_alumno.html', 'correo_alumno')


def registrar_docente(request):
    return _registrar(request, DocenteForm, 'inicio_secion/nuevo_docente.html',
                      'correo_docente', requiere_aprobacion=True)


def _vincular_alumno(tutor, form):
  
    tutor.alumnos.add(Alumno.objects.get(pk=form.cleaned_data['num_control_hijo']))


def registrar_tutor(request):
    return _registrar(request, TutorForm, 'inicio_secion/nuevo_tutor.html', 'correo_tutor',
                      despues=_vincular_alumno)



def notificar_alumno(alumno, mensaje):
   
    usuarios = []
    if alumno.usuario:
        usuarios.append(alumno.usuario)
    usuarios += [t.usuario for t in alumno.tutores.select_related('usuario') if t.usuario]
    Notificacion.objects.bulk_create([Notificacion(usuario=u, mensaje=mensaje[:255]) for u in usuarios])


def resumen_asistencia(queryset):
    r = queryset.aggregate(
        total=Count('id'),
        asistencias=Count('id', filter=Q(estado='asistencia')),
        faltas=Count('id', filter=Q(estado='falta')),
        retardos=Count('id', filter=Q(estado='retardo')),
    )
    r['porcentaje'] = round(r['asistencias'] * 100 / r['total'], 1) if r['total'] else 0
    return r


def alumno_actual(request):
   
    rol = rol_de(request.user)
    if rol == 'alumno':
        return request.user.alumno
    if rol == 'tutor':
        alumnos = request.user.tutor.alumnos.all()
        elegido = request.GET.get('alumno') or request.session.get('alumno_sel')
        alumno = alumnos.filter(pk=elegido).first() if elegido else None
        alumno = alumno or alumnos.first()
        if alumno:
            request.session['alumno_sel'] = alumno.pk
        return alumno
    return None


def con_alumno(vista):
    
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        alumno = alumno_actual(request)
        if alumno is None:
            messages.info(request, 'Todavía no tienes alumnos vinculados a tu cuenta.')
            return redirect('panel_tutor')
        request.alumno = alumno
        return vista(request, *args, **kwargs)
    return requiere_rol('alumno', 'tutor')(envoltura)


def contexto_resumen(alumno):
    resumen = resumen_asistencia(alumno.asistencias.all())
    total = resumen['total']

    def pct(n):
        return round(n * 100 / total) if total else 0

    return {
        'alumno': alumno,
        'resumen': resumen,
        'barra_asist': pct(resumen['asistencias']),
        'barra_falta': pct(resumen['faltas']),
        'barra_retardo': pct(resumen['retardos']),
        'ultimas': alumno.asistencias.select_related('materia')[:4],
        'reportes': alumno.reportes.select_related('docente_reporte').order_by('-num_reporte'),
        'retardos': alumno.retardos.select_related('docente'),
        'justificantes': alumno.justificantes.all(),
    }


def _a_fecha_hora(fecha):
    return timezone.make_aware(datetime.combine(fecha, time.min))


def estadisticas_generales():
   
    hoy_res = resumen_asistencia(Asistencia.objects.filter(fecha=timezone.localdate()))
    general = resumen_asistencia(Asistencia.objects.all())

    total = general['total'] or 1
    a, f = general['asistencias'] * 100 / total, general['faltas'] * 100 / total
    if general['total']:
        donut = (f"conic-gradient(#3d48e6 0 {a:.2f}%, #e5556b {a:.2f}% {a + f:.2f}%, "
                 f"#f2b84b {a + f:.2f}% 100%)")
    else:
        donut = 'conic-gradient(#6c757d 0 100%)'

    grupos = [
        {'grupo': g['alumno__grupo_alumno'], 'pct': round(g['ok'] * 100 / g['total'])}
        for g in (Asistencia.objects.values('alumno__grupo_alumno')
                  .annotate(total=Count('id'), ok=Count('id', filter=Q(estado='asistencia')))
                  .order_by('alumno__grupo_alumno'))
    ]

    eventos = []
    for x in Asistencia.objects.filter(estado='falta').select_related('alumno')[:5]:
        eventos.append((x.registrado, f'Se registró una falta del alumno {x.alumno}'))
    for x in Reporte.objects.select_related('alumno_reporte').order_by('-num_reporte')[:5]:
        eventos.append((_a_fecha_hora(x.fecha_reporte), f'Se generó un reporte a {x.alumno_reporte}'))
    for x in Retardo.objects.select_related('alumno')[:5]:
        eventos.append((_a_fecha_hora(x.fecha), f'Se generó un retardo a {x.alumno}'))
    for x in Justificante.objects.select_related('alumno')[:5]:
        eventos.append((x.fecha_solicitud,
                        f'Justificante {x.get_estado_display().lower()} de {x.alumno}'))
    eventos.sort(key=lambda e: e[0], reverse=True)

    return {
        'total_alumnos': Alumno.objects.count(),
        'presentes': hoy_res['asistencias'], 'retardos_hoy': hoy_res['retardos'],
        'faltas_hoy': hoy_res['faltas'],
        'general': general, 'donut': donut, 'grupos': grupos,
        'actividades': [e[1] for e in eventos[:4]],
    }




@requiere_rol('alumno')
def panel_alumno(request):
    return render(request, 'blog/panel_alumno.html', contexto_resumen(request.user.alumno))


@con_alumno
def calificaciones(request):
    alumno = request.alumno
    try:
        semestre = int(request.GET.get('semestre', alumno.grado_alumno))
    except ValueError:
        semestre = alumno.grado_alumno
    semestre = min(max(semestre, 1), 6)
    filas = alumno.calificaciones.filter(materia__semestre=semestre).select_related('materia')
    totales = [f.total for f in filas if f.total is not None]
    promedio = round(sum(totales) / len(totales), 1) if totales else None
    return render(request, 'blog/calificaciones.html', {
        'alumno': alumno, 'filas': filas, 'semestre': semestre, 'promedio': promedio,
        'semestres': range(1, max(alumno.grado_alumno, 1) + 1),
    })


@requiere_rol('alumno', 'tutor')
def notificaciones(request):
    lista = list(request.user.notificaciones.all()[:50])
    request.user.notificaciones.filter(leida=False).update(leida=True)
    return render(request, 'blog/notificaciones.html', {'lista': lista})


@con_alumno
def crear_comentario(request):
    form = ComentarioForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        comentario = form.save(commit=False)
        comentario.alumno = request.alumno
        comentario.autor = request.user
        comentario.rol_autor = rol_de(request.user)
        comentario.save()
        messages.success(request, 'Tu comentario se envió al administrador.')
        return redirect('crear_comentario')
    return render(request, 'blog/crear_comentario.html', {
        'form': form,
        'comentarios': request.alumno.comentarios.filter(autor=request.user)[:10],
    })


@requiere_rol('alumno', 'tutor')
def calendario(request):
    return render(request, 'blog/calendario.html')


@con_alumno
def horario(request):
    # Busca la imagen del horario del grupo del alumno: static/blog/img/horario_<grupo>.jpg
    alumno = request.alumno
    nombre = f'blog/img/horario_{alumno.grupo_alumno}.jpg'
    imagen = nombre if finders.find(nombre) else None
    return render(request, 'blog/horario.html', {'alumno': alumno, 'imagen': imagen})


@con_alumno
def perfil(request):
    return render(request, 'blog/perfil.html', {'alumno': request.alumno})


@requiere_rol('alumno')
def perfil_editar(request):
    form = PerfilAlumnoForm(request.POST or None, instance=request.user.alumno)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Perfil actualizado.')
        return redirect('perfil')
    return render(request, 'blog/perfil_editar.html', {'form': form})


@requiere_rol('docente')
def justificar_faltas(request):
    if request.method == 'POST':
        form = JustificanteForm(request.POST, request.FILES)
        if form.is_valid():
            justificante = form.save(commit=False)
            justificante.alumno = request.alumno
            justificante.save()
            messages.success(request, 'Tu justificante se envió para revisión.')
            return redirect('panel_maestro')
    else:
        form = JustificanteForm()
    return render(request, 'blog/justificar_faltas.html', {'form': form})
 


@requiere_rol('docente')
def panel_maestro(request):
    docente = request.user.docente
    return render(request, 'blog/panel_maestro.html', {
        'docente': docente,
        'reportes': docente.reportes_creados.select_related('alumno_reporte').order_by('-num_reporte'),
        'retardos': docente.retardos_creados.select_related('alumno'),
        **estadisticas_generales(),
    })


def _alumno_inicial(request):
    numero = request.GET.get('alumno')
    return {'alumno_reporte': numero, 'alumno': numero} if numero else {}


@requiere_rol('docente', 'admin')
def crear_reporte(request):
    if request.method == 'POST':
        form = ReporteForm(request.POST, request.FILES)
        if form.is_valid():
            reporte = form.save(commit=False)
            reporte.docente_reporte = getattr(request.user, 'docente', None)
            reporte.save()
            notificar_alumno(reporte.alumno_reporte,
                             f'Se generó un reporte a {reporte.alumno_reporte}: {reporte.titulo_reporte}.')
            messages.success(request, 'Reporte guardado.')
            return redirect('reporte_detalle', pk=reporte.pk)
    else:
        form = ReporteForm(initial=_alumno_inicial(request))
    return render(request, 'blog/crear_reporte.html', {'form': form})


@requiere_rol('docente', 'admin')
def crear_retardo(request):
    if request.method == 'POST':
        form = RetardoForm(request.POST)
        if form.is_valid():
            retardo = form.save(commit=False)
            retardo.docente = getattr(request.user, 'docente', None)
            retardo.save()
            notificar_alumno(retardo.alumno, f'Se generó un retardo a {retardo.alumno} el '
                                             f'{retardo.fecha:%d/%m/%Y}.')
            messages.success(request, 'Retardo guardado.')
            return redirect('retardo_detalle', pk=retardo.pk)
    else:
        form = RetardoForm(initial=_alumno_inicial(request))
    return render(request, 'blog/crear_retardo.html', {'form': form})




@requiere_rol(*PERSONAL)
def alumnos(request):
    q = request.GET.get('q', '').strip()
    lista = Alumno.objects.order_by('grupo_alumno', 'nombre_alumno')
    if q:
        lista = lista.filter(
            Q(nombre_alumno__icontains=q) | Q(num_control_alumno__icontains=q)
            | Q(grupo_alumno__icontains=q) | Q(curp_alumno__icontains=q)
        )
    return render(request, 'blog/alumnos.html', {'lista': lista, 'q': q})


@requiere_rol(*PERSONAL)
def alumno_detalle(request, pk):
    alumno = get_object_or_404(Alumno, pk=pk)
    return render(request, 'blog/alumno_detalle.html', {
        'alumno': alumno,
        'resumen': resumen_asistencia(alumno.asistencias.all()),
        'calificaciones': alumno.calificaciones.select_related('materia'),
        'reportes': alumno.reportes.select_related('docente_reporte').order_by('-num_reporte'),
        'retardos': alumno.retardos.select_related('docente'),
        'justificantes': alumno.justificantes.all(),
    })


@requiere_rol(*PERSONAL)
def calificar_alumno(request, pk):
    alumno = get_object_or_404(Alumno, pk=pk)
    form = CalificacionForm(request.POST or None)
    form.fields['materia'].queryset = Materia.objects.filter(semestre=alumno.grado_alumno)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        Calificacion.objects.update_or_create(
            alumno=alumno, materia=d['materia'],
            defaults={'parcial1': d['parcial1'], 'parcial2': d['parcial2'], 'parcial3': d['parcial3']},
        )
        notificar_alumno(alumno, f"Se registraron calificaciones de {d['materia'].nombre}.")
        messages.success(request, 'Calificaciones guardadas.')
        return redirect('alumno_detalle', pk=alumno.pk)
    return render(request, 'blog/calificar.html', {'form': form, 'alumno': alumno})


@requiere_rol(*PERSONAL)
def registrar_asistencia(request):
    datos = request.POST if request.method == 'POST' else request.GET
    form = (SeleccionAsistenciaForm(datos) if datos
            else SeleccionAsistenciaForm(initial={'fecha': timezone.localdate()}))
    filas, contexto = [], {}
    if datos and form.is_valid():
        grupo = form.cleaned_data['grupo']
        materia = form.cleaned_data['materia']
        fecha = form.cleaned_data['fecha']
        alumnos_grupo = list(Alumno.objects.filter(grupo_alumno__iexact=grupo)
                             .order_by('nombre_alumno'))
        existentes = {a.alumno_id: a.estado for a in
                      Asistencia.objects.filter(fecha=fecha, materia=materia, alumno__in=alumnos_grupo)}
        if request.method == 'POST':
            with transaction.atomic():
                for alumno in alumnos_grupo:
                    estado = request.POST.get(f'al_{alumno.pk}')
                    if estado not in Asistencia.Estado.values:
                        continue
                    anterior = existentes.get(alumno.pk)
                    Asistencia.objects.update_or_create(
                        alumno=alumno, materia=materia, fecha=fecha, defaults={'estado': estado})
                    if estado != anterior and estado in ('falta', 'retardo'):
                        tipo = 'Falta' if estado == 'falta' else 'Retardo'
                        notificar_alumno(alumno, f"{tipo} registrado el {fecha:%d/%m/%Y}"
                                                 f"{' en ' + materia.nombre if materia else ''}.")
            messages.success(request, f'Asistencia del grupo {grupo} guardada.')
            return redirect('asistencia')
        filas = [{'alumno': a, 'estado': existentes.get(a.pk, 'asistencia')} for a in alumnos_grupo]
        contexto = {'grupo': grupo, 'fecha_iso': fecha.isoformat(),
                    'materia_id': materia.pk if materia else '', 'consultado': True}
    return render(request, 'blog/asistencia.html', {
        'form': form, 'filas': filas, 'estados': Asistencia.Estado.choices, **contexto,
    })


@requiere_rol(*PERSONAL)
def avisos(request):
    form = AvisoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        alumnos_destino = Alumno.objects.all()
        if d['destino'] == 'grupo':
            alumnos_destino = alumnos_destino.filter(grupo_alumno__iexact=d['grupo'])
        usuarios = set()
        for alumno in alumnos_destino.select_related('usuario').prefetch_related('tutores__usuario'):
            if alumno.usuario:
                usuarios.add(alumno.usuario)
            usuarios.update(t.usuario for t in alumno.tutores.all() if t.usuario)
        Notificacion.objects.bulk_create([Notificacion(usuario=u, mensaje=d['mensaje']) for u in usuarios])
        messages.success(request, f'Aviso enviado a {len(usuarios)} usuario(s).')
        return redirect('avisos')
    return render(request, 'blog/avisos.html', {'form': form})




@requiere_rol('tutor')
def panel_tutor(request):
    tutor = request.user.tutor
    contexto = {'tutor': tutor, 'alumnos': tutor.alumnos.all()}
    alumno = alumno_actual(request)
    if alumno:
        contexto.update(contexto_resumen(alumno))
    return render(request, 'blog/panel_tutor.html', contexto)




@requiere_rol('admin')
def panel_admin(request):
    return render(request, 'blog/panel_admin.html', {
        'total_docentes': Docente.objects.count(),
        'total_reportes': Reporte.objects.count(),
        'docentes_pendientes': Docente.objects.filter(usuario__is_active=False),
        'justificantes': Justificante.objects.filter(
            estado=Justificante.Estado.PENDIENTE).select_related('alumno'),
        'reportes': Reporte.objects.select_related(
            'alumno_reporte', 'docente_reporte').order_by('-num_reporte')[:20],
        'retardos': Retardo.objects.select_related('alumno', 'docente')[:20],
        'comentarios': CrearComentario.objects.select_related('alumno')[:20],
        **estadisticas_generales(),
    })


@requiere_rol('admin')
@require_POST
def aprobar_docente(request, pk):
    docente = get_object_or_404(Docente, pk=pk, usuario__is_active=False)
    docente.usuario.is_active = True
    docente.usuario.save(update_fields=['is_active'])
    messages.success(request, f'Se aprobó la cuenta de {docente}.')
    return redirect('panel_admin')


@requiere_rol('admin')
def docentes(request):
    return render(request, 'blog/docentes.html', {
        'lista': Docente.objects.select_related('usuario').order_by('usuario__is_active', 'nombre_docente'),
    })


@requiere_rol('admin')
@require_POST
def alternar_docente(request, pk):
    """Autoriza o quita el acceso a un docente."""
    docente = get_object_or_404(Docente, pk=pk, usuario__isnull=False)
    docente.usuario.is_active = not docente.usuario.is_active
    docente.usuario.save(update_fields=['is_active'])
    messages.success(request, f"Docente {'autorizado' if docente.usuario.is_active else 'sin acceso'}.")
    return redirect('docentes')


@requiere_rol('admin')
@require_POST
def revisar_justificante(request, pk):
    justificante = get_object_or_404(Justificante, pk=pk)
    decision = request.POST.get('decision')
    if decision in (Justificante.Estado.APROBADO, Justificante.Estado.RECHAZADO):
        justificante.estado = decision
        justificante.save(update_fields=['estado'])
        notificar_alumno(justificante.alumno,
                         f'Tu justificante del {justificante.fecha_falta:%d/%m/%Y} fue '
                         f'{justificante.get_estado_display().lower()}.')
        messages.success(request, 'Justificante actualizado.')
    return redirect('panel_admin')


@requiere_rol('admin')
def materias(request):
    form = MateriaForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Materia agregada.')
        return redirect('materias')
    return render(request, 'blog/materias.html', {'form': form, 'lista': Materia.objects.all()})



def _puede_ver_alumno(user, alumno_id):
    rol = rol_de(user)
    if rol in PERSONAL:
        return True
    if rol == 'alumno':
        return user.alumno.pk == alumno_id
    if rol == 'tutor':
        return user.tutor.alumnos.filter(pk=alumno_id).exists()
    return False


@login_required
def justificante_imprimir(request, pk):
   
    justificante = get_object_or_404(Justificante.objects.select_related('alumno'), pk=pk)
    if not _puede_ver_alumno(request.user, justificante.alumno_id):
        raise PermissionDenied
    alumno = justificante.alumno
    filas = []
    for materia in Materia.objects.filter(semestre=alumno.grado_alumno):
        filas.append({'materia': materia.nombre, 'docente': ''})
    filas += [{'materia': '', 'docente': ''}] * max(0, 5 - len(filas))
    return render(request, 'blog/justificante_imprimir.html', {
        'j': justificante, 'alumno': alumno, 'filas': filas,
    })


@login_required
def retardo_detalle(request, pk):
    retardo = get_object_or_404(Retardo.objects.select_related('alumno', 'docente'), pk=pk)
    rol = rol_de(request.user)
    if rol == 'docente':
        permitido = retardo.docente_id == request.user.docente.pk
    else:
        permitido = _puede_ver_alumno(request.user, retardo.alumno_id)
    if not permitido:
        raise PermissionDenied
    return render(request, 'blog/retardo_detalle.html', {'retardo': retardo})



def _puede_ver_reporte(user, reporte):
    rol = rol_de(user)
    if rol == 'admin':
        return True
    if rol == 'docente':
        return reporte.docente_reporte_id == user.docente.pk
    if rol == 'alumno':
        return reporte.alumno_reporte_id == user.alumno.pk
    if rol == 'tutor':
        return user.tutor.alumnos.filter(pk=reporte.alumno_reporte_id).exists()
    return False


def _obtener_reporte(request, pk):
    reporte = get_object_or_404(Reporte, pk=pk)
    if not _puede_ver_reporte(request.user, reporte):
        raise PermissionDenied
    return reporte


def _enviar_archivo(archivo, descargar=False):
    if not archivo:
        raise Http404('No hay archivo.')
    try:
        contenido = archivo.open('rb')
    except FileNotFoundError:
        raise Http404('El archivo no existe.')
    return FileResponse(contenido, as_attachment=descargar, filename=Path(archivo.name).name)


@login_required
def reporte_detalle(request, pk):
    return render(request, 'blog/reporte_detalle.html', {'reporte': _obtener_reporte(request, pk)})


@login_required
def firma_reporte(request, pk, quien):
    reporte = _obtener_reporte(request, pk)
    firmas = {
        'orientadora': reporte.firma_orientadora_reporte,
        'alumno': reporte.firma_alumno_reporte,
    }
    return _enviar_archivo(firmas.get(quien))


@login_required
def comprobante(request, pk):
    justificante = get_object_or_404(Justificante, pk=pk)
    rol = rol_de(request.user)
    permitido = (
        rol == 'admin'
        or (rol == 'alumno' and justificante.alumno_id == request.user.alumno.pk)
        or (rol == 'tutor'
            and request.user.tutor.alumnos.filter(pk=justificante.alumno_id).exists())
    )
    if not permitido:
        raise PermissionDenied
    return _enviar_archivo(justificante.comprobante, descargar=True)

