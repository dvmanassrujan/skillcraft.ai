from django.urls import path
from . import views

app_name = 'progress'

urlpatterns = [
    path('planner/', views.learning_planner_view, name='planner'),
    path('competencies/', views.competencies_dashboard_view, name='competencies'),
    path('leaderboard/', views.gamification_leaderboard_view, name='leaderboard'),
    path('gamification/manage/', views.manage_gamification_view, name='manage_gamification'),
    path('course/<slug:slug>/', views.course_progress_detail_view, name='course_progress'),
]
