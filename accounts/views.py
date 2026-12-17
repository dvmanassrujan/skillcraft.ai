import os
from django.conf import settings
from django.http import JsonResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import CustomUser, StudentProfile, TrainerProfile, StudentPortfolio
from .permissions import admin_required
from .email_utils import issue_and_send_otp, send_candidate_welcome_email
from core.automation import N8nAutomationService
from core.audit import AuditService
from core.models import SecurityAuditLog
from analytics.conversion import record_conversion_event
from analytics.models import LandingConversionEvent
from .forms import (
    StudentRegistrationForm,
    LoginForm,
    TrainerLoginForm,
    StudentProfileUpdateForm
)


def register_student_view(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard_router')

    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            dashboard_url = request.build_absolute_uri('/accounts/student/dashboard/')
            target_role = getattr(getattr(user, 'student_profile', None), 'target_job_role', 'AI Software Engineer')
            send_candidate_welcome_email(
                to_email=user.email,
                recipient_name=user.get_full_name() or user.first_name or user.username,
                target_role=target_role,
                dashboard_url=dashboard_url,
            )
            issue_and_send_otp(
                email=user.email,
                user=user,
                recipient_name=user.get_full_name() or user.first_name or user.username,
            )
            AuditService.log(
                'STUDENT_REGISTERED',
                actor=user,
                actor_email=user.email,
                request=request,
                target_type='User',
                target_id=str(user.id),
                metadata={'role': user.role, 'target_job_role': target_role},
            )
            record_conversion_event(
                request,
                LandingConversionEvent.EventType.REGISTRATION,
                page_path='/accounts/register/',
                cta_label='student_registration',
            )
            N8nAutomationService.emit(
                'student.registered',
                f'student_registered:{user.id}',
                {
                    'user_id': user.id,
                    'full_name': user.get_full_name() or user.username,
                    'email': user.email,
                    'phone': getattr(user, 'phone_number', '') or '',
                    'whatsapp_number': user.effective_whatsapp_number,
                    'whatsapp_opt_in': user.whatsapp_opt_in,
                    'target_role': target_role,
                },
            )
            messages.success(request, f"Welcome to SkillCraft AI, {user.first_name}! Your student account is now active.")
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({
                    'status': 'success',
                    'message': f"Welcome to SkillCraft AI, {user.first_name}!",
                    'redirectUrl': '/accounts/student/dashboard/'
                })
            return redirect('accounts:student_dashboard')
        else:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'errors': form.errors}, status=400)
            messages.error(request, "Please correct the errors below.")
    else:
        form = StudentRegistrationForm()

    context = {
        'form': form,
        'PLATFORM_NAME': 'SkillCraft.AI',
    }
    return render(request, 'accounts/register.html', context)


def login_student_view(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard_router')

    form = LoginForm()
    context = {'form': form, 'is_trainer_account': False}

    if request.method == 'POST':
        form = LoginForm(request.POST)
        context['form'] = form

        if form.is_valid():
            email = form.cleaned_data['email'].strip().lower()
            password = form.cleaned_data['password']

            # Lookup candidate by email (case-insensitive)
            user_candidate = CustomUser.objects.filter(email__iexact=email).first()

            if not user_candidate:
                # 1. No account found
                msg = "No account found with this email address. Please register as a student."
                messages.error(request, msg)
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'status': 'error', 'code': 'USER_NOT_FOUND', 'message': msg}, status=404)
            else:
                # 2. Check password
                if user_candidate.check_password(password):
                    # Check if user is a Trainer/Administrator
                    if user_candidate.is_trainer or (user_candidate.is_administrator and not user_candidate.is_student):
                        msg = "This account is registered as an Instructor/Trainer. Please use the Trainer Portal to sign in."
                        messages.warning(request, msg)
                        context['is_trainer_account'] = True
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                            return JsonResponse({'status': 'error', 'code': 'TRAINER_ACCOUNT', 'message': msg, 'trainer_portal_url': '/accounts/trainer-login/'}, status=403)
                    # Check active status
                    elif not user_candidate.is_active:
                        msg = "Your account has been deactivated. Please contact support."
                        messages.error(request, msg)
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                            return JsonResponse({'status': 'error', 'code': 'ACCOUNT_DEACTIVATED', 'message': msg}, status=403)
                    else:
                        # Ensure verified flag is True
                        if not user_candidate.is_verified:
                            user_candidate.is_verified = True
                            user_candidate.save(update_fields=['is_verified'])

                        # Success: Authenticate and log in
                        login(request, user_candidate, backend='django.contrib.auth.backends.ModelBackend')
                        AuditService.log(
                            'LOGIN_SUCCESS',
                            actor=user_candidate,
                            actor_email=user_candidate.email,
                            request=request,
                            target_type='User',
                            target_id=str(user_candidate.id),
                            metadata={'portal': 'student', 'role': user_candidate.role},
                        )
                        messages.success(request, f"Welcome back, {user_candidate.first_name or user_candidate.username}!")
                        next_url = request.GET.get('next')
                        if next_url:
                            return redirect(next_url)
                        return redirect('core:dashboard_router')
                else:
                    # Password mismatch
                    AuditService.log(
                        'LOGIN_FAILED',
                        actor_email=user_candidate.email,
                        request=request,
                        target_type='User',
                        target_id=str(user_candidate.id),
                        metadata={'portal': 'student', 'reason': 'invalid_password'},
                        status=SecurityAuditLog.Status.FAILED,
                    )
                    msg = "Incorrect password. Please verify your credentials and try again."
                    messages.error(request, msg)
                    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                        return JsonResponse({'status': 'error', 'code': 'INVALID_PASSWORD', 'message': msg}, status=401)

    return render(request, 'accounts/login.html', context)


def login_trainer_view(request):
    if request.user.is_authenticated:
        if request.user.is_trainer or request.user.is_administrator:
            return redirect('accounts:trainer_dashboard')
        return redirect('core:dashboard_router')

    if request.method == 'POST':
        form = TrainerLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            user = authenticate(request, username=email, password=password)
            if user is not None:
                if user.is_trainer or user.is_administrator:
                    login(request, user)
                    AuditService.log(
                        'TRAINER_LOGIN_SUCCESS',
                        actor=user,
                        actor_email=user.email,
                        request=request,
                        target_type='User',
                        target_id=str(user.id),
                        metadata={'portal': 'trainer', 'role': user.role},
                    )
                    messages.success(request, f"Welcome to Trainer Portal, {user.get_full_name() or user.username}!")
                    return redirect('accounts:trainer_dashboard')
                else:
                    AuditService.log(
                        'TRAINER_LOGIN_DENIED',
                        actor=user,
                        actor_email=user.email,
                        request=request,
                        target_type='User',
                        target_id=str(user.id),
                        metadata={'portal': 'trainer', 'reason': 'non_trainer_role'},
                        status=SecurityAuditLog.Status.DENIED,
                    )
                    messages.error(request, "Access denied. This portal is reserved for authorized trainers.")
            else:
                AuditService.log(
                    'TRAINER_LOGIN_FAILED',
                    actor_email=email,
                    request=request,
                    target_type='Auth',
                    metadata={'portal': 'trainer', 'reason': 'invalid_credentials'},
                    status=SecurityAuditLog.Status.FAILED,
                )
                messages.error(request, "Invalid trainer credentials.")
    else:
        form = TrainerLoginForm()

    return render(request, 'accounts/trainer_login.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been successfully signed out.")
    return redirect('core:home')


@login_required
def profile_view(request):
    user = request.user
    if user.is_student:
        profile, _ = StudentProfile.objects.get_or_create(user=user)
        if request.method == 'POST':
            form = StudentProfileUpdateForm(request.POST, request.FILES, instance=profile)
            if form.is_valid():
                user.first_name = form.cleaned_data['first_name']
                user.last_name = form.cleaned_data['last_name']
                user.phone_number = form.cleaned_data['phone_number']
                user.whatsapp_number = form.cleaned_data.get('whatsapp_number', '').strip()
                user.whatsapp_opt_in = bool(form.cleaned_data.get('whatsapp_opt_in'))
                user.timezone = form.cleaned_data.get('timezone') or user.timezone or 'Asia/Kolkata'
                if form.cleaned_data.get('reminder_minutes_before'):
                    user.reminder_minutes_before = form.cleaned_data['reminder_minutes_before']
                if 'profile_picture' in request.FILES:
                    user.profile_picture = request.FILES['profile_picture']
                user.save()
                form.save()
                AuditService.log(
                    'PROFILE_UPDATED',
                    actor=user,
                    request=request,
                    target_type='User',
                    target_id=str(user.id),
                    metadata={'role': user.role, 'whatsapp_opt_in': user.whatsapp_opt_in},
                )
                messages.success(request, "Your profile has been updated.")
                return redirect('accounts:profile')
        else:
            initial = {
                'first_name': user.first_name,
                'last_name': user.last_name,
                'phone_number': user.phone_number,
                'whatsapp_number': user.whatsapp_number,
                'whatsapp_opt_in': user.whatsapp_opt_in,
                'timezone': user.timezone or 'Asia/Kolkata',
                'reminder_minutes_before': user.reminder_minutes_before or 30,
            }
            form = StudentProfileUpdateForm(instance=profile, initial=initial)
        return render(request, 'accounts/student_profile.html', {'form': form, 'profile': profile})
    else:
        profile, _ = TrainerProfile.objects.get_or_create(user=user)
        from .forms import TIMEZONE_CHOICES
        if request.method == 'POST':
            tz = request.POST.get('timezone', 'Asia/Kolkata').strip()
            rem = request.POST.get('reminder_minutes_before', '30').strip()
            wa_num = request.POST.get('whatsapp_number', '').strip()[:20]
            wa_opt = request.POST.get('whatsapp_opt_in') == 'on'
            if tz:
                user.timezone = tz
            if rem.isdigit():
                user.reminder_minutes_before = max(5, min(1440, int(rem)))
            user.whatsapp_number = wa_num
            user.whatsapp_opt_in = wa_opt
            user.save(update_fields=['timezone', 'reminder_minutes_before', 'whatsapp_number', 'whatsapp_opt_in'])
            AuditService.log(
                'PROFILE_UPDATED',
                actor=user,
                request=request,
                target_type='User',
                target_id=str(user.id),
                metadata={'role': user.role, 'whatsapp_opt_in': user.whatsapp_opt_in},
            )
            messages.success(request, "Timezone, reminder, and WhatsApp notification preferences updated.")
            return redirect('accounts:profile')
        return render(request, 'accounts/trainer_profile.html', {'profile': profile, 'timezone_choices': TIMEZONE_CHOICES})


@login_required
def portfolio_builder_view(request):
    """Student Portfolio Builder with custom projects, privacy controls & shareable URL."""
    portfolio, _ = StudentPortfolio.objects.get_or_create(student=request.user)
    sp = getattr(request.user, 'student_profile', None)
    if sp and not portfolio.bio and sp.bio:
        portfolio.bio = sp.bio
        portfolio.github_url = portfolio.github_url or sp.github_url
        portfolio.linkedin_url = portfolio.linkedin_url or sp.linkedin_url
        portfolio.education = portfolio.education or sp.education
        portfolio.save()

    if request.method == 'POST':
        custom_slug = request.POST.get('slug', '').strip()
        if custom_slug and custom_slug != portfolio.slug:
            if StudentPortfolio.objects.filter(slug=custom_slug).exclude(id=portfolio.id).exists():
                messages.error(request, f"Portfolio URL slug '{custom_slug}' is already taken.")
                return redirect('accounts:portfolio_builder')
            portfolio.slug = custom_slug

        portfolio.headline = request.POST.get('headline', portfolio.headline).strip()
        portfolio.bio = request.POST.get('bio', '').strip()
        portfolio.skills = request.POST.get('skills', '').strip()
        portfolio.education = request.POST.get('education', '').strip()
        portfolio.experience_summary = request.POST.get('experience_summary', '').strip()
        portfolio.achievements = request.POST.get('achievements', '').strip()
        portfolio.github_url = request.POST.get('github_url', '').strip()
        portfolio.linkedin_url = request.POST.get('linkedin_url', '').strip()
        portfolio.website_url = request.POST.get('website_url', '').strip()

        raw_projects = request.POST.get('custom_projects_text', '').strip()
        parsed_projects = []
        for ln in raw_projects.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            parts = [p.strip() for p in ln.split('|')]
            parsed_projects.append({
                'title': parts[0] if len(parts) > 0 else '',
                'tech_stack': parts[1] if len(parts) > 1 else '',
                'description': parts[2] if len(parts) > 2 else '',
                'github_url': parts[3] if len(parts) > 3 else '',
                'live_url': parts[4] if len(parts) > 4 else '',
            })
        portfolio.custom_projects = parsed_projects

        vis = request.POST.get('visibility', portfolio.visibility)
        if vis in {c[0] for c in StudentPortfolio.Visibility.choices}:
            portfolio.visibility = vis
        portfolio.include_lms_projects = request.POST.get('include_lms_projects') == 'on'
        portfolio.include_certificates = request.POST.get('include_certificates') == 'on'
        portfolio.show_email = request.POST.get('show_email') == 'on'
        portfolio.save()
        messages.success(request, f"Saved portfolio! Shareable URL: /accounts/portfolio/{portfolio.slug}/")
        return redirect('accounts:portfolio_builder')

    projects_text = "\n".join(
        " | ".join([
            p.get('title', ''), p.get('tech_stack', ''), p.get('description', ''),
            p.get('github_url', ''), p.get('live_url', ''),
        ])
        for p in (portfolio.custom_projects or [])
    )
    return render(request, 'accounts/portfolio_builder.html', {
        'portfolio': portfolio,
        'projects_text': projects_text,
        'visibility_choices': StudentPortfolio.Visibility.choices,
        'share_url': request.build_absolute_uri(f"/accounts/portfolio/{portfolio.slug}/"),
    })


def public_portfolio_view(request, slug):
    """Shareable portfolio page respecting configurable visibility & email privacy controls."""
    portfolio = get_object_or_404(StudentPortfolio.objects.select_related('student'), slug=slug)
    is_owner_or_staff = request.user.is_authenticated and (
        request.user == portfolio.student or request.user.is_trainer or request.user.is_administrator
    )
    if portfolio.visibility == StudentPortfolio.Visibility.PRIVATE and not is_owner_or_staff:
        raise Http404("This student portfolio is set to private.")

    from assessments.models import StudentProjectSubmission
    from certificates.models import Certificate

    lms_projects = (
        StudentProjectSubmission.objects.filter(
            student=portfolio.student,
            status__in=[StudentProjectSubmission.Status.SUBMITTED, StudentProjectSubmission.Status.APPROVED],
        ).select_related('project', 'project__course')
        if portfolio.include_lms_projects else []
    )
    certificates = (
        Certificate.objects.filter(user=portfolio.student, is_valid=True).select_related('course')
        if portfolio.include_certificates else []
    )
    skills_list = [s.strip() for s in (portfolio.skills or '').split(',') if s.strip()]

    return render(request, 'accounts/portfolio_public.html', {
        'portfolio': portfolio,
        'skills_list': skills_list,
        'lms_projects': lms_projects,
        'certificates': certificates,
        'can_see_email': portfolio.show_email or is_owner_or_staff,
        'is_owner_or_staff': is_owner_or_staff,
    })


@login_required
def export_learning_data_view(request):
    """Self-service authenticated Student Learning Data Export generator (PDF/CSV/JSON)."""
    from .models import DataExportAudit
    from .export_service import LearningDataExportService

    if request.method == 'POST':
        fmt = request.POST.get('export_format', DataExportAudit.Format.JSON).upper()
        if fmt not in dict(DataExportAudit.Format.choices):
            fmt = DataExportAudit.Format.JSON
        ip_addr = request.META.get('REMOTE_ADDR')
        record = LearningDataExportService.create_export_record(
            request.user, fmt, ttl_minutes=15, ip_address=ip_addr
        )
        messages.success(request, f"Generated secure {fmt} export link (valid for 15 minutes).")
        return redirect('accounts:download_learning_data', token=record.download_token)

    recent_exports = DataExportAudit.objects.filter(student=request.user)[:15]
    return render(request, 'accounts/export_data.html', {
        'recent_exports': recent_exports,
        'formats': DataExportAudit.Format.choices,
    })


@login_required
def download_learning_data_view(request, token):
    """Serves temporary expiring student learning export restricted strictly to its owner."""
    from django.http import HttpResponse
    from django.utils import timezone as dj_tz
    from .models import DataExportAudit
    from .export_service import LearningDataExportService

    record = get_object_or_404(DataExportAudit, download_token=token)
    if record.student != request.user:
        return HttpResponse("Unauthorized: you can only export your own learning records.", status=403)
    if record.is_expired:
        return HttpResponse("This temporary download link has expired. Please generate a fresh export.", status=410)

    payload = LearningDataExportService.collect_student_payload(request.user)
    record.download_count += 1
    record.downloaded_at = dj_tz.now()
    record.ip_address = request.META.get('REMOTE_ADDR') or record.ip_address
    record.save(update_fields=['download_count', 'downloaded_at', 'ip_address'])

    if record.export_format == DataExportAudit.Format.PDF:
        data = LearningDataExportService.render_pdf(payload)
        resp = HttpResponse(data, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="skillcraft_learning_data_{request.user.id}.pdf"'
        return resp
    if record.export_format == DataExportAudit.Format.CSV:
        data = LearningDataExportService.render_csv(payload)
        resp = HttpResponse(data, content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="skillcraft_learning_data_{request.user.id}.csv"'
        return resp

    data = LearningDataExportService.render_json(payload)
    resp = HttpResponse(data, content_type='application/json')
    resp['Content-Disposition'] = f'attachment; filename="skillcraft_learning_data_{request.user.id}.json"'
    return resp


@admin_required
def admin_export_audit_view(request):
    from .models import DataExportAudit
    audits = DataExportAudit.objects.select_related('student').all()[:60]
    return render(request, 'accounts/admin_export_audit.html', {'audits': audits})


from django.contrib.auth import views as auth_views
import logging as _logging


class SafePasswordResetView(auth_views.PasswordResetView):
    """Prevents unhandled 500 crashes if production email transport fails temporarily."""

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except Exception as exc:
            _logging.getLogger(__name__).error("Password reset email dispatch failed: %s", exc)
            messages.error(
                self.request,
                "Unable to dispatch the password reset email right now. Please contact SkillCraftAIHub@gmail.com or WhatsApp support.",
            )
            return self.form_invalid(form)
