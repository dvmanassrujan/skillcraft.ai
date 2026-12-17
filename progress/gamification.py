from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Sum, Count
from django.utils import timezone
from .models import (
    GamificationConfig,
    AchievementBadge,
    PointTransaction,
    StudentBadge,
    LessonProgress,
    CourseProgress,
)

User = get_user_model()

DEFAULT_BADGES = [
    ('first-lesson', 'First Step Explorer', 'Completed your first recorded lesson.', AchievementBadge.Category.LEARNING, 'bi-play-circle-fill', 20),
    ('assignment-achiever', 'Hands-On Practitioner', 'Submitted an assignment or practical lab.', AchievementBadge.Category.ASSIGNMENT, 'bi-journal-check', 30),
    ('quiz-ace', 'Quiz Champion', 'Passed an online technical quiz.', AchievementBadge.Category.QUIZ, 'bi-patch-check-fill', 40),
    ('project-builder', 'Capstone Architect', 'Completed a real-world practical project.', AchievementBadge.Category.PROJECT, 'bi-kanban-fill', 100),
    ('interview-ready', 'Interview Ready Pro', 'Cleared an AI Mock Interview assessment.', AchievementBadge.Category.MOCK_INTERVIEW, 'bi-mic-fill', 75),
    ('course-graduate', 'SkillCraft Graduate', 'Completed 100% of a training program.', AchievementBadge.Category.COURSE_COMPLETION, 'bi-trophy-fill', 150),
]


class GamificationService:
    @classmethod
    def ensure_default_badges(cls):
        for slug, name, desc, cat, icon, bonus in DEFAULT_BADGES:
            AchievementBadge.objects.get_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'description': desc,
                    'category': cat,
                    'icon_class': icon,
                    'points_bonus': bonus,
                    'is_active': True,
                },
            )

    @classmethod
    def award_points(cls, student, source_key: str, points: int, reason: str) -> bool:
        if not student or points <= 0:
            return False
        _, created = PointTransaction.objects.get_or_create(
            student=student,
            source_key=source_key[:120],
            defaults={'points': int(points), 'reason': reason[:200]},
        )
        if created:
            cls.check_and_award_badges(student)
        return created

    @classmethod
    def check_and_award_badges(cls, student):
        from assessments.models import AssignmentSubmission, QuizAttempt, StudentProjectSubmission
        from interviews.models import InterviewSession, EvaluationConfig

        cls.ensure_default_badges()
        checks = {
            'first-lesson': LessonProgress.objects.filter(user=student, is_completed=True).exists(),
            'assignment-achiever': AssignmentSubmission.objects.filter(student=student).exists(),
            'quiz-ace': QuizAttempt.objects.filter(student=student, passed=True).exists(),
            'project-builder': StudentProjectSubmission.objects.filter(
                student=student, status=StudentProjectSubmission.Status.APPROVED
            ).exists(),
            'interview-ready': InterviewSession.objects.filter(
                user=student,
                status=InterviewSession.Status.COMPLETED,
                overall_score__gte=EvaluationConfig.get_active().passing_score,
            ).exists(),
            'course-graduate': CourseProgress.objects.filter(user=student, is_completed=True).exists(),
        }
        for slug, qualified in checks.items():
            if qualified:
                badge = AchievementBadge.objects.filter(slug=slug, is_active=True).first()
                if badge:
                    _, created = StudentBadge.objects.get_or_create(student=student, badge=badge)
                    if created and badge.points_bonus > 0:
                        PointTransaction.objects.get_or_create(
                            student=student,
                            source_key=f"badge_{badge.slug}",
                            defaults={'points': badge.points_bonus, 'reason': f"Unlocked Badge: {badge.name}"},
                        )

    @classmethod
    def get_student_total_points(cls, student) -> int:
        return int(PointTransaction.objects.filter(student=student).aggregate(total=Sum('points'))['total'] or 0)

    @classmethod
    def get_learning_streak(cls, student, reference_date=None) -> dict:
        """Return current/longest streaks and a seven-day activity summary."""
        activity_dates = {
            timezone.localtime(updated_at).date()
            for updated_at in LessonProgress.objects.filter(user=student).values_list('updated_at', flat=True)
        }
        today = reference_date or timezone.localdate()

        streak_day = today if today in activity_dates else today - timedelta(days=1)
        current_streak = 0
        while streak_day in activity_dates:
            current_streak += 1
            streak_day -= timedelta(days=1)

        longest_streak = 0
        running_streak = 0
        previous_day = None
        for activity_day in sorted(activity_dates):
            if previous_day is None or activity_day == previous_day + timedelta(days=1):
                running_streak += 1
            else:
                running_streak = 1
            longest_streak = max(longest_streak, running_streak)
            previous_day = activity_day

        weekly_activity = []
        for offset in range(6, -1, -1):
            activity_day = today - timedelta(days=offset)
            weekly_activity.append({
                'date': activity_day,
                'label': activity_day.strftime('%a'),
                'active': activity_day in activity_dates,
            })

        return {
            'current': current_streak,
            'longest': longest_streak,
            'weekly_activity': weekly_activity,
        }

    @classmethod
    def get_leaderboard(cls, limit=20) -> list:
        students = (
            User.objects.filter(role=User.Role.STUDENT, is_active=True)
            .annotate(total_points=Sum('point_transactions__points'), badge_count=Count('earned_badges', distinct=True))
            .order_by('-total_points', '-badge_count', 'email')[:limit]
        )
        board = []
        for idx, stu in enumerate(students, 1):
            board.append({
                'rank': idx,
                'student': stu,
                'total_points': int(stu.total_points or 0),
                'badge_count': int(stu.badge_count or 0),
            })
        return board
