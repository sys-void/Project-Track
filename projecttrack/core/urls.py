
from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    path('student/dashboard/', views.student_dashboard, name='student_dashboard'),
    path('teacher/dashboard/', views.teacher_dashboard, name='teacher_dashboard'),

    path('student/project/<int:project_id>/', views.student_project_detail, name='student_project_detail'),
    path('teacher/project/<int:project_id>/', views.teacher_project_detail, name='teacher_project_detail'),

    # Legacy URL: redirects to the correct role-specific URL
    path('project/<int:project_id>/', views.project_detail, name='project_detail'),

    path('project/new/', views.project_create, name='project_create'),
    path('project/<int:project_id>/submit-title/', views.submit_title, name='submit_title'),
    path('project/<int:project_id>/progress/', views.add_progress, name='add_progress'),
    path('project/<int:project_id>/submission/', views.add_submission, name='add_submission'),
    path('project/<int:project_id>/submission/<int:submission_id>/download/',
    views.download_submission,
    name='download_submission'),
    path('project/<int:project_id>/submission/<int:submission_id>/preview/',
    views.preview_submission,
    name='preview_submission'),
    path('project/<int:project_id>/review/', views.review_project, name='review_project'),
    path('project/<int:project_id>/viva/', views.schedule_viva, name='schedule_viva'),
    path('project/<int:project_id>/evaluation/', views.add_evaluation, name='add_evaluation'),
]

