import json
from datetime import date, time
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse
from django.contrib import messages
from django.db.models import Avg, Max
from django.utils import timezone

from accounts.models import CustomUser
from accounts.permissions import student_required, trainer_required, admin_required
from .models import (
    InterviewSession,
    InterviewQuestion,
    InterviewAnswer,
    EvaluationConfig,
    JobReadinessCriteria,
    StudentJobReadiness,
    StudentResumeProfile,
    JobOpportunity,
    JobApplication,
    CareerNotification,
    MentorshipSlot,
    MentorshipBooking,
)
from .services import InterviewService, CodeExecutionService
from .career_services import (
    JobReadinessService,
    JobMatchingService,
    CareerPrepService,
    notify_eligible_students_for_job,
)
from .resume_pdf import generate_ats_resume_pdf
from core.notifications import NotificationService
from core.models import Notification


@login_required
def interview_hub_view(request):
    """
    Overview hub for AI Interview Preparation, Readiness status & Retake Rules.
    """
    past_sessions = InterviewSession.objects.filter(user=request.user).order_by('-created_at')[:15]
    completed_sessions = InterviewSession.objects.filter(
        user=request.user, status=InterviewSession.Status.COMPLETED
    )
    avg_score = completed_sessions.aggregate(avg=Avg('overall_score'))['avg'] or 0.0
    eval_config = EvaluationConfig.get_active()
    readiness = JobReadinessService.evaluate_student(request.user)
    unread_notifications = CareerNotification.objects.filter(user=request.user, is_read=False).count()

    context = {
        'past_sessions': past_sessions,
        'avg_score': round(float(avg_score), 1),
        'subjects': InterviewSession.Subject.choices,
        'difficulties': InterviewSession.Difficulty.choices,
        'modes': InterviewSession.InterviewMode.choices,
        'eval_config': eval_config,
        'readiness': readiness,
        'unread_notifications': unread_notifications,
    }
    return render(request, 'interviews/hub.html', context)


@login_required
def start_interview_view(request):
    if request.method != 'POST':
        return redirect('interviews:hub')

    subject = request.POST.get('subject', InterviewSession.Subject.PYTHON)
    difficulty = request.POST.get('difficulty', InterviewSession.Difficulty.INTERMEDIATE)
    mode = request.POST.get('mode', InterviewSession.InterviewMode.TECHNICAL_THEORY)

    allowed, note = InterviewService.check_retake_allowed(request.user, subject, difficulty)
    if not allowed:
        messages.error(request, note)
        return redirect('interviews:hub')

    attempt_num = (
        InterviewSession.objects.filter(user=request.user, subject=subject, difficulty=difficulty).count() + 1
    )

    session = InterviewSession.objects.create(
        user=request.user,
        subject=subject,
        difficulty=difficulty,
        mode=mode,
        attempt_number=attempt_num,
        status=InterviewSession.Status.IN_PROGRESS,
    )

    q_data = InterviewService.get_questions_for_subject(subject, difficulty, count=3, mode=mode)
    for idx, item in enumerate(q_data, 1):
        InterviewQuestion.objects.create(
            session=session,
            order=idx,
            question_text=item['text'],
            code_snippet=item.get('code', ''),
            ideal_concept=item.get('ideal', ''),
            is_coding=bool(item.get('is_coding', False)),
            coding_language=item.get('coding_language', 'python'),
            starter_code=item.get('code', ''),
            test_cases=item.get('test_cases', []),
            difficulty_level=item.get('difficulty', difficulty),
        )

    return redirect('interviews:room', session_id=session.id)


@login_required
def interview_room_view(request, session_id):
    session = get_object_or_404(InterviewSession, id=session_id, user=request.user)

    if session.status == InterviewSession.Status.COMPLETED:
        return redirect('interviews:result', session_id=session.id)

    current_question = session.questions.filter(is_answered=False).order_by('order').first()

    if not current_question:
        InterviewService.summarize_session(session)
        JobReadinessService.evaluate_student(request.user)
        return redirect('interviews:result', session_id=session.id)

    total_questions = session.questions.count()
    context = {
        'session': session,
        'question': current_question,
        'total_questions': total_questions,
        'current_number': current_question.order,
    }
    return render(request, 'interviews/room.html', context)


@login_required
def api_run_code(request, question_id):
    """Run candidate code against question test cases without finalizing the answer."""
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    question = get_object_or_404(InterviewQuestion, id=question_id, session__user=request.user)
    try:
        data = json.loads(request.body)
        code = data.get('code', '')
        result = CodeExecutionService.run_tests(
            code,
            question.test_cases or [],
            language=question.coding_language or 'python',
        )
        return JsonResponse({'status': 'success', 'execution': result})
    except Exception as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=500)


@login_required
def api_submit_interview_answer(request, question_id):
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    question = get_object_or_404(InterviewQuestion, id=question_id, session__user=request.user)

    try:
        data = json.loads(request.body)
        user_answer = data.get('answer', '').strip()
        submitted_code = data.get('code', '').strip()

        if not user_answer and not submitted_code:
            return JsonResponse({'status': 'error', 'message': 'Answer or code solution cannot be blank.'}, status=400)

        if not user_answer and submitted_code:
            user_answer = "Submitted coding solution for automated test validation."

        eval_result = InterviewService.evaluate_answer(question, user_answer, submitted_code=submitted_code)

        InterviewAnswer.objects.update_or_create(
            question=question,
            defaults={
                'user_answer': user_answer,
                'submitted_code': submitted_code,
                'code_execution_output': eval_result.get('code_execution_output', ''),
                'tests_passed': eval_result.get('tests_passed', 0),
                'tests_total': eval_result.get('tests_total', 0),
                'score': eval_result.get('score', 60),
                'technical_score': eval_result.get('technical_score', 60),
                'problem_solving_score': eval_result.get('problem_solving_score', 60),
                'coding_score': eval_result.get('coding_score', 60),
                'communication_score': eval_result.get('communication_score', 60),
                'explanation_score': eval_result.get('explanation_score', 60),
                'conceptual_errors': eval_result.get('conceptual_errors', ''),
                'explanation': eval_result.get('explanation', ''),
                'ideal_answer': eval_result.get('ideal_answer', ''),
                'improvement_tips': eval_result.get('improvement_tips', ''),
            },
        )

        question.is_answered = True
        question.save()

        has_next = question.session.questions.filter(is_answered=False).exists()
        if not has_next:
            InterviewService.summarize_session(question.session)
            JobReadinessService.evaluate_student(request.user)

        return JsonResponse({
            'status': 'success',
            'evaluation': eval_result,
            'has_next': has_next,
            'next_url': f"/interviews/room/{question.session.id}/" if has_next else f"/interviews/result/{question.session.id}/",
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@login_required
def interview_result_view(request, session_id):
    if request.user.is_trainer or request.user.is_administrator:
        session = get_object_or_404(InterviewSession, id=session_id)
    else:
        session = get_object_or_404(InterviewSession, id=session_id, user=request.user)

    questions = session.questions.prefetch_related('answer').all()
    eval_config = EvaluationConfig.get_active()
    readiness = JobReadinessService.evaluate_student(session.user)

    context = {
        'session': session,
        'questions': questions,
        'eval_config': eval_config,
        'readiness': readiness,
        'passed': session.overall_score >= eval_config.passing_score,
    }
    return render(request, 'interviews/result.html', context)


@login_required
def job_opportunities_view(request):
    """
    Career Assistance & Job Opportunities dashboard.
    Evaluates readiness criteria, matches student skills/resume/scores transparently against openings,
    and shows application tracking + notifications.
    """
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    criteria = JobReadinessCriteria.get_active()
    readiness = JobReadinessService.evaluate_student(request.user)

    best_score = (
        InterviewSession.objects.filter(user=request.user, status=InterviewSession.Status.COMPLETED)
        .order_by('-overall_score')
        .values_list('overall_score', flat=True)
        .first()
    )
    best_score_val = float(best_score) if best_score is not None else 0.0

    if is_staff_role:
        is_eligible = True
    elif readiness.is_manual_override:
        is_eligible = readiness.status == StudentJobReadiness.Status.ELIGIBLE
    else:
        is_eligible = (
            readiness.status == StudentJobReadiness.Status.ELIGIBLE
            or (best_score is not None and best_score >= criteria.min_mock_interview_score)
        )

    matched_jobs = []
    if is_eligible:
        matched_jobs = JobMatchingService.match_jobs_for_student(request.user, active_only=not is_staff_role)

    applications = JobApplication.objects.filter(student=request.user).select_related('job')
    applied_map = {app.job_id: app for app in applications}
    for m in matched_jobs:
        m['application'] = applied_map.get(m['job'].id)

    notifications = CareerNotification.objects.filter(user=request.user)[:10]
    CareerNotification.objects.filter(user=request.user, is_read=False).update(is_read=True)

    return render(request, 'interviews/jobs.html', {
        'jobs': [m['job'] for m in matched_jobs],
        'matched_jobs': matched_jobs,
        'applications': applications,
        'application_statuses': JobApplication.Status.choices,
        'is_eligible': is_eligible,
        'readiness': readiness,
        'criteria': criteria,
        'best_score': round(best_score_val, 1),
        'required_score': float(criteria.min_mock_interview_score),
        'is_staff_role': is_staff_role,
        'notifications': notifications,
    })


@login_required
def apply_job_view(request, job_id):
    if request.method != 'POST':
        return redirect('interviews:jobs')

    job = get_object_or_404(JobOpportunity, id=job_id, is_active=True)
    match_data = JobMatchingService.match_job_for_student(request.user, job)
    sp = getattr(request.user, 'student_profile', None)
    resume_used = request.POST.get('resume_used', '').strip() or (
        sp.resume.name if sp and sp.resume else 'Online Career Profile'
    )
    notes = request.POST.get('notes', '').strip()

    app, created = JobApplication.objects.get_or_create(
        student=request.user,
        job=job,
        defaults={
            'status': JobApplication.Status.APPLIED,
            'match_score': Decimal(str(match_data['match_score'])),
            'missing_skills': match_data['missing_skills'],
            'resume_used': resume_used[:255],
            'notes': notes,
            'employer_decision_verified': False,
        },
    )
    if not created:
        app.status = JobApplication.Status.APPLIED
        app.match_score = Decimal(str(match_data['match_score']))
        app.missing_skills = match_data['missing_skills']
        if resume_used:
            app.resume_used = resume_used[:255]
        if notes:
            app.notes = notes
        app.save()

    messages.success(
        request,
        f"Tracked application for {job.title} at {job.company_name}. Complete submission on the official company link.",
    )
    return redirect('interviews:jobs')


@login_required
def update_application_status_view(request, application_id):
    if request.method != 'POST':
        return redirect('interviews:jobs')

    if request.user.is_trainer or request.user.is_administrator:
        app = get_object_or_404(JobApplication, id=application_id)
    else:
        app = get_object_or_404(JobApplication, id=application_id, student=request.user)

    new_status = request.POST.get('status', app.status)
    notes = request.POST.get('notes', app.notes)
    valid_statuses = {choice[0] for choice in JobApplication.Status.choices}
    if new_status in valid_statuses:
        app.status = new_status
    app.notes = notes
    if request.user.is_trainer or request.user.is_administrator:
        app.employer_decision_verified = request.POST.get('employer_decision_verified') == 'on'
    app.save()
    messages.success(request, f"Updated application status for {app.job.title} to {app.get_status_display()}.")
    return redirect('interviews:jobs')


def _parse_pipe_lines(raw_text: str, keys: list) -> list:
    items = []
    for line in (raw_text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split('|')]
        entry = {}
        for idx, k in enumerate(keys):
            entry[k] = parts[idx] if idx < len(parts) else ''
        items.append(entry)
    return items


def _format_pipe_lines(entries: list, keys: list) -> str:
    return "\n".join(
        " | ".join(str(item.get(k, '')) for k in keys)
        for item in (entries or [])
    )


@login_required
def career_prep_view(request):
    """Structured AI Resume Builder, Existing Resume Upload, JD ATS Analyzer, Soft-Skills & Career Prep."""
    profile, _ = StudentResumeProfile.objects.get_or_create(student=request.user)
    readiness = JobReadinessService.evaluate_student(request.user)
    sp = getattr(request.user, 'student_profile', None)
    report = profile.ai_analysis_report or {}

    if request.method == 'POST':
        action = request.POST.get('action', 'analyze')
        if action == 'soft_skills':
            conf = int(request.POST.get('confidence_rating', '4'))
            comm_text = request.POST.get('communication_sample', '').strip()
            score = min(100, max(40, conf * 15 + (25 if len(comm_text.split()) >= 15 else 10)))
            readiness.soft_skills_completed = True
            readiness.soft_skills_score = Decimal(str(score))
            readiness.save()
            profile.soft_skills_notes = comm_text
            profile.save()
            readiness = JobReadinessService.evaluate_student(request.user)
            messages.success(request, f"Soft-skills assessment recorded ({score}/100).")
        elif action == 'save_builder':
            profile.full_name = request.POST.get('full_name', profile.full_name).strip()
            profile.phone = request.POST.get('phone', profile.phone).strip()
            profile.location = request.POST.get('location', profile.location).strip()
            profile.linkedin_url = request.POST.get('linkedin_url', profile.linkedin_url).strip()
            profile.github_url = request.POST.get('github_url', profile.github_url).strip()
            profile.portfolio_url = request.POST.get('portfolio_url', profile.portfolio_url).strip()
            profile.target_role = request.POST.get('target_role', profile.target_role).strip()
            profile.summary = request.POST.get('summary', profile.summary).strip()
            profile.skills = request.POST.get('skills', profile.skills).strip()
            profile.education = request.POST.get('education', profile.education).strip()
            profile.experience_summary = request.POST.get('experience_summary', profile.experience_summary).strip()
            exp_raw = request.POST.get('experience_years', str(profile.experience_years)).strip() or '0'
            try:
                profile.experience_years = Decimal(exp_raw)
            except Exception:
                profile.experience_years = Decimal('0.0')

            profile.education_entries = _parse_pipe_lines(
                request.POST.get('education_entries_text', ''), ['degree', 'institution', 'period', 'score']
            )
            profile.projects = _parse_pipe_lines(
                request.POST.get('projects_text', ''), ['title', 'tech_stack', 'summary', 'link']
            )
            profile.certifications = _parse_pipe_lines(
                request.POST.get('certifications_text', ''), ['title', 'issuer', 'year']
            )
            profile.experience_entries = _parse_pipe_lines(
                request.POST.get('experience_entries_text', ''), ['role', 'company', 'period', 'highlights']
            )
            if request.FILES.get('uploaded_resume_file'):
                profile.uploaded_resume_file = request.FILES['uploaded_resume_file']

            submit_review = request.POST.get('submit_for_review') == '1'
            if submit_review:
                profile.review_status = StudentResumeProfile.ReviewStatus.SUBMITTED_FOR_REVIEW

            compiled_text = profile.compile_ats_text()
            profile.resume_text = compiled_text
            profile.save()

            jd_text = request.POST.get('jd_text', '').strip()
            report = CareerPrepService.analyze_resume_and_jd(request.user, compiled_text, jd_text)
            readiness = JobReadinessService.evaluate_student(request.user)
            if submit_review:
                for staff in CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER], is_active=True):
                    NotificationService.notify(
                        user=staff,
                        category=Notification.Category.JOB,
                        title="Resume Submitted for Trainer Review",
                        message=f"{request.user.email} submitted their structured resume for feedback.",
                        action_url="/interviews/resumes/review/",
                    )
            messages.success(request, "Structured resume saved, compiled for ATS PDF export, and analyzed!")
        else:
            profile.skills = request.POST.get('skills', profile.skills).strip()
            profile.education = request.POST.get('education', profile.education).strip()
            exp_raw = request.POST.get('experience_years', '0').strip() or '0'
            try:
                profile.experience_years = Decimal(exp_raw)
            except Exception:
                profile.experience_years = Decimal('0.0')
            profile.experience_summary = request.POST.get('experience_summary', profile.experience_summary).strip()
            profile.target_role = request.POST.get('target_role', profile.target_role).strip()
            if request.FILES.get('uploaded_resume_file'):
                profile.uploaded_resume_file = request.FILES['uploaded_resume_file']
            profile.save()

            resume_text = request.POST.get('resume_text', profile.resume_text).strip()
            jd_text = request.POST.get('jd_text', '').strip()
            report = CareerPrepService.analyze_resume_and_jd(request.user, resume_text, jd_text)
            readiness = JobReadinessService.evaluate_student(request.user)
            messages.success(request, "Career profile & resume analysis updated successfully!")

    return render(request, 'interviews/career_prep.html', {
        'profile': profile,
        'student_profile': sp,
        'readiness': readiness,
        'report': report,
        'education_entries_text': _format_pipe_lines(profile.education_entries, ['degree', 'institution', 'period', 'score']),
        'projects_text': _format_pipe_lines(profile.projects, ['title', 'tech_stack', 'summary', 'link']),
        'certifications_text': _format_pipe_lines(profile.certifications, ['title', 'issuer', 'year']),
        'experience_entries_text': _format_pipe_lines(profile.experience_entries, ['role', 'company', 'period', 'highlights']),
    })


@login_required
def download_resume_pdf_view(request, student_id=None):
    """Generates and downloads the student's structured ATS-compliant PDF resume."""
    if student_id is None:
        target_user = request.user
    else:
        if request.user.id != student_id and not (request.user.is_trainer or request.user.is_administrator):
            return HttpResponse("Unauthorized", status=403)
        target_user = get_object_or_404(CustomUser, id=student_id)

    profile, _ = StudentResumeProfile.objects.get_or_create(student=target_user)
    pdf_bytes = generate_ats_resume_pdf(profile)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Resume_{target_user.username}.pdf"'
    return response


@trainer_required
def trainer_resume_review_list_view(request):
    """Trainer & Admin resume review queue with feedback and approval status."""
    if request.method == 'POST':
        profile = get_object_or_404(StudentResumeProfile, id=request.POST.get('profile_id'))
        new_status = request.POST.get('review_status', profile.review_status)
        feedback = request.POST.get('trainer_feedback', '').strip()
        if new_status in {c[0] for c in StudentResumeProfile.ReviewStatus.choices}:
            profile.review_status = new_status
        profile.trainer_feedback = feedback
        profile.reviewed_by = request.user
        profile.reviewed_at = timezone.now()
        profile.save()
        NotificationService.notify(
            user=profile.student,
            category=Notification.Category.JOB,
            title=f"Resume Review Update: {profile.get_review_status_display()}",
            message=feedback or f"Your trainer reviewed your resume ({profile.get_review_status_display()}).",
            action_url="/interviews/career/",
            send_email=True,
            created_by=request.user,
        )
        messages.success(request, f"Saved resume feedback for {profile.student.email}.")
        return redirect('interviews:resume_reviews')

    profiles = StudentResumeProfile.objects.select_related('student').order_by('-review_status', '-updated_at')
    return render(request, 'interviews/trainer_resume_reviews.html', {
        'profiles': profiles,
        'review_statuses': StudentResumeProfile.ReviewStatus.choices,
    })


@trainer_required
def create_job_opportunity_view(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        company_name = request.POST.get('company_name', '').strip()
        location = request.POST.get('location', 'Bengaluru / Remote').strip()
        experience_required = request.POST.get('experience_required', '0-2 Years').strip()
        educational_qualifications = request.POST.get('educational_qualifications', 'Any Graduate / B.Tech / MCA').strip()
        required_skills = request.POST.get('required_skills', '').strip()
        salary_info = request.POST.get('salary_info', '').strip()
        deadline_raw = request.POST.get('application_deadline', '').strip()
        description = request.POST.get('description', '').strip()
        eligibility_criteria = request.POST.get('eligibility_criteria', '').strip()
        apply_url = request.POST.get('apply_url', '').strip()
        company_website = request.POST.get('company_website', '').strip()
        min_score = request.POST.get('min_interview_score', '60').strip() or '60'
        is_active = request.POST.get('is_active', 'on') == 'on'

        if not title or not company_name or not description or not apply_url:
            messages.error(request, "Please fill all required job fields.")
        else:
            deadline = date.fromisoformat(deadline_raw) if deadline_raw else None
            job = JobOpportunity.objects.create(
                title=title,
                company_name=company_name,
                location=location,
                experience_required=experience_required,
                educational_qualifications=educational_qualifications,
                required_skills=required_skills,
                salary_info=salary_info,
                application_deadline=deadline,
                description=description,
                eligibility_criteria=eligibility_criteria,
                apply_url=apply_url,
                company_website=company_website,
                min_interview_score=Decimal(min_score),
                is_active=is_active,
                created_by=request.user,
            )
            notified = notify_eligible_students_for_job(job) if job.is_active else 0
            messages.success(request, f"Job opportunity '{title}' at {company_name} saved! Notified {notified} eligible student(s).")
            return redirect('interviews:jobs')

    return render(request, 'interviews/job_form.html', {'editing': False})


@trainer_required
def edit_job_opportunity_view(request, job_id):
    job = get_object_or_404(JobOpportunity, id=job_id)
    if request.method == 'POST':
        job.title = request.POST.get('title', job.title).strip()
        job.company_name = request.POST.get('company_name', job.company_name).strip()
        job.location = request.POST.get('location', job.location).strip()
        job.experience_required = request.POST.get('experience_required', job.experience_required).strip()
        job.educational_qualifications = request.POST.get('educational_qualifications', job.educational_qualifications).strip()
        job.required_skills = request.POST.get('required_skills', job.required_skills).strip()
        job.salary_info = request.POST.get('salary_info', job.salary_info).strip()
        deadline_raw = request.POST.get('application_deadline', '').strip()
        job.application_deadline = date.fromisoformat(deadline_raw) if deadline_raw else None
        job.description = request.POST.get('description', job.description).strip()
        job.eligibility_criteria = request.POST.get('eligibility_criteria', job.eligibility_criteria).strip()
        job.apply_url = request.POST.get('apply_url', job.apply_url).strip()
        job.company_website = request.POST.get('company_website', job.company_website).strip()
        min_score = request.POST.get('min_interview_score', str(job.min_interview_score)).strip() or '60'
        job.min_interview_score = Decimal(min_score)
        job.is_active = request.POST.get('is_active') == 'on'
        job.save()
        messages.success(request, f"Updated job opportunity '{job.title}'.")
        return redirect('interviews:jobs')

    return render(request, 'interviews/job_form.html', {'job': job, 'editing': True})


@trainer_required
def toggle_job_publish_view(request, job_id):
    if request.method == 'POST':
        job = get_object_or_404(JobOpportunity, id=job_id)
        job.is_active = not job.is_active
        job.save()
        state = "published" if job.is_active else "unpublished"
        messages.success(request, f"Job '{job.title}' has been {state}.")
    return redirect('interviews:jobs')


@trainer_required
def delete_job_opportunity_view(request, job_id):
    if request.method == 'POST':
        job = get_object_or_404(JobOpportunity, id=job_id)
        title = job.title
        job.delete()
        messages.success(request, f"Deleted job opportunity '{title}'.")
    return redirect('interviews:jobs')


@trainer_required
def manage_readiness_view(request):
    """Admin/Trainer management for Job Readiness criteria, Interview Rubric weights, and student review."""
    criteria = JobReadinessCriteria.get_active()
    eval_cfg = EvaluationConfig.get_active()

    if request.method == 'POST':
        form_type = request.POST.get('form_type')
        if form_type == 'criteria':
            criteria.min_course_completion_pct = Decimal(request.POST.get('min_course_completion_pct', '75'))
            criteria.min_mock_interview_score = Decimal(request.POST.get('min_mock_interview_score', '60'))
            criteria.min_assignments_completed = int(request.POST.get('min_assignments_completed', '0'))
            criteria.min_quiz_score_pct = Decimal(request.POST.get('min_quiz_score_pct', '50'))
            criteria.require_resume = request.POST.get('require_resume') == 'on'
            criteria.require_soft_skills_assessment = request.POST.get('require_soft_skills_assessment') == 'on'
            criteria.min_soft_skills_score = Decimal(request.POST.get('min_soft_skills_score', '60'))
            criteria.require_technical_clearance = request.POST.get('require_technical_clearance') == 'on'
            criteria.auto_mark_pending_review = request.POST.get('auto_mark_pending_review') == 'on'
            criteria.updated_by = request.user
            criteria.save()

            eval_cfg.passing_score = Decimal(request.POST.get('passing_score', '60'))
            eval_cfg.max_retakes = int(request.POST.get('max_retakes', '5'))
            eval_cfg.retake_cooldown_hours = int(request.POST.get('retake_cooldown_hours', '0'))
            eval_cfg.technical_weight = int(request.POST.get('technical_weight', '30'))
            eval_cfg.problem_solving_weight = int(request.POST.get('problem_solving_weight', '25'))
            eval_cfg.coding_weight = int(request.POST.get('coding_weight', '20'))
            eval_cfg.communication_weight = int(request.POST.get('communication_weight', '15'))
            eval_cfg.explanation_weight = int(request.POST.get('explanation_weight', '10'))
            eval_cfg.updated_by = request.user
            eval_cfg.save()

            # Re-evaluate all students after criteria update
            for stu in CustomUser.objects.filter(role=CustomUser.Role.STUDENT):
                JobReadinessService.evaluate_student(stu)
            messages.success(request, "Updated configurable Job Readiness criteria & Interview rubric settings.")

        elif form_type == 'review_student':
            student_id = request.POST.get('student_id')
            student = get_object_or_404(CustomUser, id=student_id, role=CustomUser.Role.STUDENT)
            readiness = JobReadinessService.evaluate_student(student)
            action = request.POST.get('review_action', 'APPROVE')
            notes = request.POST.get('review_notes', '').strip()
            if action == 'RESET_AUTO':
                readiness.is_manual_override = False
                readiness.reviewed_by = request.user
                readiness.reviewed_at = timezone.now()
                readiness.review_notes = notes
                readiness.save()
                JobReadinessService.evaluate_student(student, force_recalculate=True)
            else:
                new_status = (
                    StudentJobReadiness.Status.ELIGIBLE
                    if action == 'APPROVE'
                    else StudentJobReadiness.Status.NOT_ELIGIBLE
                )
                readiness.status = new_status
                readiness.is_manual_override = True
                readiness.reviewed_by = request.user
                readiness.reviewed_at = timezone.now()
                readiness.review_notes = notes
                if new_status == StudentJobReadiness.Status.ELIGIBLE:
                    readiness.technical_cleared = True
                readiness.save()
                CareerNotification.objects.create(
                    user=student,
                    title=f"Job Readiness Status Updated: {readiness.get_status_display()}",
                    message=notes or f"Your trainer/administrator updated your career readiness status to {readiness.get_status_display()}.",
                    link_url='/interviews/jobs/',
                    notification_type='READINESS_REVIEW',
                )
            messages.success(request, f"Updated readiness status for {student.email}.")

        return redirect('interviews:manage_readiness')

    students = CustomUser.objects.filter(role=CustomUser.Role.STUDENT).order_by('email')
    student_rows = [JobReadinessService.evaluate_student(stu) for stu in students]
    applications = JobApplication.objects.select_related('student', 'job').all()[:30]

    return render(request, 'interviews/manage_readiness.html', {
        'criteria': criteria,
        'eval_cfg': eval_cfg,
        'student_rows': student_rows,
        'applications': applications,
        'application_statuses': JobApplication.Status.choices,
    })


@login_required
def mentorship_hub_view(request):
    """1-on-1 Career Mentorship booking portal for students."""
    today = timezone.localdate()
    available_slots = MentorshipSlot.objects.filter(
        is_active=True, is_booked=False, slot_date__gte=today
    ).select_related('trainer').order_by('slot_date', 'start_time')

    if request.method == 'POST':
        slot_id = request.POST.get('slot_id', '').strip()
        topic = request.POST.get('topic', MentorshipBooking.Topic.TECHNICAL_PREP)
        student_notes = request.POST.get('student_notes', '').strip()

        slot = MentorshipSlot.objects.filter(id=slot_id, is_active=True, is_booked=False).first() if slot_id else None
        if not slot:
            messages.error(request, "Please select an available mentorship slot. That slot may already be booked.")
            return redirect('interviews:mentorship_hub')

        slot.is_booked = True
        slot.save(update_fields=['is_booked'])

        booking = MentorshipBooking.objects.create(
            student=request.user,
            slot=slot,
            trainer=slot.trainer,
            topic=topic,
            student_notes=student_notes,
        )
        NotificationService.notify(
            user=slot.trainer,
            category=Notification.Category.LIVE_CLASS,
            title=f"New 1-on-1 Mentorship Request ({booking.get_topic_display()})",
            message=f"{request.user.email} booked {slot.slot_date} at {slot.start_time.strftime('%I:%M %p')}.",
            action_url="/interviews/mentorship/manage/",
        )
        messages.success(request, f"Booked 1-on-1 mentorship session for {slot.slot_date} at {slot.start_time.strftime('%I:%M %p')}.")
        return redirect('interviews:mentorship_hub')

    my_bookings = MentorshipBooking.objects.filter(student=request.user).select_related('slot', 'trainer')
    return render(request, 'interviews/mentorship_hub.html', {
        'available_slots': available_slots,
        'my_bookings': my_bookings,
        'topics': MentorshipBooking.Topic.choices,
    })


@trainer_required
def manage_mentorship_view(request):
    """Trainer & Admin portal to publish availability slots and approve/review 1-on-1 bookings."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'create_slot':
            topic_focus = request.POST.get('topic_focus', '1-on-1 Career & Technical Mentorship').strip()
            slot_date = date.fromisoformat(request.POST.get('slot_date'))
            start_time = time.fromisoformat(request.POST.get('start_time'))
            duration = int(request.POST.get('duration_minutes', '30') or '30')
            meeting_link = request.POST.get('meeting_link', '').strip()
            MentorshipSlot.objects.create(
                trainer=request.user,
                topic_focus=topic_focus[:150],
                slot_date=slot_date,
                start_time=start_time,
                duration_minutes=max(15, duration),
                meeting_link=meeting_link,
            )
            messages.success(request, f"Published mentorship availability on {slot_date} at {start_time.strftime('%I:%M %p')}.")

        elif action == 'delete_slot':
            slot = get_object_or_404(MentorshipSlot, id=request.POST.get('slot_id'))
            if not (request.user.is_administrator or slot.trainer == request.user):
                messages.error(request, "You are not authorized to delete this mentorship slot.")
            elif slot.is_booked:
                messages.error(request, "Cannot delete a booked mentorship slot; cancel the booking first.")
            else:
                slot.delete()
                messages.success(request, "Mentorship availability slot removed.")

        elif action == 'update_booking':
            booking = get_object_or_404(MentorshipBooking, id=request.POST.get('booking_id'))
            new_status = request.POST.get('status', booking.status)
            feedback = request.POST.get('trainer_feedback', '').strip()
            if new_status in {c[0] for c in MentorshipBooking.Status.choices}:
                booking.status = new_status
                if new_status == MentorshipBooking.Status.CANCELLED and booking.slot:
                    booking.slot.is_booked = False
                    booking.slot.save(update_fields=['is_booked'])
            booking.trainer_feedback = feedback
            booking.save()
            NotificationService.notify(
                user=booking.student,
                category=Notification.Category.LIVE_CLASS,
                title=f"Mentorship Update: {booking.get_status_display()}",
                message=feedback or f"Your 1-on-1 {booking.get_topic_display()} session status is now {booking.get_status_display()}.",
                action_url="/interviews/mentorship/",
                send_email=True,
                created_by=request.user,
            )
            messages.success(request, f"Updated mentorship session for {booking.student.email}.")
        return redirect('interviews:manage_mentorship')

    slots = MentorshipSlot.objects.filter(trainer=request.user) if not request.user.is_administrator else MentorshipSlot.objects.all()
    bookings = MentorshipBooking.objects.select_related('student', 'slot', 'trainer').all()[:30]
    return render(request, 'interviews/mentorship_manage.html', {
        'slots': slots[:20],
        'bookings': bookings,
        'statuses': MentorshipBooking.Status.choices,
    })

