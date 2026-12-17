import io
import textwrap
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def generate_ats_resume_pdf(profile) -> bytes:
    """
    Generates a clean, single-column ATS-compliant PDF resume from StudentResumeProfile.
    """
    buffer = io.BytesIO()
    width, height = A4
    margin = 48
    max_chars = 92
    p = canvas.Canvas(buffer, pagesize=A4)
    y = height - 48

    def ensure_space(needed=40):
        nonlocal y
        if y - needed < 48:
            p.showPage()
            y = height - 48

    def draw_heading(title):
        nonlocal y
        ensure_space(45)
        y -= 10
        p.setFont('Helvetica-Bold', 11)
        p.setFillColor(colors.HexColor('#1E3A8A'))
        p.drawString(margin, y, title.upper())
        y -= 4
        p.setStrokeColor(colors.HexColor('#CBD5E1'))
        p.line(margin, y, width - margin, y)
        y -= 14

    def draw_wrapped(text, font='Helvetica', size=9.5, color='#1E293B', bullet=False):
        nonlocal y
        if not text:
            return
        p.setFont(font, size)
        p.setFillColor(colors.HexColor(color))
        prefix = '• ' if bullet else ''
        for para in str(text).splitlines():
            wrapped = textwrap.wrap(para.strip(), width=max_chars) or ['']
            for idx, line in enumerate(wrapped):
                ensure_space(16)
                line_text = f"{prefix}{line}" if idx == 0 else (f"  {line}" if bullet else line)
                p.drawString(margin, y, line_text)
                y -= 13

    # Header
    name = profile.full_name or profile.student.get_full_name() or profile.student.username
    p.setFont('Helvetica-Bold', 18)
    p.setFillColor(colors.HexColor('#0F172A'))
    p.drawString(margin, y, name)
    y -= 18

    if profile.target_role:
        p.setFont('Helvetica-Bold', 11)
        p.setFillColor(colors.HexColor('#2563EB'))
        p.drawString(margin, y, profile.target_role)
        y -= 15

    contact_parts = [part for part in [profile.student.email, profile.phone, profile.location] if part]
    draw_wrapped(' | '.join(contact_parts), size=9, color='#475569')
    links = [lnk for lnk in [profile.linkedin_url, profile.github_url, profile.portfolio_url] if lnk]
    if links:
        draw_wrapped(' | '.join(links), size=8.5, color='#2563EB')

    if profile.summary:
        draw_heading('Professional Summary')
        draw_wrapped(profile.summary)

    if profile.skills:
        draw_heading('Technical Skills')
        draw_wrapped(profile.skills)

    if profile.experience_entries or profile.experience_summary:
        draw_heading('Experience')
        for exp in (profile.experience_entries or []):
            role_line = f"{exp.get('role', '')} — {exp.get('company', '')} ({exp.get('period', '')})".strip(' —()')
            if role_line:
                draw_wrapped(role_line, font='Helvetica-Bold', size=9.8, color='#0F172A')
            if exp.get('highlights'):
                draw_wrapped(exp.get('highlights'), bullet=True)
        if profile.experience_summary:
            draw_wrapped(profile.experience_summary)

    if profile.projects:
        draw_heading('Technical Projects')
        for proj in profile.projects:
            header = f"{proj.get('title', '')}"
            if proj.get('tech_stack'):
                header += f" | Tech: {proj.get('tech_stack')}"
            draw_wrapped(header, font='Helvetica-Bold', size=9.8, color='#0F172A')
            if proj.get('summary'):
                draw_wrapped(proj.get('summary'), bullet=True)
            if proj.get('link'):
                draw_wrapped(f"Link: {proj.get('link')}", size=8.5, color='#2563EB')

    if profile.education_entries or profile.education:
        draw_heading('Education')
        for edu in (profile.education_entries or []):
            edu_line = f"{edu.get('degree', '')} — {edu.get('institution', '')} ({edu.get('period', '')})".strip(' —()')
            if edu.get('score'):
                edu_line += f" | {edu.get('score')}"
            draw_wrapped(edu_line, font='Helvetica-Bold', size=9.5)
        if profile.education:
            draw_wrapped(profile.education)

    if profile.certifications:
        draw_heading('Certifications & Achievements')
        for cert in profile.certifications:
            line = f"{cert.get('title', '')}"
            if cert.get('issuer'):
                line += f" — {cert.get('issuer')}"
            if cert.get('year'):
                line += f" ({cert.get('year')})"
            draw_wrapped(line, bullet=True)

    if not any([profile.summary, profile.skills, profile.projects, profile.experience_entries, profile.education_entries]) and profile.resume_text:
        draw_heading('Resume Details')
        draw_wrapped(profile.resume_text)

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.read()
