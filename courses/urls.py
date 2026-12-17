from django.urls import path
from . import views

app_name = 'courses'

urlpatterns = [
    path('', views.course_list_view, name='list'),
    path('resources/', views.resource_library_view, name='resource_library'),
    path('compare/', views.course_compare_view, name='compare'),
    path('combo/', views.combo_detail_view, name='combo_default'),
    path('combo/<slug:slug>/', views.combo_detail_view, name='combo_detail'),
    path('trainer/my-courses/', views.trainer_courses_view, name='trainer_courses'),
    path('trainer/course/new/', views.create_course_view, name='create_course'),
    path('trainer/course/<int:course_id>/edit/', views.edit_course_view, name='edit_course'),
    path('trainer/course/<int:course_id>/delete/', views.delete_course_view, name='delete_course'),
    path('trainer/course/<int:course_id>/modules/', views.manage_modules_view, name='manage_modules'),
    path('trainer/module/<int:module_id>/edit/', views.edit_module_view, name='edit_module'),
    path('trainer/module/<int:module_id>/reorder/', views.reorder_module_view, name='reorder_module'),
    path('trainer/module/<int:module_id>/delete/', views.delete_module_view, name='delete_module'),
    path('trainer/module/<int:module_id>/lesson/new/', views.create_lesson_view, name='create_lesson'),
    path('trainer/lesson/<int:lesson_id>/edit/', views.edit_lesson_view, name='edit_lesson'),
    path('trainer/lesson/<int:lesson_id>/reorder/', views.reorder_lesson_view, name='reorder_lesson'),
    path('trainer/course/<int:course_id>/overrides/', views.manage_course_overrides_view, name='manage_overrides'),
    path('trainer/course/<int:course_id>/instructors/', views.manage_course_instructors_view, name='manage_instructors'),
    path('trainer/quality-audit/', views.course_quality_audit_view, name='quality_audit'),
    path('admin/reviews/', views.moderate_reviews_view, name='moderate_reviews'),
    path('review/<int:review_id>/report/', views.report_course_review_view, name='report_review'),
    path('trainer/lesson/<int:lesson_id>/toggle-publish/', views.toggle_lesson_publish_view, name='toggle_lesson_publish'),
    path('trainer/lesson/<int:lesson_id>/delete/', views.delete_lesson_view, name='delete_lesson'),
    path('admin/combo/manage/', views.manage_combo_view, name='manage_combo'),
    path('forum/moderation/', views.moderate_forum_view, name='moderate_forum'),
    path('<slug:slug>/', views.course_detail_view, name='detail'),
    path('<slug:slug>/review/', views.add_course_review_view, name='add_review'),
    path('<slug:slug>/forum/', views.course_forum_view, name='forum_list'),
    path('<slug:slug>/forum/<int:thread_id>/', views.forum_thread_detail_view, name='forum_thread'),
]
