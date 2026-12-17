import json
import logging
import re
from decimal import Decimal
from django.conf import settings
from django.db.models import Avg, Max
from django.utils import timezone

from courses.models import Course
from enrollments.models import Enrollment
from progress.models import CourseProgress
from assessments.models import AssignmentSubmission, QuizAttempt
from accounts.email_utils import send_email_detailed
from .models import (
    InterviewSession,
    JobReadinessCriteria,
    StudentJobReadiness,
    StudentResumeProfile,
    JobOpportunity,
    JobApplication,
    CareerNotification,
)

logger = logging.getLogger(__name__)


SKILL_SYNONYMS = {
    'python': ['python', 'py', 'django', 'flask', 'fastapi', 'pandas', 'numpy'],
    'mysql': ['mysql', 'sql', 'database', 'rdbms', 'innodb', 'postgresql', 'sqlite'],
    'machine learning': ['machine learning', 'ml', 'scikit-learn', 'sklearn', 'xgboost', 'regression', 'classification'],
    'artificial intelligence': ['artificial intelligence', 'ai', 'search', 'heuristics', 'reasoning'],
    'deep learning': ['deep learning', 'dl', 'pytorch', 'tensorflow', 'keras', 'cnn', 'transformer', 'neural network'],
    'prompt engineering': ['prompt engineering', 'prompting', 'cot', 'chain of thought', 'few-shot', 'system prompt'],
    'generative ai': ['generative ai', 'genai', 'llm', 'rag', 'langchain', 'embeddings', 'vector db', 'fine-tuning'],
    'agentic ai': ['agentic ai', 'ai agents', 'langgraph', 'autogen', 'crewai', 'tool calling', 'react', 'mcp'],
    'django': ['django', 'drf', 'django rest framework'],
    'rag': ['rag', 'retrieval augmented generation', 'vector database', 'faiss', 'chromadb'],
    'sql': ['sql', 'mysql', 'postgresql', 'sqlite', 'queries', 'joins'],
    'git': ['git', 'github', 'version control'],
    'docker': ['docker', 'container', 'kubernetes'],
}


def _tokenize_skills(text: str) -> list:
    if not text:
        return []
    raw = [part.strip().lower() for part in re.split(r'[,;\n|/]+', text) if part.strip()]
    seen = []
    for item in raw:
        if item not in seen:
            seen.append(item)
    return seen


def _extract_skills_from_free_text(text: str) -> set:
    lowered = (text or '').lower()
    found = set()
    for canonical, aliases in SKILL_SYNONYMS.items():
        for alias in aliases:
            if re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', lowered):
                found.add(canonical)
                found.add(alias)
    return found


class JobReadinessService:
    @classmethod
    def evaluate_student(cls, user, force_recalculate=False) -> StudentJobReadiness:
        criteria = JobReadinessCriteria.get_active()
        readiness, _ = StudentJobReadiness.objects.get_or_create(student=user)

        # Gather real academic and interview metrics from database
        enrollments = Enrollment.objects.filter(user=user, is_active=True)
        progress_qs = CourseProgress.objects.filter(user=user)
        if progress_qs.exists():
            avg_course_pct = progress_qs.aggregate(v=Avg('completion_percentage'))['v'] or Decimal('0.00')
            max_course_pct = progress_qs.aggregate(v=Max('completion_percentage'))['v'] or Decimal('0.00')
            effective_course_pct = round(Decimal(str(max(avg_course_pct, max_course_pct))), 2)
        else:
            effective_course_pct = Decimal('0.00')

        completed_interviews = InterviewSession.objects.filter(
            user=user, status=InterviewSession.Status.COMPLETED
        )
        completed_interview_count = completed_interviews.count()
        best_interview_score = completed_interviews.aggregate(v=Max('overall_score'))['v'] or Decimal('0.00')

        assignments_completed = AssignmentSubmission.objects.filter(student=user).count()

        quiz_attempts = QuizAttempt.objects.filter(student=user)
        best_quiz_pct = Decimal('0.00')
        if quiz_attempts.exists():
            best_quiz_pct = round(quiz_attempts.aggregate(v=Max('percentage'))['v'] or Decimal('0.00'), 2)

        student_profile = getattr(user, 'student_profile', None)
        resume_profile, _ = StudentResumeProfile.objects.get_or_create(student=user)
        has_resume_file = bool((student_profile and student_profile.resume) or resume_profile.uploaded_resume_file)
        has_resume_text = bool((resume_profile.resume_text or '').strip() or (resume_profile.skills or '').strip())
        resume_completed = has_resume_file or has_resume_text

        soft_skills_ok = (
            not criteria.require_soft_skills_assessment
            or (readiness.soft_skills_completed and readiness.soft_skills_score >= criteria.min_soft_skills_score)
        )
        technical_cleared_effective = (
            readiness.technical_cleared
            or (completed_interview_count > 0 and Decimal(str(best_interview_score)) >= criteria.min_mock_interview_score)
        )
        if technical_cleared_effective and not readiness.technical_cleared:
            readiness.technical_cleared = True

        checks = {
            'course_completion': {
                'label': 'Course Completion (%)',
                'required': float(criteria.min_course_completion_pct),
                'actual': float(effective_course_pct),
                'passed': Decimal(str(effective_course_pct)) >= criteria.min_course_completion_pct,
            },
            'mock_interview': {
                'label': 'Best Mock Interview Score (%)',
                'required': float(criteria.min_mock_interview_score),
                'actual': float(best_interview_score),
                'passed': Decimal(str(best_interview_score)) >= criteria.min_mock_interview_score,
            },
            'assignments': {
                'label': 'Assignments Completed',
                'required': int(criteria.min_assignments_completed),
                'actual': int(assignments_completed),
                'passed': assignments_completed >= criteria.min_assignments_completed,
            },
            'quiz_performance': {
                'label': 'Quiz Performance (%)',
                'required': float(criteria.min_quiz_score_pct),
                'actual': float(best_quiz_pct),
                'passed': Decimal(str(best_quiz_pct)) >= criteria.min_quiz_score_pct,
            },
            'resume': {
                'label': 'Resume / Career Profile Completed',
                'required': bool(criteria.require_resume),
                'actual': bool(resume_completed),
                'passed': (not criteria.require_resume) or resume_completed,
            },
            'soft_skills': {
                'label': 'Soft Skills Assessment',
                'required': float(criteria.min_soft_skills_score) if criteria.require_soft_skills_assessment else 'Optional',
                'actual': float(readiness.soft_skills_score) if readiness.soft_skills_completed else 'Not Attempted',
                'passed': soft_skills_ok,
            },
            'technical_clearance': {
                'label': 'Technical Interview Clearance',
                'required': bool(criteria.require_technical_clearance),
                'actual': bool(readiness.technical_cleared),
                'passed': (not criteria.require_technical_clearance) or readiness.technical_cleared,
            },
        }

        all_passed = all(c['passed'] for c in checks.values())
        any_activity = (
            enrollments.exists()
            or effective_course_pct > 0
            or InterviewSession.objects.filter(user=user).exists()
            or assignments_completed > 0
            or quiz_attempts.exists()
            or resume_completed
        )

        readiness.evaluation_snapshot = {
            'checks': checks,
            'all_passed': all_passed,
            'completed_interview_count': completed_interview_count,
            'best_interview_score': float(best_interview_score),
            'course_completion_pct': float(effective_course_pct),
            'best_quiz_pct': float(best_quiz_pct),
            'assignments_completed': assignments_completed,
            'resume_completed': resume_completed,
        }

        if force_recalculate or not readiness.is_manual_override:
            if not any_activity:
                readiness.status = StudentJobReadiness.Status.NOT_STARTED
            elif all_passed:
                readiness.status = (
                    StudentJobReadiness.Status.PENDING_REVIEW
                    if criteria.auto_mark_pending_review
                    else StudentJobReadiness.Status.ELIGIBLE
                )
            elif (
                completed_interview_count > 0
                and Decimal(str(best_interview_score)) < criteria.min_mock_interview_score
                and Decimal(str(effective_course_pct)) >= criteria.min_course_completion_pct
            ):
                readiness.status = StudentJobReadiness.Status.NOT_ELIGIBLE
            else:
                readiness.status = StudentJobReadiness.Status.IN_PROGRESS

        readiness.save()
        return readiness


class JobMatchingService:
    @classmethod
    def get_student_skill_set(cls, user) -> set:
        skills = set()
        profile, _ = StudentResumeProfile.objects.get_or_create(student=user)
        for token in _tokenize_skills(profile.skills):
            skills.add(token)
        skills.update(_extract_skills_from_free_text(profile.skills))
        skills.update(_extract_skills_from_free_text(profile.resume_text))
        skills.update(_extract_skills_from_free_text(profile.experience_summary))

        # Add skills demonstrated by completed interviews with score >= 50
        for sess in InterviewSession.objects.filter(
            user=user, status=InterviewSession.Status.COMPLETED, overall_score__gte=Decimal('50.00')
        ):
            subj = sess.subject.lower().replace('_', ' ')
            skills.add(subj)
            skills.update(_extract_skills_from_free_text(subj))

        # Add skills from enrolled courses
        for enr in Enrollment.objects.filter(user=user, is_active=True).select_related('course', 'course__category'):
            cat_name = enr.course.category.name if enr.course.category else ''
            skills.update(_extract_skills_from_free_text(f"{enr.course.title} {cat_name}"))
        return skills

    @classmethod
    def recommend_courses_for_skills(cls, missing_skills: list) -> list:
        if not missing_skills:
            return []
        courses = Course.objects.filter(is_published=True).select_related('category')
        recommendations = []
        seen_ids = set()
        for course in courses:
            cat_name = course.category.name if course.category else ''
            haystack = f"{course.title} {cat_name} {course.description}".lower()
            matched_for_course = [s for s in missing_skills if s.lower() in haystack]
            if matched_for_course and course.id not in seen_ids:
                seen_ids.add(course.id)
                recommendations.append({
                    'id': course.id,
                    'title': course.title,
                    'slug': course.slug,
                    'covers': matched_for_course,
                })
        return recommendations[:4]

    @classmethod
    def match_job_for_student(cls, user, job: JobOpportunity, readiness: StudentJobReadiness = None) -> dict:
        if readiness is None:
            readiness = JobReadinessService.evaluate_student(user)
        student_skills = cls.get_student_skill_set(user)
        resume_profile, _ = StudentResumeProfile.objects.get_or_create(student=user)
        sp = getattr(user, 'student_profile', None)

        req_skills = job.skills_list()
        matched_skills = []
        missing_skills = []
        for req in req_skills:
            req_l = req.lower()
            aliases = set(SKILL_SYNONYMS.get(req_l, [req_l]))
            aliases.add(req_l)
            if any(a in student_skills or any(a in sk for sk in student_skills) for a in aliases):
                matched_skills.append(req)
            else:
                missing_skills.append(req)

        skill_score = (len(matched_skills) / len(req_skills) * 60.0) if req_skills else 40.0

        best_interview = readiness.evaluation_snapshot.get('best_interview_score', 0)
        interview_score_part = 25.0 if best_interview >= float(job.min_interview_score) else (best_interview / max(float(job.min_interview_score), 1.0)) * 25.0

        edu_text = f"{resume_profile.education} {getattr(sp, 'education', '')}".strip()
        profile_bonus = 0.0
        if edu_text:
            profile_bonus += 7.5
        if resume_profile.resume_text or (sp and sp.resume):
            profile_bonus += 7.5

        total_match = round(min(100.0, skill_score + interview_score_part + profile_bonus), 1)

        warnings = []
        if best_interview < float(job.min_interview_score):
            warnings.append(f"Recommended mock interview score is {job.min_interview_score}% (your best: {best_interview}%).")
        if readiness.status not in (StudentJobReadiness.Status.ELIGIBLE, StudentJobReadiness.Status.PENDING_REVIEW):
            warnings.append(f"Current job readiness status is {readiness.get_status_display()}.")
        if missing_skills:
            warnings.append("Consider upskilling in missing skills shown below; administrator review remains available.")

        return {
            'job': job,
            'match_score': total_match,
            'matched_skills': matched_skills,
            'missing_skills': missing_skills,
            'missing_skill_courses': cls.recommend_courses_for_skills(missing_skills),
            'warnings': warnings,
            'meets_score_threshold': best_interview >= float(job.min_interview_score),
            'is_expired': bool(job.application_deadline and job.application_deadline < timezone.now().date()),
        }

    @classmethod
    def match_jobs_for_student(cls, user, active_only=True) -> list:
        readiness = JobReadinessService.evaluate_student(user)
        qs = JobOpportunity.objects.filter(is_active=True) if active_only else JobOpportunity.objects.all()
        results = [cls.match_job_for_student(user, job, readiness=readiness) for job in qs]
        results.sort(key=lambda item: item['match_score'], reverse=True)
        return results


class CareerPrepService:
    @classmethod
    def analyze_resume_and_jd(cls, user, resume_text: str, jd_text: str = '') -> dict:
        profile, _ = StudentResumeProfile.objects.get_or_create(student=user)
        text = (resume_text or '').strip()
        jd = (jd_text or '').strip()

        extracted = sorted(_extract_skills_from_free_text(text) | set(_tokenize_skills(profile.skills)))
        # Keep readable canonical skills only
        canonical_found = sorted({s for s in extracted if s in SKILL_SYNONYMS or len(s) <= 24})

        sections = {
            'summary_or_objective': any(k in text.lower() for k in ['summary', 'objective', 'profile', 'about']),
            'technical_skills': any(k in text.lower() for k in ['skill', 'python', 'sql', 'django', 'ai', 'ml']),
            'projects_or_experience': any(k in text.lower() for k in ['project', 'experience', 'intern', 'developed', 'built']),
            'education': any(k in text.lower() for k in ['education', 'b.tech', 'b.e', 'mca', 'bsc', 'degree', 'university']),
        }
        has_metrics = bool(re.search(r'\d+%|\d+\+|\d+x|\d+ users|\d+ ms', text.lower()))
        action_verbs = [v for v in ['built', 'designed', 'implemented', 'optimized', 'deployed', 'developed', 'automated', 'trained'] if v in text.lower()]

        score = 30 if text else 0
        if text:
            score += sum(12 for ok in sections.values() if ok)
            score += 10 if has_metrics else 0
            score += min(12, len(action_verbs) * 3)
            score = min(100, score)

        strengths = []
        improvements = []
        if sections['technical_skills']:
            strengths.append("Technical skills are clearly discoverable in your resume text.")
        else:
            improvements.append("Add a dedicated Technical Skills section listing Python, SQL, ML/AI frameworks, and tools.")

        if sections['projects_or_experience']:
            strengths.append("Includes hands-on project or work experience evidence.")
        else:
            improvements.append("Add 2-3 real AI/Django/ML projects with architecture and outcome bullets.")

        if has_metrics:
            strengths.append("Includes quantified metrics/impact numbers.")
        else:
            improvements.append("Quantify impact in bullets (e.g., 'Reduced API latency by 35%' or 'Achieved 92% F1 score').")

        if not action_verbs:
            improvements.append("Start bullet points with strong engineering verbs (Built, Architected, Deployed, Evaluated).")

        # Job Description analysis & skill gap
        jd_required = sorted({k for k in SKILL_SYNONYMS if any(alias in jd.lower() for alias in SKILL_SYNONYMS[k])}) if jd else []
        resume_lower = text.lower() + " " + " ".join(canonical_found).lower()
        jd_matched = [s for s in jd_required if any(a in resume_lower for a in SKILL_SYNONYMS.get(s, [s]))]
        jd_missing = [s for s in jd_required if s not in jd_matched]
        jd_alignment = round((len(jd_matched) / len(jd_required)) * 100, 1) if jd_required else None

        soft_skill_tips = [
            "Use the STAR method (Situation, Task, Action, Result) when explaining challenging bugs or AI trade-offs.",
            "Keep technical explanations structured: problem definition -> chosen approach -> complexity/latency -> edge cases.",
            "Practice speaking concisely for 60-90 seconds per architecture decision before diving into code details.",
        ]

        learning_recs = JobMatchingService.recommend_courses_for_skills(
            jd_missing if jd_missing else [s for s in ['python', 'mysql', 'generative ai', 'agentic ai'] if s not in canonical_found]
        )

        # Optional Gemini enhancement
        from core.ai_client import get_gemini_client
        ai_summary = ''
        client = get_gemini_client()
        if client and text:
            try:
                prompt = (
                    f"Analyze this student resume and optional target job description.\n"
                    f"Resume:\n{text[:3000]}\n\nJD:\n{jd[:1500]}\n\n"
                    f"Give a concise 3-sentence career coach critique focusing on missing technical skills, measurable impact, and interview readiness."
                )
                resp = client.models.generate_content(
                    model=getattr(settings, 'AI_MODEL_NAME', 'gemini-2.5-flash'),
                    contents=prompt,
                )
                if resp and resp.text:
                    ai_summary = resp.text.strip()
            except Exception:
                ai_summary = ''

        report = {
            'resume_score': score,
            'detected_skills': canonical_found[:20],
            'sections': sections,
            'strengths': strengths,
            'improvements': improvements,
            'jd_alignment_pct': jd_alignment,
            'jd_matched_skills': jd_matched,
            'jd_missing_skills': jd_missing,
            'soft_skill_tips': soft_skill_tips,
            'recommended_courses': learning_recs,
            'ai_coach_note': ai_summary,
        }

        profile.resume_text = text
        if canonical_found and not profile.skills:
            profile.skills = ', '.join(canonical_found[:15])
        profile.ai_analysis_report = report
        profile.last_analyzed_at = timezone.now()
        profile.save()
        return report


def notify_eligible_students_for_job(job: JobOpportunity):
    """Send in-app CareerNotification and email alert to eligible/qualified students when a job is published."""
    if not job.is_active:
        return 0
    readiness_qs = StudentJobReadiness.objects.select_related('student').all()
    notified_count = 0
    for sr in readiness_qs:
        best_score = sr.evaluation_snapshot.get('best_interview_score', 0)
        if sr.status in (StudentJobReadiness.Status.ELIGIBLE, StudentJobReadiness.Status.PENDING_REVIEW) or best_score >= float(job.min_interview_score):
            CareerNotification.objects.get_or_create(
                user=sr.student,
                title=f"New Job Match: {job.title} at {job.company_name}",
                link_url='/interviews/jobs/',
                defaults={
                    'message': f"A verified opening for {job.title} ({job.location}) is now open. Review requirements and track your application from the Jobs Dashboard.",
                    'notification_type': 'JOB_ALERT',
                },
            )
            notified_count += 1
            if sr.student.email:
                try:
                    text_body = (
                        f"Hi {sr.student.first_name or sr.student.email},\n\n"
                        f"A new verified opportunity is available on SkillCraft.AI:\n"
                        f"Role: {job.title}\nCompany: {job.company_name}\nLocation: {job.location}\n"
                        f"Skills: {job.required_skills}\nApply URL: {job.apply_url}\n\n"
                        f"Note: SkillCraft.AI provides career guidance and job opportunity matching and does not guarantee employment."
                    )
                    html_body = (
                        f"<p>Hi {sr.student.first_name or sr.student.email},</p>"
                        f"<p>A new verified opportunity is available on <strong>SkillCraft.AI</strong>:</p>"
                        f"<ul><li><strong>Role:</strong> {job.title}</li>"
                        f"<li><strong>Company:</strong> {job.company_name}</li>"
                        f"<li><strong>Location:</strong> {job.location}</li>"
                        f"<li><strong>Skills:</strong> {job.required_skills}</li></ul>"
                        f"<p><a href='{job.apply_url}'>Apply on Company Portal</a></p>"
                        f"<p><small>Career guidance and job matching support only; employment is not guaranteed.</small></p>"
                    )
                    send_email_detailed(
                        subject=f"SkillCraft.AI Career Alert: {job.title} at {job.company_name}",
                        text_content=text_body,
                        html_content=html_body,
                        to_email=sr.student.email,
                    )
                except Exception:
                    pass
            from whatsapp_integration.services import send_job_notification

            whatsapp_result = send_job_notification(sr.student, job)
            if not whatsapp_result['sent'] and whatsapp_result['error'] not in {
                'WhatsApp integration is disabled.',
                'Student opted out.',
                'No WhatsApp number is available.',
            }:
                logger.warning(
                    "WhatsApp job notification failed for %s: %s",
                    sr.student.email,
                    whatsapp_result['error'],
                )
    return notified_count
