import re
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Prefetch
from django.utils import timezone
from decimal import Decimal

from .models import (
    Course,
    ContentStatus,
    CourseCategory,
    Module,
    Lesson,
    ComboPackage,
    CourseReview,
    ForumThread,
    ForumReply,
    ForumReport,
    CourseReviewReport,
    CourseReviewModerationLog,
    CourseInstructor,
    InstructorActivityLog,
)
from .forms import CourseForm, ModuleForm, LessonForm, ComboPackageForm, CourseReviewForm
from .services import DripContentService, InstructorAccessService, CourseQualityAuditService
from enrollments.models import Enrollment, WaitlistEntry
from enrollments.services import PrerequisiteDiagnosticService, CapacityWaitlistService
from interviews.models import JobOpportunity
from accounts.models import CustomUser
from accounts.permissions import trainer_required, admin_required
from core.notifications import NotificationService
from core.models import Notification

LEGACY_CATEGORY_SLUGS = {
    'career-development-and-professional-training',
    'artificial-intelligence-and-machine-learning',
    'programming-and-database-technologies',
}


def course_list_view(request):
    query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    difficulty = request.GET.get('difficulty', '').strip()
    skill = request.GET.get('skill', '').strip()
    learning_format = request.GET.get('format', '').strip()
    max_duration = request.GET.get('max_duration', '').strip()
    max_price = request.GET.get('max_price', '').strip()

    courses = Course.objects.filter(
        is_published=True,
        content_status=ContentStatus.PUBLISHED,
    ).select_related('category', 'trainer').prefetch_related('modules__lessons', 'reviews')

    if query:
        courses = courses.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query) |
            Q(tagline__icontains=query)
        )

    if category_slug:
        if category_slug in LEGACY_CATEGORY_SLUGS:
            courses = courses.none()
        else:
            courses = courses.filter(category__slug=category_slug)

    if difficulty:
        courses = courses.filter(difficulty=difficulty)

    if learning_format:
        courses = courses.filter(learning_format=learning_format)

    if max_duration.isdigit():
        courses = courses.filter(duration_hours__lte=int(max_duration))

    if max_price:
        try:
            courses = courses.filter(price__lte=Decimal(max_price))
        except Exception:
            pass

    course_list = list(courses)
    if skill:
        skill_lower = skill.lower()
        course_list = [
            c for c in course_list
            if skill_lower in ' '.join(c.skills_covered or []).lower()
            or skill_lower in c.title.lower()
            or skill_lower in c.description.lower()
        ]

    # Build verified skills dropdown from published courses
    available_skills = sorted({
        str(s).strip()
        for c in Course.objects.filter(
            is_published=True,
            content_status=ContentStatus.PUBLISHED,
        ).only('skills_covered')
        for s in (c.skills_covered or [])
        if str(s).strip()
    })

    categories = CourseCategory.objects.exclude(slug__in=LEGACY_CATEGORY_SLUGS)
    combo = ComboPackage.objects.filter(is_active=True).prefetch_related('courses').first()

    from core.models import SiteConfiguration
    from core.seo import (
        build_breadcrumb_schema,
        build_organization_schema,
        get_canonical_url,
        serialize_jsonld,
    )
    site_config = SiteConfiguration.get_solo()
    is_filtered = bool(query or category_slug or difficulty or learning_format or skill or max_duration or max_price)
    breadcrumbs = [('Home', '/'), ('Courses', '/courses/')]

    context = {
        'courses': course_list,
        'categories': categories,
        'available_skills': available_skills,
        'difficulty_choices': Course.Difficulty.choices,
        'format_choices': Course._meta.get_field('learning_format').choices,
        'selected_category': category_slug,
        'selected_difficulty': difficulty,
        'selected_skill': skill,
        'selected_format': learning_format,
        'max_duration': max_duration,
        'max_price': max_price,
        'search_query': query,
        'combo': combo,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/courses/'),
        'seo_meta_robots': 'noindex, follow' if is_filtered else 'index, follow',
        'seo_meta_description': (
            "Explore 13 online technical courses at SkillCraftAIHub led by C. Vishnu Nandan: Python, MySQL, "
            "AI, Machine Learning, Deep Learning, Prompt Engineering, Generative AI, LLMs, Agentic AI & Career Prep."
        ),
        'seo_jsonld': serialize_jsonld([
            build_organization_schema(request, site_config),
            build_breadcrumb_schema(request, breadcrumbs),
        ]),
    }
    return render(request, 'courses/course_list.html', context)


def course_compare_view(request):
    raw_ids = request.GET.getlist('courses')
    if not raw_ids and request.GET.get('ids'):
        raw_ids = [x.strip() for x in request.GET.get('ids', '').split(',') if x.strip()]
    selected_ids = []
    for rid in raw_ids:
        if str(rid).isdigit() and int(rid) not in selected_ids:
            selected_ids.append(int(rid))
    selected_ids = selected_ids[:4]

    all_courses = Course.objects.filter(
        is_published=True,
        content_status=ContentStatus.PUBLISHED,
    ).select_related('category', 'trainer').order_by('title')
    if selected_ids:
        compared_qs = (
            Course.objects.filter(
                id__in=selected_ids,
                is_published=True,
                content_status=ContentStatus.PUBLISHED,
            )
            .select_related('category', 'trainer')
            .prefetch_related('modules__lessons', 'prerequisite_courses', 'practical_projects', 'assignments', 'quizzes', 'reviews')
        )
        by_id = {c.id: c for c in compared_qs}
        compared_courses = [by_id[cid] for cid in selected_ids if cid in by_id]
    else:
        compared_courses = list(
            all_courses.prefetch_related('modules__lessons', 'prerequisite_courses', 'practical_projects', 'assignments', 'quizzes', 'reviews')[:3]
        )

    comparison_items = []
    for c in compared_courses:
        mods = list(c.modules.all())
        lessons_cnt = sum(sum(1 for l in m.lessons.all() if l.is_published) for m in mods)
        comparison_items.append({
            'course': c,
            'modules_count': len(mods),
            'lessons_count': lessons_cnt,
            'projects_count': c.practical_projects.count(),
            'assignments_count': c.assignments.count(),
            'quizzes_count': c.quizzes.filter(is_diagnostic=False).count(),
            'prereq_courses': list(c.prerequisite_courses.all()),
            'seat_status': CapacityWaitlistService.get_seat_status(c),
        })

    return render(request, 'courses/course_compare.html', {
        'comparison_items': comparison_items,
        'all_courses': all_courses,
        'selected_ids': [item['course'].id for item in comparison_items],
    })


def course_detail_view(request, slug):
    course = get_object_or_404(
        Course.objects.filter(
            is_published=True,
            content_status=ContentStatus.PUBLISHED,
        ).select_related('category', 'trainer').prefetch_related('prerequisite_courses'),
        slug=slug,
    )
    public_lessons = Lesson.objects.filter(
        is_published=True,
        content_status=ContentStatus.PUBLISHED,
    ).select_related('module').prefetch_related('video_asset', 'prerequisite_lesson')
    modules = list(
        course.modules.filter(
            is_published=True,
            content_status=ContentStatus.PUBLISHED,
        ).prefetch_related(
            Prefetch('lessons', queryset=public_lessons),
            'lessons__video_asset',
            'lessons__prerequisite_lesson',
        ).order_by('order', 'id')
    )
    learning_levels = list(
        course.learning_levels.filter(
            content_status=ContentStatus.PUBLISHED,
        ).order_by('order', 'id')
    )
    reviews = course.reviews.filter(is_approved=True).select_related('user').all()
    reviews_count = reviews.count()
    rating_breakdown = []
    for star in (5, 4, 3, 2, 1):
        cnt = sum(1 for r in reviews if r.rating == star)
        pct = round((cnt / reviews_count) * 100) if reviews_count else 0
        rating_breakdown.append({'star': star, 'count': cnt, 'pct': pct})
    practical_projects = course.practical_projects.prefetch_related('milestones').all()
    job_opportunities = JobOpportunity.objects.filter(is_active=True).order_by('-created_at')[:3]
    total_lessons_count = sum(sum(1 for l in m.lessons.all() if l.is_published) for m in modules)

    enrollment = None
    is_enrolled = False
    user_waitlist_entry = None
    if request.user.is_authenticated:
        enrollment = Enrollment.objects.filter(user=request.user, course=course, is_active=True).first()
        is_enrolled = enrollment is not None
        user_waitlist_entry = WaitlistEntry.objects.filter(
            user=request.user,
            course=course,
            status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
        ).first()

    prereq_eval = PrerequisiteDiagnosticService.evaluate_user_for_course(request.user, course)
    seat_status = CapacityWaitlistService.get_seat_status(course)
    if user_waitlist_entry:
        user_waitlist_entry.refresh_from_db()

    for mod in modules:
        mod_ok, mod_unlock_at, mod_reason = DripContentService.is_module_unlocked(request.user, mod, enrollment=enrollment)
        mod.drip_unlocked = mod_ok
        mod.drip_unlock_at = mod_unlock_at
        mod.drip_reason = mod_reason
        for les in mod.lessons.all():
            l_ok, l_unlock_at, l_reason = DripContentService.is_lesson_unlocked(request.user, les, enrollment=enrollment)
            les.drip_unlocked = l_ok
            les.drip_unlock_at = l_unlock_at
            les.drip_reason = l_reason

    review_form = CourseReviewForm() if is_enrolled else None
    instructors = course.course_instructors.select_related('instructor').all()
    competencies = course.competencies.all()
    interactive_packages = course.interactive_packages.filter(is_published=True).order_by('created_at')
    from whatsapp_integration.click_to_chat import ClickToChatConfigurationError, generate_course_enquiry_link
    try:
        whatsapp_course_link = generate_course_enquiry_link(course.title)
    except ClickToChatConfigurationError:
        whatsapp_course_link = ''

    from core.models import SiteConfiguration
    from core.seo import (
        build_breadcrumb_schema,
        build_course_schema,
        build_organization_schema,
        get_canonical_url,
        serialize_jsonld,
    )
    site_config = SiteConfiguration.get_solo()
    breadcrumbs = [
        ('Home', '/'),
        ('Courses', '/courses/'),
        (course.title, f'/courses/{course.slug}/'),
    ]
    course_desc = (course.tagline or course.description or '').strip()
    seo_desc = f"{course.title} online course at SkillCraftAIHub with C. Vishnu Nandan. {course_desc}"[:160]

    context = {
        'course': course,
        'modules': modules,
        'learning_levels': learning_levels,
        'reviews': reviews,
        'reviews_count': reviews_count,
        'rating_breakdown': rating_breakdown,
        'practical_projects': practical_projects,
        'job_opportunities': job_opportunities,
        'total_lessons_count': total_lessons_count,
        'is_enrolled': is_enrolled,
        'prereq_eval': prereq_eval,
        'seat_status': seat_status,
        'user_waitlist_entry': user_waitlist_entry,
        'review_form': review_form,
        'instructors': instructors,
        'competencies': competencies,
        'interactive_packages': interactive_packages,
        'whatsapp_course_link': whatsapp_course_link,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, f'/courses/{course.slug}/'),
        'seo_meta_description': seo_desc,
        'seo_jsonld': serialize_jsonld([
            build_course_schema(request, course, reviews_count=reviews_count),
            build_organization_schema(request, site_config),
            build_breadcrumb_schema(request, breadcrumbs),
        ]),
    }
    return render(request, 'courses/course_detail.html', context)


def combo_detail_view(request, slug=None):
    if slug:
        combo = get_object_or_404(ComboPackage, slug=slug)
    else:
        combo = ComboPackage.objects.filter(is_active=True).first()
        if combo is None:
            messages.info(request, "No active combo package is published yet. Explore individual courses below.")
            return redirect('courses:list')

    courses = combo.courses.filter(
        is_published=True,
        content_status=ContentStatus.PUBLISHED,
    ).select_related('category', 'trainer')

    is_fully_enrolled = False
    if request.user.is_authenticated:
        enrolled_course_ids = set(Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True))
        combo_course_ids = set(courses.values_list('id', flat=True))
        if combo_course_ids and combo_course_ids.issubset(enrolled_course_ids):
            is_fully_enrolled = True

    from core.seo import build_breadcrumb_schema, get_canonical_url, serialize_jsonld
    breadcrumbs = [('Home', '/'), ('Courses', '/courses/'), (combo.title, '/courses/combo/')]
    context = {
        'combo': combo,
        'courses': courses,
        'is_fully_enrolled': is_fully_enrolled,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, request.path),
        'seo_meta_description': (
            f"{combo.title} at SkillCraftAIHub: comprehensive online Python, AI, ML, GenAI, LLMs, Agentic AI "
            "& career preparation bundle mentored by C. Vishnu Nandan."
        )[:160],
        'seo_jsonld': serialize_jsonld([build_breadcrumb_schema(request, breadcrumbs)]),
    }
    return render(request, 'courses/combo_detail.html', context)


@login_required
def add_course_review_view(request, slug):
    course = get_object_or_404(Course, slug=slug)
    if not Enrollment.objects.filter(user=request.user, course=course, is_active=True).exists():
        messages.error(request, "Only enrolled students can review this course.")
        return redirect('courses:detail', slug=slug)

    min_pct = course.min_completion_for_review or 0
    if min_pct > 0:
        from progress.models import CourseProgress
        cp = CourseProgress.objects.filter(user=request.user, course=course).first()
        current_pct = float(cp.completion_percentage) if cp else 0.0
        if current_pct < min_pct:
            messages.warning(
                request,
                f"Complete at least {min_pct}% of '{course.title}' before submitting a verified review (currently {round(current_pct, 1)}%).",
            )
            return redirect('courses:detail', slug=slug)

    if request.method == 'POST':
        form = CourseReviewForm(request.POST)
        if form.is_valid():
            review, created = CourseReview.objects.update_or_create(
                course=course,
                user=request.user,
                defaults={
                    'rating': form.cleaned_data['rating'],
                    'issue_category': form.cleaned_data.get('issue_category', ''),
                    'comment': form.cleaned_data['comment'],
                    'is_verified_enrollment': True,
                    'is_approved': True,
                }
            )
            from core.audit import AuditService
            AuditService.log(
                'REVIEW_SUBMITTED',
                actor=request.user,
                request=request,
                target_type='CourseReview',
                target_id=str(review.id),
                metadata={'course_id': course.id, 'rating': review.rating},
            )
            messages.success(request, "Thank you for your verified rating and review!")
        else:
            messages.error(request, "Error saving your review.")

    return redirect('courses:detail', slug=slug)


@login_required
def report_course_review_view(request, review_id):
    review = get_object_or_404(CourseReview.objects.select_related('course'), id=review_id)
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()[:255] or 'Inappropriate or inaccurate review'
        rep, created = CourseReviewReport.objects.get_or_create(
            review=review,
            reporter=request.user,
            defaults={'reason': reason},
        )
        if created:
            review.is_flagged = True
            review.save(update_fields=['is_flagged'])
            from core.audit import AuditService
            AuditService.log(
                'REVIEW_REPORTED',
                actor=request.user,
                request=request,
                target_type='CourseReview',
                target_id=str(review.id),
                metadata={'reason': reason},
            )
            messages.info(request, "Review reported to platform moderators.")
        else:
            messages.info(request, "You have already reported this review.")
    return redirect('courses:detail', slug=review.course.slug)


@trainer_required
def moderate_reviews_view(request):
    """Moderation queue, verified review control, and recurring course quality feedback analytics."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        review_id = request.POST.get('review_id')
        notes = request.POST.get('notes', '').strip()
        if action in ('approve', 'hide') and review_id:
            review = get_object_or_404(CourseReview, id=review_id)
            review.is_approved = (action == 'approve')
            if action == 'approve':
                review.is_flagged = False
            if notes:
                review.moderation_notes = notes
            review.save(update_fields=['is_approved', 'is_flagged', 'moderation_notes', 'updated_at'])
            CourseReviewModerationLog.objects.create(
                review=review,
                moderator=request.user,
                action='APPROVED' if action == 'approve' else 'HIDDEN',
                notes=notes,
            )
            from core.audit import AuditService
            AuditService.log(
                'REVIEW_MODERATED',
                actor=request.user,
                request=request,
                target_type='CourseReview',
                target_id=str(review.id),
                metadata={'action': 'APPROVED' if action == 'approve' else 'HIDDEN', 'course_id': review.course_id},
            )
            messages.success(request, f"Review #{review.id} marked {'Approved' if review.is_approved else 'Hidden'}.")
        elif action == 'resolve_report':
            rep = get_object_or_404(CourseReviewReport, id=request.POST.get('report_id'))
            rep.status = request.POST.get('status', CourseReviewReport.Status.RESOLVED)
            rep.resolved_by = request.user
            rep.resolution_notes = notes[:255]
            rep.save(update_fields=['status', 'resolved_by', 'resolution_notes'])
            messages.success(request, "Updated review report status.")
        return redirect('courses:moderate_reviews')

    from django.db.models import Count
    accessible = InstructorAccessService.accessible_courses_queryset(request.user)
    reviews = CourseReview.objects.filter(course__in=accessible).select_related('course', 'user').order_by('-is_flagged', '-created_at')[:50]
    reports = CourseReviewReport.objects.filter(review__course__in=accessible).select_related('review', 'review__course', 'reporter')[:40]
    issue_breakdown = (
        CourseReview.objects.filter(course__in=accessible)
        .exclude(issue_category='')
        .values('issue_category')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    mod_logs = CourseReviewModerationLog.objects.filter(review__course__in=accessible).select_related('review', 'moderator')[:25]
    return render(request, 'courses/review_moderation.html', {
        'reviews': reviews,
        'reports': reports,
        'issue_breakdown': issue_breakdown,
        'mod_logs': mod_logs,
    })


# --- Trainer & Admin Management Views ---

@trainer_required
def trainer_courses_view(request):
    courses = InstructorAccessService.accessible_courses_queryset(request.user).select_related('category', 'trainer')
    return render(request, 'courses/trainer_courses.html', {'courses': courses})


@admin_required
def create_course_view(request):
    if request.method == 'POST':
        form = CourseForm(request.POST, request.FILES)
        if form.is_valid():
            course = form.save(commit=False)
            course.trainer = request.user
            course.save()
            form.save_m2m()
            messages.success(request, f"Course '{course.title}' created successfully!")
            return redirect('courses:manage_modules', course_id=course.id)
    else:
        form = CourseForm()
    return render(request, 'courses/course_form.html', {'form': form, 'title': 'Create New Course'})


@trainer_required
def edit_course_view(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content'):
        messages.error(request, "You are not authorized to edit this course.")
        return redirect('courses:trainer_courses')

    if request.method == 'POST':
        form = CourseForm(request.POST, request.FILES, instance=course)
        if form.is_valid():
            form.save()
            InstructorAccessService.log_activity(course, request.user, 'Updated Course Settings', course.title)
            messages.success(request, f"Course '{course.title}' updated successfully!")
            return redirect('courses:trainer_courses')
    else:
        form = CourseForm(instance=course)
    return render(request, 'courses/course_form.html', {'form': form, 'course': course, 'title': f'Edit Course: {course.title}'})


@trainer_required
def manage_modules_view(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content'):
        messages.error(request, "You are not authorized to manage modules for this course.")
        return redirect('courses:trainer_courses')

    modules = course.modules.prefetch_related('lessons').all()

    if request.method == 'POST':
        form = ModuleForm(request.POST)
        if form.is_valid():
            module = form.save(commit=False)
            module.course = course
            module.save()
            messages.success(request, f"Module '{module.title}' added successfully!")
            return redirect('courses:manage_modules', course_id=course.id)
    else:
        form = ModuleForm(initial={'order': modules.count() + 1})

    return render(request, 'courses/manage_modules.html', {'course': course, 'modules': modules, 'form': form})


@trainer_required
def manage_course_overrides_view(request, course_id):
    """Manage student drip content release overrides for a course."""
    if request.user.is_administrator:
        course = get_object_or_404(Course, id=course_id)
    else:
        course = get_object_or_404(Course, id=course_id, trainer=request.user)

    from .models import ContentReleaseOverride
    enrolled_students = CustomUser.objects.filter(
        enrollments__course=course, enrollments__is_active=True
    ).distinct().order_by('email')
    modules = course.modules.prefetch_related('lessons').all()
    lessons = Lesson.objects.filter(module__course=course).select_related('module')

    if request.method == 'POST':
        if request.POST.get('action') == 'delete_override':
            ov = ContentReleaseOverride.objects.filter(id=request.POST.get('override_id'), course=course).first()
            if ov:
                ov.delete()
                messages.info(request, "Drip release override removed.")
            return redirect('courses:manage_overrides', course_id=course.id)
        student_id = request.POST.get('student_id')
        module_id = request.POST.get('module_id') or None
        lesson_id = request.POST.get('lesson_id') or None
        reason = request.POST.get('reason', '').strip()
        student = get_object_or_404(CustomUser, id=student_id)
        mod = Module.objects.filter(id=module_id, course=course).first() if module_id else None
        les = Lesson.objects.filter(id=lesson_id, module__course=course).first() if lesson_id else None
        DripContentService.grant_override(request.user, student, course, module=mod, lesson=les, reason=reason)
        messages.success(request, f"Drip release override granted to {student.email}.")
        return redirect('courses:manage_overrides', course_id=course.id)

    overrides = ContentReleaseOverride.objects.filter(course=course).select_related('student', 'module', 'lesson', 'unlocked_by')[:40]
    return render(request, 'courses/manage_overrides.html', {
        'course': course,
        'enrolled_students': enrolled_students,
        'modules': modules,
        'lessons': lessons,
        'overrides': overrides,
    })


@trainer_required
def toggle_lesson_publish_view(request, lesson_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    lesson = get_object_or_404(Lesson.objects.select_related('module__course'), id=lesson_id)
    course = lesson.module.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=lesson.module):
        messages.error(request, "You are not authorized to manage lessons for this course.")
        return redirect('courses:trainer_courses')

    lesson.is_published = not lesson.is_published
    lesson.save(update_fields=['is_published'])
    state_label = 'published' if lesson.is_published else 'moved to draft'
    InstructorAccessService.log_activity(course, request.user, f'Lesson {state_label}', lesson.title)
    messages.success(request, f"Lesson '{lesson.title}' {state_label}.")
    return redirect('courses:manage_modules', course_id=course.id)


@trainer_required
def edit_module_view(request, module_id):
    mod = get_object_or_404(Module.objects.select_related('course'), id=module_id)
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=mod):
        messages.error(request, "You are not authorized to edit modules for this course.")
        return redirect('courses:trainer_courses')

    if request.method == 'POST':
        form = ModuleForm(request.POST, instance=mod)
        if form.is_valid():
            form.save()
            InstructorAccessService.log_activity(course, request.user, 'Updated Module', mod.title)
            messages.success(request, f"Module '{mod.title}' updated.")
            return redirect('courses:manage_modules', course_id=course.id)
    else:
        form = ModuleForm(instance=mod)
    return render(request, 'courses/module_form.html', {
        'form': form,
        'course': course,
        'module': mod,
        'title': f'Edit Module: {mod.title}',
    })


@trainer_required
def create_lesson_view(request, module_id):
    mod = get_object_or_404(Module.objects.select_related('course'), id=module_id)
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=mod):
        messages.error(request, "You are not authorized to add lessons to this course.")
        return redirect('courses:trainer_courses')

    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES, course=course)
        if form.is_valid():
            lesson = form.save(commit=False)
            lesson.module = mod
            lesson.save()
            InstructorAccessService.log_activity(course, request.user, 'Created Lesson', f"{mod.title} -> {lesson.title}")
            messages.success(request, f"Lesson '{lesson.title}' added to Module '{mod.title}'.")
            return redirect('courses:manage_modules', course_id=course.id)
    else:
        next_order = (mod.lessons.order_by('-order').values_list('order', flat=True).first() or 0) + 1
        form = LessonForm(course=course, initial={'order': next_order, 'is_published': True})
    return render(request, 'courses/lesson_form.html', {
        'form': form,
        'course': course,
        'module': mod,
        'title': f'Add Lesson to {mod.title}',
    })


@trainer_required
def edit_lesson_view(request, lesson_id):
    lesson = get_object_or_404(Lesson.objects.select_related('module__course'), id=lesson_id)
    mod = lesson.module
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=mod):
        messages.error(request, "You are not authorized to edit lessons in this course.")
        return redirect('courses:trainer_courses')

    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES, instance=lesson, course=course)
        if form.is_valid():
            form.save()
            InstructorAccessService.log_activity(course, request.user, 'Updated Lesson', lesson.title)
            messages.success(request, f"Lesson '{lesson.title}' updated.")
            return redirect('courses:manage_modules', course_id=course.id)
    else:
        form = LessonForm(instance=lesson, course=course)
    return render(request, 'courses/lesson_form.html', {
        'form': form,
        'course': course,
        'module': mod,
        'lesson': lesson,
        'title': f'Edit Lesson: {lesson.title}',
    })


@trainer_required
def reorder_module_view(request, module_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    mod = get_object_or_404(Module.objects.select_related('course'), id=module_id)
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=mod):
        messages.error(request, "You are not authorized to reorder modules.")
        return redirect('courses:trainer_courses')

    direction = request.POST.get('direction', 'up')
    ordered = list(course.modules.order_by('order', 'id'))
    idx = next((i for i, m in enumerate(ordered) if m.id == mod.id), None)
    if idx is not None:
        swap_idx = idx - 1 if direction == 'up' else idx + 1
        if 0 <= swap_idx < len(ordered):
            ordered[idx], ordered[swap_idx] = ordered[swap_idx], ordered[idx]
            for pos, item in enumerate(ordered, start=1):
                if item.order != pos:
                    item.order = pos
                    item.save(update_fields=['order'])
            InstructorAccessService.log_activity(course, request.user, 'Reordered Module', mod.title)
    return redirect('courses:manage_modules', course_id=course.id)


@trainer_required
def reorder_lesson_view(request, lesson_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    lesson = get_object_or_404(Lesson.objects.select_related('module__course'), id=lesson_id)
    mod = lesson.module
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=mod):
        messages.error(request, "You are not authorized to reorder lessons.")
        return redirect('courses:trainer_courses')

    direction = request.POST.get('direction', 'up')
    ordered = list(mod.lessons.order_by('order', 'id'))
    idx = next((i for i, l in enumerate(ordered) if l.id == lesson.id), None)
    if idx is not None:
        swap_idx = idx - 1 if direction == 'up' else idx + 1
        if 0 <= swap_idx < len(ordered):
            ordered[idx], ordered[swap_idx] = ordered[swap_idx], ordered[idx]
            for pos, item in enumerate(ordered, start=1):
                if item.order != pos:
                    item.order = pos
                    item.save(update_fields=['order'])
            InstructorAccessService.log_activity(course, request.user, 'Reordered Lesson', lesson.title)
    return redirect('courses:manage_modules', course_id=course.id)


@trainer_required
def delete_course_view(request, course_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    course = get_object_or_404(Course, id=course_id)
    if not request.user.is_administrator and course.trainer != request.user:
        messages.error(request, "You are not authorized to delete this course.")
        return redirect('courses:trainer_courses')

    from payments.models import Order
    if Enrollment.objects.filter(course=course).exists() or Order.objects.filter(course=course).exists():
        messages.error(
            request,
            f"Cannot delete '{course.title}' because active/historical enrollments or orders exist. Unpublish it instead.",
        )
        return redirect('courses:trainer_courses')

    title = course.title
    course.delete()
    messages.success(request, f"Draft course '{title}' deleted.")
    return redirect('courses:trainer_courses')


@trainer_required
def delete_module_view(request, module_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    mod = get_object_or_404(Module.objects.select_related('course'), id=module_id)
    course = mod.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content'):
        messages.error(request, "You are not authorized to delete modules for this course.")
        return redirect('courses:trainer_courses')

    title = mod.title
    mod.delete()
    InstructorAccessService.log_activity(course, request.user, 'Deleted Module', title)
    messages.success(request, f"Module '{title}' and its lessons deleted.")
    return redirect('courses:manage_modules', course_id=course.id)


@trainer_required
def delete_lesson_view(request, lesson_id):
    if request.method != 'POST':
        return redirect('courses:trainer_courses')
    lesson = get_object_or_404(Lesson.objects.select_related('module__course'), id=lesson_id)
    course = lesson.module.course
    if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content', module=lesson.module):
        messages.error(request, "You are not authorized to delete lessons for this course.")
        return redirect('courses:trainer_courses')

    title = lesson.title
    lesson.delete()
    messages.success(request, f"Lesson '{title}' deleted.")
    return redirect('courses:manage_modules', course_id=course.id)


@admin_required
def manage_combo_view(request):
    combo = ComboPackage.objects.first()
    if request.method == 'POST':
        if combo:
            form = ComboPackageForm(request.POST, request.FILES, instance=combo)
        else:
            form = ComboPackageForm(request.POST, request.FILES)

        if form.is_valid():
            combo = form.save()
            messages.success(request, "Combo package configuration updated successfully!")
            return redirect('courses:manage_combo')
    else:
        form = ComboPackageForm(instance=combo) if combo else ComboPackageForm()

    return render(request, 'courses/manage_combo.html', {'form': form, 'combo': combo})


SPAM_KEYWORDS = ('buy followers', 'free money', 'casino', 'crypto giveaway', 'click here win')


def _check_forum_spam(user, text: str) -> str:
    lowered = (text or '').lower()
    for term in SPAM_KEYWORDS:
        if term in lowered:
            return f"Blocked potential spam phrase ('{term}')."
    if len(re.findall(r'https?://', lowered)) >= 4:
        return "Too many external links in a single post (maximum 3 allowed)."
    recent_dup = ForumThread.objects.filter(
        author=user,
        body=text,
        created_at__gte=timezone.now() - timedelta(seconds=60),
    ).exists()
    if recent_dup:
        return "Duplicate submission detected within 60 seconds."
    return ""


@login_required
def course_forum_view(request, slug):
    """Course-wise Discussion Forum with announcements, resource links, and spam protection."""
    course = get_object_or_404(Course, slug=slug)
    is_staff_role = request.user.is_administrator or request.user.is_trainer
    if not is_staff_role and not Enrollment.objects.filter(user=request.user, course=course, is_active=True).exists():
        messages.error(request, "Enrollment required to participate in this course discussion forum.")
        return redirect('courses:detail', slug=slug)

    if request.method == 'POST':
        action = request.POST.get('action', 'create_thread')
        if action == 'create_thread':
            title = request.POST.get('title', '').strip()
            body = request.POST.get('body', '').strip()
            resource_url = request.POST.get('resource_url', '').strip()
            attachment = request.FILES.get('attachment')
            is_announcement = is_staff_role and (request.POST.get('is_announcement') == 'on')
            is_pinned = is_staff_role and (request.POST.get('is_pinned') == 'on' or is_announcement)

            spam_err = _check_forum_spam(request.user, f"{title}\n{body}")
            if not title or not body:
                messages.error(request, "Discussion title and body are required.")
            elif spam_err:
                messages.error(request, spam_err)
            else:
                thread = ForumThread.objects.create(
                    course=course,
                    author=request.user,
                    title=title[:200],
                    body=body,
                    resource_url=resource_url,
                    attachment=attachment,
                    is_announcement=is_announcement,
                    is_pinned=is_pinned,
                )
                if is_announcement:
                    NotificationService.broadcast_announcement(
                        title=f"[{course.title}] {thread.title}",
                        message=body[:240],
                        category=Notification.Category.ANNOUNCEMENT,
                        course=course,
                        action_url=f"/courses/{course.slug}/forum/{thread.id}/",
                        sender=request.user,
                    )
                messages.success(request, "Posted discussion thread!")
                return redirect('courses:forum_thread', slug=course.slug, thread_id=thread.id)

    threads = course.forum_threads.filter(is_hidden=False).select_related('author').prefetch_related('replies')
    if is_staff_role:
        threads = course.forum_threads.all().select_related('author').prefetch_related('replies')

    return render(request, 'courses/forum_list.html', {
        'course': course,
        'threads': threads,
        'is_staff_role': is_staff_role,
    })


@login_required
def forum_thread_detail_view(request, slug, thread_id):
    course = get_object_or_404(Course, slug=slug)
    is_staff_role = request.user.is_administrator or request.user.is_trainer
    if not is_staff_role and not Enrollment.objects.filter(user=request.user, course=course, is_active=True).exists():
        messages.error(request, "Enrollment required to view this thread.")
        return redirect('courses:detail', slug=slug)

    thread = get_object_or_404(ForumThread.objects.select_related('author'), id=thread_id, course=course)

    if request.method == 'POST':
        action = request.POST.get('action', 'reply')
        if action == 'reply':
            body = request.POST.get('body', '').strip()
            resource_url = request.POST.get('resource_url', '').strip()
            spam_err = _check_forum_spam(request.user, body)
            if not body:
                messages.error(request, "Reply text cannot be blank.")
            elif spam_err:
                messages.error(request, spam_err)
            else:
                ForumReply.objects.create(
                    thread=thread,
                    author=request.user,
                    body=body,
                    resource_url=resource_url,
                )
                if thread.author != request.user:
                    NotificationService.notify(
                        user=thread.author,
                        category=Notification.Category.COURSE,
                        title=f"New Reply in '{thread.title}'",
                        message=f"{request.user.get_full_name() or request.user.email} replied: {body[:120]}",
                        action_url=f"/courses/{course.slug}/forum/{thread.id}/",
                    )
                messages.success(request, "Reply posted!")

        elif action == 'report':
            reason = request.POST.get('reason', '').strip() or 'Inappropriate or off-topic content'
            reply_id = request.POST.get('reply_id', '').strip()
            reply_obj = ForumReply.objects.filter(id=reply_id, thread=thread).first() if reply_id else None
            ForumReport.objects.create(
                reporter=request.user,
                thread=None if reply_obj else thread,
                reply=reply_obj,
                reason=reason[:255],
            )
            for staff in CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER], is_active=True):
                NotificationService.notify(
                    user=staff,
                    category=Notification.Category.SUPPORT,
                    title=f"Forum Content Reported ({course.title})",
                    message=f"Reported by {request.user.email}: {reason}",
                    action_url="/courses/forum/moderation/",
                )
            messages.info(request, "Thank you. Your report has been sent to course moderators.")

        elif action == 'delete_thread':
            if request.user == thread.author or is_staff_role:
                thread.delete()
                messages.success(request, "Discussion thread deleted.")
                return redirect('courses:forum_list', slug=course.slug)
            messages.error(request, "You are not authorized to delete this thread.")

        elif action == 'delete_reply':
            reply_id = request.POST.get('reply_id', '').strip()
            reply_obj = ForumReply.objects.filter(id=reply_id, thread=thread).first()
            if reply_obj and (request.user == reply_obj.author or is_staff_role):
                reply_obj.delete()
                messages.success(request, "Reply deleted.")
            else:
                messages.error(request, "You are not authorized to delete this reply.")

        return redirect('courses:forum_thread', slug=course.slug, thread_id=thread.id)

    replies = thread.replies.all().select_related('author') if is_staff_role else thread.replies.filter(is_hidden=False).select_related('author')
    return render(request, 'courses/forum_thread.html', {
        'course': course,
        'thread': thread,
        'replies': replies,
        'is_staff_role': is_staff_role,
    })


@trainer_required
def moderate_forum_view(request):
    """Trainer & Admin moderation queue to hide/restore reported threads/replies."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'toggle_thread':
            t = get_object_or_404(ForumThread, id=request.POST.get('thread_id'))
            t.is_hidden = not t.is_hidden
            t.save(update_fields=['is_hidden'])
            messages.success(request, f"Thread '{t.title}' visibility updated.")
        elif action == 'toggle_reply':
            r = get_object_or_404(ForumReply, id=request.POST.get('reply_id'))
            r.is_hidden = not r.is_hidden
            r.save(update_fields=['is_hidden'])
            messages.success(request, "Reply visibility updated.")
        elif action == 'resolve_report':
            rep = get_object_or_404(ForumReport, id=request.POST.get('report_id'))
            rep.is_resolved = True
            rep.save(update_fields=['is_resolved'])
            messages.success(request, "Marked forum report resolved.")
        return redirect('courses:moderate_forum')

    reports = ForumReport.objects.select_related('reporter', 'thread', 'reply', 'thread__course').all()[:40]
    return render(request, 'courses/forum_moderation.html', {'reports': reports})


@trainer_required
def manage_course_instructors_view(request, course_id):
    """Multi-instructor collaboration assignments, workload stats, and activity log."""
    course = get_object_or_404(Course, id=course_id)
    if not InstructorAccessService.has_course_permission(request.user, course, permission='any'):
        messages.error(request, "You are not authorized to view instructors for this course.")
        return redirect('courses:trainer_courses')

    can_assign = request.user.is_administrator or course.trainer_id == request.user.id
    if request.method == 'POST' and can_assign:
        action = request.POST.get('action', '')
        if action == 'assign':
            trainer_id = request.POST.get('instructor_id')
            instructor = get_object_or_404(CustomUser, id=trainer_id, role__in=[CustomUser.Role.TRAINER, CustomUser.Role.ADMIN])
            role = request.POST.get('role', CourseInstructor.InstructorRole.ASSISTANT)
            ci, _ = CourseInstructor.objects.update_or_create(
                course=course,
                instructor=instructor,
                defaults={
                    'role': role,
                    'can_edit_content': bool(request.POST.get('can_edit_content')),
                    'can_grade_assignments': bool(request.POST.get('can_grade_assignments')),
                    'can_manage_live_classes': bool(request.POST.get('can_manage_live_classes')),
                    'can_resolve_doubts': bool(request.POST.get('can_resolve_doubts')),
                    'assigned_by': request.user,
                },
            )
            mod_ids = request.POST.getlist('assigned_modules')
            ci.assigned_modules.set(course.modules.filter(id__in=mod_ids))
            InstructorAccessService.log_activity(course, request.user, 'Assigned Collaborator', f'{instructor.email} ({ci.get_role_display()})')
            messages.success(request, f"Updated collaborator permissions for {instructor.email}.")
        elif action == 'remove':
            ci = get_object_or_404(CourseInstructor, id=request.POST.get('assignment_id'), course=course)
            email = ci.instructor.email
            ci.delete()
            InstructorAccessService.log_activity(course, request.user, 'Removed Collaborator', email)
            messages.info(request, f"Removed {email} from '{course.title}'.")
        return redirect('courses:manage_instructors', course_id=course.id)

    collaborators = list(course.course_instructors.select_related('instructor').prefetch_related('assigned_modules').all())
    from assessments.models import AssignmentSubmission
    from live_classes.models import LiveClass
    workload_rows = []
    for c in collaborators:
        workload_rows.append({
            'collab': c,
            'graded_count': AssignmentSubmission.objects.filter(assignment__course=course, graded_by=c.instructor).count(),
            'live_count': LiveClass.objects.filter(course=course, trainer=c.instructor).count(),
        })
    all_trainers = CustomUser.objects.filter(role__in=[CustomUser.Role.TRAINER, CustomUser.Role.ADMIN]).order_by('email')
    activity_logs = course.instructor_activity_logs.select_related('instructor')[:30]
    return render(request, 'courses/manage_instructors.html', {
        'course': course,
        'workload_rows': workload_rows,
        'all_trainers': all_trainers,
        'modules': course.modules.all(),
        'roles': CourseInstructor.InstructorRole.choices,
        'activity_logs': activity_logs,
        'can_assign': can_assign,
    })


@trainer_required
def course_quality_audit_view(request):
    """Module 13: Non-destructive Automated Course Quality Audit with explicit trainer/admin approval fixes."""
    courses = list(InstructorAccessService.accessible_courses_queryset(request.user).select_related('category', 'trainer'))
    if request.method == 'POST':
        action = request.POST.get('action', '')
        course = get_object_or_404(Course, id=request.POST.get('course_id'))
        if action == 'normalize_order' and InstructorAccessService.has_course_permission(request.user, course, permission='edit_content'):
            updated = CourseQualityAuditService.normalize_lesson_order(course, actor=request.user)
            messages.success(request, f"Normalized ordering for {updated} lesson(s) in '{course.title}'.")
        return redirect('courses:quality_audit')

    audit_reports = [CourseQualityAuditService.audit_course(c) for c in courses]
    return render(request, 'courses/quality_audit.html', {'audit_reports': audit_reports})


@login_required
def resource_library_view(request):
    """
    Centralized Digital Notes & Resource Library (#5): aggregates downloadable PDFs,
    lesson notes, and assignment reference packs for authorized courses + free preview resources.
    """
    from assessments.models import Assignment

    if request.user.is_administrator or request.user.is_trainer:
        authorized_courses = InstructorAccessService.accessible_courses_queryset(request.user).order_by('title')
    else:
        enrolled_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        authorized_courses = Course.objects.filter(id__in=enrolled_ids, is_published=True).order_by('title')

    selected_course_id = request.GET.get('course', '').strip()
    search_q = request.GET.get('q', '').strip()

    lessons_qs = (
        Lesson.objects.filter(is_published=True)
        .exclude(downloadable_material='')
        .filter(Q(module__course__in=authorized_courses) | Q(is_free_preview=True, module__course__is_published=True))
        .select_related('module', 'module__course')
        .distinct()
        .order_by('module__course__title', 'module__order', 'order')
    )
    assignments_qs = (
        Assignment.objects.filter(course__in=authorized_courses)
        .exclude(reference_file='')
        .select_related('course', 'module')
        .order_by('course__title', 'title')
    )

    if selected_course_id.isdigit():
        cid = int(selected_course_id)
        lessons_qs = lessons_qs.filter(module__course_id=cid)
        assignments_qs = assignments_qs.filter(course_id=cid)

    if search_q:
        lessons_qs = lessons_qs.filter(
            Q(title__icontains=search_q)
            | Q(description__icontains=search_q)
            | Q(module__course__title__icontains=search_q)
        )
        assignments_qs = assignments_qs.filter(
            Q(title__icontains=search_q)
            | Q(instructions__icontains=search_q)
            | Q(course__title__icontains=search_q)
        )

    return render(request, 'courses/resource_library.html', {
        'lesson_resources': lessons_qs,
        'assignment_resources': assignments_qs,
        'authorized_courses': authorized_courses,
        'selected_course_id': selected_course_id,
        'search_q': search_q,
    })
