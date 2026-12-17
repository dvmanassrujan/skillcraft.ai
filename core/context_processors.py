from django.conf import settings
from django.templatetags.static import static as static_url
from courses.models import ComboPackage, CourseCategory
from whatsapp_integration.click_to_chat import (
    ClickToChatConfigurationError,
    generate_admission_enquiry_link,
    generate_general_enquiry_link,
    generate_payment_support_link,
    generate_technical_support_link,
    get_click_to_chat_status,
)
from .models import SiteConfiguration, Notification


def global_platform_context(request):
    """
    Injects platform-wide contextual variables into all rendered templates.
    """
    active_combo = ComboPackage.objects.filter(is_active=True).first()
    categories = CourseCategory.objects.all()
    try:
        site_config = SiteConfiguration.get_solo()
    except Exception:
        site_config = None

    unread_notifications_count = 0
    if getattr(request, 'user', None) and request.user.is_authenticated:
        try:
            unread_notifications_count = Notification.objects.filter(user=request.user, is_read=False).count()
        except Exception:
            unread_notifications_count = 0

    wa_status = get_click_to_chat_status()
    wa_active = bool(wa_status.get('enabled') and wa_status.get('configured'))
    wa_general_link = ''
    wa_admission_link = ''
    wa_payment_support_link = ''
    wa_tech_support_link = ''
    if wa_active:
        try:
            wa_general_link = generate_general_enquiry_link()
            wa_admission_link = generate_admission_enquiry_link()
            wa_payment_support_link = generate_payment_support_link()
            wa_tech_support_link = generate_technical_support_link()
        except ClickToChatConfigurationError:
            wa_active = False
            wa_general_link = ''
            wa_admission_link = ''
            wa_payment_support_link = ''
            wa_tech_support_link = ''

    origin = f"{request.scheme}://{request.get_host()}" if hasattr(request, 'get_host') else ''
    default_og_image = request.build_absolute_uri(static_url('images/icon-512.png')) if hasattr(request, 'build_absolute_uri') else ''

    return {
        'PLATFORM_NAME': site_config.institute_name if site_config else 'SkillCraftAIHub',
        'BRAND_NAME': 'SkillCraftAIHub',
        'BRAND_TAGLINE': 'Learn. Build. Grow.',
        'PLATFORM_TAGLINE': site_config.institute_tagline if site_config else 'Learn. Build. Grow.',
        'SUPPORT_EMAIL': site_config.support_email if site_config else 'SkillCraftAIHub2026@gmail.com',
        'INSTAGRAM_URL': (site_config.instagram_url if site_config and site_config.instagram_url else 'https://www.instagram.com/skillcraftaihub?evlk=MWlldXgyb3V6ZGFmcQ%3D%3D&utm_source=qr'),
        'YOUTUBE_CHANNEL_URL': (site_config.youtube_url if site_config and site_config.youtube_url else 'https://www.youtube.com/@vishnunandan2870'),
        'FACEBOOK_URL': (site_config.facebook_url if site_config and getattr(site_config, 'facebook_url', '') else ''),
        'LINKEDIN_URL': (site_config.trainer_linkedin_url if site_config and site_config.trainer_linkedin_url else ''),
        'GITHUB_URL': (site_config.trainer_github_url if site_config and site_config.trainer_github_url else ''),
        'PORTFOLIO_URL': (site_config.trainer_portfolio_url if site_config and site_config.trainer_portfolio_url else ''),
        'SITE_ORIGIN': origin,
        'CANONICAL_URL': f"{origin}{request.path}" if origin and hasattr(request, 'path') else '',
        'DEFAULT_OG_IMAGE_URL': default_og_image,
        'SITE_CONFIG': site_config,
        'ACTIVE_COMBO': active_combo,
        'HEADER_CATEGORIES': categories,
        'UNREAD_NOTIFICATIONS_COUNT': unread_notifications_count,
        'RAZORPAY_KEY_ID': getattr(settings, 'RAZORPAY_KEY_ID', ''),
        'IS_R2_CONFIGURED': bool(getattr(settings, 'CLOUDFLARE_R2_ACCESS_KEY_ID', '')),
        'IS_YOUTUBE_CONFIGURED': bool(getattr(settings, 'YOUTUBE_API_KEY', '')),
        'WHATSAPP_CLICK_TO_CHAT_ENABLED': wa_active,
        'WHATSAPP_STATUS': wa_status,
        'WHATSAPP_GENERAL_LINK': wa_general_link,
        'WHATSAPP_ADMISSION_LINK': wa_admission_link,
        'WHATSAPP_PAYMENT_SUPPORT_LINK': wa_payment_support_link,
        'WHATSAPP_TECH_SUPPORT_LINK': wa_tech_support_link,
        'WHATSAPP_GENERAL_MESSAGE': 'Hello SkillCraft.AI Team, I would like to know more about your training programs.',
    }
