from urllib.parse import urlencode

from django.conf import settings


MAX_MESSAGE_LENGTH = 4096


class ClickToChatConfigurationError(ValueError):
    pass


def _is_enabled():
    return (
        bool(getattr(settings, 'WHATSAPP_ENABLED', False))
        and getattr(settings, 'WHATSAPP_INTEGRATION_TYPE', 'click_to_chat') == 'click_to_chat'
        and not bool(getattr(settings, 'WHATSAPP_CLOUD_API_ENABLED', False))
    )


def get_whatsapp_base_url():
    base_url = getattr(settings, 'WHATSAPP_BASE_URL', 'https://wa.me').strip().rstrip('/')
    if base_url != 'https://wa.me':
        raise ClickToChatConfigurationError(
            'WHATSAPP_BASE_URL must be exactly https://wa.me.'
        )
    return base_url


def get_whatsapp_number():
    raw_number = str(getattr(settings, 'WHATSAPP_PHONE_NUMBER', '') or '').strip()
    digits = ''.join(char for char in raw_number if char.isdigit())
    if not digits:
        raise ClickToChatConfigurationError(
            'WHATSAPP_PHONE_NUMBER is required for Click-to-Chat.'
        )

    country_code = ''.join(
        char for char in str(
            getattr(settings, 'WHATSAPP_DEFAULT_COUNTRY_CODE', '91') or ''
        ) if char.isdigit()
    )
    if country_code and not digits.startswith(country_code):
        digits = country_code + digits

    if not 8 <= len(digits) <= 15:
        raise ClickToChatConfigurationError(
            'WHATSAPP_PHONE_NUMBER must contain 8 to 15 digits.'
        )
    return digits


def _clean_message(message):
    message = str(message or '').strip()
    message = ''.join(
        char for char in message
        if char in '\n\t' or ord(char) >= 32
    )
    if len(message) > MAX_MESSAGE_LENGTH:
        raise ClickToChatConfigurationError(
            f'WhatsApp prefilled messages cannot exceed {MAX_MESSAGE_LENGTH} characters.'
        )
    return message


def generate_whatsapp_link(message=None):
    if not _is_enabled():
        return ''

    base_url = get_whatsapp_base_url()
    number = get_whatsapp_number()
    link = f'{base_url}/{number}'
    cleaned_message = _clean_message(message)
    if cleaned_message:
        link = f'{link}?{urlencode({"text": cleaned_message})}'
    return link


def generate_general_enquiry_link():
    return generate_whatsapp_link(
        'Hello SkillCraft.AI Team, I would like to know more about your training programs.'
    )


def generate_course_enquiry_link(course_name):
    course_name = str(course_name or '').strip()
    if not course_name:
        raise ClickToChatConfigurationError('Course name is required.')
    return generate_whatsapp_link(
        f'Hello SkillCraft.AI Team, I am interested in the {course_name} course. '
        'Please share the syllabus, duration and fee details.'
    )


def generate_admission_enquiry_link():
    return generate_whatsapp_link(
        'Hello SkillCraft.AI Team, I would like to enquire about admission to SkillCraft.AI.'
    )


def generate_payment_support_link(payment_reference=None):
    message = (
        'Hello SkillCraft.AI Team, I need assistance regarding my course payment.'
    )
    payment_reference = str(payment_reference or '').strip()
    if payment_reference:
        message += f' Payment reference: {payment_reference}'
    return generate_whatsapp_link(message)


def generate_technical_support_link():
    return generate_whatsapp_link(
        'Hello SkillCraft.AI Team, I need technical assistance with my student account.'
    )


def mask_whatsapp_number():
    try:
        number = get_whatsapp_number()
    except ClickToChatConfigurationError:
        return ''
    if len(number) <= 4:
        return '*' * len(number)
    return f'{number[:2]} {"*" * (len(number) - 6)} {number[-4:]}'


def get_click_to_chat_status():
    configured = False
    number = ''
    error = ''
    try:
        number = get_whatsapp_number()
        get_whatsapp_base_url()
        configured = True
    except ClickToChatConfigurationError as exc:
        error = str(exc)

    return {
        'enabled': _is_enabled(),
        'configured': configured,
        'integration_type': getattr(settings, 'WHATSAPP_INTEGRATION_TYPE', ''),
        'base_url': getattr(settings, 'WHATSAPP_BASE_URL', ''),
        'number': number,
        'masked_number': mask_whatsapp_number(),
        'error': error,
    }
