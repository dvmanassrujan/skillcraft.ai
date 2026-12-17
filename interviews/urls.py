from django.urls import path
from . import views

app_name = 'interviews'

urlpatterns = [
    path('', views.interview_hub_view, name='hub'),
    path('start/', views.start_interview_view, name='start'),
    path('room/<uuid:session_id>/', views.interview_room_view, name='room'),
    path('api/run-code/<int:question_id>/', views.api_run_code, name='run_code'),
    path('api/submit/<int:question_id>/', views.api_submit_interview_answer, name='submit_answer'),
    path('result/<uuid:session_id>/', views.interview_result_view, name='result'),
    path('jobs/', views.job_opportunities_view, name='jobs'),
    path('jobs/create/', views.create_job_opportunity_view, name='create_job'),
    path('jobs/<int:job_id>/edit/', views.edit_job_opportunity_view, name='edit_job'),
    path('jobs/<int:job_id>/toggle/', views.toggle_job_publish_view, name='toggle_job'),
    path('jobs/<int:job_id>/delete/', views.delete_job_opportunity_view, name='delete_job'),
    path('jobs/<int:job_id>/apply/', views.apply_job_view, name='apply_job'),
    path('applications/<int:application_id>/status/', views.update_application_status_view, name='update_application_status'),
    path('career/', views.career_prep_view, name='career_prep'),
    path('career/resume-pdf/', views.download_resume_pdf_view, name='download_resume_pdf'),
    path('career/resume-pdf/<int:student_id>/', views.download_resume_pdf_view, name='download_student_resume_pdf'),
    path('resumes/review/', views.trainer_resume_review_list_view, name='resume_reviews'),
    path('mentorship/', views.mentorship_hub_view, name='mentorship_hub'),
    path('mentorship/manage/', views.manage_mentorship_view, name='manage_mentorship'),
    path('manage/readiness/', views.manage_readiness_view, name='manage_readiness'),
]
