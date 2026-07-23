from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from docentes import views

urlpatterns = [
    path('admin_django/', admin.site.urls),
    path('', views.login_sistema, name='login'), 
    path('inicio/', views.inicio, name='inicio'), 
    path('gestion/', views.gestion_facultad, name='gestion_facultad'),
    path('buscar/', views.buscar_docente, name='buscar_docente'),
    path('registrar/', views.agregar_docente, name='agregar_docente'),
    path('editar/<int:docente_id>/', views.editar_docente, name='editar_docente'),
    path('eliminar/<int:docente_id>/', views.eliminar_docente, name='eliminar_docente'),
    path('perfil/<int:docente_id>/', views.perfil_docente, name='perfil_docente'),
    path('imprimir/<int:docente_id>/', views.exportar_docente_pdf, name='exportar_pdf'),
    path('roles/', views.gestionar_roles, name='gestionar_roles'),
    path('roles/otorgar/<int:user_id>/', views.roles_otorgar, name='roles_otorgar'),
    path('roles/quitar/<int:user_id>/', views.roles_quitar, name='roles_quitar'),
    path('roles/habilitar/<int:user_id>/', views.roles_habilitar, name='roles_habilitar'),
    path('roles/deshabilitar/<int:user_id>/', views.roles_deshabilitar, name='roles_deshabilitar'),
    path('imprimir_facultad/', views.imprimir_facultad, name='imprimir_facultad'),
    path('salir/', views.logout_sistema, name='logout'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
