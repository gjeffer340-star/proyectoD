from django.db import models

class Docente(models.Model):
    cedula = models.CharField(max_length=10, unique=True)
    carrera = models.CharField(max_length=150)
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    grado_academico = models.CharField(max_length=150)
    email = models.EmailField()
    email_personal = models.EmailField(blank=True, null=True)
    telefono = models.CharField(max_length=15)
    departamento = models.CharField(max_length=100) # Guarda "Biología" o "Agropecuaria"
    foto = models.ImageField(upload_to='fotos_docentes/', blank=True, null=True)
    estado = models.CharField(max_length=50)
    publicaciones = models.IntegerField(default=0)
    biografia = models.TextField(blank=True, null=True)
    formacion_academica = models.TextField(blank=True, null=True)
    docencia = models.TextField(blank=True, null=True)
    investigacion = models.TextField(blank=True, null=True)
    sexo = models.CharField(max_length=20, choices=[('Masculino', 'Masculino'), ('Femenino', 'Femenino')], default='Masculino')

    # === NUEVOS CAMPOS: FORMACIÓN ACADÉMICA POR NIVELES ===
    fa_secundaria = models.CharField(max_length=255, blank=True, null=True, default='')
    fa_tercer_nivel = models.CharField(max_length=255, blank=True, null=True, default='')
    fa_cuarto_nivel = models.CharField(max_length=255, blank=True, null=True, default='')

    # === NUEVOS CAMPOS: FORMACIÓN CONTINUA ===
    fc_seminarios = models.TextField(blank=True, null=True, default='')
    fc_talleres = models.TextField(blank=True, null=True, default='')
    fc_foros = models.TextField(blank=True, null=True, default='')
    fc_congresos = models.TextField(blank=True, null=True, default='')

    # === NUEVOS CAMPOS: HISTORIAL DE DOCENCIA POR SEMESTRES ===
    asig_2026_1 = models.CharField(max_length=500, blank=True, null=True, default='')
    asig_2026_2 = models.CharField(max_length=500, blank=True, null=True, default='')
    asig_2025_1 = models.CharField(max_length=500, blank=True, null=True, default='')
    asig_2025_2 = models.CharField(max_length=500, blank=True, null=True, default='')
    asig_2024_1 = models.CharField(max_length=500, blank=True, null=True, default='')
    asig_2024_2 = models.CharField(max_length=500, blank=True, null=True, default='')

    # === HISTORIAL EXTENSO DE PUBLICACIONES EN TEXTO REAL ===
    pub_anio_actual   = models.TextField(default='', blank=True)
    pub_anio_menos_1  = models.TextField(default='', blank=True)
    pub_anio_menos_2  = models.TextField(default='', blank=True)
    pub_anio_menos_3  = models.TextField(default='', blank=True)
    pub_anio_menos_4  = models.TextField(default='', blank=True)

    def __str__(self):
        return f"{self.nombre} {self.apellido}"
