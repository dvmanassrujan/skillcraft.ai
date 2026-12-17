from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification
from .notifications import NotificationService


@receiver(post_save, sender='courses.Course')
def notify_course_published(sender, instance, created, **kwargs):
    if created and instance.is_published:
        NotificationService.broadcast_announcement(
            title=f"New Course Available: {instance.title}",
            message=f"Explore the new '{instance.title}' curriculum and start building hands-on AI & engineering projects.",
            category=Notification.Category.COURSE,
            audience='ALL_STUDENTS',
            action_url=f"/courses/{instance.slug}/",
            send_email=False,
        )


@receiver(post_save, sender='live_classes.LiveClass')
def notify_live_class_event(sender, instance, created, **kwargs):
    if created:
        NotificationService.broadcast_announcement(
            title=f"Live Class Scheduled: {instance.title}",
            message=f"{instance.course.title} live session scheduled for {instance.scheduled_start_time.strftime('%d %b %Y, %I:%M %p')}.",
            category=Notification.Category.LIVE_CLASS,
            course=instance.course,
            action_url="/live-classes/",
            send_email=False,
        )


@receiver(post_save, sender='assessments.Assignment')
def notify_new_assignment(sender, instance, created, **kwargs):
    if created:
        NotificationService.broadcast_announcement(
            title=f"New Assignment: {instance.title}",
            message=f"A new assignment ({instance.max_marks} marks) has been posted in {instance.course.title}.",
            category=Notification.Category.ASSIGNMENT,
            course=instance.course,
            action_url=f"/assessments/assignments/{instance.id}/",
            send_email=False,
        )


@receiver(post_save, sender='assessments.AssignmentSubmission')
def notify_assignment_graded(sender, instance, created, **kwargs):
    from progress.models import GamificationConfig
    from progress.gamification import GamificationService

    cfg = GamificationConfig.get_active()
    GamificationService.award_points(
        instance.student,
        source_key=f"assignment_{instance.assignment_id}",
        points=cfg.assignment_submitted_points,
        reason=f"Submitted assignment: {instance.assignment.title}",
    )
    if not created and instance.is_graded:
        NotificationService.notify(
            user=instance.student,
            category=Notification.Category.ASSIGNMENT,
            title=f"Assignment Graded: {instance.assignment.title}",
            message=f"Score: {instance.marks_obtained}/{instance.assignment.max_marks}. Check trainer feedback.",
            action_url=f"/assessments/assignments/{instance.assignment_id}/",
        )


@receiver(post_save, sender='assessments.QuizAttempt')
def notify_quiz_attempt(sender, instance, created, **kwargs):
    from progress.models import GamificationConfig
    from progress.gamification import GamificationService

    if created:
        if instance.passed:
            cfg = GamificationConfig.get_active()
            GamificationService.award_points(
                instance.student,
                source_key=f"quiz_{instance.quiz_id}",
                points=cfg.quiz_passed_points,
                reason=f"Passed quiz: {instance.quiz.title}",
            )
        NotificationService.notify(
            user=instance.student,
            category=Notification.Category.QUIZ,
            title=f"Quiz Result: {instance.quiz.title}",
            message=f"You scored {instance.score}/{instance.total_marks} ({instance.percentage}%).",
            action_url=f"/assessments/quizzes/result/{instance.id}/",
        )


@receiver(post_save, sender='payments.Payment')
def notify_payment_success(sender, instance, **kwargs):
    if instance.status == 'SUCCESS':
        exists = Notification.objects.filter(
            user=instance.user,
            category=Notification.Category.PAYMENT,
            title=f"Payment Confirmed: Order #{instance.order.order_number}",
        ).exists()
        if not exists:
            NotificationService.notify(
                user=instance.user,
                category=Notification.Category.PAYMENT,
                title=f"Payment Confirmed: Order #{instance.order.order_number}",
                message=f"Payment of ₹{instance.amount} verified. Download your PDF receipt anytime from Payment History.",
                action_url="/payments/history/",
            )


@receiver(post_save, sender='certificates.Certificate')
def notify_certificate_issued(sender, instance, created, **kwargs):
    if created:
        NotificationService.notify(
            user=instance.user,
            category=Notification.Category.CERTIFICATE,
            title=f"Certificate Issued: {instance.course.title}",
            message=f"Congratulations! Your verified certificate ({instance.certificate_code}) is ready to download.",
            action_url="/certificates/",
        )


@receiver(post_save, sender='interviews.InterviewSession')
def notify_mock_interview_completed(sender, instance, **kwargs):
    from progress.models import GamificationConfig
    from progress.gamification import GamificationService
    from interviews.models import EvaluationConfig

    if instance.status == 'COMPLETED':
        if instance.overall_score >= EvaluationConfig.get_active().passing_score:
            cfg = GamificationConfig.get_active()
            GamificationService.award_points(
                instance.user,
                source_key=f"interview_{instance.id}",
                points=cfg.mock_interview_cleared_points,
                reason=f"Cleared Mock Interview: {instance.get_subject_display()}",
            )
        title = f"Mock Interview Report Ready: {instance.get_subject_display()}"
        if not Notification.objects.filter(user=instance.user, category=Notification.Category.MOCK_INTERVIEW, action_url=f"/interviews/result/{instance.id}/").exists():
            NotificationService.notify(
                user=instance.user,
                category=Notification.Category.MOCK_INTERVIEW,
                title=title,
                message=f"Completed {instance.get_subject_display()} ({instance.get_difficulty_display()}) with overall score {instance.overall_score}%.",
                action_url=f"/interviews/result/{instance.id}/",
            )


@receiver(post_save, sender='progress.LessonProgress')
def gamify_lesson_completion(sender, instance, **kwargs):
    if instance.is_completed:
        from progress.models import GamificationConfig
        from progress.gamification import GamificationService
        cfg = GamificationConfig.get_active()
        GamificationService.award_points(
            instance.user,
            source_key=f"lesson_{instance.lesson_id}",
            points=cfg.lesson_completed_points,
            reason=f"Completed lesson: {instance.lesson.title}",
        )


@receiver(post_save, sender='progress.CourseProgress')
def gamify_course_completion(sender, instance, **kwargs):
    if instance.is_completed:
        from progress.models import GamificationConfig
        from progress.gamification import GamificationService
        cfg = GamificationConfig.get_active()
        GamificationService.award_points(
            instance.user,
            source_key=f"course_{instance.course_id}",
            points=cfg.course_completed_points,
            reason=f"Completed course: {instance.course.title}",
        )


@receiver(post_save, sender='assessments.StudentProjectSubmission')
def gamify_project_approval(sender, instance, **kwargs):
    if instance.status == 'APPROVED':
        from progress.models import GamificationConfig
        from progress.gamification import GamificationService
        cfg = GamificationConfig.get_active()
        GamificationService.award_points(
            instance.student,
            source_key=f"project_{instance.project_id}",
            points=cfg.project_approved_points,
            reason=f"Approved capstone project: {instance.project.title}",
        )


@receiver(post_save, sender='interviews.CareerNotification')
def sync_career_notification(sender, instance, created, **kwargs):
    if created:
        NotificationService.notify(
            user=instance.user,
            category=Notification.Category.JOB,
            title=instance.title,
            message=instance.message,
            action_url=instance.link_url or "/interviews/jobs/",
        )
