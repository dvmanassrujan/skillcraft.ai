from datetime import date, datetime, time, timedelta
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponseBadRequest
from django.utils import timezone
from django.utils.text import slugify
from accounts.permissions import admin_required
from .models import (
    CourseProgress,
    LessonProgress,
    StudyGoal,
    StudySchedulePreference,
    GamificationConfig,
    AchievementBadge,
    PointTransaction,
    StudentBadge,
    CourseCompetency,
    StudentCompetencyRecord,
)
from .gamification import GamificationService
from .competencies import CompetencyService
from courses.models import Course, Lesson, Module
from courses.services import InstructorAccessService
from enrollments.models import Enrollment
from assessments.models import Assignment, PracticalProject, Quiz
from live_classes.models import LiveClass


@login_required
def course_progress_detail_view(request, slug):
    course = get_object_or_404(Course, slug=slug)
    progress, _ = CourseProgress.objects.get_or_create(user=request.user, course=course)
    progress.recalculate()

    modules = course.modules.prefetch_related('lessons').all()
    lesson_progresses = {
        lp.lesson_id: lp
        for lp in LessonProgress.objects.filter(user=request.user, lesson__module__course=course)
    }

    context = {
        'course': course,
        'progress': progress,
        'modules': modules,
        'lesson_progresses': lesson_progresses,
    }
    return render(request, 'progress/course_progress.html', context)


@login_required
def learning_planner_view(request):
    """
    Personalized Learning Planner combining custom study goals, weekly target settings,
    enrolled course pacing, upcoming assignment/project deadlines, and live class schedule.
    """
    pref = StudySchedulePreference.get_for_user(request.user)
    enrolled_course_ids = list(
        Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
    )
    enrolled_courses = Course.objects.filter(id__in=enrolled_course_ids)

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'add_goal':
            title = request.POST.get('title', '').strip()
            target_raw = request.POST.get('target_date', '').strip()
            course_id = request.POST.get('course_id', '').strip()
            priority = request.POST.get('priority', StudyGoal.Priority.MEDIUM)
            est_mins = int(request.POST.get('estimated_minutes', '45') or '45')
            notes = request.POST.get('notes', '').strip()
            if not title or not target_raw:
                messages.error(request, "Study goal title and target date are required.")
            else:
                course_obj = enrolled_courses.filter(id=course_id).first() if course_id else None
                StudyGoal.objects.create(
                    user=request.user,
                    course=course_obj,
                    title=title[:200],
                    notes=notes,
                    target_date=date.fromisoformat(target_raw),
                    estimated_minutes=max(10, est_mins),
                    priority=priority,
                )
                messages.success(request, f"Added study goal '{title}'.")

        elif action == 'toggle_goal':
            goal = get_object_or_404(StudyGoal, id=request.POST.get('goal_id'), user=request.user)
            if goal.status == StudyGoal.Status.COMPLETED:
                goal.status = StudyGoal.Status.IN_PROGRESS
                goal.completed_at = None
            else:
                goal.status = StudyGoal.Status.COMPLETED
                goal.completed_at = timezone.now()
            goal.save()
            messages.success(request, f"Updated '{goal.title}' to {goal.get_status_display()}.")

        elif action == 'delete_goal':
            goal = get_object_or_404(StudyGoal, id=request.POST.get('goal_id'), user=request.user)
            title = goal.title
            goal.delete()
            messages.success(request, f"Removed study goal '{title}'.")

        elif action == 'update_schedule':
            pref.weekly_hours_target = max(1, int(request.POST.get('weekly_hours_target', pref.weekly_hours_target)))
            pref.preferred_days = request.POST.get('preferred_days', pref.preferred_days).strip()[:120]
            pref.daily_study_slot = request.POST.get('daily_study_slot', pref.daily_study_slot).strip()[:60]
            pref.reminder_enabled = request.POST.get('reminder_enabled') == 'on'
            pref.save()
            messages.success(request, "Saved weekly study schedule preferences.")

        return redirect('progress:planner')

    goals = StudyGoal.objects.filter(user=request.user).select_related('course')
    now = timezone.now()
    horizon = now + timedelta(days=14)

    upcoming_assignments = Assignment.objects.filter(
        course_id__in=enrolled_course_ids, due_date__gte=now
    ).select_related('course').order_by('due_date')[:10]

    upcoming_projects = PracticalProject.objects.filter(
        course_id__in=enrolled_course_ids, due_date__gte=now
    ).select_related('course').order_by('due_date')[:10]

    upcoming_classes = LiveClass.objects.filter(
        course_id__in=enrolled_course_ids,
        scheduled_start_time__gte=now,
        scheduled_start_time__lte=horizon,
    ).exclude(status=LiveClass.Status.CANCELLED).select_related('course').order_by('scheduled_start_time')[:10]

    upcoming_quizzes = Quiz.objects.filter(
        course_id__in=enrolled_course_ids
    ).select_related('course').order_by('release_at', 'id')[:10]

    tz = timezone.get_current_timezone()
    calendar_events = []
    for cls in upcoming_classes:
        calendar_events.append({
            'kind': 'Live Class',
            'badge_class': 'bg-danger',
            'title': cls.title,
            'course_title': cls.course.title,
            'event_dt': cls.scheduled_start_time,
            'url': '/live-classes/',
        })
    for a in upcoming_assignments:
        calendar_events.append({
            'kind': 'Assignment',
            'badge_class': 'bg-warning text-dark',
            'title': a.title,
            'course_title': a.course.title,
            'event_dt': a.due_date,
            'url': f'/assessments/assignments/{a.id}/',
        })
    for p in upcoming_projects:
        calendar_events.append({
            'kind': 'Project',
            'badge_class': 'bg-info text-dark',
            'title': p.title,
            'course_title': p.course.title,
            'event_dt': p.due_date,
            'url': f'/assessments/projects/{p.id}/',
        })
    for qz in upcoming_quizzes:
        dt_val = qz.release_at or now
        calendar_events.append({
            'kind': 'Exam / Quiz',
            'badge_class': 'bg-primary',
            'title': f"{qz.title} ({qz.time_limit_minutes} mins)",
            'course_title': qz.course.title,
            'event_dt': dt_val,
            'url': f'/assessments/quizzes/{qz.id}/',
        })
    for g in goals.exclude(status=StudyGoal.Status.COMPLETED):
        goal_dt = timezone.make_aware(datetime.combine(g.target_date, time(18, 0)), tz)
        if goal_dt >= now - timedelta(days=1):
            calendar_events.append({
                'kind': 'Study Goal',
                'badge_class': 'bg-success',
                'title': g.title,
                'course_title': g.course.title if g.course else 'Personal Goal',
                'event_dt': goal_dt,
                'url': '/progress/planner/',
            })
    calendar_events.sort(key=lambda item: item['event_dt'])

    # Next recommended uncompleted lesson per enrolled course
    course_pacing = []
    completed_lesson_ids = set(
        LessonProgress.objects.filter(user=request.user, is_completed=True).values_list('lesson_id', flat=True)
    )
    for course in enrolled_courses:
        cp, _ = CourseProgress.objects.get_or_create(user=request.user, course=course)
        next_lesson = None
        for mod in course.modules.prefetch_related('lessons').all():
            for les in mod.lessons.filter(is_published=True):
                if les.id not in completed_lesson_ids:
                    next_lesson = les
                    break
            if next_lesson:
                break
        course_pacing.append({
            'course': course,
            'progress': cp,
            'next_lesson': next_lesson,
        })

    return render(request, 'progress/planner.html', {
        'pref': pref,
        'goals': goals,
        'completed_goals_count': goals.filter(status=StudyGoal.Status.COMPLETED).count(),
        'open_goals_count': goals.exclude(status=StudyGoal.Status.COMPLETED).count(),
        'enrolled_courses': enrolled_courses,
        'course_pacing': course_pacing,
        'upcoming_assignments': upcoming_assignments,
        'upcoming_projects': upcoming_projects,
        'upcoming_classes': upcoming_classes,
        'upcoming_quizzes': upcoming_quizzes,
        'calendar_events': calendar_events[:20],
        'priorities': StudyGoal.Priority.choices,
    })


@login_required
def gamification_leaderboard_view(request):
    """Displays student learning points, achievement badges, and platform leaderboard."""
    GamificationService.ensure_default_badges()
    GamificationService.check_and_award_badges(request.user)
    total_points = GamificationService.get_student_total_points(request.user)
    earned_badges = StudentBadge.objects.filter(student=request.user).select_related('badge')
    all_badges = AchievementBadge.objects.filter(is_active=True)
    transactions = PointTransaction.objects.filter(student=request.user)[:15]
    leaderboard = GamificationService.get_leaderboard(limit=20)
    my_rank = next((row['rank'] for row in leaderboard if row['student'].id == request.user.id), None)

    return render(request, 'progress/leaderboard.html', {
        'total_points': total_points,
        'my_rank': my_rank,
        'earned_badges': earned_badges,
        'earned_ids': {sb.badge_id for sb in earned_badges},
        'all_badges': all_badges,
        'transactions': transactions,
        'leaderboard': leaderboard,
    })


@admin_required
def manage_gamification_view(request):
    """Administrator interface to configure point rewards and achievement badges."""
    cfg = GamificationConfig.get_active()
    GamificationService.ensure_default_badges()

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'update_config':
            cfg.lesson_completed_points = int(request.POST.get('lesson_completed_points', cfg.lesson_completed_points))
            cfg.assignment_submitted_points = int(request.POST.get('assignment_submitted_points', cfg.assignment_submitted_points))
            cfg.quiz_passed_points = int(request.POST.get('quiz_passed_points', cfg.quiz_passed_points))
            cfg.project_approved_points = int(request.POST.get('project_approved_points', cfg.project_approved_points))
            cfg.mock_interview_cleared_points = int(request.POST.get('mock_interview_cleared_points', cfg.mock_interview_cleared_points))
            cfg.course_completed_points = int(request.POST.get('course_completed_points', cfg.course_completed_points))
            cfg.referral_bonus_points = int(request.POST.get('referral_bonus_points', cfg.referral_bonus_points))
            cfg.save()
            messages.success(request, "Updated gamification point reward configuration!")
        elif action == 'create_badge':
            name = request.POST.get('name', '').strip()
            desc = request.POST.get('description', '').strip()
            cat = request.POST.get('category', AchievementBadge.Category.LEARNING)
            bonus = int(request.POST.get('points_bonus', '50') or '50')
            if name and desc:
                AchievementBadge.objects.get_or_create(
                    slug=slugify(name)[:75],
                    defaults={'name': name[:120], 'description': desc, 'category': cat, 'points_bonus': max(0, bonus)},
                )
                messages.success(request, f"Created achievement badge '{name}'.")
        return redirect('progress:manage_gamification')

    return render(request, 'progress/manage_gamification.html', {
        'cfg': cfg,
        'badges': AchievementBadge.objects.all(),
        'categories': AchievementBadge.Category.choices,
    })


@login_required
def competencies_dashboard_view(request):
    """Student My Learning Competencies view & Trainer Competency Mapping / Evaluation Reports."""
    is_staff = request.user.is_trainer or request.user.is_administrator

    if not is_staff:
        enrollments = Enrollment.objects.filter(user=request.user, is_active=True).select_related('course')
        course_reports = []
        for enr in enrollments:
            recs = CompetencyService.recalculate_for_student_course(request.user, enr.course)
            if recs:
                course_reports.append({'course': enr.course, 'records': recs})
        return render(request, 'progress/competencies.html', {
            'is_staff': False,
            'course_reports': course_reports,
        })

    courses = list(InstructorAccessService.accessible_courses_queryset(request.user).order_by('title'))
    selected_course = None
    course_id = request.GET.get('course') or request.POST.get('course_id')
    if course_id and str(course_id).isdigit():
        selected_course = next((c for c in courses if c.id == int(course_id)), None)
    if selected_course is None and courses:
        selected_course = courses[0]

    if request.method == 'POST' and selected_course:
        action = request.POST.get('action', '')
        if action == 'create_competency':
            title = request.POST.get('title', '').strip()
            outcome = request.POST.get('outcome_statement', '').strip()
            min_score = int(request.POST.get('minimum_pass_score', '60') or '60')
            mod_id = request.POST.get('module_id') or None
            if title:
                comp = CourseCompetency.objects.create(
                    course=selected_course,
                    module=Module.objects.filter(id=mod_id, course=selected_course).first() if mod_id else None,
                    title=title[:180],
                    outcome_statement=outcome,
                    minimum_pass_score=max(0, min(100, min_score)),
                    order=selected_course.competencies.count() + 1,
                )
                comp.assignments.set(Assignment.objects.filter(id__in=request.POST.getlist('assignments'), course=selected_course))
                comp.quizzes.set(Quiz.objects.filter(id__in=request.POST.getlist('quizzes'), course=selected_course))
                comp.projects.set(PracticalProject.objects.filter(id__in=request.POST.getlist('projects'), course=selected_course))
                messages.success(request, f"Created competency '{comp.title}' for {selected_course.title}.")
        elif action == 'verify_record':
            rec = get_object_or_404(StudentCompetencyRecord, id=request.POST.get('record_id'), competency__course=selected_course)
            rec.trainer_verified = True
            rec.verified_by = request.user
            rec.trainer_notes = request.POST.get('trainer_notes', '').strip()
            rec.proficiency_status = StudentCompetencyRecord.ProficiencyStatus.DEMONSTRATED
            rec.save(update_fields=['trainer_verified', 'verified_by', 'trainer_notes', 'proficiency_status', 'updated_at'])
            messages.success(request, f"Verified competency mastery for {rec.student.email}.")
        elif action == 'delete_competency':
            comp = CourseCompetency.objects.filter(id=request.POST.get('competency_id'), course=selected_course).first()
            if comp and InstructorAccessService.has_course_permission(request.user, selected_course, permission='edit_content'):
                title = comp.title
                comp.delete()
                messages.success(request, f"Deleted competency '{title}'.")
            else:
                messages.error(request, "You are not authorized to delete this competency.")
        return redirect(f"/progress/competencies/?course={selected_course.id}")

    report = CompetencyService.get_course_competency_report(selected_course) if selected_course else None
    return render(request, 'progress/competencies.html', {
        'is_staff': True,
        'courses': courses,
        'selected_course': selected_course,
        'report': report,
        'modules': selected_course.modules.all() if selected_course else [],
        'assignments': selected_course.assignments.all() if selected_course else [],
        'quizzes': selected_course.quizzes.all() if selected_course else [],
        'projects': selected_course.practical_projects.all() if selected_course else [],
    })
