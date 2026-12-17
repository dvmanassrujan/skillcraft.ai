from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser, StudentProfile, TrainerProfile, StudentPortfolio, DataExportAudit


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    verbose_name_plural = 'Student Profile'


class TrainerProfileInline(admin.StackedInline):
    model = TrainerProfile
    can_delete = False
    verbose_name_plural = 'Trainer Profile'


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'username', 'first_name', 'last_name', 'role', 'is_verified', 'phone_verified_at', 'is_staff', 'created_at')
    list_filter = ('role', 'is_verified', 'is_staff', 'is_superuser', 'created_at')
    search_fields = ('email', 'username', 'first_name', 'last_name')
    ordering = ('-created_at',)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal Info', {'fields': ('username', 'first_name', 'last_name', 'phone_number', 'profile_picture')}),
        ('Role & Verification', {'fields': ('role', 'is_verified', 'phone_verified_at')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    inlines = [StudentProfileInline, TrainerProfileInline]


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'headline', 'education', 'target_job_role')
    search_fields = ('user__email', 'user__username', 'headline')


@admin.register(StudentPortfolio)
class StudentPortfolioAdmin(admin.ModelAdmin):
    list_display = ('student', 'slug', 'visibility', 'show_email', 'updated_at')
    list_filter = ('visibility',)
    search_fields = ('student__email', 'slug', 'skills')


@admin.register(DataExportAudit)
class DataExportAuditAdmin(admin.ModelAdmin):
    list_display = ('student', 'export_format', 'download_count', 'expires_at', 'downloaded_at', 'created_at')
    list_filter = ('export_format',)
    search_fields = ('student__email', 'download_token')


@admin.register(TrainerProfile)
class TrainerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'expertise', 'years_of_experience', 'is_featured', 'is_approved')
    list_filter = ('is_featured', 'is_approved')
    search_fields = ('user__email', 'user__username', 'title', 'expertise')
