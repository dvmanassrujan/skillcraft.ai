from django.contrib import admin
from .models import (
    Assignment,
    AssignmentSubmission,
    Quiz,
    QuizQuestion,
    QuizAttempt,
    PracticalProject,
    ProjectMilestone,
    StudentProjectSubmission,
    CodingAssessment,
    CodingProblem,
    CodingAssessmentAttempt,
)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'max_marks', 'due_date', 'allow_resubmission')
    list_filter = ('course',)


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = ('assignment', 'student', 'marks_obtained', 'is_graded', 'resubmission_requested', 'submitted_at')
    list_filter = ('is_graded', 'resubmission_requested')


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'pass_percentage', 'time_limit_minutes')


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ('quiz', 'order', 'question_text', 'correct_option')


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ('quiz', 'student', 'score', 'percentage', 'passed', 'attempted_at')


@admin.register(PracticalProject)
class PracticalProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'domain', 'max_marks', 'due_date')
    list_filter = ('domain', 'course')


@admin.register(ProjectMilestone)
class ProjectMilestoneAdmin(admin.ModelAdmin):
    list_display = ('project', 'order', 'title', 'weight_pct')


@admin.register(StudentProjectSubmission)
class StudentProjectSubmissionAdmin(admin.ModelAdmin):
    list_display = ('project', 'student', 'status', 'completion_pct', 'marks_obtained', 'updated_at')
    list_filter = ('status',)


@admin.register(CodingAssessment)
class CodingAssessmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'time_limit_minutes', 'randomize_questions', 'pass_percentage', 'is_published')


@admin.register(CodingProblem)
class CodingProblemAdmin(admin.ModelAdmin):
    list_display = ('title', 'assessment', 'problem_type', 'marks', 'order')


@admin.register(CodingAssessmentAttempt)
class CodingAssessmentAttemptAdmin(admin.ModelAdmin):
    list_display = ('assessment', 'student', 'percentage', 'passed', 'auto_submitted', 'is_submitted', 'started_at')

