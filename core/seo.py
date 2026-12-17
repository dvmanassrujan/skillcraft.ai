import json
from django.templatetags.static import static


TRAINING_SUBJECTS = [
    "Python Programming",
    "MySQL Database",
    "Artificial Intelligence",
    "Machine Learning",
    "Deep Learning",
    "Prompt Engineering",
    "Generative AI",
    "Large Language Models",
    "Agentic AI",
    "Career Preparation",
    "Resume Building",
    "Soft Skills",
    "Interview Preparation",
]


def get_site_origin(request) -> str:
    return f"{request.scheme}://{request.get_host()}"


def get_canonical_url(request, path: str | None = None) -> str:
    target_path = path if path is not None else request.path
    if not target_path.startswith('/'):
        target_path = '/' + target_path
    return f"{get_site_origin(request)}{target_path}"


def absolute_static_url(request, static_path: str) -> str:
    return request.build_absolute_uri(static(static_path))


def get_organization_same_as(site_config) -> list[str]:
    if not site_config:
        return []
    candidates = [
        getattr(site_config, 'youtube_url', ''),
        getattr(site_config, 'instagram_url', ''),
        getattr(site_config, 'facebook_url', ''),
        getattr(site_config, 'trainer_linkedin_url', ''),
    ]
    return [u.strip() for u in candidates if u and u.strip()]


def get_trainer_same_as(site_config) -> list[str]:
    if not site_config:
        return []
    candidates = [
        getattr(site_config, 'trainer_linkedin_url', ''),
        getattr(site_config, 'youtube_url', ''),
        getattr(site_config, 'trainer_github_url', ''),
        getattr(site_config, 'trainer_portfolio_url', ''),
    ]
    return [u.strip() for u in candidates if u and u.strip()]


def build_organization_schema(request, site_config) -> dict:
    origin = get_site_origin(request)
    org_name = "SkillCraftAIHub"
    logo_url = absolute_static_url(request, "images/icon-512.png")
    email = getattr(site_config, 'official_email', '') or "SkillCraftAIHub@gmail.com"
    phone = getattr(site_config, 'phone_number', '') or ""
    same_as = get_organization_same_as(site_config)

    schema = {
        "@context": "https://schema.org",
        "@type": "EducationalOrganization",
        "@id": f"{origin}/#organization",
        "name": org_name,
        "alternateName": ["SkillCraft AI", "SkillCraftAIHub Ballari"],
        "slogan": "Learn. Build. Grow.",
        "description": (
            "SkillCraftAIHub is a technical training institution and online learning platform in Ballari, "
            "Karnataka, India offering structured training in Python, MySQL, Artificial Intelligence, "
            "Machine Learning, Deep Learning, Prompt Engineering, Generative AI, LLMs, Agentic AI, and Career Preparation."
        ),
        "url": f"{origin}/",
        "logo": {
            "@type": "ImageObject",
            "url": logo_url,
        },
        "email": email,
        "founder": {"@id": f"{origin}/#person-trainer"},
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Ballari",
            "addressRegion": "Karnataka",
            "addressCountry": "IN",
        },
        "areaServed": "IN",
        "knowsAbout": TRAINING_SUBJECTS,
    }
    if phone:
        schema["telephone"] = phone
    if same_as:
        schema["sameAs"] = same_as
    return schema


def build_person_schema(request, site_config) -> dict:
    origin = get_site_origin(request)
    photo_url = absolute_static_url(request, "images/trainer_vishnu.jpg")
    same_as = get_trainer_same_as(site_config)
    summary = getattr(site_config, 'trainer_summary', '') or (
        "C. Vishnu Nandan is the Trainer and CEO of SkillCraftAIHub in Ballari, Karnataka, India."
    )
    schema = {
        "@context": "https://schema.org",
        "@type": "Person",
        "@id": f"{origin}/#person-trainer",
        "name": "C. Vishnu Nandan",
        "alternateName": ["Chilukur Vishnu Nandan", "Vishnu Nandan"],
        "jobTitle": "Trainer and CEO",
        "worksFor": {"@id": f"{origin}/#organization"},
        "url": f"{origin}/about-trainer/",
        "image": photo_url,
        "description": summary,
        "homeLocation": {
            "@type": "Place",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Ballari",
                "addressRegion": "Karnataka",
                "addressCountry": "IN",
            },
        },
        "knowsAbout": TRAINING_SUBJECTS,
    }
    if same_as:
        schema["sameAs"] = same_as
    return schema


def build_website_schema(request) -> dict:
    origin = get_site_origin(request)
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": f"{origin}/#website",
        "name": "SkillCraftAIHub",
        "alternateName": "SkillCraftAIHub – Learn. Build. Grow.",
        "url": f"{origin}/",
        "publisher": {"@id": f"{origin}/#organization"},
        "inLanguage": "en-IN",
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{origin}/courses/?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    }


def build_breadcrumb_schema(request, items: list[tuple[str, str]]) -> dict:
    origin = get_site_origin(request)
    elements = []
    for idx, (label, path) in enumerate(items, start=1):
        full_url = path if path.startswith("http") else f"{origin}{path}"
        elements.append({
            "@type": "ListItem",
            "position": idx,
            "name": label,
            "item": full_url,
        })
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": elements,
    }


def build_course_schema(request, course, reviews_count: int = 0) -> dict:
    origin = get_site_origin(request)
    course_url = get_canonical_url(request, f"/courses/{course.slug}/")
    description = (course.tagline or course.description or "").strip()[:300]
    schema = {
        "@context": "https://schema.org",
        "@type": "Course",
        "@id": f"{course_url}#course",
        "name": course.title,
        "description": description,
        "url": course_url,
        "provider": {"@id": f"{origin}/#organization"},
        "instructor": {"@id": f"{origin}/#person-trainer"},
        "inLanguage": "en",
        "coursePrerequisites": course.prerequisites or "Foundational interest in computing",
        "hasCourseInstance": {
            "@type": "CourseInstance",
            "courseMode": "online",
            "courseWorkload": f"PT{int(course.duration_hours or 30)}H",
            "instructor": {"@id": f"{origin}/#person-trainer"},
        },
    }
    if reviews_count > 0 and getattr(course, 'average_rating', None):
        schema["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": float(course.average_rating),
            "reviewCount": int(reviews_count),
        }
    return schema


def build_blog_posting_schema(request, post) -> dict:
    origin = get_site_origin(request)
    post_url = get_canonical_url(request, f"/blog/{post.slug}/")
    if post.is_author_verified:
        author_ref = {"@id": f"{origin}/#person-trainer"}
    else:
        author_ref = {"@type": "Organization", "@id": f"{origin}/#organization"}

    schema = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "@id": f"{post_url}#article",
        "headline": post.title,
        "description": (post.meta_description or post.summary)[:165],
        "url": post_url,
        "mainEntityOfPage": post_url,
        "publisher": {"@id": f"{origin}/#organization"},
        "author": author_ref,
        "inLanguage": "en-IN",
    }
    if post.published_at:
        schema["datePublished"] = post.published_at.isoformat()
    if post.updated_at:
        schema["dateModified"] = post.updated_at.date().isoformat()
    return schema


def serialize_jsonld(schemas: list[dict]) -> str:
    payload = schemas[0] if len(schemas) == 1 else schemas
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


def parse_article_blocks(content: str) -> list[dict]:
    """Converts plain-text markdown-like headings, bullets, and paragraphs safely without raw HTML."""
    blocks = []
    bullet_buffer = []

    def flush_bullets():
        nonlocal bullet_buffer
        if bullet_buffer:
            blocks.append({"type": "list", "items": bullet_buffer})
            bullet_buffer = []

    for raw_line in (content or "").splitlines():
        line = raw_line.strip()
        if not line:
            flush_bullets()
            continue
        if line.startswith("### "):
            flush_bullets()
            blocks.append({"type": "h3", "text": line[4:].strip()})
        elif line.startswith("## "):
            flush_bullets()
            blocks.append({"type": "h2", "text": line[3:].strip()})
        elif line.startswith("- "):
            bullet_buffer.append(line[2:].strip())
        else:
            flush_bullets()
            blocks.append({"type": "p", "text": line})
    flush_bullets()
    return blocks
