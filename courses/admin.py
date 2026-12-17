from django.contrib import admin
from .models import (
    CourseCategory,
    Course,
    LearningLevel,
    Module,
    Lesson,
    ComboPackage,
    CourseReview,
    ForumThread,
    ForumReply,
    ForumReport,
    ContentReleaseOverride,
    CourseReviewReport,
    CourseReviewModerationLog,
    CourseInstructor,
    InstructorActivityLog,
)


class ModuleInline(admin.TabularInline):
    model = Module
    extra = 1


class LearningLevelInline(admin.TabularInline):
    model = LearningLevel
    extra = 3


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 1


@admin.register(CourseCategory)
class CourseCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'order')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'trainer', 'price', 'difficulty', 'is_published', 'is_featured')
    list_filter = ('category', 'difficulty', 'is_published', 'is_featured')
    search_fields = ('title', 'description', 'tagline')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [LearningLevelInline, ModuleInline]


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'level', 'order', 'content_status', 'is_published')
    list_filter = ('course', 'level', 'content_status', 'is_published')
    search_fields = ('title', 'course__title')
    inlines = [LessonInline]


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ('title', 'module', 'order', 'duration_seconds', 'is_free_preview', 'content_status', 'is_published')
    list_filter = ('content_status', 'is_published', 'is_free_preview', 'module__course')
    search_fields = ('title', 'module__title', 'module__course__title')


@admin.register(ComboPackage)
class ComboPackageAdmin(admin.ModelAdmin):
    list_display = ('title', 'price', 'is_active', 'total_savings')
    filter_horizontal = ('courses',)
    prepopulated_fields = {'slug': ('title',)}


@admin.register(CourseReview)
class CourseReviewAdmin(admin.ModelAdmin):
    list_display = ('course', 'user', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')


@admin.register(ForumThread)
class ForumThreadAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'author', 'is_announcement', 'is_pinned', 'is_hidden', 'created_at')
    list_filter = ('is_announcement', 'is_pinned', 'is_hidden', 'course')


@admin.register(ForumReply)
class ForumReplyAdmin(admin.ModelAdmin):
    list_display = ('thread', 'author', 'is_hidden', 'created_at')
    list_filter = ('is_hidden',)


@admin.register(ForumReport)
class ForumReportAdmin(admin.ModelAdmin):
    list_display = ('reporter', 'thread', 'reply', 'reason', 'is_resolved', 'created_at')
    list_filter = ('is_resolved',)


@admin.register(ContentReleaseOverride)
class ContentReleaseOverrideAdmin(admin.ModelAdmin):
    list_display = ('student', 'course', 'module', 'lesson', 'unlocked_by', 'created_at')
    list_filter = ('course',)
    search_fields = ('student__email', 'course__title')


@admin.register(CourseReviewReport)
class CourseReviewReportAdmin(admin.ModelAdmin):
    list_display = ('review', 'reporter', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(CourseReviewModerationLog)
class CourseReviewModerationLogAdmin(admin.ModelAdmin):
    list_display = ('review', 'moderator', 'action', 'created_at')


@admin.register(CourseInstructor)
class CourseInstructorAdmin(admin.ModelAdmin):
    list_display = ('course', 'instructor', 'role', 'can_edit_content', 'can_grade_assignments', 'can_manage_live_classes')
    list_filter = ('role', 'course')


@admin.register(InstructorActivityLog)
class InstructorActivityLogAdmin(admin.ModelAdmin):
    list_display = ('course', 'instructor', 'action', 'created_at')
    list_filter = ('course',)
