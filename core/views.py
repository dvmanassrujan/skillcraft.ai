import hashlib
import hmac
import html
import json
import os
from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import connection
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from courses.models import Course, CourseCategory, ComboPackage, CourseReview
from enrollments.models import Enrollment
from accounts.models import CustomUser
from accounts.permissions import admin_required, trainer_required
from .models import (
    ContactInquiry, FAQItem, SiteConfiguration, Notification, SupportTicket, SupportTicketReply,
    AutomationEventLog, DatabaseBackupRecord, SecurityAuditLog, BlogPost,
)
from .seo import (
    absolute_static_url,
    build_blog_posting_schema,
    build_breadcrumb_schema,
    build_organization_schema,
    build_person_schema,
    build_website_schema,
    get_canonical_url,
    parse_article_blocks,
    serialize_jsonld,
)
from .notifications import NotificationService
from .forms import ContactForm, SiteConfigurationForm
from .automation import N8nAutomationService
from .backup_service import BackupService
from .audit import AuditService
from accounts.email_utils import send_contact_confirmation_email
from analytics.conversion import record_conversion_event
from analytics.models import LandingConversionEvent


def finish_signup_view(request):
    """
    Verification is disabled across the platform. Redirects immediately.
    """
    if request.user.is_authenticated:
        return redirect('accounts:student_dashboard')
    return redirect('accounts:login')



def home_view(request):
    featured_qs = Course.objects.filter(is_published=True, is_featured=True).select_related('category', 'trainer')
    featured_courses = list(featured_qs.order_by('id')[:6])
    if len(featured_courses) < 6:
        existing_ids = [c.id for c in featured_courses]
        extra = list(
            Course.objects.filter(is_published=True)
            .exclude(id__in=existing_ids)
            .select_related('category', 'trainer')
            .order_by('id')[: 6 - len(featured_courses)]
        )
        featured_courses.extend(extra)

    categories = CourseCategory.objects.all()
    combo = ComboPackage.objects.filter(is_active=True).first()
    reviews = CourseReview.objects.filter(is_approved=True).select_related('course', 'user').order_by('-rating')[:6]
    faqs = FAQItem.objects.filter(is_active=True)[:8]
    site_config = SiteConfiguration.get_solo()

    total_courses = Course.objects.filter(is_published=True).count()
    total_enrollments = Enrollment.objects.filter(is_active=True).count()

    seo_jsonld = serialize_jsonld([
        build_website_schema(request),
        build_organization_schema(request, site_config),
        build_person_schema(request, site_config),
    ])

    context = {
        'featured_courses': featured_courses,
        'categories': categories,
        'combo': combo,
        'combo_course_count': combo.courses.filter(is_published=True).count() if combo else total_courses,
        'reviews': reviews,
        'faqs': faqs,
        'total_courses': total_courses,
        'total_enrollments': total_enrollments,
        'site_config': site_config,
        'seo_canonical_url': get_canonical_url(request, '/'),
        'seo_meta_description': (
            "SkillCraftAIHub (Learn. Build. Grow.) led by C. Vishnu Nandan (Trainer & CEO) offers practical "
            "online training in Python, MySQL, AI, Machine Learning, Generative AI, LLMs & Agentic AI from Ballari, Karnataka."
        ),
        'seo_jsonld': seo_jsonld,
    }
    record_conversion_event(request, LandingConversionEvent.EventType.PAGE_VIEW, page_path='/')
    return render(request, 'pages/landing.html', context)


def about_view(request):
    site_config = SiteConfiguration.get_solo()
    total_courses = Course.objects.filter(is_published=True).count()
    courses = Course.objects.filter(is_published=True).order_by('id')[:13]
    breadcrumbs = [('Home', '/'), ('About SkillCraftAIHub', '/about/')]
    seo_jsonld = serialize_jsonld([
        build_organization_schema(request, site_config),
        build_person_schema(request, site_config),
        build_breadcrumb_schema(request, breadcrumbs),
    ])
    return render(request, 'pages/about.html', {
        'site_config': site_config,
        'total_courses': total_courses,
        'courses': courses,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/about/'),
        'seo_meta_description': (
            "Learn about SkillCraftAIHub (Learn. Build. Grow.) in Ballari, Karnataka—our online AI & software "
            "engineering platform led by C. Vishnu Nandan and our upcoming physical classroom training centre."
        ),
        'seo_jsonld': seo_jsonld,
    })


def about_trainer_view(request):
    """
    Dedicated About Trainer page showcasing C. Vishnu Nandan (Chilukur Vishnu Nandan),
    Trainer and CEO of SkillCraftAIHub, with verified resume details, photo, and structured data.
    """
    site_config = SiteConfiguration.get_solo()
    courses = Course.objects.filter(is_published=True).select_related('category').order_by('id')
    breadcrumbs = [('Home', '/'), ('C. Vishnu Nandan – Trainer & CEO', '/about-trainer/')]
    seo_jsonld = serialize_jsonld([
        build_person_schema(request, site_config),
        build_organization_schema(request, site_config),
        build_breadcrumb_schema(request, breadcrumbs),
    ])
    return render(request, 'pages/about_trainer.html', {
        'site_config': site_config,
        'courses': courses,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/about-trainer/'),
        'seo_og_image': absolute_static_url(request, 'images/trainer_vishnu.jpg'),
        'seo_meta_description': (
            "C. Vishnu Nandan (Chilukur Vishnu Nandan) is the Trainer and CEO of SkillCraftAIHub in Ballari, "
            "Karnataka, teaching Python, MySQL, AI, Machine Learning, Generative AI, LLMs, and Agentic AI."
        ),
        'seo_jsonld': seo_jsonld,
    })


def contact_view(request):
    site_config = SiteConfiguration.get_solo()
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            inquiry = form.save()
            send_contact_confirmation_email(inquiry)
            record_conversion_event(
                request,
                LandingConversionEvent.EventType.ENQUIRY,
                page_path='/contact/',
                cta_label='contact_form',
            )
            N8nAutomationService.emit(
                'enquiry.created',
                f'enquiry_created:{inquiry.id}',
                {
                    'inquiry_id': inquiry.id,
                    'full_name': inquiry.name,
                    'email': inquiry.email,
                    'phone': getattr(inquiry, 'phone', '') or '',
                    'subject': getattr(inquiry, 'subject', '') or 'General Enquiry',
                },
            )
            messages.success(request, "Thank you for reaching out! Our academic counseling team will contact you shortly.")
            return redirect('core:contact')
    else:
        form = ContactForm()
    breadcrumbs = [('Home', '/'), ('Contact Us', '/contact/')]
    return render(request, 'pages/contact.html', {
        'form': form,
        'site_config': site_config,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/contact/'),
        'seo_meta_description': (
            "Contact SkillCraftAIHub and Trainer & CEO C. Vishnu Nandan in Ballari, Karnataka for online course "
            "admissions, Python & AI training guidance, and upcoming classroom updates."
        ),
        'seo_jsonld': serialize_jsonld([
            build_organization_schema(request, site_config),
            build_breadcrumb_schema(request, breadcrumbs),
        ]),
    })


@admin_required
def manage_site_config_view(request):
    """
    Allows Administrators to update institute address, trainer contact details,
    and optional trainer resume sections without editing source code.
    """
    site_config = SiteConfiguration.get_solo()
    if request.method == 'POST':
        form = SiteConfigurationForm(request.POST, instance=site_config)
        if form.is_valid():
            form.save()
            messages.success(request, "Institute and trainer settings updated successfully!")
            return redirect('core:manage_site_config')
    else:
        form = SiteConfigurationForm(instance=site_config)

    inquiries = ContactInquiry.objects.all().order_by('-created_at')[:30]
    return render(request, 'pages/manage_site_config.html', {
        'form': form,
        'site_config': site_config,
        'inquiries': inquiries,
    })


@admin_required
def resolve_inquiry_view(request, inquiry_id):
    if request.method == 'POST':
        inquiry = get_object_or_404(ContactInquiry, id=inquiry_id)
        inquiry.is_resolved = not inquiry.is_resolved
        inquiry.lead_status = ContactInquiry.LeadStatus.CLOSED if inquiry.is_resolved else ContactInquiry.LeadStatus.CONTACTED
        inquiry.save(update_fields=['is_resolved', 'lead_status', 'updated_at'])
        messages.success(request, f"Inquiry from {inquiry.name} marked {'resolved' if inquiry.is_resolved else 'open'}.")
    next_url = request.POST.get('next', '').strip()
    if next_url == 'crm':
        return redirect('core:enquiry_crm')
    return redirect('core:manage_site_config')


@admin_required
def enquiry_crm_view(request):
    """
    Admissions & Student Enquiry CRM (#15): pipeline tracking from enquiry to demo and enrollment.
    """
    if request.method == 'POST':
        inquiry = get_object_or_404(ContactInquiry, id=request.POST.get('inquiry_id'))
        new_status = request.POST.get('lead_status', '').strip()
        if new_status in {c[0] for c in ContactInquiry.LeadStatus.choices}:
            inquiry.lead_status = new_status
            inquiry.is_resolved = new_status in (
                ContactInquiry.LeadStatus.ENROLLED,
                ContactInquiry.LeadStatus.CLOSED,
            )

        course_id = request.POST.get('interested_course_id', '').strip()
        if course_id.isdigit():
            inquiry.interested_course = Course.objects.filter(id=int(course_id)).first()
        elif course_id == '':
            inquiry.interested_course = None

        assignee_id = request.POST.get('assigned_to_id', '').strip()
        if assignee_id.isdigit():
            inquiry.assigned_to = CustomUser.objects.filter(
                id=int(assignee_id),
                role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER],
            ).first()
        elif assignee_id == '':
            inquiry.assigned_to = None

        follow_raw = request.POST.get('next_follow_up_at', '').strip()
        if follow_raw:
            dt = parse_datetime(follow_raw)
            if dt:
                if timezone.is_naive(dt):
                    dt = timezone.make_aware(dt, timezone.get_current_timezone())
                inquiry.next_follow_up_at = dt
        else:
            inquiry.next_follow_up_at = None

        inquiry.counselor_notes = request.POST.get('counselor_notes', '').strip()[:1500]
        inquiry.save()

        AuditService.log(
            'ENQUIRY_CRM_UPDATED',
            actor=request.user,
            request=request,
            target_type='ContactInquiry',
            target_id=str(inquiry.id),
            metadata={'lead_status': inquiry.lead_status, 'lead_email': inquiry.email},
        )
        N8nAutomationService.emit(
            'enquiry.updated',
            f"enquiry_updated:{inquiry.id}:{inquiry.lead_status}:{int(inquiry.updated_at.timestamp())}",
            {
                'inquiry_id': inquiry.id,
                'name': inquiry.name,
                'email': inquiry.email,
                'phone': inquiry.phone,
                'lead_status': inquiry.lead_status,
                'interested_course': inquiry.interested_course.title if inquiry.interested_course else '',
            },
        )
        messages.success(request, f"CRM record updated for {inquiry.name} ({inquiry.get_lead_status_display()}).")
        return redirect('core:enquiry_crm')

    status_filter = request.GET.get('status', '').strip()
    search_q = request.GET.get('q', '').strip()

    all_inquiries = ContactInquiry.objects.all()
    stage_counts = {
        val: all_inquiries.filter(lead_status=val).count()
        for val, _ in ContactInquiry.LeadStatus.choices
    }

    qs = ContactInquiry.objects.select_related('interested_course', 'assigned_to').all()
    if status_filter:
        qs = qs.filter(lead_status=status_filter)
    if search_q:
        qs = qs.filter(
            Q(name__icontains=search_q)
            | Q(email__icontains=search_q)
            | Q(phone__icontains=search_q)
            | Q(subject__icontains=search_q)
        )

    inquiries = list(qs[:60])
    emails = [inq.email.lower() for inq in inquiries if inq.email]
    registered_emails = set(
        u.lower() for u in CustomUser.objects.filter(email__in=emails).values_list('email', flat=True)
    )
    enrolled_emails = set(
        e.lower() for e in Enrollment.objects.filter(user__email__in=emails, is_active=True).values_list('user__email', flat=True)
    )
    for inq in inquiries:
        em = (inq.email or '').lower()
        inq.has_account = em in registered_emails
        inq.has_enrollment = em in enrolled_emails

    return render(request, 'core/enquiry_crm.html', {
        'inquiries': inquiries,
        'stage_counts': stage_counts,
        'lead_statuses': ContactInquiry.LeadStatus.choices,
        'selected_status': status_filter,
        'search_q': search_q,
        'courses_list': Course.objects.filter(is_published=True).order_by('title'),
        'counselors_list': CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER]).order_by('first_name', 'email'),
    })


def faq_view(request):
    faqs = FAQItem.objects.filter(is_active=True)
    breadcrumbs = [('Home', '/'), ('FAQ', '/faq/')]
    return render(request, 'pages/faq.html', {
        'faqs': faqs,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/faq/'),
        'seo_meta_description': (
            "Frequently asked questions about SkillCraftAIHub online courses, fees, live classes, certificates, "
            "and upcoming Ballari classroom training."
        ),
        'seo_jsonld': serialize_jsonld([build_breadcrumb_schema(request, breadcrumbs)]),
    })


def blog_list_view(request):
    category = request.GET.get('category', '').strip()
    posts_qs = BlogPost.objects.filter(is_published=True).select_related('related_course')
    if category:
        posts_qs = posts_qs.filter(category__iexact=category)
    categories = list(
        BlogPost.objects.filter(is_published=True).values_list('category', flat=True).distinct().order_by('category')
    )
    breadcrumbs = [('Home', '/'), ('Educational Blog', '/blog/')]
    site_config = SiteConfiguration.get_solo()
    return render(request, 'pages/blog_list.html', {
        'posts': posts_qs,
        'categories': categories,
        'selected_category': category,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, '/blog/'),
        'seo_meta_robots': 'noindex, follow' if category else 'index, follow',
        'seo_meta_description': (
            "Read beginner-friendly guides and technical articles from SkillCraftAIHub on Python, Artificial "
            "Intelligence, Machine Learning, Generative AI, LLMs, Agentic AI, ATS Resumes, and Ballari tech education."
        ),
        'seo_jsonld': serialize_jsonld([
            build_organization_schema(request, site_config),
            build_breadcrumb_schema(request, breadcrumbs),
        ]),
    })


def blog_detail_view(request, slug):
    post = get_object_or_404(
        BlogPost.objects.select_related('related_course'),
        slug=slug,
        is_published=True,
    )
    related_posts = BlogPost.objects.filter(is_published=True).exclude(id=post.id)[:4]
    breadcrumbs = [('Home', '/'), ('Blog', '/blog/'), (post.title, f'/blog/{post.slug}/')]
    site_config = SiteConfiguration.get_solo()
    return render(request, 'pages/blog_detail.html', {
        'post': post,
        'content_blocks': parse_article_blocks(post.content),
        'related_posts': related_posts,
        'seo_breadcrumbs': breadcrumbs,
        'seo_canonical_url': get_canonical_url(request, f'/blog/{post.slug}/'),
        'seo_og_type': 'article',
        'seo_meta_description': post.meta_description or post.summary[:160],
        'seo_jsonld': serialize_jsonld([
            build_blog_posting_schema(request, post),
            build_organization_schema(request, site_config),
            build_breadcrumb_schema(request, breadcrumbs),
        ]),
    })


def privacy_policy_view(request):
    return render(request, 'pages/privacy.html', {
        'seo_canonical_url': get_canonical_url(request, '/privacy-policy/'),
        'seo_meta_description': 'Privacy Policy for SkillCraftAIHub online learning management platform and student data handling.',
    })


def terms_view(request):
    return render(request, 'pages/terms.html', {
        'seo_canonical_url': get_canonical_url(request, '/terms/'),
        'seo_meta_description': 'Terms and Conditions for using the SkillCraftAIHub online learning platform and enrolling in courses.',
    })


def custom_404_view(request, exception=None):
    return render(request, '404.html', {
        'seo_meta_robots': 'noindex, nofollow',
    }, status=404)


@login_required
def dashboard_router_view(request):
    """
    Intelligently routes the authenticated user to their role-specific dashboard.
    """
    user = request.user
    if user.is_administrator:
        return redirect('accounts:admin_dashboard')
    elif user.is_trainer:
        return redirect('accounts:trainer_dashboard')
    else:
        return redirect('accounts:student_dashboard')


def _gmail_callback_uri(request) -> str:
    host = request.get_host()
    if host.startswith('127.0.0.1'):
        host = host.replace('127.0.0.1', 'localhost', 1)
    return f"{request.scheme}://{host}/gmail/oauth2callback/"


def gmail_authorize_view(request):
    """
    Starts Google OAuth 2.0 consent flow using gmail_credentials.json so
    candidates receive live Gmail emails without needing a CLI timeout window.
    """
    if not settings.DEBUG and not (request.user.is_authenticated and request.user.is_administrator):
        return HttpResponseForbidden("Administrator access required in production.")

    from .gmail_service import build_oauth_authorization_url
    auth_url = build_oauth_authorization_url(redirect_uri=_gmail_callback_uri(request))
    return redirect(auth_url)


def gmail_oauth2callback_view(request):
    """
    Handles Google OAuth 2.0 callback, exchanges code for gmail_token.json,
    and confirms live Gmail API email readiness.
    """
    if not settings.DEBUG and not (request.user.is_authenticated and request.user.is_administrator):
        return HttpResponseForbidden("Administrator access required in production.")

    error = request.GET.get('error')
    code = request.GET.get('code')
    if error or not code:
        safe_err = html.escape(error or 'Missing authorization code')
        return HttpResponse(
            f"<html><body style='background:#070B14;color:#F8FAFC;font-family:sans-serif;text-align:center;padding:60px;'>"
            f"<h2 style='color:#EF4444;'>Gmail Authorization Failed</h2>"
            f"<p>{safe_err}</p>"
            f"<p><a href='/gmail/authorize/' style='color:#60A5FA;'>Try Again</a></p>"
            f"</body></html>",
            status=400,
        )

    from .gmail_service import exchange_code_for_token, get_token_file_path
    try:
        _, sender_email = exchange_code_for_token(code, redirect_uri=_gmail_callback_uri(request))
        safe_sender = html.escape(sender_email or 'Connected Gmail Account')
        safe_path = html.escape(str(get_token_file_path()))
        return HttpResponse(
            f"<html><body style='background:#070B14;color:#F8FAFC;font-family:sans-serif;text-align:center;padding:60px;'>"
            f"<h2 style='color:#10B981;'>SkillCraft.AI Gmail Connected!</h2>"
            f"<p>Authorized Sender: <strong>{safe_sender}</strong></p>"
            f"<p style='color:#94A3B8;font-size:13px;'>Token saved to: <code>{safe_path}</code></p>"
            f"<p style='margin-top:24px;'><a href='/' style='background:#2563EB;color:#fff;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:700;'>Return to SkillCraft.AI</a></p>"
            f"</body></html>"
        )
    except Exception as exc:
        safe_exc = html.escape(str(exc))
        return HttpResponse(
            f"<html><body style='background:#070B14;color:#F8FAFC;font-family:sans-serif;text-align:center;padding:60px;'>"
            f"<h2 style='color:#EF4444;'>Token Exchange Error</h2>"
            f"<p>{safe_exc}</p>"
            f"</body></html>",
            status=500,
        )


@login_required
def notification_centre_view(request):
    """Centralized in-app notification centre scoped strictly to request.user."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'mark_all_read':
            Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
            messages.success(request, "All notifications marked as read.")
        elif action == 'delete_notification':
            notif = Notification.objects.filter(id=request.POST.get('notif_id'), user=request.user).first()
            if notif:
                notif.delete()
                messages.info(request, "Notification deleted.")
        elif action == 'clear_read':
            deleted_count, _ = Notification.objects.filter(user=request.user, is_read=True).delete()
            messages.info(request, f"Cleared {deleted_count} read notification(s).")
        return redirect('core:notifications')

    cat_filter = request.GET.get('category', '').strip()
    unread_only = request.GET.get('unread', '') == '1'
    qs = Notification.objects.filter(user=request.user)
    if cat_filter:
        qs = qs.filter(category=cat_filter)
    if unread_only:
        qs = qs.filter(is_read=False)

    return render(request, 'core/notifications.html', {
        'notifications': qs[:60],
        'categories': Notification.Category.choices,
        'selected_category': cat_filter,
        'unread_only': unread_only,
        'unread_count': Notification.objects.filter(user=request.user, is_read=False).count(),
    })


@login_required
def mark_notification_read_view(request, notif_id):
    notif = get_object_or_404(Notification, id=notif_id, user=request.user)
    if request.method == 'POST':
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        next_url = request.POST.get('next', '').strip()
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
    return redirect('core:notifications')


@trainer_required
def manage_notifications_view(request):
    """Admin/Trainer interface to send cohort announcements, deadlines, and notifications."""
    courses = Course.objects.filter(is_published=True) if request.user.is_administrator else Course.objects.filter(trainer=request.user)

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        message = request.POST.get('message', '').strip()
        category = request.POST.get('category', Notification.Category.ANNOUNCEMENT)
        target_course_id = request.POST.get('course_id', '').strip()
        audience = request.POST.get('audience', 'ALL_STUDENTS')
        action_url = request.POST.get('action_url', '').strip()
        send_email = request.POST.get('send_email') == 'on'
        send_whatsapp = request.POST.get('send_whatsapp') == 'on'

        if not title or not message:
            messages.error(request, "Title and message are required to send an announcement.")
        else:
            course_obj = Course.objects.filter(id=target_course_id).first() if target_course_id else None
            count = NotificationService.broadcast_announcement(
                title=title,
                message=message,
                category=category,
                audience=audience,
                course=course_obj,
                action_url=action_url,
                send_email=send_email,
                send_whatsapp=send_whatsapp,
                sender=request.user,
            )
            wa_suffix = " (with WhatsApp n8n trigger for opted-in users)" if send_whatsapp else ""
            messages.success(request, f"Dispatched notification '{title}' to {count} user(s){wa_suffix}.")
            return redirect('core:manage_notifications')

    recent_dispatches = Notification.objects.filter(created_by__isnull=False).select_related('user', 'created_by')[:25]
    return render(request, 'core/manage_notifications.html', {
        'courses': courses,
        'categories': Notification.Category.choices,
        'recent_dispatches': recent_dispatches,
    })


@login_required
def support_ticket_list_view(request):
    """Student & Staff Support Ticket System with creation & filtered listing."""
    is_staff_role = request.user.is_trainer or request.user.is_administrator

    if request.method == 'POST':
        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()
        category = request.POST.get('category', SupportTicket.Category.TECHNICAL)
        priority = request.POST.get('priority', SupportTicket.Priority.MEDIUM)
        course_id = request.POST.get('course_id', '').strip()
        attachment = request.FILES.get('attachment')

        if not subject or not description:
            messages.error(request, "Subject and issue description are required.")
        else:
            course_obj = Course.objects.filter(id=course_id).first() if course_id else None
            ticket = SupportTicket.objects.create(
                user=request.user,
                course=course_obj,
                category=category,
                priority=priority,
                subject=subject[:200],
                description=description,
                attachment=attachment,
            )
            for staff in CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER], is_active=True):
                NotificationService.notify(
                    user=staff,
                    category=Notification.Category.SUPPORT,
                    title=f"New Support Ticket {ticket.ticket_id} ({ticket.get_priority_display()})",
                    message=f"{request.user.email}: {ticket.subject}",
                    action_url=f"/support/{ticket.ticket_id}/",
                )
            AuditService.log(
                'SUPPORT_TICKET_CREATED',
                actor=request.user,
                request=request,
                target_type='SupportTicket',
                target_id=ticket.ticket_id,
                metadata={'category': ticket.category, 'priority': ticket.priority},
            )
            N8nAutomationService.emit(
                'support.ticket_created',
                f'support_created:{ticket.ticket_id}',
                {
                    'ticket_id': ticket.ticket_id,
                    'student_email': request.user.email,
                    'whatsapp_number': request.user.effective_whatsapp_number,
                    'category': ticket.category,
                    'priority': ticket.priority,
                    'subject': ticket.subject,
                },
            )
            messages.success(request, f"Support ticket {ticket.ticket_id} submitted! Our team will respond shortly.")
            return redirect('core:support_detail', ticket_id=ticket.ticket_id)

    status_filter = request.GET.get('status', '').strip()
    cat_filter = request.GET.get('category', '').strip()
    qs = SupportTicket.objects.all() if is_staff_role else SupportTicket.objects.filter(user=request.user)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if cat_filter:
        qs = qs.filter(category=cat_filter)

    enrolled_courses = Course.objects.filter(
        id__in=Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
    ) if not is_staff_role else Course.objects.filter(is_published=True)

    return render(request, 'core/support_list.html', {
        'tickets': qs.select_related('user', 'course')[:50],
        'categories': SupportTicket.Category.choices,
        'priorities': SupportTicket.Priority.choices,
        'statuses': SupportTicket.Status.choices,
        'selected_status': status_filter,
        'selected_category': cat_filter,
        'courses': enrolled_courses,
        'is_staff_role': is_staff_role,
    })


@login_required
def support_ticket_detail_view(request, ticket_id):
    ticket = get_object_or_404(SupportTicket.objects.select_related('user', 'course', 'assigned_to'), ticket_id=ticket_id)
    is_staff_role = request.user.is_trainer or request.user.is_administrator
    if ticket.user != request.user and not is_staff_role:
        from django.http import Http404
        raise Http404("Support ticket not found.")

    if request.method == 'POST':
        msg_text = request.POST.get('message', '').strip()
        attachment = request.FILES.get('attachment')
        if msg_text or attachment:
            SupportTicketReply.objects.create(
                ticket=ticket,
                author=request.user,
                message=msg_text or "(File attached)",
                attachment=attachment,
                is_staff_reply=is_staff_role,
            )

        if is_staff_role:
            new_status = request.POST.get('status', '').strip()
            if new_status in {c[0] for c in SupportTicket.Status.choices}:
                ticket.status = new_status
            if not ticket.assigned_to:
                ticket.assigned_to = request.user
            ticket.save()
            NotificationService.notify(
                user=ticket.user,
                category=Notification.Category.SUPPORT,
                title=f"Support Ticket {ticket.ticket_id} Updated ({ticket.get_status_display()})",
                message=msg_text or f"Your support ticket status changed to {ticket.get_status_display()}.",
                action_url=f"/support/{ticket.ticket_id}/",
                send_email=True,
                created_by=request.user,
            )
            AuditService.log(
                'SUPPORT_TICKET_UPDATED',
                actor=request.user,
                request=request,
                target_type='SupportTicket',
                target_id=ticket.ticket_id,
                metadata={'status': ticket.status},
            )
            N8nAutomationService.emit(
                'support.ticket_updated',
                f'support_updated:{ticket.ticket_id}:{ticket.status}:{int(ticket.updated_at.timestamp())}',
                {
                    'ticket_id': ticket.ticket_id,
                    'student_email': ticket.user.email,
                    'whatsapp_number': ticket.user.effective_whatsapp_number,
                    'status': ticket.status,
                    'updated_by': request.user.email,
                },
            )
        else:
            if ticket.status == SupportTicket.Status.AWAITING_STUDENT:
                ticket.status = SupportTicket.Status.IN_PROGRESS
                ticket.save(update_fields=['status', 'updated_at'])

        messages.success(request, "Reply added to support ticket.")
        return redirect('core:support_detail', ticket_id=ticket.ticket_id)

    return render(request, 'core/support_detail.html', {
        'ticket': ticket,
        'replies': ticket.replies.select_related('author').all(),
        'statuses': SupportTicket.Status.choices,
        'is_staff_role': is_staff_role,
    })


@admin_required
def admin_operations_view(request):
    """
    Centralized admin operations hub for Database Backups (#19),
    n8n Automation & WhatsApp Hooks (#18), and Security Audit Logs (#20).
    """
    if request.method == 'POST':
        op = request.POST.get('operation', '').strip()
        if op == 'create_backup':
            notes = request.POST.get('notes', '').strip()[:300]
            try:
                record = BackupService.create_backup(triggered_by=request.user, notes=notes)
                AuditService.log(
                    'DATABASE_BACKUP_CREATED',
                    actor=request.user,
                    request=request,
                    target_type='DatabaseBackupRecord',
                    target_id=str(record.id),
                    metadata={'engine': record.engine, 'verified': record.verified, 'file_path': record.file_path},
                )
                messages.success(
                    request,
                    f"Backup created ({record.engine}) — Verified: {'Yes' if record.verified else 'No'} ({record.file_path}).",
                )
            except Exception as exc:
                AuditService.log(
                    'DATABASE_BACKUP_FAILED',
                    actor=request.user,
                    request=request,
                    target_type='DatabaseBackupRecord',
                    metadata={'error': str(exc)[:300]},
                    status=SecurityAuditLog.Status.FAILED,
                )
                messages.error(request, f"Backup creation failed: {exc}")
            return redirect('core:admin_operations')

        if op == 'retry_automation':
            event_id = request.POST.get('event_id', '').strip()
            ok, msg = N8nAutomationService.retry_event(event_id)
            AuditService.log(
                'AUTOMATION_EVENT_RETRIED',
                actor=request.user,
                request=request,
                target_type='AutomationEventLog',
                target_id=str(event_id),
                metadata={'message': msg},
                status=SecurityAuditLog.Status.SUCCESS if ok else SecurityAuditLog.Status.FAILED,
            )
            if ok:
                messages.success(request, msg)
            else:
                messages.warning(request, msg)
            return redirect('core:admin_operations')

        if op == 'update_user_role':
            target_user = get_object_or_404(CustomUser, id=request.POST.get('user_id'))
            new_role = request.POST.get('role', '').strip()
            valid_roles = {c[0] for c in CustomUser.Role.choices}
            if target_user == request.user:
                messages.error(request, "You cannot modify your own administrator role here.")
            elif target_user.is_superuser:
                messages.error(request, "Superuser roles cannot be altered from this panel.")
            elif new_role not in valid_roles:
                messages.error(request, "Invalid role selected.")
            else:
                old_role = target_user.role
                target_user.role = new_role
                target_user.save(update_fields=['role'])
                AuditService.log(
                    'USER_ROLE_CHANGED',
                    actor=request.user,
                    request=request,
                    target_type='User',
                    target_id=str(target_user.id),
                    metadata={'target_email': target_user.email, 'old_role': old_role, 'new_role': new_role},
                )
                messages.success(request, f"Updated role for {target_user.email} from {old_role} to {new_role}.")
            return redirect('core:admin_operations')

    action_filter = request.GET.get('action', '').strip()
    status_filter = request.GET.get('status', '').strip()

    audit_qs = SecurityAuditLog.objects.select_related('actor').all()
    if action_filter:
        audit_qs = audit_qs.filter(action__icontains=action_filter)
    if status_filter:
        audit_qs = audit_qs.filter(status=status_filter)

    distinct_actions = list(
        SecurityAuditLog.objects.order_by('action').values_list('action', flat=True).distinct()[:30]
    )
    from whatsapp_integration.click_to_chat import get_click_to_chat_status
    return render(request, 'core/admin_operations.html', {
        'backups': DatabaseBackupRecord.objects.select_related('triggered_by')[:20],
        'automation_events': AutomationEventLog.objects.all()[:30],
        'audit_logs': audit_qs[:50],
        'distinct_actions': distinct_actions,
        'audit_statuses': SecurityAuditLog.Status.choices,
        'selected_action': action_filter,
        'selected_status': status_filter,
        'n8n_config': N8nAutomationService.get_config(),
        'whatsapp_status': get_click_to_chat_status(),
        'db_engine': connection.vendor,
        'managed_users': CustomUser.objects.order_by('-date_joined')[:30],
        'role_choices': CustomUser.Role.choices,
    })


@csrf_exempt
@require_POST
def n8n_inbound_webhook_api(request):
    """
    Authenticated inbound webhook from n8n to report WhatsApp / workflow delivery callbacks
    back into Django (`AutomationEventLog` + `SecurityAuditLog`).
    """
    cfg = N8nAutomationService.get_config()
    secret = cfg.get('webhook_secret', '')
    if not secret:
        AuditService.log(
            'N8N_WEBHOOK_UNCONFIGURED',
            request=request,
            target_type='AutomationWebhook',
            status=SecurityAuditLog.Status.DENIED,
        )
        return JsonResponse({'status': 'error', 'message': 'N8N_WEBHOOK_SECRET is not configured.'}, status=503)

    raw_body = request.body or b''
    sig_header = request.META.get('HTTP_X_SKILLCRAFT_SIGNATURE', '').strip()
    shared_header = request.META.get('HTTP_X_N8N_WEBHOOK_SECRET', '').strip()
    expected_hmac = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()

    is_valid = (
        (sig_header and hmac.compare_digest(sig_header, expected_hmac))
        or (shared_header and hmac.compare_digest(shared_header, secret))
    )
    if not is_valid:
        AuditService.log(
            'N8N_WEBHOOK_UNAUTHORIZED',
            request=request,
            target_type='AutomationWebhook',
            status=SecurityAuditLog.Status.DENIED,
        )
        return JsonResponse({'status': 'error', 'message': 'Invalid webhook signature.'}, status=403)

    try:
        data = json.loads(raw_body.decode('utf-8') or '{}')
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    idem_key = str(data.get('idempotency_key', '')).strip()[:120]
    delivery_status = str(data.get('delivery_status', '')).strip().upper()
    note = str(data.get('note', '')).strip()[:400]

    updated = False
    if idem_key:
        entry = AutomationEventLog.objects.filter(idempotency_key=idem_key).first()
        if entry:
            if delivery_status in ('SENT', 'DELIVERED', 'OK'):
                entry.status = AutomationEventLog.Status.SENT
                entry.last_error = ''
                updated = True
            elif delivery_status in ('FAILED', 'ERROR'):
                entry.status = AutomationEventLog.Status.FAILED
                entry.last_error = note or 'Reported failed by n8n callback'
                updated = True
            if updated:
                entry.save(update_fields=['status', 'last_error', 'updated_at'])

    AuditService.log(
        'N8N_WEBHOOK_CALLBACK',
        request=request,
        target_type='AutomationEventLog',
        target_id=idem_key or 'callback',
        metadata={'delivery_status': delivery_status or 'ack', 'updated': updated},
    )
    return JsonResponse({'status': 'ok', 'updated': updated})


def pwa_manifest_view(request):
    """Web App Manifest for SkillCraftAIHub PWA mobile installation (#22)."""
    platform_name = getattr(settings, 'PLATFORM_NAME', 'SkillCraftAIHub')
    manifest = {
        'name': f'{platform_name} — AI Learning Platform',
        'short_name': platform_name,
        'description': 'Interactive AI Engineering & Data Science LMS by Chilukur Vishnu Nandan.',
        'start_url': '/',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait-primary',
        'background_color': '#070B14',
        'theme_color': '#070B14',
        'icons': [
            {
                'src': '/static/images/pwa-icon-192.png',
                'sizes': '192x192',
                'type': 'image/png',
                'purpose': 'any maskable',
            },
            {
                'src': '/static/images/pwa-icon-512.png',
                'sizes': '512x512',
                'type': 'image/png',
                'purpose': 'any maskable',
            },
        ],
    }
    return JsonResponse(manifest, content_type='application/manifest+json')


def pwa_service_worker_view(request):
    """Service Worker served at /sw.js with safe network-first HTML handling (#22)."""
    sw_js = """const CACHE_NAME = 'skillcraft-ai-hub-v2';
const STATIC_ASSETS = [
  '/manifest.json',
  '/offline/',
  '/static/css/theme.css',
  '/static/images/pwa-icon-192.png',
  '/static/images/pwa-icon-512.png'
];

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS).catch(() => {}))
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then((cached) => cached || fetch(event.request))
    );
    return;
  }

  // Network-first for HTML/dynamic pages so auth state and CSRF tokens stay fresh
  event.respondWith(
    fetch(event.request).catch(() => caches.match('/offline/').then((off) => off || caches.match('/')))
  );
});
"""
    response = HttpResponse(sw_js, content_type='application/javascript; charset=utf-8')
    response['Cache-Control'] = 'no-cache'
    return response


def pwa_offline_view(request):
    """Branded offline fallback page precached by the PWA service worker (#22)."""
    return render(request, 'core/offline.html')


def robots_txt_view(request):
    """Robots crawler directives & dynamic Sitemap URL (#24)."""
    sitemap_url = request.build_absolute_uri('/sitemap.xml')
    lines = [
        'User-agent: *',
        'Allow: /',
        'Allow: /static/',
        'Disallow: /admin/',
        'Disallow: /accounts/',
        'Disallow: /dashboard/',
        'Disallow: /payments/',
        'Disallow: /enrollments/',
        'Disallow: /assessments/',
        'Disallow: /videos/',
        'Disallow: /progress/',
        'Disallow: /certificates/',
        'Disallow: /chatbot/',
        'Disallow: /interviews/',
        'Disallow: /live-classes/',
        'Disallow: /operations/',
        'Disallow: /analytics/',
        'Disallow: /manage-site-config/',
        'Disallow: /manage-inquiries/',
        'Disallow: /manage-notifications/',
        'Disallow: /crm/',
        'Disallow: /support/',
        'Disallow: /notifications/',
        'Disallow: /gmail/',
        'Disallow: /api/',
        'Disallow: /webhooks/',
        'Disallow: /finish-signup',
        'Disallow: /*?q=',
        'Disallow: /*?category=',
        f'Sitemap: {sitemap_url}',
    ]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')


def sitemap_xml_view(request):
    """Dynamic XML Sitemap listing canonical, public, indexable URLs only."""
    static_named_urls = [
        ('core:home', '1.0', 'daily'),
        ('core:about_trainer', '0.9', 'weekly'),
        ('core:about', '0.8', 'monthly'),
        ('courses:list', '0.9', 'daily'),
        ('courses:combo_default', '0.8', 'weekly'),
        ('core:blog_list', '0.8', 'weekly'),
        ('core:contact', '0.7', 'monthly'),
        ('core:faq', '0.6', 'monthly'),
    ]
    url_entries = []
    seen_locs = set()
    for name, priority, freq in static_named_urls:
        try:
            loc = request.build_absolute_uri(reverse(name))
            if loc not in seen_locs:
                seen_locs.add(loc)
                url_entries.append((loc, '', freq, priority))
        except Exception:
            continue

    for course in Course.objects.filter(is_published=True).order_by('id'):
        loc = request.build_absolute_uri(reverse('courses:detail', kwargs={'slug': course.slug}))
        if loc in seen_locs:
            continue
        seen_locs.add(loc)
        lastmod = course.updated_at.strftime('%Y-%m-%d') if getattr(course, 'updated_at', None) else ''
        url_entries.append((loc, lastmod, 'weekly', '0.85'))

    for combo in ComboPackage.objects.filter(is_active=True).order_by('id'):
        try:
            loc = request.build_absolute_uri(reverse('courses:combo_detail', kwargs={'slug': combo.slug}))
            if loc not in seen_locs:
                seen_locs.add(loc)
                url_entries.append((loc, '', 'weekly', '0.80'))
        except Exception:
            continue

    for post in BlogPost.objects.filter(is_published=True).order_by('-published_at', 'id'):
        loc = request.build_absolute_uri(reverse('core:blog_detail', kwargs={'slug': post.slug}))
        if loc in seen_locs:
            continue
        seen_locs.add(loc)
        ref_date = post.updated_at.date() if getattr(post, 'updated_at', None) else post.published_at
        lastmod = ref_date.strftime('%Y-%m-%d') if ref_date else ''
        url_entries.append((loc, lastmod, 'monthly', '0.75'))

    xml_parts = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq, priority in url_entries:
        xml_parts.append('  <url>')
        xml_parts.append(f'    <loc>{html.escape(loc)}</loc>')
        if lastmod:
            xml_parts.append(f'    <lastmod>{lastmod}</lastmod>')
        xml_parts.append(f'    <changefreq>{freq}</changefreq>')
        xml_parts.append(f'    <priority>{priority}</priority>')
        xml_parts.append('  </url>')
    xml_parts.append('</urlset>')
    return HttpResponse('\n'.join(xml_parts), content_type='application/xml; charset=utf-8')
