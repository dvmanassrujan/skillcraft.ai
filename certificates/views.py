from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse, Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST

from accounts.permissions import admin_required, student_required
from courses.models import Course
from enrollments.models import Enrollment

from .forms import CertificateRequirementForm
from .models import Certificate, CertificateRequirement
from .pdf_generator import generate_certificate_pdf
from .services import (
    CertificateDuplicateError,
    CertificateEligibilityError,
    CertificateEligibilityService,
)


@student_required
def my_certificates_view(request):
    certificates = Certificate.objects.filter(user=request.user).select_related('course')
    active_certificate_course_ids = set(
        certificates.filter(status=Certificate.Status.ACTIVE, is_valid=True).values_list('course_id', flat=True)
    )
    eligible_courses = []
    ineligible_courses = []

    enrolled_courses = Course.objects.filter(
        enrollments__user=request.user,
        enrollments__is_active=True,
    ).exclude(id__in=active_certificate_course_ids).distinct()
    for course in enrolled_courses:
        result = CertificateEligibilityService.evaluate(request.user, course)
        item = {'course': course, 'reasons': result.reasons}
        if result.eligible:
            eligible_courses.append(item)
        else:
            ineligible_courses.append(item)

    return render(request, 'certificates/list.html', {
        'certificates': certificates,
        'eligible_courses': eligible_courses,
        'ineligible_courses': ineligible_courses,
    })


@student_required
@require_POST
def issue_certificate_view(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not Enrollment.objects.filter(
        user=request.user,
        course=course,
        is_active=True,
    ).exists():
        messages.error(request, "You must be actively enrolled in this course.")
        return redirect('certificates:list')

    try:
        certificate = CertificateEligibilityService.issue(
            request.user,
            course,
            actor=request.user,
        )
        messages.success(request, f"Certificate issued: {certificate.certificate_code}")
    except CertificateDuplicateError:
        messages.info(request, "An active certificate already exists for this course.")
    except CertificateEligibilityError as exc:
        messages.error(request, str(exc))
    return redirect('certificates:list')


def verify_certificate_view(request, code):
    certificate = Certificate.objects.select_related('user', 'course').filter(
        verification_token=code,
    ).first()
    if certificate is None:
        legacy_certificate = get_object_or_404(
            Certificate.objects.select_related('user', 'course'),
            certificate_code=code,
        )
        return redirect(legacy_certificate.get_absolute_url())
    return render(request, 'certificates/verify.html', {'certificate': certificate})


@login_required
def download_certificate_pdf_view(request, code):
    certificate = get_object_or_404(
        Certificate.objects.select_related('user', 'course'),
        Q(certificate_code=code) | Q(verification_token=code),
    )
    if certificate.user != request.user and not request.user.is_administrator and not request.user.is_trainer:
        return HttpResponse("Unauthorized", status=403)

    verification_url = request.build_absolute_uri(certificate.get_absolute_url())
    pdf_bytes = generate_certificate_pdf(certificate, verification_url)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    filename = f"Certificate_{certificate.certificate_code}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@admin_required
def manage_certificates_view(request):
    search = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    selected_course_id = request.GET.get('course', '').strip()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'revoke':
            certificate = get_object_or_404(Certificate, id=request.POST.get('certificate_id'))
            try:
                CertificateEligibilityService.revoke(
                    certificate,
                    actor=request.user,
                    reason=request.POST.get('reason', ''),
                )
                messages.success(request, "Certificate revoked.")
            except CertificateEligibilityError as exc:
                messages.error(request, str(exc))
        elif action == 'reissue':
            certificate = get_object_or_404(Certificate, id=request.POST.get('certificate_id'))
            try:
                new_certificate = CertificateEligibilityService.reissue(
                    certificate,
                    actor=request.user,
                    reason=request.POST.get('reason', ''),
                )
                messages.success(
                    request,
                    f"Certificate reissued: {new_certificate.certificate_code}",
                )
            except CertificateEligibilityError as exc:
                messages.error(request, str(exc))
        elif action == 'save_requirement':
            course = get_object_or_404(Course, id=request.POST.get('course_id'))
            requirement, _ = CertificateRequirement.objects.get_or_create(course=course)
            form = CertificateRequirementForm(request.POST, instance=requirement)
            if form.is_valid():
                requirement = form.save(commit=False)
                requirement.updated_by = request.user
                requirement.save()
                messages.success(request, f"Certificate requirements updated for {course.title}.")
            else:
                messages.error(request, "Please correct the certificate requirement values.")
        return redirect('certificates:manage')

    certificates = Certificate.objects.select_related(
        'user',
        'course',
        'revoked_by',
    ).order_by('-issue_date', '-created_at')
    if search:
        certificates = certificates.filter(
            Q(certificate_code__icontains=search)
            | Q(user__email__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(course__title__icontains=search)
        )
    if status_filter in (Certificate.Status.ACTIVE, Certificate.Status.REVOKED):
        certificates = certificates.filter(status=status_filter)

    selected_course = (
        Course.objects.filter(id=selected_course_id).first()
        if selected_course_id
        else None
    )
    requirement = None
    requirement_form = None
    if selected_course:
        requirement, _ = CertificateRequirement.objects.get_or_create(course=selected_course)
        requirement_form = CertificateRequirementForm(instance=requirement)

    context = {
        'certificates': certificates,
        'search': search,
        'status_filter': status_filter,
        'total_certificates': Certificate.objects.count(),
        'active_certificates': Certificate.objects.filter(status=Certificate.Status.ACTIVE).count(),
        'revoked_certificates': Certificate.objects.filter(status=Certificate.Status.REVOKED).count(),
        'courses': Course.objects.all().order_by('title'),
        'selected_course': selected_course,
        'requirement_form': requirement_form,
    }
    return render(request, 'certificates/manage.html', context)
