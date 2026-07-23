import os
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse
from django.template.loader import get_template
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User, Group
from django.views.decorators.cache import never_cache
from django.db.models import Sum, Count, Q
from xhtml2pdf import pisa  # Se mantiene para el reporte tabular de nómina general
from .models import Docente

# Validación de imagen para foto de docente
def validate_foto(foto):
    valid_exts = ['.jpg', '.jpeg', '.png']
    max_size_bytes = 2 * 1024 * 1024
    filename = foto.name or ''
    ext = os.path.splitext(filename)[1].lower()

    if ext not in valid_exts:
        return 'La foto debe ser JPG o PNG.'
    if foto.size > max_size_bytes:
        return 'La foto no puede pesar más de 2 MB.'
    return None

# 1. VISTA DE INICIO
@never_cache
def inicio(request):
    # Regula que el usuario haya iniciado sesión de forma nativa
    if not request.user.is_authenticated:
        return redirect('login')
    
    # 1. Si es el Superusuario real, permitimos acceso total siempre
    if request.user.is_superuser:
        return render(request, 'inicio.html', {'es_admin': True, 'es_super': True})
        
    # 2. CONSULTA EN TIEMPO REAL: Verificamos si el administrador tiene el grupo activo en la BD
    tiene_grupo_activo = request.user.groups.filter(name='admin_allowed').exists()
    
    # 3. EXPULSIÓN INMEDIATA: Si le diste al botón azul (deshabilitado), se le deniega el acceso
    if not tiene_grupo_activo:  # <-- CORREGIDO: Sin la "s" al final
        from django.contrib.auth import logout
        logout(request) # Destruye la sesión del navegador por completo de inmediato
        return redirect('login') # Lo manda directo al formulario de inicio de sesión
        
    # 4. Si el usuario está correctamente habilitado en el panel, continúa normalmente
    es_admin = request.user.is_staff or tiene_grupo_activo
    
    # Sincronizamos las variables de sesión con la realidad
    request.session['es_admin'] = es_admin
    request.session['es_super'] = False
    
    return render(request, 'inicio.html', {'es_admin': es_admin, 'es_super': False})

# 2. GESTIÓN INTERMEDIA
@never_cache
def gestion_facultad(request):
    if not request.user.is_authenticated or not (request.session.get('es_admin', False) or request.session.get('es_super', False)):
        return redirect('login')
    facultad_actual = request.GET.get('facultad', 'Biología')
    es_super = request.session.get('es_super', False)
    return render(request, 'gestion_facultad.html', {'facultad': facultad_actual, 'es_super': es_super})
# 3. LOGIN DEL SISTEMA UNIFICADO (Inicio por Cédula + Auto-Registro de Docentes Blindado)
@never_cache
def login_sistema(request):
    error = None
    success = None
    
    if request.method == 'POST':
        tipo_formulario = request.POST.get('tipo_formulario')
        
        # ================= ACCIÓN 1: EL DOCENTE INTENTA REGISTRARSE POR PRIMERA VEZ =================
        if tipo_formulario == 'register_action':
            cedula_reg = request.POST.get('reg_username', '').strip()
            clave_1 = request.POST.get('reg_password', '').strip()
            clave_2 = request.POST.get('reg_password_confirm', '').strip()
            
            # Candado 1: Las claves deben coincidir
            if clave_1 != clave_2:
                error = "Las contraseñas ingresadas no coinciden."
            # Candado 2: Validación estricta de fuerza (Mínimo 8 caracteres, letras y números)
            elif len(clave_1) < 8 or not any(c.isdigit() for c in clave_1) or not any(c.isalpha() for c in clave_1):
                error = "La contraseña debe tener al menos 8 caracteres, incluir letras y números."
            else:
                # TRUCO MULTI-FILTRO: Buscamos la cédula como texto y también como número entero
                docente_encontrado = Docente.objects.filter(cedula__iexact=cedula_reg).first()
                
                if not docente_encontrado:
                    try:
                        # Si tu modelo guarda la cédula como número entero, este bloque la rescatará
                        cedula_entera = int(cedula_reg)
                        docente_encontrado = Docente.objects.filter(cedula=cedula_entera).first()
                    except ValueError:
                        pass
                
                # Evaluamos el resultado del filtro inteligente
                if docente_encontrado:
                    # Candado 3: Evitar duplicados si ya tiene usuario activo en la tabla auth_user
                    if User.objects.filter(username=cedula_reg).exists():
                        error = "Esta cédula ya se encuentra registrada en el sistema. Intente iniciar sesión."
                    else:
                        # Todo correcto: Se inyecta el usuario tradicional para habilitar sus ingresos
                        User.objects.create_user(username=cedula_reg, password=clave_1, is_staff=False, is_superuser=False)
                        success = "¡Cuenta activada con éxito! Ya puede iniciar sesión con su contraseña."
                else:
                    error = f"La cédula {cedula_reg} no consta en el registro oficial de docentes. Verifique el número."
        # ================= ACCIÓN 2: EL USUARIO INTENTA INICIAR SESIÓN =================
        elif tipo_formulario == 'login_action':
            usuario_input = request.POST.get('username', '').strip()
            clave_input = request.POST.get('password', '').strip()
            
            # Validación automática para Juan (Superusuario)
            if usuario_input == "1309299848":
                user, created = User.objects.get_or_create(username=usuario_input, defaults={'is_superuser': True, 'is_staff': True})
                if created or user.password == "":
                    user.set_password("juan48#")
                    user.save()
                
                user = authenticate(username=usuario_input, password=clave_input)
                if user is not None:
                    login(request, user)
                    request.session['es_super'] = True  # Muestra los 4 cuadros de operaciones
                    request.session['es_admin'] = True
                    return redirect('inicio')
                else: 
                    error = "Contraseña incorrecta para el perfil de Superusuario."

            #             # Validación automática para Betsy (Administrador)
            elif usuario_input == "1309741617":
                user, created = User.objects.get_or_create(username=usuario_input, defaults={'is_superuser': False, 'is_staff': True})
                if created or user.password == "":
                    user.set_password("Betsy17*")
                    user.save()
                
                # Comprobamos si está habilitada en la base de datos
                admin_group, _ = Group.objects.get_or_create(name='admin_allowed')
                tiene_acceso_habilitado = admin_group in user.groups.all()
                
                # SI EL SUPERUSUARIO LA DESHABILITÓ, LE DENEGAMOS EL INGRESO DE INMEDIATO
                if not tiene_acceso_habilitado:
                    error = "Su acceso administrativo ha sido deshabilitado por el Superusuario."
                else:
                    # Si tiene el grupo permitido, procedemos con la autenticación normal
                    user = authenticate(username=usuario_input, password=clave_input)
                    if user is not None:
                        login(request, user)
                        request.session['es_super'] = False  # Oculta botones de editar y eliminar
                        request.session['es_admin'] = True
                        return redirect('inicio')
                    else: 
                        error = "Contraseña incorrecta para el perfil de Administrador."

            # Validación y redirección directa para el Docente a su perfil propio
            else:
                user = authenticate(username=usuario_input, password=clave_input)
                if user is not None:
                    login(request, user)
                    
                    # TRUCO MULTI-FILTRO: Buscamos la coincidencia de ficha como texto o entero
                    docente_login = Docente.objects.filter(cedula__iexact=user.username).first()
                    if not docente_login:
                        try:
                            cedula_entera = int(user.username)
                            docente_login = Docente.objects.filter(cedula=cedula_entera).first()
                        except ValueError:
                            pass
                            
                    if docente_login:
                        request.session['docente_id'] = docente_login.id
                        request.session['es_super'] = False
                        request.session['es_admin'] = False
                        
                        # REDIRECCIÓN DIRECTA A SU PROPIO PERFIL CON BOTÓN DE EDITAR PERMITIDO
                        return redirect('perfil_docente', docente_id=docente_login.id)
                    else:
                        logout(request)
                        error = "Acceso denegado. Sus datos no constan en el registro oficial de la Uleam."
                else:
                    error = "Número de cédula o contraseña incorrectos."
                
    return render(request, 'login.html', {'error': error, 'success': success})


# 4. BUSCADOR ACADÉMICO (Saneado con Conteo Mixto de Publicaciones para evitar TypeError)
@never_cache
def buscar_docente(request):
    if not request.user.is_authenticated:
        return redirect('login')
        
    facultad_url = request.GET.get('facultad')
    if facultad_url:
        request.session['facultad_actual'] = facultad_url

    facultad_actual = request.session.get('facultad_actual', 'Biología')
    es_admin = request.session.get('es_admin', False)
    es_super = request.session.get('es_super', False)

    query = request.GET.get('cedula', '').strip()
    accion = request.GET.get('accion', '')
    docentes_facultad = Docente.objects.filter(departamento=facultad_actual)
    search_error = None
    
    if query:
        docentes = docentes_facultad.filter(cedula__iexact=query)
        if not docentes.exists():
            otra_facultad = Docente.objects.filter(cedula__iexact=query).exclude(departamento=facultad_actual).first()
            if otra_facultad:
                search_error = f"La cédula {query} no pertenece a {facultad_actual}. Pertenece a {otra_facultad.departamento}."
    else:
        docentes = docentes_facultad
    
    # Métricas base de la facultad (Removida la columna única 'publicaciones' obsoleta)
    metricas = docentes_facultad.aggregate(
        total=Count('id'), 
        activos=Count('id', filter=Q(estado='Activo'))
    )
    total_docentes = metricas['total'] or 0
    total_activos = metricas['activos'] or 0
    recientes = docentes_facultad.order_by('-id')[:4]
    
              # === FUNCIÓN INTERNA DE CONTEO AUTOMÁTICO SEGURO DE LÍNEAS / NÚMEROS ===
    def contar_lineas_publicacion(valor):
        if not valor: 
            return 0
            
        # 1. Si el dato es una cadena de texto (redacción de publicaciones nuevas)
        if isinstance(valor, str):
            # Limpiamos espacios en blanco o saltos de línea vacíos
            texto_limpio = valor.strip()
            if not texto_limpio or texto_limpio == '0' or texto_limpio == '0.0':
                return 0
            # Si solo contiene un dígito numérico limpio del registro anterior
            if texto_limpio.isdigit():
                val_int = int(texto_limpio)
                return 0 if val_int > 500 else val_int
                
            # Cuenta únicamente los renglones que de verdad tengan texto redactado
            return len([linea.strip() for linea in texto_limpio.split('\n') if linea.strip()])
            
        # 2. Si el dato es un número entero o decimal flotante antiguo de control
        if isinstance(valor, (int, float)):
            val_int = int(valor)
            return 0 if val_int > 500 else val_int
            
        return 0
 
          # === CORRECCIÓN MAESTRA DE ESCALA Y ACUMULACIÓN DE ENTRADAS ===
    suma_actual  = 0
    suma_menos_1 = 0
    suma_menos_2 = 0
    suma_menos_3 = 0
    suma_menos_4 = 0

    # Recorremos el QuerySet filtrado de docentes para acumular de forma transparente
    for d in docentes:
        suma_actual  += contar_lineas_publicacion(d.pub_anio_actual)
        suma_menos_1 += contar_lineas_publicacion(d.pub_anio_menos_1)
        suma_menos_2 += contar_lineas_publicacion(d.pub_anio_menos_2)
        suma_menos_3 += contar_lineas_publicacion(d.pub_anio_menos_3)
        suma_menos_4 += contar_lineas_publicacion(d.pub_anio_menos_4)
    
    # El gran total superior se auto-calcula con la suma de las líneas de los 5 periodos
    total_publicaciones = suma_actual + suma_menos_1 + suma_menos_2 + suma_menos_3 + suma_menos_4

    # === CÁLCULO DINÁMICO DE GÉNERO CON FILTRO BLINDADO ===
    total_hombres = docentes_facultad.filter(sexo__iexact='Masculino').count()
    total_mujeres = docentes_facultad.filter(sexo__iexact='Femenino').count()
    max_c = 100 
    
    dept_stats = [
        {'name': 'Total de Docentes', 'count': total_docentes, 'percentage': (total_docentes / max_c) * 100},
        {'name': 'Total de Hombres', 'count': total_hombres, 'percentage': (total_hombres / max_c) * 100},
        {'name': 'Total de Mujeres', 'count': total_mujeres, 'percentage': (total_mujeres / max_c) * 100}
    ]

    # === MOTOR CRONOLÓGICO INFINITO PERPETUO ===
    import datetime
    anio_actual = datetime.date.today().year
    
    # ESCALA GLOBAL ESTABLE: Ponemos un tope de 20 para que las barras no se estiren al 100% si hay pocos registros
    max_valor_periodo = max(suma_actual, suma_menos_1, suma_menos_2, suma_menos_3, suma_menos_4)
    max_pub_escala = max_valor_periodo if max_valor_periodo > 0 else 1

    # Construcción de la matriz cronológica auto-actualizable enviada al HTML buscador
    publicaciones_por_anio = [
        {'anio': anio_actual,     'cantidad': suma_actual,  'porcentaje': (suma_actual / max_pub_escala) * 100 if max_pub_escala > 0 else 0},
        {'anio': anio_actual - 1, 'cantidad': suma_menos_1, 'porcentaje': (suma_menos_1 / max_pub_escala) * 100 if max_pub_escala > 0 else 0},
        {'anio': anio_actual - 2, 'cantidad': suma_menos_2, 'porcentaje': (suma_menos_2 / max_pub_escala) * 100 if max_pub_escala > 0 else 0},
        {'anio': anio_actual - 3, 'cantidad': suma_menos_3, 'porcentaje': (suma_menos_3 / max_pub_escala) * 100 if max_pub_escala > 0 else 0},
        {'anio': anio_actual - 4, 'cantidad': suma_menos_4, 'porcentaje': (suma_menos_4 / max_pub_escala) * 100 if max_pub_escala > 0 else 0}
    ]

    # Retornamos el diccionario de contexto unificado (Corregida la variable 'recientes')
    return render(request, 'buscar.html', {
        'docentes': docentes, 'query': query, 'accion': accion,
        'total_docentes': total_docentes, 'total_activos': total_activos,
        'total_publicaciones': total_publicaciones, 'recientes': recientes,
        'dept_stats': dept_stats,
        'publicaciones_por_anio': publicaciones_por_anio,  
        'es_admin': es_admin, 'es_super': es_super,
        'facultad': facultad_actual, 'search_error': search_error
    })

# 5. REGISTRAR DOCENTE NUEVO (REPARADO Y BLINDADO CONTRA SINTAXIS INCOMPLETA)
@never_cache
def agregar_docente(request):
    if not request.user.is_authenticated or not (request.session.get('es_admin', False) or request.session.get('es_super', False)):
        return redirect('login')

    facultad = request.GET.get('facultad', request.session.get('facultad_actual', 'Biología'))
    
    import datetime
    anio_actual = datetime.date.today().year
    publicaciones_por_anio = [{'anio': anio_actual - i} for i in range(5)]

    if request.method == 'POST':
        # Definimos rígidamente los campos que recibe el formulario POST
        fields = [
            'cedula','carrera','nombre','apellido','sexo','grado_academico','email','email_personal',
            'telefono','departamento','estado','biografia','formacion_academica','docencia','investigacion',
            'pub_anio_actual', 'pub_anio_menos_1', 'pub_anio_menos_2', 'pub_anio_menos_3', 'pub_anio_menos_4',
        ]
        form_data = {f: (request.POST.get(f) or '').strip() for f in fields}
        foto_archivo = request.FILES.get('foto')

        # 1. VALIDACIÓN BASE: Campos obligatorios vacíos
        missing = [f for f, v in form_data.items() if v == '' and not f.startswith('pub_')]
        if missing:
            error = 'Por favor complete todos los campos obligatorios. Faltan: ' + ', '.join(missing)
            return render(request, 'agregar_docente.html', {'facultad': facultad, 'docente': form_data, 'error': error, 'publicaciones_por_anio': publicaciones_por_anio})

        # 2. CANDADO DE CÉDULA: Exactamente 10 dígitos numéricos
        cedula_limpia = form_data['cedula']
        if len(cedula_limpia) != 10 or not cedula_limpia.isdigit():
            error = 'Error de validación: La cédula de identidad debe contener exactamente 10 dígitos numéricos.'
            return render(request, 'agregar_docente.html', {'facultad': facultad, 'docente': form_data, 'error': error, 'publicaciones_por_anio': publicaciones_por_anio})

        # 3. CANDADO DE PÁRRAFOS: Máximo 100 caracteres
        campos_texto_largo = ['biografia', 'formacion_academica', 'docencia', 'investigacion']
        for campo in campos_texto_largo:
            if len(form_data[campo]) > 100:
                nombres_esteticos = {
                    'biografia': 'Experiencia Profesional / Trayectoria',
                    'formacion_academica': 'Formación Académica',
                    'docencia': 'Docencia / Cátedras',
                    'investigacion': 'Proyectos de Investigación'
                }
                error = f'Error de extensión: El párrafo de "{nombres_esteticos[campo]}" excede el límite permitido de 100 caracteres (Tiene {len(form_data[campo])} caracteres).'
                return render(request, 'agregar_docente.html', {'facultad': facultad, 'docente': form_data, 'error': error, 'publicaciones_por_anio': publicaciones_por_anio})

        if foto_archivo:
            error = validate_foto(foto_archivo)
            if error: 
                return render(request, 'agregar_docente.html', {'facultad': facultad, 'docente': form_data, 'error': error, 'publicaciones_por_anio': publicaciones_por_anio})

        # CONVERSOR DE COMAS AUTOMÁTICO: Mapea comas escritas y las vuelve saltos de línea (\n)
        pub_fields = ['pub_anio_actual', 'pub_anio_menos_1', 'pub_anio_menos_2', 'pub_anio_menos_3', 'pub_anio_menos_4']
        for p_field in pub_fields:
            if form_data[p_field]:
                form_data[p_field] = "\n".join([art.strip() for art in form_data[p_field].split(',') if art.strip()])
        # Creación del docente en db.sqlite3 una vez procesados los saltos de línea (\n)
        Docente.objects.create(
            cedula=form_data['cedula'], 
            carrera=form_data['carrera'], 
            nombre=form_data['nombre'], 
            apellido=form_data['apellido'],
            sexo=form_data['sexo'], 
            grado_academico=form_data.get('grado_academico', 'Profesor Uleam'), 
            email=form_data['email'], 
            email_personal=form_data['email_personal'], 
            telefono=form_data['telefono'], 
            departamento=form_data['departamento'], 
            estado=form_data['estado'], 
            biografia=form_data['biografia'], 
            formacion_academica=form_data['formacion_academica'], 
            docencia=form_data['docencia'], 
            investigacion=form_data['investigacion'], 
            foto=foto_archivo,
            pub_anio_actual=form_data['pub_anio_actual'], 
            pub_anio_menos_1=form_data['pub_anio_menos_1'], 
            pub_anio_menos_2=form_data['pub_anio_menos_2'], 
            pub_anio_menos_3=form_data['pub_anio_menos_3'], 
            pub_anio_menos_4=form_data['pub_anio_menos_4']
        )
        return redirect(f"{redirect('gestion_facultad').url}?facultad={facultad}")
        
    return render(request, 'agregar_docente.html', {
        'facultad': facultad, 
        'editando': False, 
        'publicaciones_por_anio': publicaciones_por_anio
    })


# 6. EDITAR DOCENTE EXISTENTE (Parte 1 de 2 - Reparación de Persistencia)
@never_cache
def editar_docente(request, docente_id):
    from .models import Docente
    from django.contrib import messages
    from django.shortcuts import get_object_or_404, redirect, render
    from django.urls import reverse

    if not request.user.is_authenticated:
        return redirect('login')

    docente = get_object_or_404(Docente, id=docente_id)
    facultad = docente.departamento
    
    import datetime
    anio_actual = datetime.date.today().year  # Base dinámica (2026)
    publicaciones_por_anio = [{'anio': anio_actual - i} for i in range(5)]
    
    # CONTROL DE SEGURIDAD BASADO EN CÉDULA
    es_propietario = str(request.user.username) == str(docente.cedula)
    es_gestion = request.session.get('es_admin', False) or request.session.get('es_super', False)

    if not es_gestion and not es_propietario:
        return redirect('login')

    # CONVERSOR INVERSO (GET): Carga los datos en la pantalla separados por comas
    campos_con_saltos = [
        'fc_seminarios', 'fc_talleres', 'fc_foros', 'fc_congresos',
        f'asig_{anio_actual}_1', f'asig_{anio_actual}_2',
        f'asig_{anio_actual-1}_1', f'asig_{anio_actual-1}_2',
        f'asig_{anio_actual-2}_1', f'asig_{anio_actual-2}_2',
        'pub_anio_actual', 'pub_anio_menos_1', 'pub_anio_menos_2', 'pub_anio_menos_3', 'pub_anio_menos_4'
    ]

    if request.method == 'GET':
        for campo in campos_con_saltos:
            valor_original = getattr(docente, campo, '') or ''
            if valor_original:
                setattr(docente, campo, ", ".join([linea.strip() for linea in valor_original.split('\n') if linea.strip()]))

    if request.method == 'POST':
        # ¡SOLUCIÓN! Extracción LIBERADA para que CUALQUIER ROL pueda guardar la información nueva
        docente.email_personal = request.POST.get('email_personal', '').strip()
        docente.telefono = request.POST.get('telefono', '').strip()
        docente.biografia = request.POST.get('biografia', '').strip()
        docente.investigacion = request.POST.get('investigacion', '').strip()
        
        # Guardado de Formación Académica por Niveles
        docente.fa_secundaria = request.POST.get('fa_secundaria', '').strip()
        docente.fa_tercer_nivel = request.POST.get('fa_tercer_nivel', '').strip()
        docente.fa_cuarto_nivel = request.POST.get('fa_cuarto_nivel', '').strip()

        # Captura cruda de Formación Continua
        raw_seminarios = request.POST.get('fc_seminarios', '').strip()
        raw_talleres = request.POST.get('fc_talleres', '').strip()
        raw_foros = request.POST.get('fc_foros', '').strip()
        raw_congresos = request.POST.get('fc_congresos', '').strip()

        # Captura cruda de Asignaturas por Semestres
        raw_asig_act_1 = request.POST.get(f'asig_{anio_actual}_1', '').strip()
        raw_asig_act_2 = request.POST.get(f'asig_{anio_actual}_2', '').strip()
        raw_asig_ant_1 = request.POST.get(f'asig_{anio_actual-1}_1', '').strip()
        raw_asig_ant_2 = request.POST.get(f'asig_{anio_actual-1}_2', '').strip()
        raw_asig_ant2_1 = request.POST.get(f'asig_{anio_actual-2}_1', '').strip()
        raw_asig_ant2_2 = request.POST.get(f'asig_{anio_actual-2}_2', '').strip()

        # Captura cruda de Publicaciones Indexadas
        raw_actual  = request.POST.get('pub_anio_actual', '').strip()
        raw_menos_1 = request.POST.get('pub_anio_menos_1', '').strip()
        raw_menos_2 = request.POST.get('pub_anio_menos_2', '').strip()
        raw_menos_3 = request.POST.get('pub_anio_menos_3', '').strip()
        raw_menos_4 = request.POST.get('pub_anio_menos_4', '').strip()
# CONVERSOR AUTOMÁTICO (POST): Convierte las comas ingresadas en saltos de línea (\n)
        # 1. Conversor de Publicaciones Científicas
        docente.pub_anio_actual   = "\n".join([art.strip() for art in raw_actual.split(',') if art.strip()]) if raw_actual else ''
        docente.pub_anio_menos_1  = "\n".join([art.strip() for art in raw_menos_1.split(',') if art.strip()]) if raw_menos_1 else ''
        docente.pub_anio_menos_2  = "\n".join([art.strip() for art in raw_menos_2.split(',') if art.strip()]) if raw_menos_2 else ''
        docente.pub_anio_menos_3  = "\n".join([art.strip() for art in raw_menos_3.split(',') if art.strip()]) if raw_menos_3 else ''
        docente.pub_anio_menos_4  = "\n".join([art.strip() for art in raw_menos_4.split(',') if art.strip()]) if raw_menos_4 else ''

        # 2. Conversor de Formación Continua
        docente.fc_seminarios = "\n".join([item.strip() for item in raw_seminarios.split(',') if item.strip()]) if raw_seminarios else ''
        docente.fc_talleres   = "\n".join([item.strip() for item in raw_talleres.split(',') if item.strip()]) if raw_talleres else ''
        docente.fc_foros      = "\n".join([item.strip() for item in raw_foros.split(',') if item.strip()]) if raw_foros else ''
        docente.fc_congresos  = "\n".join([item.strip() for item in raw_congresos.split(',') if item.strip()]) if raw_congresos else ''

        # 3. Conversor de Historial de Docencia por Semestres
        setattr(docente, f'asig_{anio_actual}_1', "\n".join([m.strip() for m in raw_asig_act_1.split(',') if m.strip()]) if raw_asig_act_1 else '')
        setattr(docente, f'asig_{anio_actual}_2', "\n".join([m.strip() for m in raw_asig_act_2.split(',') if m.strip()]) if raw_asig_act_2 else '')
        setattr(docente, f'asig_{anio_actual-1}_1', "\n".join([m.strip() for m in raw_asig_ant_1.split(',') if m.strip()]) if raw_asig_ant_1 else '')
        setattr(docente, f'asig_{anio_actual-1}_2', "\n".join([m.strip() for m in raw_asig_ant_2.split(',') if m.strip()]) if raw_asig_ant_2 else '')
        setattr(docente, f'asig_{anio_actual-2}_1', "\n".join([m.strip() for m in raw_asig_ant2_1.split(',') if m.strip()]) if raw_asig_ant2_1 else '')
        setattr(docente, f'asig_{anio_actual-2}_2', "\n".join([m.strip() for m in raw_asig_ant2_2.split(',') if m.strip()]) if raw_asig_ant2_2 else '')

        # CANDADO INSTITUCIONAL STRICTO: Solo el Administrador modifica datos de contrato o identidad
        if es_gestion:
            docente.cedula = request.POST.get('cedula', '').strip()
            docente.carrera = request.POST.get('carrera', '').strip()
            docente.nombre = request.POST.get('nombre', '').strip()
            docente.apellido = request.POST.get('apellido', '').strip()
            docente.sexo = request.POST.get('sexo', 'Masculino').strip()
            docente.grado_academico = request.POST.get('grado_academico', '').strip()
            docente.email = request.POST.get('email', '').strip()
            docente.departamento = request.POST.get('departamento', '').strip()
            docente.estado = request.POST.get('estado', '').strip()

        # VALIDACIÓN DE LA FOTOGRAFÍA PRESERVADA
        foto_archivo = request.FILES.get('foto')
        if foto_archivo:
            error = validate_foto(foto_archivo)
            if error: 
                # Revertimos saltos a comas temporalmente para el renderizado del error en pantalla
                for campo in campos_con_saltos:
                    v = getattr(docente, campo, '') or ''
                    if '\n' in v:
                        setattr(docente, campo, ", ".join([linea.strip() for linea in v.split('\n') if linea.strip()]))
                
                return render(request, 'agregar_docente.html', {
                    'facultad': facultad, 'docente': docente, 'editando': True, 'error': error, 'publicaciones_por_anio': publicaciones_por_anio
                })
            docente.foto = foto_archivo

        # 1. GUARDADO PERSISTENTE EN TU ARCHIVO DB.SQLITE3
        docente.save()
        
        # 2. LÓGICA EXCLUSIVA DE ALERTA: Si NO es administrador (es el docente logueado)
                # 2. LÓGICA EXCLUSIVA DE ALERTA: Si NO es administrador (es el docente logueado)
        if not es_gestion:
            from django.conf import settings
            from django.core.mail import send_mail
            
            asunto_correo = f"{docente.nombre} {docente.apellido} modificó su perfil"
            cuerpo_correo = f"Alerta de Control - Cambios en Portafolio Docente ULEAM\n\nEl docente {docente.nombre} {docente.apellido} ha guardado con éxito nuevas modificaciones en sus datos personales y trayectoria técnica.\n\nDETALLES DEL CAMBIO:\n• Cédula de Identidad (Login): {docente.cedula}\n• Facultad / Departamento: {docente.departamento}\n\nPor favor, revise la ficha actualizada desde el panel administrativo de su Facultad.\n\nSistema de Alertas de Auditoría - ULEAM"

            # -----------------------------------------------------------------
            # SOLUCIÓN: Enrutamiento dinámico por Facultad / Tarjeta
            # -----------------------------------------------------------------
            departamento_docente = str(docente.departamento).strip().lower()
            
            if 'biologia' in departamento_docente or 'biología' in departamento_docente:
                # Reemplaza con el correo real del administrador técnico de Biología
                correo_destino_admin = "admin.biologia@uleam.edu.ec"  
            elif 'ambiental' in departamento_docente:
                # Correo del encargado de Ambiental (el que sí está funcionando)
                correo_destino_admin = "admin.ambiental@uleam.edu.ec"  
            else:
                # Correo por defecto del archivo settings
                correo_destino_admin = settings.EMAIL_HOST_USER

            try:
                send_mail(
                    subject=asunto_correo, 
                    message=cuerpo_correo, 
                    from_email=settings.DEFAULT_FROM_EMAIL, 
                    recipient_list=[correo_destino_admin], # Envía a la dirección correspondiente
                    fail_silently=False
                )
                print(f"--> [SMTP DOCENTE] Notificación enviada exitosamente a: {correo_destino_admin}")
                messages.success(request, f"¡Cambios guardados! Se envió la alerta a la administración de {docente.departamento}.")
            except Exception as e:
                print(f"--> [SMTP ERROR] Fallo al despachar correo. Motivo: {e}")
                messages.warning(request, f"Sus cambios se guardaron, pero la tarjeta de notificación de {docente.departamento} no pudo ser entregada.")

        # 3. REDIRECCIÓN CONDICIONAL SEGÚN EL ROL DE ACCESO ORIGINAL
        if es_gestion:
            accion_actual = request.GET.get('accion', 'editar')
            return redirect(f"{reverse('buscar_docente')}?facultad={facultad}&accion={accion_actual}")
        else:
            return redirect('perfil_docente', docente_id=docente.id)
            
    # RETORNO FINAL: Apunta al archivo reciclado inteligente 'agregar_docente.html'
    return render(request, 'agregar_docente.html', {
        'facultad': facultad, 
        'docente': docente, 
        'editando': True, 
        'es_propietario': es_propietario, 
        'publicaciones_por_anio': publicaciones_por_anio
    })

# 7. ELIMINAR DOCENTE DE TODOS LADOS (Borrado con Redirección Fluida a Operaciones Administrativas)
@never_cache
def eliminar_docente(request, docente_id):
    # Candado de seguridad: solo Juan (Super) o Betsy (Admin) pueden borrar personal
    if not request.user.is_authenticated or not (request.session.get('es_admin', False) or request.session.get('es_super', False)):
        return redirect('login')
        
    # 1. Buscamos al docente en la base de datos de la facultad
    docente = get_object_or_404(Docente, id=docente_id)
    facultad = docente.departamento
    cedula_docente = str(docente.cedula).strip()
    
    # 2. ACCIÓN CRÍTICA: Buscamos y eliminamos su cuenta de usuario en auth_user para quitarle el acceso
    try:
        usuario_login = User.objects.get(username=cedula_docente)
        usuario_login.delete() # Borrado completo del acceso al sistema
    except User.DoesNotExist:
        # Si el docente existía en la facultad pero nunca se había auto-registrado en el login, continúa sin caerse
        pass

    # 3. Finalmente, eliminamos su registro de la facultad
    docente.delete()
    
    # Capturamos la acción administrativa actual desde la sesión o la URL para no perder la pestaña
    accion_actual = request.GET.get('accion', 'bajas')
    
    # REDIRECCIÓN INTELIGENTE: Te mantiene en la misma pestaña de operaciones administrativas de esa facultad
    from django.urls import reverse
    return redirect(f"{reverse('buscar_docente')}?facultad={facultad}&accion={accion_actual}")


# 9. CONTROLADOR DE CIERRE DE SESIÓN
def logout_sistema(request):
    logout(request)
    return redirect('login')

# 10. PANEL DE ROLES PARA EL SUPERUSUARIO (¡MANTENER ESTE BLOQUE!)
@never_cache
def gestionar_roles(request):
    if not request.user.is_authenticated or not request.user.is_superuser: 
        return redirect('inicio')
    usuarios_db = User.objects.all().exclude(id=request.user.id)
    admin_group, _ = Group.objects.get_or_create(name='admin_allowed')
    usuarios_lista = [{
        'id': u.id, 
        'username': u.username, 
        'is_staff': u.is_staff, 
        'is_superuser': u.is_superuser, 
        'admin_allowed': admin_group in u.groups.all()
    } for u in usuarios_db]
    return render(request, 'gestionar_roles.html', {'usuarios': usuarios_lista})

from django.contrib.sessions.models import Session
from django.utils import timezone

def expulsar_usuario_del_sistema(usuario_id):
    """Función auxiliar para borrar todas las sesiones activas de un usuario"""
    sesiones = Session.objects.filter(expire_date__gte=timezone.now())
    for sesion in sesiones:
        data = sesion.get_decoded()
        # Buscamos si la sesión pertenece al ID del usuario modificado
        if data.get('_auth_user_id') == str(usuario_id):
            sesion.delete()

# 11. MODIFICACIONES DE ROLES SECUENCIALES (ESTRUCTURA CORREGIDA)
@never_cache
def roles_otorgar(request, user_id):
    if not request.user.is_authenticated or not request.user.is_superuser: 
        return redirect('inicio')
    usuario = get_object_or_404(User, id=user_id)
    usuario.is_staff = True # Solo manejamos el atributo staff nativo
    usuario.save()
    return redirect('gestionar_roles')

@never_cache
def roles_quitar(request, user_id):
    if not request.user.is_authenticated or not request.user.is_superuser: 
        return redirect('inicio')
    usuario = get_object_or_404(User, id=user_id)
    usuario.is_staff = False
    usuario.is_superuser = False
    usuario.save()
    # NO removemos el grupo aquí para no alterar el estado del botón de acceso
    return redirect('gestionar_roles')

@never_cache
def roles_habilitar(request, user_id):
    if not request.user.is_authenticated or not request.user.is_superuser: 
        return redirect('inicio')
    usuario = get_object_or_404(User, id=user_id)
    admin_group, _ = Group.objects.get_or_create(name='admin_allowed')
    usuario.groups.add(admin_group) # Agrega el acceso
    usuario.save() 
    return redirect('gestionar_roles')

@never_cache
def roles_deshabilitar(request, user_id):
    if not request.user.is_authenticated or not request.user.is_superuser: 
        return redirect('inicio')
    usuario = get_object_or_404(User, id=user_id)
    admin_group, _ = Group.objects.get_or_create(name='admin_allowed')
    usuario.groups.remove(admin_group) # Quita el acceso
    usuario.save() 
    return redirect('gestionar_roles')

# 12. VISTA DE PERFIL DETALLADO (Blindada contra errores de tipo float/int en publicaciones)
@never_cache
def perfil_docente(request, docente_id):
    if not request.user.is_authenticated: 
        return redirect('login')
        
    docente = get_object_or_404(Docente, id=docente_id)
    facultad_actual = request.session.get('facultad_actual', docente.departamento)
    
    # CONTROL DE SEGURIDAD: Verifica si el docente logueado es el dueño de esta misma ficha de perfil
    es_propietario = str(request.user.username) == str(docente.cedula)

    # Si un docente común intenta vulnerar el sistema escribiendo el ID de otro compañero en la URL, lo rebota
    if not request.session.get('es_admin', False) and not request.session.get('es_super', False) and not es_propietario:
        try:
            perfil_propio = Docente.objects.get(cedula=request.user.username)
            return redirect('perfil_docente', docente_id=perfil_propio.id)
        except Docente.DoesNotExist:
            return redirect('login')

    # === MOTOR CRONOLÓGICO: CALCULAMOS EL HISTORIAL DE 5 AÑOS DE ESTE DOCENTE ===
    import datetime
    anio_actual = datetime.date.today().year
    
    # Función interna blindada que maneja floats, ints y texto plano para evitar caídas del sistema
    def separar_titulos_linea(valor):
        if not valor: 
            return []
        # Si el dato es un número flotante (decimal) o entero antiguo, lo convierte a lista amigable
        if isinstance(valor, (int, float)):
            if int(valor) == 0:
                return []
            return [f"Registro previo: {int(valor)} publicaciones indexadas"]
        # Si es una cadena de texto (redacción nueva), la limpia y separa por saltos de línea
        if isinstance(valor, str):
            if valor.isdigit():
                if int(valor) == 0:
                    return []
                return [f"Registro previo: {valor} publicaciones indexadas"]
            return [linea.strip() for linea in valor.split('\n') if linea.strip()]
        return []

    # Empaquetamos los datos guardados contando las líneas y enviando el texto a la vez
    publicaciones_docente = [
        {
            'anio': anio_actual, 
            'cantidad': len(separar_titulos_linea(docente.pub_anio_actual)), 
            'titulos': separar_titulos_linea(docente.pub_anio_actual)
        },
        {
            'anio': anio_actual - 1, 
            'cantidad': len(separar_titulos_linea(docente.pub_anio_menos_1)), 
            'titulos': separar_titulos_linea(docente.pub_anio_menos_1)
        },
        {
            'anio': anio_actual - 2, 
            'cantidad': len(separar_titulos_linea(docente.pub_anio_menos_2)), 
            'titulos': separar_titulos_linea(docente.pub_anio_menos_2)
        },
        {
            'anio': anio_actual - 3, 
            'cantidad': len(separar_titulos_linea(docente.pub_anio_menos_3)), 
            'titulos': separar_titulos_linea(docente.pub_anio_menos_3)
        },
        {
            'anio': anio_actual - 4, 
            'cantidad': len(separar_titulos_linea(docente.pub_anio_menos_4)), 
            'titulos': separar_titulos_linea(docente.pub_anio_menos_4)
        }
    ]
    
    # Sumatoria acumulada dinámica basada en la cantidad de ítems válidos por año
    total_publicaciones_docente = sum(item['cantidad'] for item in publicaciones_docente)

    return render(request, 'perfil.html', {
        'docente': docente, 
        'facultad': facultad_actual, 
        'es_admin': request.session.get('es_admin', False), 
        'es_super': request.session.get('es_super', False),
        'es_propietario': es_propietario,
        'publicaciones_docente': publicaciones_docente,             # Variable para el bucle HTML
        'total_publicaciones_docente': total_publicaciones_docente   # Métrica unificada
    })

# =====================================================================
# BLOC FINAL UNIFICADO Y ORDENADO DE REPORTES PDF Y COMPATIBILIDAD
# =====================================================================

# =====================================================================
# BLOC FINAL UNIFICADO Y CORREGIDO DE REPORTES PDF Y COMPATIBILIDAD
# =====================================================================

# CONTROLADOR REPARADO: FILTRA EL PDF SEGÚN EL AÑO SELECCIONADO EN PANTALLA
@never_cache
def hoja_vida_pdf(request, docente_id):
    from django.template.loader import get_template
    from xhtml2pdf import pisa
    from django.shortcuts import get_object_or_404, redirect
    from django.http import HttpResponse
    import datetime

    if not request.user.is_authenticated:
        return redirect('login')

    docente = get_object_or_404(Docente, id=docente_id)

    # 1. CAPTURA EL FILTRO DE AÑO DESDE LA URL (Enviado por el botón Imprimir PDF)
    anio_filtro = request.GET.get('anio_filtro', 'todos').strip()
    if not anio_filtro:
        anio_filtro = 'todos'
        
    import datetime
    anio_actual = datetime.date.today().year

    def separar_titulos_linea(valor):
        if not valor:
            return []
        if isinstance(valor, (int, float)):
            if int(valor) == 0:
                return []
            return [f"Registro previo: {int(valor)} publicaciones"]
        if isinstance(valor, str):
            if valor.isdigit():
                if int(valor) == 0:
                    return []
                return [f"Registro previo: {valor} publicaciones"]
            return [x.strip() for x in valor.split("\n") if x.strip()]
        return []

    # 2. CONSTRUCCIÓN DEL ARREGLO DE PUBLICACIONES
    publicaciones_docente = [
        {
            "anio": str(anio_actual),
            "cantidad": len(separar_titulos_linea(docente.pub_anio_actual)),
            "titulos": separar_titulos_linea(docente.pub_anio_actual),
        },
        {
            "anio": str(anio_actual-1),
            "cantidad": len(separar_titulos_linea(docente.pub_anio_menos_1)),
            "titulos": separar_titulos_linea(docente.pub_anio_menos_1),
        },
        {
            "anio": str(anio_actual-2),
            "cantidad": len(separar_titulos_linea(docente.pub_anio_menos_2)),
            "titulos": separar_titulos_linea(docente.pub_anio_menos_2),
        },
        {
            "anio": str(anio_actual-3),
            "cantidad": len(separar_titulos_linea(docente.pub_anio_menos_3)),
            "titulos": separar_titulos_linea(docente.pub_anio_menos_3),
        },
        {
            "anio": str(anio_actual-4),
            "cantidad": len(separar_titulos_linea(docente.pub_anio_menos_4)),
            "titulos": separar_titulos_linea(docente.pub_anio_menos_4),
        },
    ]

    # 3. FILTRADO ESTRICTO DE PUBLICACIONES SEGÚN LA BOTONERA
    if anio_filtro and anio_filtro != "todos":
        publicaciones_docente = [
            p for p in publicaciones_docente
            if p["anio"] == anio_filtro
        ]

    total_publicaciones_docente = sum(
        p["cantidad"] for p in publicaciones_docente
    )

    # 4. PROCESAMIENTO RUTA DE LA FOTO
    foto_path = None
    if docente.foto:
        foto_path = docente.foto.path

    # 5. INYECCIÓN DEL FILTRO AL CONTEXTO (Para que el HTML oculte o muestre las filas)
    context = {
        "docente": docente,
        "foto_path": foto_path,
        "publicaciones_docente": publicaciones_docente,
        "total_publicaciones_docente": total_publicaciones_docente,
        "anio_filtro": anio_filtro,  # <-- VARIABLE ENCARGADA DE ACTIVAR LOS {% if %} DEL HTML
    }

    template = get_template("hoja_vida_pdf.html")
    html = template.render(context)

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="hoja_vida_{docente.cedula}.pdf"'

    def link_callback(uri, rel):
        return uri

    pisa.CreatePDF(
        html,
        dest=response,
        link_callback=link_callback
    )

    return response

@never_cache
def imprimir_facultad(request):
    from django.template.loader import get_template
    from xhtml2pdf import pisa
    
    if not request.user.is_authenticated: 
        return redirect('login')
        
    facultad_actual = request.session.get('facultad_actual', 'Biología')
    docentes = Docente.objects.filter(departamento=facultad_actual).order_by('apellido', 'nombre')
    total_docentes = docentes.count()
    
    def contar_lineas_seguro(valor):
        if not valor: return 0
        if isinstance(valor, (int, float)): return int(valor)
        if isinstance(valor, str):
            if valor.isdigit(): return int(valor)
            return len([l.strip() for l in valor.split('\n') if l.strip()])
        return 0

    total_publicaciones = sum(
        contar_lineas_seguro(d.pub_anio_actual) + 
        contar_lineas_seguro(d.pub_anio_menos_1) + 
        contar_lineas_seguro(d.pub_anio_menos_2) + 
        contar_lineas_seguro(d.pub_anio_menos_3) + 
        contar_lineas_seguro(d.pub_anio_menos_4) 
        for d in docentes
    )
    
    template = get_template('docentes_por_facultad_pdf.html')
    html = template.render({
        'docentes': docentes, 
        'facultad': facultad_actual, 
        'total_docentes': total_docentes, 
        'total_publicaciones': total_publicaciones
    })
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="reporte_{facultad_actual}.pdf"'
    pisa.CreatePDF(html, dest=response)
    return response


# === VARIABLES ESPEJO AL FINAL ABSOLUTO ===
exportar_docente_pdf = hoja_vida_pdf
exportar_pdf = hoja_vida_pdf
# ==============================================================================
# CONFIGURACIÓN DEL SERVIDOR DE CORREO SALIENTE (SMTP) - GMAIL ULEAM
# ==============================================================================
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'  # <-- CORREGIDO: Este es el host oficial de Google
EMAIL_PORT = 587
EMAIL_USE_TLS = True

# 1. Coloca tu cuenta real de Gmail de la captura de pantalla
#EMAIL_HOST_USER = 'fabif8367@gmail.com'

# 2. Pega aquí tus 16 letras amarillas de Google sin espacios (ejemplo: 'xydh jfks ldoe mfur')
#EMAIL_HOST_PASSWORD = 'enbjxehnhbzewayz'

#DEFAULT_FROM_EMAIL = f'Portafolio Docente ULEAM <{EMAIL_HOST_USER}>'
