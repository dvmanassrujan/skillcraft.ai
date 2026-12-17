from datetime import timedelta
from django.utils import timezone
from core.notifications import NotificationService
from core.models import Notification
from enrollments.models import Enrollment
from progress.models import LessonProgress
from .models import ContentReleaseOverride, Module


class DripContentService:
    """Evaluates drip release schedules and instructor overrides for modules, lessons, and assessments."""

    @staticmethod
    def is_course_staff(user, course) -> bool:
        if not user or not user.is_authenticated:
            return False
        return bool(user.is_administrator or (user.is_trainer and course.trainer_id == user.id))

    @classmethod
    def get_enrollment(cls, user, course):
        if not user or not user.is_authenticated:
            return None
        return Enrollment.objects.filter(user=user, course=course, is_active=True).first()

    @classmethod
    def is_module_unlocked(cls, user, module, enrollment=None):
        """Returns (unlocked: bool, unlock_at: datetime | None, reason: str)."""
        if cls.is_course_staff(user, module.course):
            return True, None, ''

        if user and user.is_authenticated:
            if ContentReleaseOverride.objects.filter(
                student=user,
                course=module.course,
                module=module,
                lesson__isnull=True,
            ).exists():
                return True, None, 'Unlocked by instructor override'

        mode = module.release_mode
        now = timezone.now()

        if mode == Module.ReleaseMode.IMMEDIATE:
            return True, None, ''

        if mode == Module.ReleaseMode.FIXED_DATE:
            if not module.release_at or now >= module.release_at:
                return True, None, ''
            return False, module.release_at, f"Unlocks on {timezone.localtime(module.release_at).strftime('%b %d, %Y %I:%M %p')}"

        if enrollment is None:
            enrollment = cls.get_enrollment(user, module.course)

        if mode == Module.ReleaseMode.DAYS_AFTER_ENROLLMENT:
            days = module.release_days_after_enrollment or 0
            if days <= 0:
                return True, None, ''
            if not enrollment:
                return False, None, f"Unlocks {days} day(s) after enrollment"
            unlock_at = enrollment.enrolled_at + timedelta(days=days)
            if now >= unlock_at:
                return True, None, ''
            return False, unlock_at, f"Unlocks on {timezone.localtime(unlock_at).strftime('%b %d, %Y')}"

        if mode == Module.ReleaseMode.AFTER_PREVIOUS_MODULE:
            prev_module = (
                Module.objects.filter(course=module.course, order__lt=module.order)
                .order_by('-order', '-id')
                .first()
            )
            if not prev_module:
                return True, None, ''
            if not user or not user.is_authenticated:
                return False, None, f"Complete '{prev_module.title}' first"
            published_lesson_ids = list(prev_module.lessons.filter(is_published=True).values_list('id', flat=True))
            if not published_lesson_ids:
                return True, None, ''
            completed_count = LessonProgress.objects.filter(
                user=user,
                lesson_id__in=published_lesson_ids,
                is_completed=True,
            ).count()
            if completed_count >= len(published_lesson_ids):
                return True, None, ''
            return False, None, f"Complete all lessons in '{prev_module.title}' first"

        return True, None, ''

    @classmethod
    def is_lesson_unlocked(cls, user, lesson, enrollment=None):
        """Returns (unlocked: bool, unlock_at: datetime | None, reason: str)."""
        course = lesson.module.course
        if cls.is_course_staff(user, course):
            return True, None, ''

        if lesson.is_free_preview and lesson.is_published:
            return True, None, ''

        if user and user.is_authenticated:
            if ContentReleaseOverride.objects.filter(
                student=user,
                course=course,
                lesson=lesson,
            ).exists() or ContentReleaseOverride.objects.filter(
                student=user,
                course=course,
                module=lesson.module,
                lesson__isnull=True,
            ).exists():
                return True, None, 'Unlocked by instructor override'

        mod_ok, mod_unlock_at, mod_reason = cls.is_module_unlocked(user, lesson.module, enrollment=enrollment)
        if not mod_ok:
            return False, mod_unlock_at, mod_reason

        now = timezone.now()
        if lesson.release_at and now < lesson.release_at:
            return False, lesson.release_at, f"Unlocks on {timezone.localtime(lesson.release_at).strftime('%b %d, %Y %I:%M %p')}"

        days = lesson.release_days_after_enrollment or 0
        if days > 0:
            if enrollment is None:
                enrollment = cls.get_enrollment(user, course)
            if not enrollment:
                return False, None, f"Unlocks {days} day(s) after enrollment"
            unlock_at = enrollment.enrolled_at + timedelta(days=days)
            if now < unlock_at:
                return False, unlock_at, f"Unlocks on {timezone.localtime(unlock_at).strftime('%b %d, %Y')}"

        if lesson.prerequisite_lesson_id:
            if not user or not user.is_authenticated:
                return False, None, f"Complete '{lesson.prerequisite_lesson.title}' first"
            prereq_done = LessonProgress.objects.filter(
                user=user,
                lesson_id=lesson.prerequisite_lesson_id,
                is_completed=True,
            ).exists()
            if not prereq_done:
                return False, None, f"Complete '{lesson.prerequisite_lesson.title}' first"

        return True, None, ''

    @classmethod
    def is_assessment_unlocked(cls, user, item, course, enrollment=None):
        """Evaluate release_at and release_days_after_enrollment for Assignment, Quiz, or PracticalProject."""
        if cls.is_course_staff(user, course):
            return True, None, ''

        now = timezone.now()
        release_at = getattr(item, 'release_at', None)
        if release_at and now < release_at:
            return False, release_at, f"Scheduled release: {timezone.localtime(release_at).strftime('%b %d, %Y %I:%M %p')}"

        days = getattr(item, 'release_days_after_enrollment', 0) or 0
        if days > 0:
            if enrollment is None:
                enrollment = cls.get_enrollment(user, course)
            if not enrollment:
                return False, None, f"Releases {days} day(s) after enrollment"
            unlock_at = enrollment.enrolled_at + timedelta(days=days)
            if now < unlock_at:
                return False, unlock_at, f"Releases on {timezone.localtime(unlock_at).strftime('%b %d, %Y')}"

        return True, None, ''

    @classmethod
    def get_upcoming_unlocks(cls, user, limit: int = 8) -> list:
        """Return upcoming scheduled module and lesson unlocks for an enrolled student."""
        if not user or not user.is_authenticated:
            return []
        enrollments = list(
            Enrollment.objects.filter(user=user, is_active=True)
            .select_related('course')
            .prefetch_related('course__modules__lessons')
        )
        upcoming = []
        for enr in enrollments:
            for mod in enr.course.modules.all():
                ok, unlock_at, reason = cls.is_module_unlocked(user, mod, enrollment=enr)
                if not ok:
                    upcoming.append({
                        'course': enr.course,
                        'kind': 'Module',
                        'title': f"Module {mod.order}: {mod.title}",
                        'unlock_at': unlock_at,
                        'reason': reason,
                    })
                    continue
                for lesson in mod.lessons.filter(is_published=True):
                    l_ok, l_unlock_at, l_reason = cls.is_lesson_unlocked(user, lesson, enrollment=enr)
                    if not l_ok:
                        upcoming.append({
                            'course': enr.course,
                            'kind': 'Lesson',
                            'title': lesson.title,
                            'unlock_at': l_unlock_at,
                            'reason': l_reason,
                        })
        upcoming.sort(key=lambda x: (x['unlock_at'] is None, x['unlock_at'] or timezone.now()))
        return upcoming[:limit]

    @classmethod
    def grant_override(cls, actor, student, course, module=None, lesson=None, reason: str = ''):
        override = ContentReleaseOverride.objects.create(
            student=student,
            course=course,
            module=module,
            lesson=lesson,
            unlocked_by=actor,
            reason=reason.strip(),
        )
        target_label = lesson.title if lesson else (module.title if module else course.title)
        NotificationService.notify(
            user=student,
            category=Notification.Category.COURSE,
            title=f"Content Unlocked: {target_label}",
            message=f"An instructor granted early access to '{target_label}' in {course.title}.",
            action_url=f"/courses/{course.slug}/",
            created_by=actor,
        )
        return override


class InstructorAccessService:
    """Multi-instructor access resolution, workload summaries, and activity audit logging."""

    @staticmethod
    def accessible_courses_queryset(user):
        from django.db.models import Q
        from .models import Course
        if not user or not user.is_authenticated:
            return Course.objects.none()
        if user.is_administrator:
            return Course.objects.all()
        if user.is_trainer:
            return Course.objects.filter(Q(trainer=user) | Q(course_instructors__instructor=user)).distinct()
        return Course.objects.none()

    @staticmethod
    def has_course_permission(user, course, permission: str = 'any', module=None) -> bool:
        from .models import CourseInstructor
        if not user or not user.is_authenticated:
            return False
        if user.is_administrator or course.trainer_id == user.id:
            return True
        if not user.is_trainer:
            return False
        collab = (
            CourseInstructor.objects.filter(course=course, instructor=user)
            .prefetch_related('assigned_modules')
            .first()
        )
        if not collab:
            return False
        if module is not None:
            assigned_ids = list(collab.assigned_modules.values_list('id', flat=True))
            if assigned_ids and module.id not in assigned_ids:
                return False
        if permission == 'edit_content':
            return collab.can_edit_content
        if permission == 'grade':
            return collab.can_grade_assignments
        if permission == 'live_class':
            return collab.can_manage_live_classes
        if permission == 'doubts':
            return collab.can_resolve_doubts
        return True

    @staticmethod
    def log_activity(course, instructor, action: str, details: str = ''):
        from .models import InstructorActivityLog
        entry = InstructorActivityLog.objects.create(
            course=course,
            instructor=instructor,
            action=action[:80],
            details=details,
        )
        try:
            from core.audit import AuditService
            audit_action = f"INSTRUCTOR_{action.upper().replace(' ', '_')}"[:100]
            AuditService.log(
                audit_action,
                actor=instructor,
                target_type='Course',
                target_id=str(course.id),
                metadata={'course_title': course.title, 'details': details},
            )
        except Exception:
            pass
        return entry


class CourseQualityAuditService:
    """Non-destructive course quality analyzer generating actionable recommendations."""

    @classmethod
    def audit_course(cls, course) -> dict:
        findings = []
        modules = list(course.modules.prefetch_related('lessons', 'lessons__video_asset').all())
        total_checks = 10

        if not (course.description or '').strip() or len(course.description.strip()) < 30:
            findings.append({
                'severity': 'WARNING',
                'code': 'MISSING_DESCRIPTION',
                'message': 'Course description is missing or too brief (< 30 characters).',
                'action_label': 'Edit Course Details',
                'action_url': f"/courses/trainer/course/{course.id}/edit/",
            })

        if not course.thumbnail:
            findings.append({
                'severity': 'INFO',
                'code': 'MISSING_THUMBNAIL',
                'message': 'Course thumbnail image is not uploaded.',
                'action_label': 'Upload Thumbnail',
                'action_url': f"/courses/trainer/course/{course.id}/edit/",
            })

        if not course.learning_objectives:
            findings.append({
                'severity': 'WARNING',
                'code': 'MISSING_OBJECTIVES',
                'message': 'Course learning objectives list is empty.',
                'action_label': 'Add Objectives',
                'action_url': f"/courses/trainer/course/{course.id}/edit/",
            })

        if not modules:
            findings.append({
                'severity': 'HIGH',
                'code': 'INCOMPLETE_SYLLABUS',
                'message': 'Course has no modules yet.',
                'action_label': 'Manage Modules',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })

        all_lessons = []
        empty_modules = 0
        missing_desc = 0
        missing_video = 0
        broken_video = 0
        draft_lessons = 0
        materials_count = 0
        order_issues = 0
        seen_titles = set()
        duplicate_titles = 0

        for m in modules:
            lessons = list(m.lessons.all())
            if not lessons:
                empty_modules += 1
            orders = [l.order for l in lessons]
            if orders and (len(orders) != len(set(orders)) or orders != sorted(orders)):
                order_issues += 1
            for les in lessons:
                all_lessons.append(les)
                norm_title = (les.title or '').strip().lower()
                if norm_title in seen_titles:
                    duplicate_titles += 1
                seen_titles.add(norm_title)
                if not (les.description or '').strip():
                    missing_desc += 1
                if not les.is_published:
                    draft_lessons += 1
                if les.downloadable_material:
                    materials_count += 1
                asset = getattr(les, 'video_asset', None)
                if not asset:
                    missing_video += 1
                elif asset.upload_status == 'FAILED' or (
                    asset.video_source == 'YOUTUBE' and not asset.youtube_video_id
                ) or (
                    asset.video_source != 'YOUTUBE' and not asset.storage_object_key and not asset.local_file
                ):
                    broken_video += 1

        if empty_modules:
            findings.append({
                'severity': 'WARNING',
                'code': 'EMPTY_MODULE',
                'message': f"{empty_modules} module(s) contain zero lessons.",
                'action_label': 'Manage Modules',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })
        if missing_desc:
            findings.append({
                'severity': 'INFO',
                'code': 'LESSONS_MISSING_DESC',
                'message': f"{missing_desc} lesson(s) have empty descriptions.",
                'action_label': 'Manage Modules',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })
        if missing_video:
            findings.append({
                'severity': 'WARNING',
                'code': 'LESSONS_MISSING_VIDEO',
                'message': f"{missing_video} lesson(s) do not have an attached recorded video yet.",
                'action_label': 'Upload Video',
                'action_url': "/videos/upload/",
            })
        if broken_video:
            findings.append({
                'severity': 'HIGH',
                'code': 'BROKEN_VIDEO_REF',
                'message': f"{broken_video} lesson video asset(s) have missing/failed references.",
                'action_label': 'Video Library',
                'action_url': "/videos/library/",
            })
        if all_lessons and materials_count == 0:
            findings.append({
                'severity': 'INFO',
                'code': 'EMPTY_MATERIALS',
                'message': 'No downloadable learning materials are attached to any lesson.',
                'action_label': 'Manage Modules',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })
        if duplicate_titles:
            findings.append({
                'severity': 'WARNING',
                'code': 'DUPLICATE_LESSONS',
                'message': f"{duplicate_titles} duplicate lesson title(s) detected.",
                'action_label': 'Manage Modules',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })
        if draft_lessons:
            findings.append({
                'severity': 'INFO',
                'code': 'UNPUBLISHED_DRAFTS',
                'message': f"{draft_lessons} unpublished draft lesson(s) present.",
                'action_label': 'Publish / Review',
                'action_url': f"/courses/trainer/course/{course.id}/modules/",
            })
        if order_issues:
            findings.append({
                'severity': 'WARNING',
                'code': 'LESSON_ORDER_ISSUE',
                'message': f"{order_issues} module(s) have non-sequential or duplicate lesson ordering.",
                'action_label': 'Fix Order Safely',
                'action_url': '',
                'fix_action': 'normalize_order',
            })

        quizzes_count = course.quizzes.filter(is_diagnostic=False).count()
        assignments_count = course.assignments.count()
        if quizzes_count == 0:
            findings.append({
                'severity': 'WARNING',
                'code': 'MISSING_QUIZZES',
                'message': 'Course does not yet include an evaluated quiz.',
                'action_label': 'View Quizzes',
                'action_url': '/assessments/quizzes/',
            })
        if assignments_count == 0:
            findings.append({
                'severity': 'WARNING',
                'code': 'MISSING_ASSIGNMENTS',
                'message': 'Course does not yet include a practical assignment.',
                'action_label': 'Create Assignment',
                'action_url': '/assessments/assignments/create/',
            })

        stale_days = (timezone.now() - course.updated_at).days if course.updated_at else 0
        if stale_days > 180:
            findings.append({
                'severity': 'INFO',
                'code': 'OUTDATED_CONTENT',
                'message': f"Course has not been updated in {stale_days} days.",
                'action_label': 'Review Course',
                'action_url': f"/courses/trainer/course/{course.id}/edit/",
            })

        passed_checks = max(0, total_checks - min(total_checks, len([f for f in findings if f['severity'] in ('HIGH', 'WARNING')])))
        quality_score = round((passed_checks / total_checks) * 100)
        return {
            'course': course,
            'findings': findings,
            'issues_count': len(findings),
            'quality_score': quality_score,
            'has_order_issue': order_issues > 0,
        }

    @staticmethod
    def normalize_lesson_order(course, actor=None):
        """Explicit instructor-approved fix renumbering lesson orders cleanly without modifying content."""
        updated = 0
        for mod in course.modules.prefetch_related('lessons').all():
            for idx, les in enumerate(mod.lessons.order_by('order', 'id'), 1):
                if les.order != idx:
                    les.order = idx
                    les.save(update_fields=['order'])
                    updated += 1
        if actor:
            InstructorAccessService.log_activity(course, actor, 'Normalized Lesson Order', f'Updated {updated} lesson order values.')
        return updated
