import io

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


NAVY = colors.HexColor('#0F172A')
BLUE = colors.HexColor('#2563EB')
LIGHT_BLUE = colors.HexColor('#DBEAFE')
TEXT = colors.HexColor('#1E293B')
MUTED = colors.HexColor('#64748B')
BORDER = colors.HexColor('#CBD5E1')
PANEL = colors.HexColor('#F8FAFC')
GREEN = colors.HexColor('#047857')


def _draw_wrapped_text(p, text, x, y, max_width, font='Helvetica', size=9, leading=12):
    p.setFont(font, size)
    words = str(text or '').split()
    lines = []
    current = ''
    for word in words:
        candidate = f'{current} {word}'.strip()
        if current and p.stringWidth(candidate, font, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)

    for line in lines:
        p.drawString(x, y, line)
        y -= leading
    return y


def _draw_signature(p, width, y):
    signature_x = width - 210
    p.setStrokeColor(BORDER)
    p.setLineWidth(0.8)
    p.line(signature_x, y + 38, width - 48, y + 38)

    p.setFillColor(BLUE)
    p.setFont('Helvetica-Oblique', 18)
    p.drawString(signature_x + 8, y + 49, 'C. Vishnu Nandan')

    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 10)
    p.drawString(signature_x, y + 18, 'C. Vishnu Nandan')
    p.setFillColor(MUTED)
    p.setFont('Helvetica', 9)
    p.drawString(signature_x, y + 5, 'CEO & Trainer')
    p.setFont('Helvetica', 7.5)
    p.drawString(signature_x, y - 8, 'Digitally signed receipt')


def generate_receipt_pdf(order, payment) -> bytes:
    """
    Generate a professional, printable payment receipt without changing payment data.
    """
    buffer = io.BytesIO()
    width, height = A4
    p = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
    margin = 48
    content_width = width - (2 * margin)

    # Header
    p.setFillColor(NAVY)
    p.rect(0, height - 126, width, 126, fill=True, stroke=False)
    p.setFillColor(BLUE)
    p.roundRect(margin, height - 74, 38, 38, 8, fill=True, stroke=False)
    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 19)
    p.drawCentredString(margin + 19, height - 62, 'S')

    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 22)
    p.drawString(margin + 50, height - 56, 'SkillCraft AI')
    p.setFillColor(LIGHT_BLUE)
    p.setFont('Helvetica', 9.5)
    p.drawString(margin + 50, height - 74, 'ENTERPRISE LMS  •  VERIFIED PAYMENT')

    p.setFillColor(GREEN)
    p.roundRect(width - 220, height - 77, 172, 30, 15, fill=True, stroke=False)
    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 9.5)
    p.drawCentredString(width - 134, height - 66, 'PAID & VERIFIED')

    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 10)
    p.drawRightString(width - margin, height - 95, f"RECEIPT  {order.order_number}")
    p.setFillColor(LIGHT_BLUE)
    p.setFont('Helvetica', 8.5)
    p.drawRightString(width - margin, height - 110, 'Official payment receipt')

    # Issuer details
    y = height - 160
    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 10)
    p.drawString(margin, y, 'ISSUED BY')
    p.setFillColor(MUTED)
    p.setFont('Helvetica', 8.5)
    p.drawString(margin, y - 16, 'SkillCraft AI Enterprise LMS')

    from core.models import SiteConfiguration

    site_cfg = SiteConfiguration.objects.first()
    address = site_cfg.institute_address if site_cfg else (
        'Upstairs, Chilukur Cellulars, Kalamma Street, Ballari - 583101, Karnataka, India'
    )
    official_email = site_cfg.official_email if site_cfg else 'SkillCraftAIHub@gmail.com'
    phone = site_cfg.phone_number if site_cfg else '+91 6363023483'
    address = address.replace('\n', ' ')
    y = _draw_wrapped_text(p, address, margin, y - 31, content_width, size=8.5, leading=11)
    p.setFillColor(MUTED)
    p.setFont('Helvetica', 8.5)
    p.drawString(margin, y - 2, f'Phone: {phone}   •   Email: {official_email}')

    # Student and transaction panels
    panel_y = y - 92
    panel_height = 72
    panel_gap = 14
    panel_width = (content_width - panel_gap) / 2
    p.setFillColor(PANEL)
    p.roundRect(margin, panel_y, panel_width, panel_height, 8, fill=True, stroke=False)
    p.roundRect(margin + panel_width + panel_gap, panel_y, panel_width, panel_height, 8, fill=True, stroke=False)

    p.setFillColor(BLUE)
    p.setFont('Helvetica-Bold', 9)
    p.drawString(margin + 14, panel_y + 52, 'BILL TO')
    p.drawString(margin + panel_width + panel_gap + 14, panel_y + 52, 'TRANSACTION')

    student = order.user
    student_name = student.get_full_name() or student.username
    paid_at = (payment.created_at or order.created_at or timezone.now()).strftime('%d %b %Y, %I:%M %p')
    left_x = margin + 14
    right_x = margin + panel_width + panel_gap + 14
    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 10)
    p.drawString(left_x, panel_y + 34, student_name[:42])
    p.setFont('Helvetica', 8.5)
    p.setFillColor(MUTED)
    p.drawString(left_x, panel_y + 19, student.email[:48])
    if student.phone_number:
        p.drawString(left_x, panel_y + 7, student.phone_number)

    p.setFont('Helvetica', 8.5)
    p.drawString(right_x, panel_y + 34, f'Payment ID: {payment.razorpay_payment_id or "Verified"}')
    p.drawString(right_x, panel_y + 19, f'Order ID: {order.razorpay_order_id or "N/A"}')
    p.drawString(right_x, panel_y + 7, f'Date: {paid_at}')

    # Itemized payment table
    table_y = panel_y - 58
    p.setFillColor(NAVY)
    p.roundRect(margin, table_y, content_width, 28, 6, fill=True, stroke=False)
    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 9)
    p.drawString(margin + 14, table_y + 10, 'DESCRIPTION')
    p.drawString(margin + 285, table_y + 10, 'TYPE')
    p.drawRightString(width - margin - 14, table_y + 10, 'AMOUNT')

    item_title = order.course.title if order.course else (
        order.combo_package.title if order.combo_package else 'SkillCraft AI Program'
    )
    item_y = table_y - 42
    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 10)
    p.drawString(margin + 14, item_y, item_title[:42])
    p.setFont('Helvetica', 9)
    p.setFillColor(MUTED)
    p.drawString(margin + 285, item_y, order.get_item_type_display())
    p.setFont('Helvetica-Bold', 10)
    p.setFillColor(TEXT)
    p.drawRightString(width - margin - 14, item_y, f'{payment.currency} {payment.amount}')

    item_y -= 20
    p.setStrokeColor(BORDER)
    p.line(margin, item_y + 8, width - margin, item_y + 8)

    # Preserve original amount and discount details when available.
    detail_y = item_y - 10
    if order.original_amount is not None:
        p.setFont('Helvetica', 8.5)
        p.setFillColor(MUTED)
        p.drawString(margin + 14, detail_y, 'Original amount')
        p.drawRightString(width - margin - 14, detail_y, f'{order.currency} {order.original_amount}')
        detail_y -= 16
    if order.discount_amount:
        p.setFont('Helvetica', 8.5)
        p.setFillColor(MUTED)
        discount_label = f'Discount ({order.applied_code})' if order.applied_code else 'Discount'
        p.drawString(margin + 14, detail_y, discount_label)
        p.drawRightString(width - margin - 14, detail_y, f'- {order.currency} {order.discount_amount}')
        detail_y -= 16

    # Combo courses
    if order.item_type == order.ItemType.COMBO and order.combo_package:
        p.setFillColor(MUTED)
        p.setFont('Helvetica-Bold', 8.5)
        p.drawString(margin + 14, detail_y, 'INCLUDES')
        included = ', '.join(c.title for c in order.combo_package.courses.all())
        detail_y = _draw_wrapped_text(
            p, included, margin + 14, detail_y - 15, content_width - 28,
            font='Helvetica', size=8.5, leading=11,
        )

    # Total
    total_y = detail_y - 33
    p.setFillColor(LIGHT_BLUE)
    p.roundRect(margin, total_y, content_width, 44, 8, fill=True, stroke=False)
    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 10)
    p.drawString(margin + 14, total_y + 17, 'TOTAL AMOUNT PAID')
    p.setFillColor(GREEN)
    p.setFont('Helvetica-Bold', 15)
    p.drawRightString(width - margin - 14, total_y + 14, f'{payment.currency} {payment.amount}')

    # Signature and footer
    signature_y = 118
    _draw_signature(p, width, signature_y)

    p.setStrokeColor(BORDER)
    p.line(margin, 76, width - margin, 76)
    p.setFillColor(MUTED)
    p.setFont('Helvetica', 7.5)
    p.drawCentredString(
        width / 2,
        58,
        'This is a system-generated verified payment receipt from SkillCraft AI LMS.',
    )
    p.drawCentredString(width / 2, 45, 'Keep this receipt for your records.')

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.getvalue()
