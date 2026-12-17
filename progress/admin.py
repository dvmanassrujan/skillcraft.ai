from django.contrib import admin
from .models import (
    LessonProgress,
    CourseProgress,
    StudyGoal,
    StudySchedulePreference,
    GamificationConfig,
    AchievementBadge,
    PointTransaction,
    StudentBadge,
    CourseCompetency,
    StudentCompetencyRecord,
)


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'lesson', 'is_completed', 'last_playback_position', 'updated_at')
    list_filter = ('is_completed',)


@admin.register(CourseProgress)
class CourseProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'course', 'completion_percentage', 'is_completed', 'last_accessed_at')
    list_filter = ('is_completed',)


@admin.register(StudyGoal)
class StudyGoalAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'course', 'target_date', 'priority', 'status')
    list_filter = ('status', 'priority')


@admin.register(StudySchedulePreference)
class StudySchedulePreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'weekly_hours_target', 'preferred_days', 'reminder_enabled')


@admin.register(GamificationConfig)
class GamificationConfigAdmin(admin.ModelAdmin):
    list_display = ('lesson_completed_points', 'assignment_submitted_points', 'quiz_passed_points', 'project_approved_points', 'course_completed_points')


@admin.register(AchievementBadge)
class AchievementBadgeAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'points_bonus', 'is_active')


@admin.register(PointTransaction)
class PointTransactionAdmin(admin.ModelAdmin):
    list_display = ('student', 'reason', 'points', 'created_at')


@admin.register(StudentBadge)
class StudentBadgeAdmin(admin.ModelAdmin):
    list_display = ('student', 'badge', 'awarded_at')


@admin.register(CourseCompetency)
class CourseCompetencyAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'module', 'minimum_pass_score', 'order')
    list_filter = ('course',)


@admin.register(StudentCompetencyRecord)
class StudentCompetencyRecordAdmin(admin.ModelAdmin):
    list_display = ('student', 'competency', 'proficiency_status', 'evidence_score', 'trainer_verified')
    list_filter = ('proficiency_status', 'trainer_verified')

