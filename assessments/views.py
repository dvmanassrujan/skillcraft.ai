import json
import random
from datetime import timedelta
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponseForbidden, JsonResponse, HttpResponseBadRequest
from django.utils import timezone

from .models import (
    Assignment,
    AssignmentSubmission,
    Quiz,
    QuizQuestion,
    QuizAttempt,
    PracticalProject,
    ProjectMilestone,
    StudentProjectSubmission,
    CodingAssessment,
    CodingProblem,
    CodingAssessmentAttempt,
)
from courses.models import Course
from interviews.services import CodeExecutionService
from core.notifications import NotificationService
from core.models import Notification
from .forms import (
    AssignmentCreateForm,
    AssignmentSubmissionForm,
    GradeSubmissionForm,
    QuizCreateForm,
    QuizQuestionForm,
    PracticalProjectForm,
    StudentProjectSubmissionForm,
)
from enrollments.models import Enrollment
from accounts.permissions import trainer_required


@login_required
def assignment_list_view(request):
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    if is_staff_role:
        assignments = Assignment.objects.all().select_related('course').order_by('-created_at')
        submission_map = {}
    else:
        enrolled_course_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        assignments = Assignment.objects.filter(course_id__in=enrolled_course_ids).select_related('course').order_by('-created_at')
        submission_map = {
            sub.assignment_id: sub
            for sub in AssignmentSubmission.objects.filter(student=request.user, assignment__in=assignments)
        }

    assignment_rows = [
        {'assignment': a, 'submission': submission_map.get(a.id)}
        for a in assignments
    ]
    return render(request, 'assessments/assignment_list.html', {
        'assignments': assignments,
        'assignment_rows': assignment_rows,
        'is_trainer': is_staff_role,
    })


@trainer_required
def create_assignment_view(request):
    if request.method == 'POST':
        form = AssignmentCreateForm(request.POST, request.FILES)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.created_by = request.user
            assignment.save()
            messages.success(request, f"Assignment '{assignment.title}' created!")
            return redirect('assessments:assignment_list')
    else:
        form = AssignmentCreateForm()
    return render(request, 'assessments/assignment_form.html', {'form': form, 'editing': False})


@trainer_required
def edit_assignment_view(request, assignment_id):
    assignment = get_object_or_404(Assignment, id=assignment_id)
    if request.method == 'POST':
        form = AssignmentCreateForm(request.POST, request.FILES, instance=assignment)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated assignment '{assignment.title}'.")
            return redirect('assessments:assignment_list')
    else:
        form = AssignmentCreateForm(instance=assignment)
    return render(request, 'assessments/assignment_form.html', {'form': form, 'assignment': assignment, 'editing': True})


def _can_manage_assessment_course(user, course, creator=None) -> bool:
    from courses.services import InstructorAccessService
    return bool(
        user.is_administrator
        or creator == user
        or InstructorAccessService.has_course_permission(user, course, permission='edit_content')
    )


@trainer_required
def delete_assignment_view(request, assignment_id):
    if request.method != 'POST':
        return redirect('assessments:assignment_list')
    assignment = get_object_or_404(Assignment.objects.select_related('course'), id=assignment_id)
    if not _can_manage_assessment_course(request.user, assignment.course, assignment.created_by):
        messages.error(request, "You are not authorized to delete this assignment.")
        return redirect('assessments:assignment_list')
    title = assignment.title
    assignment.delete()
    messages.success(request, f"Assignment '{title}' deleted.")
    return redirect('assessments:assignment_list')


@login_required
def assignment_detail_view(request, assignment_id):
    assignment = get_object_or_404(Assignment, id=assignment_id)
    is_staff_role = request.user.is_administrator or (request.user.is_trainer and assignment.course.trainer == request.user) or request.user.is_trainer

    is_authorized = (
        is_staff_role or
        Enrollment.objects.filter(user=request.user, course=assignment.course, is_active=True).exists()
    )
    if not is_authorized:
        messages.error(request, "Enrollment required to access this assignment.")
        return redirect('courses:detail', slug=assignment.course.slug)

    from courses.services import DripContentService
    unlocked, _, lock_reason = DripContentService.is_assessment_unlocked(request.user, assignment, assignment.course)
    if not unlocked:
        messages.warning(request, f"Assignment locked: {lock_reason}")
        return redirect('courses:detail', slug=assignment.course.slug)

    submission = AssignmentSubmission.objects.filter(assignment=assignment, student=request.user).first()
    trainer_submissions = (
        assignment.submissions.select_related('student').all()
        if (request.user.is_trainer or request.user.is_administrator)
        else None
    )

    can_submit = (
        submission is None
        or assignment.allow_resubmission
        or submission.resubmission_requested
        or not submission.is_graded
    )

    if request.method == 'POST':
        if not can_submit:
            messages.error(request, "Resubmission is locked for this graded assignment.")
            return redirect('assessments:assignment_detail', assignment_id=assignment.id)

        form = AssignmentSubmissionForm(request.POST, request.FILES, instance=submission)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.assignment = assignment
            sub.student = request.user
            if submission:
                sub.submission_count = (submission.submission_count or 1) + 1
                sub.resubmission_requested = False
                sub.is_graded = False
            sub.save()
            messages.success(request, "Assignment submitted successfully! Your trainer will review and grade it.")
            return redirect('assessments:assignment_detail', assignment_id=assignment.id)
    else:
        form = AssignmentSubmissionForm(instance=submission)

    return render(request, 'assessments/assignment_detail.html', {
        'assignment': assignment,
        'submission': submission,
        'form': form,
        'can_submit': can_submit,
        'trainer_submissions': trainer_submissions,
        'is_trainer': request.user.is_trainer or request.user.is_administrator,
    })


@trainer_required
def grade_submission_view(request, submission_id):
    submission = get_object_or_404(AssignmentSubmission, id=submission_id)
    from courses.services import InstructorAccessService
    if not InstructorAccessService.has_course_permission(request.user, submission.assignment.course, permission='grade', module=submission.assignment.module):
        return HttpResponseForbidden("Not authorized to evaluate submissions for this course.")
    if request.method == 'POST':
        form = GradeSubmissionForm(request.POST, instance=submission, max_marks=submission.assignment.max_marks)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.is_graded = not sub.resubmission_requested
            sub.graded_by = request.user
            sub.save()
            from progress.competencies import CompetencyService
            from core.notifications import NotificationService
            from core.models import Notification
            from core.automation import N8nAutomationService

            CompetencyService.recalculate_for_student_course(sub.student, submission.assignment.course)
            InstructorAccessService.log_activity(submission.assignment.course, request.user, 'Graded Assignment', f'{submission.assignment.title} for {sub.student.email}')

            if sub.resubmission_requested:
                notif_title = f"Resubmission Requested: {submission.assignment.title}"
                notif_msg = f"Your trainer reviewed Attempt #{sub.submission_count} and requested a revision. Feedback: {sub.trainer_feedback[:240]}"
            else:
                notif_title = f"Assignment Graded ({sub.marks_obtained}/{submission.assignment.max_marks}): {submission.assignment.title}"
                notif_msg = sub.trainer_feedback[:240] or "Your assignment submission has been graded."

            NotificationService.notify(
                user=sub.student,
                category=Notification.Category.ASSIGNMENT,
                title=notif_title[:200],
                message=notif_msg,
                action_url=f"/assessments/assignments/{submission.assignment_id}/",
                send_email=True,
                created_by=request.user,
            )
            N8nAutomationService.emit(
                'assignment.evaluated',
                f"assignment_eval:{sub.id}:attempt_{sub.submission_count}:{'resub' if sub.resubmission_requested else sub.marks_obtained}",
                {
                    'submission_id': sub.id,
                    'assignment_title': submission.assignment.title,
                    'course_title': submission.assignment.course.title,
                    'student_email': sub.student.email,
                    'whatsapp_number': sub.student.effective_whatsapp_number,
                    'marks_obtained': sub.marks_obtained,
                    'max_marks': submission.assignment.max_marks,
                    'resubmission_requested': sub.resubmission_requested,
                },
            )
            messages.success(request, f"Evaluation saved for {submission.student.email}!")
            return redirect('assessments:assignment_detail', assignment_id=submission.assignment_id)
    else:
        form = GradeSubmissionForm(instance=submission, max_marks=submission.assignment.max_marks)

    return render(request, 'assessments/grade_submission.html', {'submission': submission, 'form': form})


@login_required
def project_list_view(request):
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    domain_filter = request.GET.get('domain', '').strip()

    if is_staff_role:
        projects = PracticalProject.objects.all().select_related('course').prefetch_related('milestones')
        sub_map = {}
    else:
        enrolled_course_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        projects = PracticalProject.objects.filter(course_id__in=enrolled_course_ids).select_related('course').prefetch_related('milestones')
        sub_map = {
            sub.project_id: sub
            for sub in StudentProjectSubmission.objects.filter(student=request.user, project__in=projects)
        }

    if domain_filter:
        projects = projects.filter(domain=domain_filter)

    rows = [{'project': p, 'submission': sub_map.get(p.id)} for p in projects]
    return render(request, 'assessments/project_list.html', {
        'project_rows': rows,
        'domains': PracticalProject.Domain.choices,
        'selected_domain': domain_filter,
        'is_trainer': is_staff_role,
    })


@trainer_required
def create_project_view(request):
    if request.method == 'POST':
        form = PracticalProjectForm(request.POST)
        milestones_raw = request.POST.get('milestones_text', '').strip()
        if form.is_valid():
            project = form.save(commit=False)
            project.created_by = request.user
            project.save()
            lines = [ln.strip() for ln in milestones_raw.splitlines() if ln.strip()]
            if not lines:
                lines = [
                    'Requirement Analysis & Environment Setup',
                    'Core Implementation & Pipeline Integration',
                    'Testing, Edge-Case Handling & Documentation',
                ]
            weight = max(1, 100 // len(lines))
            for idx, title in enumerate(lines, 1):
                ProjectMilestone.objects.create(
                    project=project, order=idx, title=title[:200], weight_pct=weight
                )
            messages.success(request, f"Practical project '{project.title}' with {len(lines)} milestone(s) created!")
            return redirect('assessments:project_detail', project_id=project.id)
    else:
        form = PracticalProjectForm()
    return render(request, 'assessments/project_form.html', {'form': form})


@login_required
def project_detail_view(request, project_id):
    project = get_object_or_404(PracticalProject.objects.select_related('course').prefetch_related('milestones'), id=project_id)
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    is_authorized = (
        is_staff_role
        or Enrollment.objects.filter(user=request.user, course=project.course, is_active=True).exists()
    )
    if not is_authorized:
        messages.error(request, "Enrollment required to access this practical project.")
        return redirect('courses:detail', slug=project.course.slug)

    submission, _ = StudentProjectSubmission.objects.get_or_create(project=project, student=request.user)
    trainer_submissions = project.submissions.select_related('student').all() if is_staff_role else None

    if request.method == 'POST':
        action = request.POST.get('action', 'submit_student')
        if action == 'review_project' and is_staff_role:
            sub_id = request.POST.get('submission_id')
            target_sub = get_object_or_404(StudentProjectSubmission, id=sub_id, project=project)
            target_sub.status = request.POST.get('status', target_sub.status)
            marks_raw = request.POST.get('marks_obtained', '').strip()
            target_sub.marks_obtained = int(marks_raw) if marks_raw else target_sub.marks_obtained
            target_sub.trainer_feedback = request.POST.get('trainer_feedback', '').strip()
            target_sub.save()
            from progress.competencies import CompetencyService
            CompetencyService.recalculate_for_student_course(target_sub.student, project.course)
            messages.success(request, f"Reviewed project submission for {target_sub.student.email}.")
            return redirect('assessments:project_detail', project_id=project.id)

        form = StudentProjectSubmissionForm(request.POST, request.FILES, instance=submission)
        if form.is_valid():
            sub = form.save(commit=False)
            selected_milestone_ids = request.POST.getlist('completed_milestones')
            valid_ms = project.milestones.filter(id__in=selected_milestone_ids)
            sub.status = StudentProjectSubmission.Status.SUBMITTED if request.POST.get('mark_submitted') == '1' else StudentProjectSubmission.Status.IN_PROGRESS
            sub.save()
            sub.completed_milestones.set(valid_ms)
            sub.recalculate_completion()
            messages.success(request, f"Project progress updated ({sub.completion_pct}% milestones complete).")
            return redirect('assessments:project_detail', project_id=project.id)
    else:
        form = StudentProjectSubmissionForm(instance=submission)

    completed_ids = set(submission.completed_milestones.values_list('id', flat=True))
    return render(request, 'assessments/project_detail.html', {
        'project': project,
        'submission': submission,
        'form': form,
        'completed_ids': completed_ids,
        'is_trainer': is_staff_role,
        'trainer_submissions': trainer_submissions,
        'statuses': StudentProjectSubmission.Status.choices,
    })


@trainer_required
def delete_project_view(request, project_id):
    if request.method != 'POST':
        return redirect('assessments:project_list')
    project = get_object_or_404(PracticalProject.objects.select_related('course'), id=project_id)
    if not _can_manage_assessment_course(request.user, project.course, project.created_by):
        messages.error(request, "You are not authorized to delete this practical project.")
        return redirect('assessments:project_list')
    title = project.title
    project.delete()
    messages.success(request, f"Practical project '{title}' deleted.")
    return redirect('assessments:project_list')


@login_required
def quiz_list_view(request):
    if request.user.is_trainer or request.user.is_administrator:
        quizzes = Quiz.objects.all().select_related('course')
    else:
        enrolled_course_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        from django.db.models import Q
        quizzes = Quiz.objects.filter(
            Q(course_id__in=enrolled_course_ids) | Q(is_diagnostic=True)
        ).select_related('course').distinct()

    return render(request, 'assessments/quiz_list.html', {
        'quizzes': quizzes,
        'is_trainer': request.user.is_trainer or request.user.is_administrator,
    })


@trainer_required
def create_quiz_view(request):
    from courses.services import InstructorAccessService
    courses_qs = InstructorAccessService.accessible_courses_queryset(request.user)
    if request.method == 'POST':
        form = QuizCreateForm(request.POST)
        form.fields['course'].queryset = courses_qs
        if form.is_valid():
            quiz = form.save()
            InstructorAccessService.log_activity(quiz.course, request.user, 'Created Timed Exam / Quiz', quiz.title)
            messages.success(request, f"Exam '{quiz.title}' created. Add questions below.")
            return redirect('assessments:manage_quiz', quiz_id=quiz.id)
    else:
        form = QuizCreateForm()
        form.fields['course'].queryset = courses_qs
    return render(request, 'assessments/create_quiz.html', {'form': form})


@trainer_required
def manage_quiz_view(request, quiz_id):
    from courses.services import InstructorAccessService
    quiz = get_object_or_404(Quiz.objects.select_related('course'), id=quiz_id)
    if not _can_manage_assessment_course(request.user, quiz.course):
        messages.error(request, "You are not authorized to manage questions for this exam.")
        return redirect('assessments:quiz_list')

    if request.method == 'POST':
        action = request.POST.get('action', 'add_question')
        if action == 'update_quiz':
            quiz_form = QuizCreateForm(request.POST, instance=quiz)
            quiz_form.fields['course'].queryset = InstructorAccessService.accessible_courses_queryset(request.user)
            if quiz_form.is_valid():
                quiz_form.save()
                messages.success(request, f"Updated exam settings for '{quiz.title}'.")
                return redirect('assessments:manage_quiz', quiz_id=quiz.id)
            q_form = QuizQuestionForm()
        elif action == 'delete_question':
            q = get_object_or_404(QuizQuestion, id=request.POST.get('question_id'), quiz=quiz)
            q.delete()
            messages.info(request, "Question removed from exam.")
            return redirect('assessments:manage_quiz', quiz_id=quiz.id)
        else:
            q_form = QuizQuestionForm(request.POST)
            quiz_form = QuizCreateForm(instance=quiz)
            if q_form.is_valid():
                question = q_form.save(commit=False)
                question.quiz = quiz
                question.save()
                messages.success(request, f"Added Question #{question.order} to '{quiz.title}'.")
                return redirect('assessments:manage_quiz', quiz_id=quiz.id)
    else:
        quiz_form = QuizCreateForm(instance=quiz)
        quiz_form.fields['course'].queryset = InstructorAccessService.accessible_courses_queryset(request.user)
        next_order = (quiz.questions.order_by('-order').values_list('order', flat=True).first() or 0) + 1
        q_form = QuizQuestionForm(initial={'order': next_order, 'marks': 1})

    questions = quiz.questions.all().order_by('order', 'id')
    return render(request, 'assessments/manage_quiz.html', {
        'quiz': quiz,
        'quiz_form': quiz_form,
        'q_form': q_form,
        'questions': questions,
    })


@trainer_required
def delete_quiz_view(request, quiz_id):
    if request.method != 'POST':
        return redirect('assessments:quiz_list')
    quiz = get_object_or_404(Quiz.objects.select_related('course'), id=quiz_id)
    if not _can_manage_assessment_course(request.user, quiz.course):
        messages.error(request, "You are not authorized to delete this quiz.")
        return redirect('assessments:quiz_list')
    title = quiz.title
    quiz.delete()
    messages.success(request, f"Quiz '{title}' deleted.")
    return redirect('assessments:quiz_list')


@login_required
def quiz_attempt_view(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)

    # Authorization (diagnostic readiness quizzes are open before enrollment)
    is_authorized = (
        quiz.is_diagnostic or
        request.user.is_administrator or
        (request.user.is_trainer and quiz.course.trainer == request.user) or
        Enrollment.objects.filter(user=request.user, course=quiz.course, is_active=True).exists()
    )
    if not is_authorized:
        messages.error(request, "Enrollment required to take this quiz.")
        return redirect('courses:detail', slug=quiz.course.slug)

    if not quiz.is_diagnostic:
        from courses.services import DripContentService
        unlocked, _, lock_reason = DripContentService.is_assessment_unlocked(request.user, quiz, quiz.course)
        if not unlocked:
            messages.warning(request, f"Quiz locked: {lock_reason}")
            return redirect('courses:detail', slug=quiz.course.slug)

    questions = quiz.questions.all().order_by('order')
    session_key = f'quiz_start_{quiz.id}'
    now_ts = int(timezone.now().timestamp())
    limit_seconds = max(60, int(quiz.time_limit_minutes or 20) * 60)

    if request.method == 'POST':
        request.session.pop(session_key, None)
        score = 0
        total_marks = 0
        answers_summary = {}

        for question in questions:
            total_marks += question.marks
            user_choice = request.POST.get(f"question_{question.id}")
            is_correct = (user_choice == question.correct_option)
            if is_correct:
                score += question.marks

            answers_summary[str(question.id)] = {
                'selected': user_choice,
                'correct': question.correct_option,
                'is_correct': is_correct,
                'explanation': question.explanation
            }

        percentage = (Decimal(score) / Decimal(total_marks) * Decimal('100.0')) if total_marks > 0 else Decimal('0.0')
        passed = percentage >= quiz.pass_percentage

        attempt = QuizAttempt.objects.create(
            quiz=quiz,
            student=request.user,
            score=score,
            total_marks=total_marks,
            percentage=round(percentage, 2),
            passed=passed,
            answers_summary=answers_summary
        )
        if not quiz.is_diagnostic:
            from progress.competencies import CompetencyService
            CompetencyService.recalculate_for_student_course(request.user, quiz.course)
        from core.audit import AuditService
        AuditService.log(
            'QUIZ_SUBMITTED',
            actor=request.user,
            request=request,
            target_type='QuizAttempt',
            target_id=str(attempt.id),
            metadata={'quiz_id': quiz.id, 'score': score, 'total_marks': total_marks, 'passed': passed},
        )

        auto_note = " (Time limit reached — submitted automatically)" if request.POST.get('auto_submitted') == '1' else ""
        messages.success(request, f"Quiz completed{auto_note}! You scored {score}/{total_marks} ({round(percentage, 1)}%)")
        return redirect('assessments:quiz_result', attempt_id=attempt.id)

    started_ts = request.session.get(session_key)
    if not started_ts:
        started_ts = now_ts
        request.session[session_key] = started_ts
    elapsed = max(0, now_ts - int(started_ts))
    remaining_seconds = max(0, limit_seconds - elapsed)

    return render(request, 'assessments/quiz_attempt.html', {
        'quiz': quiz,
        'questions': questions,
        'remaining_seconds': remaining_seconds,
    })


@login_required
def quiz_result_view(request, attempt_id):
    attempt = get_object_or_404(QuizAttempt, id=attempt_id)
    if attempt.student != request.user and not request.user.is_trainer and not request.user.is_administrator:
        return HttpResponseForbidden("Unauthorized")

    questions = attempt.quiz.questions.select_related('recommended_course').all().order_by('order')
    review_data = []
    weak_topics = []
    recommended_courses = []
    seen_rec_ids = set()
    for q in questions:
        ans_info = attempt.answers_summary.get(str(q.id), {})
        is_ok = ans_info.get('is_correct', False)
        if not is_ok:
            if q.topic_tag and q.topic_tag not in weak_topics:
                weak_topics.append(q.topic_tag)
            if q.recommended_course and q.recommended_course_id not in seen_rec_ids:
                recommended_courses.append(q.recommended_course)
                seen_rec_ids.add(q.recommended_course_id)
        review_data.append({
            'question': q,
            'selected': ans_info.get('selected', 'None'),
            'correct': ans_info.get('correct', q.correct_option),
            'is_correct': is_ok,
            'explanation': ans_info.get('explanation') or q.explanation,
        })

    return render(request, 'assessments/quiz_result.html', {
        'attempt': attempt,
        'review_data': review_data,
        'weak_topics': weak_topics,
        'recommended_courses': recommended_courses,
    })


@login_required
def coding_assessment_list_view(request):
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    if is_staff_role:
        assessments = CodingAssessment.objects.all().select_related('course')
        my_attempts = CodingAssessmentAttempt.objects.filter(student=request.user, is_submitted=True).select_related('assessment')
    else:
        enrolled_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        assessments = CodingAssessment.objects.filter(course_id__in=enrolled_ids, is_published=True).select_related('course')
        my_attempts = CodingAssessmentAttempt.objects.filter(student=request.user, is_submitted=True).select_related('assessment')

    return render(request, 'assessments/coding_list.html', {
        'assessments': assessments,
        'my_attempts': my_attempts,
        'is_trainer': is_staff_role,
    })


@trainer_required
def create_coding_assessment_view(request):
    courses = Course.objects.filter(is_published=True) if request.user.is_administrator else Course.objects.filter(trainer=request.user)
    if request.method == 'POST':
        course = get_object_or_404(Course, id=request.POST.get('course_id'))
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        time_limit = int(request.POST.get('time_limit_minutes', '30') or '30')
        q_serve = int(request.POST.get('questions_to_serve', '5') or '5')
        pass_pct = int(request.POST.get('pass_percentage', '60') or '60')
        randomize = request.POST.get('randomize_questions') == 'on'
        if not title:
            messages.error(request, "Assessment title is required.")
        else:
            assessment = CodingAssessment.objects.create(
                course=course,
                title=title[:200],
                description=description,
                time_limit_minutes=max(1, time_limit),
                questions_to_serve=max(1, q_serve),
                pass_percentage=max(1, min(100, pass_pct)),
                randomize_questions=randomize,
                created_by=request.user,
            )
            messages.success(request, f"Created coding assessment '{assessment.title}'. Add coding/SQL/debugging problems below.")
            return redirect('assessments:manage_coding_assessment', assessment_id=assessment.id)

    return render(request, 'assessments/coding_create.html', {'courses': courses})


@trainer_required
def manage_coding_assessment_view(request, assessment_id):
    assessment = get_object_or_404(CodingAssessment.objects.select_related('course'), id=assessment_id)
    if request.method == 'POST':
        action = request.POST.get('action', 'add_problem')
        if action == 'delete_problem':
            if not _can_manage_assessment_course(request.user, assessment.course, assessment.created_by):
                messages.error(request, "You are not authorized to delete problems in this assessment.")
                return redirect('assessments:manage_coding_assessment', assessment_id=assessment.id)
            prob = CodingProblem.objects.filter(id=request.POST.get('problem_id'), assessment=assessment).first()
            if prob:
                prob.delete()
                messages.info(request, "Coding problem removed.")
            return redirect('assessments:manage_coding_assessment', assessment_id=assessment.id)

        problem_type = request.POST.get('problem_type', CodingProblem.ProblemType.PYTHON_CODING)
        title = request.POST.get('title', '').strip()
        prompt = request.POST.get('prompt', '').strip()
        starter_code = request.POST.get('starter_code', '').strip()
        tc_raw = request.POST.get('test_cases_json', '').strip() or '[]'
        opts_raw = request.POST.get('options_text', '').strip()
        expected_output = request.POST.get('expected_output', '').strip()
        marks = int(request.POST.get('marks', '20') or '20')

        try:
            test_cases = json.loads(tc_raw)
        except Exception:
            test_cases = []
            messages.warning(request, "Invalid test cases JSON; saved problem with empty test cases.")

        options = [o.strip() for o in opts_raw.split('|') if o.strip()] if opts_raw else []
        order = assessment.problems.count() + 1

        if title and prompt:
            CodingProblem.objects.create(
                assessment=assessment,
                order=order,
                problem_type=problem_type,
                title=title[:200],
                prompt=prompt,
                starter_code=starter_code,
                test_cases=test_cases,
                options=options,
                expected_output=expected_output,
                marks=max(1, marks),
            )
            messages.success(request, f"Added problem '{title}'.")
        else:
            messages.error(request, "Problem title and prompt are required.")
        return redirect('assessments:manage_coding_assessment', assessment_id=assessment.id)

    return render(request, 'assessments/coding_manage.html', {
        'assessment': assessment,
        'problems': assessment.problems.all(),
        'problem_types': CodingProblem.ProblemType.choices,
    })


@trainer_required
def delete_coding_assessment_view(request, assessment_id):
    if request.method != 'POST':
        return redirect('assessments:coding_list')
    assessment = get_object_or_404(CodingAssessment.objects.select_related('course'), id=assessment_id)
    if not _can_manage_assessment_course(request.user, assessment.course, assessment.created_by):
        messages.error(request, "You are not authorized to delete this coding assessment.")
        return redirect('assessments:coding_list')
    title = assessment.title
    assessment.delete()
    messages.success(request, f"Coding assessment '{title}' deleted.")
    return redirect('assessments:coding_list')


@login_required
def api_run_coding_problem_test(request, problem_id):
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")
    problem = get_object_or_404(CodingProblem.objects.select_related('assessment__course'), id=problem_id)
    is_authorized = (
        request.user.is_administrator
        or request.user.is_trainer
        or Enrollment.objects.filter(user=request.user, course=problem.assessment.course, is_active=True).exists()
    )
    if not is_authorized:
        return JsonResponse({'status': 'error', 'message': 'Enrollment required.'}, status=403)
    data = json.loads(request.body)
    code = data.get('code', '')
    lang = 'sqlite' if problem.problem_type == CodingProblem.ProblemType.SQL_QUERY else 'python'
    result = CodeExecutionService.run_tests(code, problem.test_cases or [], language=lang)
    return JsonResponse({'status': 'success', 'execution': result})


@login_required
def take_coding_assessment_view(request, assessment_id):
    assessment = get_object_or_404(CodingAssessment.objects.select_related('course'), id=assessment_id)
    is_authorized = (
        request.user.is_administrator
        or request.user.is_trainer
        or Enrollment.objects.filter(user=request.user, course=assessment.course, is_active=True).exists()
    )
    if not is_authorized:
        messages.error(request, "Enrollment required to take this coding assessment.")
        return redirect('courses:detail', slug=assessment.course.slug)

    attempt = CodingAssessmentAttempt.objects.filter(
        assessment=assessment, student=request.user, is_submitted=False
    ).first()
    if attempt is None:
        all_ids = list(assessment.problems.values_list('id', flat=True))
        serve_count = min(len(all_ids), assessment.questions_to_serve or len(all_ids))
        chosen_ids = random.sample(all_ids, serve_count) if (assessment.randomize_questions and len(all_ids) > 1) else all_ids[:serve_count]
        attempt = CodingAssessmentAttempt.objects.create(
            assessment=assessment,
            student=request.user,
            question_ids=chosen_ids,
        )

    problem_map = {p.id: p for p in assessment.problems.filter(id__in=attempt.question_ids)}
    problems = [problem_map[pid] for pid in attempt.question_ids if pid in problem_map]

    elapsed_secs = (timezone.now() - attempt.started_at).total_seconds()
    remaining_secs = max(0, int(assessment.time_limit_minutes * 60 - elapsed_secs))

    if request.method == 'POST':
        score = 0
        total_marks = 0
        breakdown = {}
        is_expired = elapsed_secs > (assessment.time_limit_minutes * 60 + 15)
        attempt.auto_submitted = is_expired or (request.POST.get('auto_submitted') == '1')

        for prob in problems:
            total_marks += prob.marks
            submitted_val = request.POST.get(f"problem_{prob.id}", "").strip()
            earned = 0
            exec_output = ""
            passed_tests = 0
            total_tests = len(prob.test_cases or [])

            if prob.problem_type in (
                CodingProblem.ProblemType.PYTHON_CODING,
                CodingProblem.ProblemType.DEBUGGING,
                CodingProblem.ProblemType.PROBLEM_SOLVING,
            ) and total_tests > 0:
                res = CodeExecutionService.run_tests(submitted_val, prob.test_cases, language='python')
                passed_tests = res.get('passed', 0)
                total_tests = res.get('total', total_tests)
                exec_output = res.get('output', '')
                earned = int(round((passed_tests / max(1, total_tests)) * prob.marks))
            elif prob.problem_type == CodingProblem.ProblemType.SQL_QUERY and total_tests > 0:
                res = CodeExecutionService.run_tests(submitted_val, prob.test_cases, language='sqlite')
                passed_tests = res.get('passed', 0)
                total_tests = res.get('total', total_tests)
                exec_output = res.get('output', '')
                earned = int(round((passed_tests / max(1, total_tests)) * prob.marks))
            else:
                expected_clean = (prob.expected_output or '').strip().lower()
                if expected_clean and submitted_val.lower() == expected_clean:
                    earned = prob.marks
                    exec_output = "Exact answer match."
                elif expected_clean:
                    exec_output = f"Expected '{prob.expected_output}', received '{submitted_val or 'None'}'."

            score += earned
            breakdown[str(prob.id)] = {
                'title': prob.title,
                'problem_type': prob.get_problem_type_display(),
                'submitted': submitted_val,
                'earned': earned,
                'max_marks': prob.marks,
                'tests_passed': passed_tests,
                'tests_total': total_tests,
                'output': exec_output,
            }

        pct = (Decimal(score) / Decimal(total_marks) * Decimal('100.0')) if total_marks > 0 else Decimal('0.0')
        attempt.score = score
        attempt.total_marks = total_marks
        attempt.percentage = round(pct, 2)
        attempt.passed = pct >= assessment.pass_percentage
        attempt.results_breakdown = breakdown
        attempt.is_submitted = True
        attempt.submitted_at = timezone.now()
        attempt.save()

        NotificationService.notify(
            user=request.user,
            category=Notification.Category.QUIZ,
            title=f"Coding Assessment Result: {assessment.title}",
            message=f"Scored {score}/{total_marks} ({attempt.percentage}%).",
            action_url=f"/assessments/coding/result/{attempt.id}/",
        )
        messages.success(request, f"Coding assessment evaluated: {score}/{total_marks} ({attempt.percentage}%).")
        return redirect('assessments:coding_result', attempt_id=attempt.id)

    return render(request, 'assessments/coding_take.html', {
        'assessment': assessment,
        'attempt': attempt,
        'problems': problems,
        'remaining_seconds': remaining_secs,
    })


@login_required
def coding_assessment_result_view(request, attempt_id):
    attempt = get_object_or_404(CodingAssessmentAttempt.objects.select_related('assessment', 'student'), id=attempt_id)
    if attempt.student != request.user and not (request.user.is_trainer or request.user.is_administrator):
        return HttpResponseForbidden("Unauthorized")

    return render(request, 'assessments/coding_result.html', {
        'attempt': attempt,
        'items': list((attempt.results_breakdown or {}).values()),
    })
