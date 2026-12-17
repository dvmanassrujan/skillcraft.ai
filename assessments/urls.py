from django.urls import path
from . import views

app_name = 'assessments'

urlpatterns = [
    path('assignments/', views.assignment_list_view, name='assignment_list'),
    path('assignments/create/', views.create_assignment_view, name='create_assignment'),
    path('assignments/<int:assignment_id>/', views.assignment_detail_view, name='assignment_detail'),
    path('assignments/<int:assignment_id>/edit/', views.edit_assignment_view, name='edit_assignment'),
    path('assignments/<int:assignment_id>/delete/', views.delete_assignment_view, name='delete_assignment'),
    path('assignments/grade/<int:submission_id>/', views.grade_submission_view, name='grade_submission'),
    path('projects/', views.project_list_view, name='project_list'),
    path('projects/create/', views.create_project_view, name='create_project'),
    path('projects/<int:project_id>/', views.project_detail_view, name='project_detail'),
    path('projects/<int:project_id>/delete/', views.delete_project_view, name='delete_project'),
    path('quizzes/', views.quiz_list_view, name='quiz_list'),
    path('quizzes/create/', views.create_quiz_view, name='create_quiz'),
    path('quizzes/<int:quiz_id>/manage/', views.manage_quiz_view, name='manage_quiz'),
    path('quizzes/<int:quiz_id>/', views.quiz_attempt_view, name='quiz_attempt'),
    path('quizzes/<int:quiz_id>/delete/', views.delete_quiz_view, name='delete_quiz'),
    path('quizzes/result/<int:attempt_id>/', views.quiz_result_view, name='quiz_result'),
    path('coding/', views.coding_assessment_list_view, name='coding_list'),
    path('coding/create/', views.create_coding_assessment_view, name='create_coding_assessment'),
    path('coding/<int:assessment_id>/manage/', views.manage_coding_assessment_view, name='manage_coding_assessment'),
    path('coding/<int:assessment_id>/delete/', views.delete_coding_assessment_view, name='delete_coding_assessment'),
    path('coding/<int:assessment_id>/take/', views.take_coding_assessment_view, name='take_coding_assessment'),
    path('coding/run-test/<int:problem_id>/', views.api_run_coding_problem_test, name='run_coding_test'),
    path('coding/result/<int:attempt_id>/', views.coding_assessment_result_view, name='coding_result'),
]
