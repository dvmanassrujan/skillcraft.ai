from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.db.models import Sum, Count, Avg
from decimal import Decimal

from .permissions import student_required, trainer_required, admin_required
from courses.models import Course, Module, Lesson, ComboPackage
from enrollments.models import Enrollment
from payments.models import Order, Payment
from videos.models import VideoAsset
from live_classes.models import LiveClass
from progress.models import LessonProgress, CourseProgress
from assessments.models import Assignment, AssignmentSubmission, QuizAttempt
from certificates.models import Certificate
from progress.gamification import GamificationService


@student_required
def student_dashboard_view(request):
    user = request.user
    enrollments = Enrollment.objects.filter(user=user, is_active=True).select_related('course', 'course__trainer')
    enrolled_courses = [e.course for e in enrollments]

    # Calculate or retrieve course progress for each enrolled course
    my_learning = []
    total_progress_sum = Decimal('0.00')

    for course in enrolled_courses:
        progress, _ = CourseProgress.objects.get_or_create(user=user, course=course)
        progress.recalculate()
        total_progress_sum += progress.completion_percentage

        # Find next/last lesson to continue
        last_progress = LessonProgress.objects.filter(
            user=user,
            lesson__module__course=course
        ).order_by('-updated_at').first()

        continue_lesson = None
        if last_progress and not last_progress.is_completed:
            continue_lesson = last_progress.lesson
        else:
            # find first uncompleted lesson
            all_lessons = Lesson.objects.filter(module__course=course, is_published=True).order_by('module__order', 'order')
            completed_lesson_ids = set(LessonProgress.objects.filter(
                user=user,
                lesson__module__course=course,
                is_completed=True
            ).values_list('lesson_id', flat=True))

            for l in all_lessons:
                if l.id not in completed_lesson_ids:
                    continue_lesson = l
                    break
            if not continue_lesson and all_lessons.exists():
                continue_lesson = all_lessons.first()

        my_learning.append({
            'course': course,
            'progress': progress,
            'continue_lesson': continue_lesson,
            'total_modules': course.modules.count(),
            'total_lessons': progress.total_lessons_count,
            'completed_lessons': progress.completed_lessons_count,
            'percentage': progress.completion_percentage,
        })

    avg_completion = (total_progress_sum / len(enrolled_courses)) if enrolled_courses else Decimal('0.00')

    # Recently watched lessons
    recent_watched = LessonProgress.objects.filter(user=user).select_related('lesson', 'lesson__module', 'lesson__module__course').order_by('-updated_at')[:5]

    # Upcoming live classes
    now = timezone.now()
    upcoming_classes = LiveClass.objects.filter(
        course__in=enrolled_courses,
        scheduled_start_time__gte=now - timezone.timedelta(hours=2),
        status__in=[LiveClass.Status.UPCOMING, LiveClass.Status.LIVE]
    ).select_related('course', 'trainer').order_by('scheduled_start_time')[:5]

    # Pending assignments
    submitted_assignment_ids = AssignmentSubmission.objects.filter(student=user).values_list('assignment_id', flat=True)
    pending_assignments = Assignment.objects.filter(
        course__in=enrolled_courses
    ).exclude(id__in=submitted_assignment_ids).select_related('course')[:5]

    # Recent quiz attempts
    recent_quiz_attempts = QuizAttempt.objects.filter(student=user).select_related('quiz', 'quiz__course').order_by('-attempted_at')[:5]

    # Certificates
    certificates = Certificate.objects.filter(user=user).select_related('course')

    # Learning consistency
    learning_streak = GamificationService.get_learning_streak(user)

    # Payment history
    orders = Order.objects.filter(user=user).order_by('-created_at')[:5]

    from chatbot.services import ChatbotService
    ai_recommendations = ChatbotService.get_student_learning_profile(user)

    context = {
        'enrollments': enrollments,
        'enrolled_courses': enrolled_courses,
        'my_learning': my_learning,
        'avg_completion': round(avg_completion, 1),
        'recent_watched': recent_watched,
        'upcoming_classes': upcoming_classes,
        'pending_assignments': pending_assignments,
        'recent_quiz_attempts': recent_quiz_attempts,
        'certificates': certificates,
        'orders': orders,
        'ai_recommendations': ai_recommendations,
        'learning_streak': learning_streak,
    }
    return render(request, 'dashboard/student_dashboard.html', context)


@trainer_required
def trainer_dashboard_view(request):
    trainer = request.user
    if trainer.is_administrator:
        courses = Course.objects.all().select_related('category', 'trainer')
    else:
        courses = Course.objects.filter(trainer=trainer).select_related('category')

    total_courses = courses.count()
    enrolled_students_count = Enrollment.objects.filter(course__in=courses, is_active=True).values('user').distinct().count()

    # Videos & Lessons stats
    uploaded_videos = VideoAsset.objects.filter(lesson__module__course__in=courses)
    total_videos = uploaded_videos.count()
    ready_videos = uploaded_videos.filter(upload_status=VideoAsset.UploadStatus.READY).count()

    total_modules = Module.objects.filter(course__in=courses).count()
    all_lessons = Lesson.objects.filter(module__course__in=courses)
    published_lessons_count = all_lessons.filter(is_published=True).count()
    draft_lessons_count = all_lessons.filter(is_published=False).count()

    # Upcoming live classes
    now = timezone.now()
    upcoming_classes = LiveClass.objects.filter(
        trainer=trainer,
        scheduled_start_time__gte=now - timezone.timedelta(hours=2)
    ).select_related('course').order_by('scheduled_start_time')[:5]

    # Recent submissions to grade
    pending_submissions = AssignmentSubmission.objects.filter(
        assignment__course__in=courses,
        is_graded=False
    ).select_related('assignment', 'student', 'assignment__course')[:10]

    # Recent quiz attempts
    recent_attempts = QuizAttempt.objects.filter(
        quiz__course__in=courses
    ).select_related('quiz', 'student', 'quiz__course').order_by('-attempted_at')[:10]

    context = {
        'courses': courses,
        'total_courses': total_courses,
        'enrolled_students_count': enrolled_students_count,
        'total_videos': total_videos,
        'ready_videos': ready_videos,
        'total_modules': total_modules,
        'published_lessons_count': published_lessons_count,
        'draft_lessons_count': draft_lessons_count,
        'upcoming_classes': upcoming_classes,
        'pending_submissions': pending_submissions,
        'recent_attempts': recent_attempts,
    }
    return render(request, 'dashboard/trainer_dashboard.html', context)


@admin_required
def admin_dashboard_view(request):
    from accounts.models import CustomUser

    total_students = CustomUser.objects.filter(role=CustomUser.Role.STUDENT).count()
    total_trainers = CustomUser.objects.filter(role=CustomUser.Role.TRAINER).count()
    total_courses = Course.objects.count()
    total_enrollments = Enrollment.objects.filter(is_active=True).count()

    # Financial stats
    completed_orders = Order.objects.filter(status=Order.Status.COMPLETED)
    total_revenue = completed_orders.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    individual_purchases_count = completed_orders.filter(item_type=Order.ItemType.COURSE).count()
    combo_purchases_count = completed_orders.filter(item_type=Order.ItemType.COMBO).count()
    pending_payments_count = Order.objects.filter(status=Order.Status.PENDING).count()
    avg_completion = CourseProgress.objects.aggregate(avg=Avg('completion_percentage'))['avg'] or 0.0

    # Recent transactions
    recent_orders = Order.objects.all().select_related('user', 'course', 'combo_package').order_by('-created_at')[:10]

    # Combo package
    combo = ComboPackage.objects.filter(is_active=True).first()

    # Recent enrollments
    recent_enrollments = Enrollment.objects.all().select_related('user', 'course').order_by('-enrolled_at')[:10]

    context = {
        'total_students': total_students,
        'total_trainers': total_trainers,
        'total_courses': total_courses,
        'total_enrollments': total_enrollments,
        'total_revenue': total_revenue,
        'individual_purchases_count': individual_purchases_count,
        'combo_purchases_count': combo_purchases_count,
        'pending_payments_count': pending_payments_count,
        'avg_completion': round(float(avg_completion), 1),
        'recent_orders': recent_orders,
        'combo': combo,
        'recent_enrollments': recent_enrollments,
    }
    return render(request, 'dashboard/admin_dashboard.html', context)
