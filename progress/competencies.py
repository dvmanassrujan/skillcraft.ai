from decimal import Decimal
from django.utils import timezone
from assessments.models import AssignmentSubmission, QuizAttempt, StudentProjectSubmission
from enrollments.models import Enrollment
from .models import CourseCompetency, StudentCompetencyRecord


class CompetencyService:
    """
    Computes verified learning outcomes and competencies strictly from real
    assessments, graded assignments, practical projects, and trainer reviews.
    Watching videos alone never marks a competency as Demonstrated.
    """

    @classmethod
    def recalculate_for_student_course(cls, student, course) -> list:
        competencies = list(
            CourseCompetency.objects.filter(course=course)
            .prefetch_related('assignments', 'quizzes', 'projects')
            .order_by('order', 'id')
        )
        if not competencies:
            return []

        records = []
        for comp in competencies:
            assign_ids = list(comp.assignments.values_list('id', flat=True))
            quiz_ids = list(comp.quizzes.values_list('id', flat=True))
            project_ids = list(comp.projects.values_list('id', flat=True))

            evidence_scores = []
            evidence_details = []

            if assign_ids:
                subs = AssignmentSubmission.objects.filter(
                    student=student,
                    assignment_id__in=assign_ids,
                    is_graded=True,
                    marks_obtained__isnull=False,
                ).select_related('assignment')
                for sub in subs:
                    max_m = sub.assignment.max_marks or 100
                    pct = min(100.0, round((sub.marks_obtained / max_m) * 100.0, 2))
                    evidence_scores.append(pct)
                    evidence_details.append({
                        'type': 'Assignment',
                        'title': sub.assignment.title,
                        'score_pct': pct,
                    })

            if quiz_ids:
                attempts = QuizAttempt.objects.filter(
                    student=student,
                    quiz_id__in=quiz_ids,
                ).select_related('quiz')
                best_by_quiz = {}
                for att in attempts:
                    pct = float(att.percentage or 0)
                    if att.quiz_id not in best_by_quiz or pct > best_by_quiz[att.quiz_id]['score_pct']:
                        best_by_quiz[att.quiz_id] = {
                            'type': 'Quiz',
                            'title': att.quiz.title,
                            'score_pct': round(pct, 2),
                        }
                for item in best_by_quiz.values():
                    evidence_scores.append(item['score_pct'])
                    evidence_details.append(item)

            if project_ids:
                projs = StudentProjectSubmission.objects.filter(
                    student=student,
                    project_id__in=project_ids,
                ).select_related('project')
                for ps in projs:
                    if ps.marks_obtained is not None:
                        max_m = ps.project.max_marks or 100
                        pct = min(100.0, round((ps.marks_obtained / max_m) * 100.0, 2))
                        evidence_scores.append(pct)
                        evidence_details.append({
                            'type': 'Project',
                            'title': ps.project.title,
                            'score_pct': pct,
                        })
                    elif ps.status == StudentProjectSubmission.Status.APPROVED:
                        evidence_scores.append(100.0)
                        evidence_details.append({
                            'type': 'Project',
                            'title': ps.project.title,
                            'score_pct': 100.0,
                        })

            rec, _ = StudentCompetencyRecord.objects.get_or_create(
                student=student,
                competency=comp,
            )

            avg_score = round(sum(evidence_scores) / len(evidence_scores), 2) if evidence_scores else 0.0
            rec.evidence_score = Decimal(str(avg_score))
            rec.evidence_summary = {'items': evidence_details, 'evidence_count': len(evidence_details)}

            if rec.trainer_verified or (evidence_scores and avg_score >= comp.minimum_pass_score):
                rec.proficiency_status = StudentCompetencyRecord.ProficiencyStatus.DEMONSTRATED
            elif evidence_scores:
                rec.proficiency_status = StudentCompetencyRecord.ProficiencyStatus.DEVELOPING
            else:
                rec.proficiency_status = StudentCompetencyRecord.ProficiencyStatus.NOT_STARTED

            rec.save(update_fields=['evidence_score', 'proficiency_status', 'evidence_summary', 'updated_at'])
            records.append(rec)

        return records

    @classmethod
    def get_course_competency_report(cls, course) -> dict:
        competencies = list(CourseCompetency.objects.filter(course=course).order_by('order', 'id'))
        enrollments = Enrollment.objects.filter(course=course, is_active=True).select_related('user')
        for enr in enrollments:
            cls.recalculate_for_student_course(enr.user, course)

        rows = []
        for comp in competencies:
            recs = list(StudentCompetencyRecord.objects.filter(competency=comp).select_related('student'))
            demonstrated = sum(1 for r in recs if r.proficiency_status == StudentCompetencyRecord.ProficiencyStatus.DEMONSTRATED)
            developing = sum(1 for r in recs if r.proficiency_status == StudentCompetencyRecord.ProficiencyStatus.DEVELOPING)
            avg = round(sum(float(r.evidence_score) for r in recs) / len(recs), 1) if recs else 0.0
            rows.append({
                'competency': comp,
                'total_tracked': len(recs),
                'demonstrated_count': demonstrated,
                'developing_count': developing,
                'avg_score': avg,
                'records': recs,
            })
        return {'course': course, 'competency_rows': rows}
