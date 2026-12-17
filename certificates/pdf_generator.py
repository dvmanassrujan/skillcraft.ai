import io

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


NAVY = colors.HexColor('#0B1F3A')
TEAL = colors.HexColor('#0F766E')
GOLD = colors.HexColor('#C9A227')
TEXT = colors.HexColor('#172033')
MUTED = colors.HexColor('#526177')
PALE_TEAL = colors.HexColor('#E7F5F3')


def _wrapped_lines(p, text, max_width, font, size):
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
    return lines


def _draw_centered_wrapped(p, text, center_x, y, max_width, font, size, leading):
    p.setFont(font, size)
    lines = _wrapped_lines(p, text, max_width, font, size)
    for line in lines:
        p.drawCentredString(center_x, y, line)
        y -= leading
    return y


def generate_certificate_pdf(certificate, verification_url='') -> bytes:
    """
    Generate the approved SkillCraftAIHub A4 landscape course completion certificate.
    """
    buffer = io.BytesIO()
    width, height = landscape(A4)
    p = canvas.Canvas(buffer, pagesize=landscape(A4), pageCompression=0)
    margin = 42

    p.setFillColor(colors.white)
    p.rect(0, 0, width, height, fill=True, stroke=False)

    p.setFillColor(NAVY)
    p.rect(0, height - 96, width, 96, fill=True, stroke=False)
    p.setFillColor(TEAL)
    p.rect(0, height - 102, width, 6, fill=True, stroke=False)
    p.setFillColor(GOLD)
    p.rect(0, height - 108, width, 6, fill=True, stroke=False)

    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 21)
    p.drawString(margin, height - 48, 'SkillCraftAIHub')
    p.setFillColor(PALE_TEAL)
    p.setFont('Helvetica-Bold', 8.5)
    p.drawString(margin, height - 68, 'LEARN. BUILD. GROW.')

    status_text = 'ACTIVE' if certificate.is_active else 'REVOKED'
    status_color = TEAL if certificate.is_active else colors.HexColor('#B91C1C')
    p.setFillColor(status_color)
    p.roundRect(width - 184, height - 64, 142, 28, 14, fill=True, stroke=False)
    p.setFillColor(colors.white)
    p.setFont('Helvetica-Bold', 9)
    p.drawCentredString(width - 113, height - 54, f'CERTIFICATE {status_text}')

    p.setStrokeColor(GOLD)
    p.setLineWidth(1.3)
    p.rect(24, 24, width - 48, height - 48, fill=False, stroke=True)
    p.setStrokeColor(TEAL)
    p.setLineWidth(0.7)
    p.rect(30, 30, width - 60, height - 60, fill=False, stroke=True)

    p.setFillColor(NAVY)
    p.setFont('Helvetica-Bold', 24)
    p.drawCentredString(width / 2, height - 148, 'CERTIFICATE OF COURSE COMPLETION')

    p.setFillColor(MUTED)
    p.setFont('Helvetica', 11)
    p.drawCentredString(width / 2, height - 174, 'This certificate is proudly presented to')

    student_name = certificate.user.get_full_name() or certificate.user.username
    p.setFillColor(TEAL)
    p.setFont('Helvetica-Bold', 23)
    p.drawCentredString(width / 2, height - 216, student_name.upper())
    p.setStrokeColor(GOLD)
    p.setLineWidth(1)
    p.line(width / 2 - 170, height - 226, width / 2 + 170, height - 226)

    p.setFillColor(MUTED)
    p.setFont('Helvetica', 10.5)
    p.drawCentredString(width / 2, height - 250, 'for successfully completing the course')

    p.setFillColor(NAVY)
    p.setFont('Helvetica-Bold', 20)
    y = _draw_centered_wrapped(
        p,
        certificate.course.title,
        width / 2,
        height - 286,
        width - 170,
        'Helvetica-Bold',
        20,
        24,
    )

    p.setFillColor(TEXT)
    p.setFont('Helvetica', 9.5)
    wording = (
        'and meeting the course completion and assessment requirements prescribed by '
        'SkillCraftAIHub. This certificate records completion of a course offered by '
        'SkillCraftAIHub and is issued by the institution.'
    )
    y = _draw_centered_wrapped(
        p,
        wording,
        width / 2,
        y - 18,
        width - 150,
        'Helvetica',
        9.5,
        13,
    )

    details_y = max(132, y - 22)
    p.setFillColor(PALE_TEAL)
    p.roundRect(margin, details_y - 25, width - (2 * margin), 55, 8, fill=True, stroke=False)
    p.setFillColor(MUTED)
    p.setFont('Helvetica-Bold', 8)
    p.drawString(margin + 14, details_y + 14, 'CERTIFICATE ID')
    p.drawString(margin + 240, details_y + 14, 'DATE OF ISSUE')
    p.drawString(margin + 410, details_y + 14, 'COURSE DURATION')
    p.drawString(margin + 565, details_y + 14, 'ASSESSMENT STATUS')

    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 9)
    p.drawString(margin + 14, details_y - 2, certificate.certificate_code)
    p.drawString(margin + 240, details_y - 2, certificate.issue_date.strftime('%d %B %Y'))
    p.drawString(margin + 410, details_y - 2, f'{certificate.course.duration_hours} hours')
    p.drawString(margin + 565, details_y - 2, certificate.assessment_status.title())

    qr_url = verification_url or certificate.get_absolute_url()
    qr_widget = QrCodeWidget(qr_url)
    qr_widget.barWidth = 74
    qr_widget.barHeight = 74
    qr_drawing = Drawing(74, 74)
    qr_drawing.add(qr_widget)
    renderPDF.draw(qr_drawing, p, margin, 55)

    p.setFillColor(MUTED)
    p.setFont('Helvetica-Bold', 8)
    p.drawString(margin + 90, 112, 'VERIFICATION')
    p.setFont('Helvetica', 7.5)
    p.drawString(margin + 90, 98, 'Scan the QR code to verify this certificate.')
    p.drawString(margin + 90, 86, qr_url[:82])

    signature_x = width - 320
    p.setStrokeColor(GOLD)
    p.setLineWidth(1)
    p.line(signature_x, 92, width - margin, 92)
    p.setFillColor(NAVY)
    p.setFont('Helvetica-Oblique', 16)
    p.drawString(signature_x + 8, 106, 'C. Vishnu Nandan')
    p.setFillColor(TEXT)
    p.setFont('Helvetica-Bold', 9.5)
    p.drawString(signature_x, 76, 'C. Vishnu Nandan')
    p.setFillColor(MUTED)
    p.setFont('Helvetica', 8.5)
    p.drawString(signature_x, 62, 'Trainer & CEO, SkillCraftAIHub')

    p.setFillColor(MUTED)
    p.setFont('Helvetica', 7.2)
    disclaimer = (
        'Private institute-issued course completion certificate; not a government-accredited '
        'qualification unless separately authorized.'
    )
    p.drawCentredString(width / 2, 43, disclaimer)

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.getvalue()
