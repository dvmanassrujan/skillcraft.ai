from django.contrib import admin
from .models import (
    InterviewSession,
    InterviewQuestion,
    InterviewAnswer,
    EvaluationConfig,
    JobReadinessCriteria,
    StudentJobReadiness,
    StudentResumeProfile,
    JobOpportunity,
    JobApplication,
    CareerNotification,
    MentorshipSlot,
    MentorshipBooking,
)


@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'subject', 'difficulty', 'mode', 'status', 'overall_score', 'attempt_number', 'created_at')
    list_filter = ('subject', 'difficulty', 'mode', 'status')
    search_fields = ('user__email',)


@admin.register(InterviewQuestion)
class InterviewQuestionAdmin(admin.ModelAdmin):
    list_display = ('session', 'order', 'is_coding', 'is_answered')


@admin.register(InterviewAnswer)
class InterviewAnswerAdmin(admin.ModelAdmin):
    list_display = ('question', 'score', 'tests_passed', 'tests_total', 'evaluated_at')


@admin.register(EvaluationConfig)
class EvaluationConfigAdmin(admin.ModelAdmin):
    list_display = ('passing_score', 'max_retakes', 'retake_cooldown_hours', 'updated_at')


@admin.register(JobReadinessCriteria)
class JobReadinessCriteriaAdmin(admin.ModelAdmin):
    list_display = ('min_course_completion_pct', 'min_mock_interview_score', 'min_quiz_score_pct', 'require_resume', 'updated_at')


@admin.register(StudentJobReadiness)
class StudentJobReadinessAdmin(admin.ModelAdmin):
    list_display = ('student', 'status', 'technical_cleared', 'is_manual_override', 'auto_evaluated_at')
    list_filter = ('status', 'is_manual_override')
    search_fields = ('student__email',)


@admin.register(StudentResumeProfile)
class StudentResumeProfileAdmin(admin.ModelAdmin):
    list_display = ('student', 'target_role', 'experience_years', 'updated_at')
    search_fields = ('student__email', 'skills')


@admin.register(JobOpportunity)
class JobOpportunityAdmin(admin.ModelAdmin):
    list_display = ('title', 'company_name', 'location', 'is_active', 'application_deadline', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('title', 'company_name', 'required_skills')


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ('student', 'job', 'status', 'match_score', 'employer_decision_verified', 'updated_at')
    list_filter = ('status', 'employer_decision_verified')
    search_fields = ('student__email', 'job__title', 'job__company_name')


@admin.register(CareerNotification)
class CareerNotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read')


@admin.register(MentorshipSlot)
class MentorshipSlotAdmin(admin.ModelAdmin):
    list_display = ('trainer', 'topic_focus', 'slot_date', 'start_time', 'is_booked', 'is_active')
    list_filter = ('is_booked', 'is_active')


@admin.register(MentorshipBooking)
class MentorshipBookingAdmin(admin.ModelAdmin):
    list_display = ('student', 'trainer', 'topic', 'status', 'created_at')
    list_filter = ('topic', 'status')

