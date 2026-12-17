import os
import re
import json
from django.conf import settings
from core.models import SiteConfiguration
from courses.models import Course, ComboPackage, Lesson
from live_classes.models import LiveClass
from enrollments.models import Enrollment
from progress.models import CourseProgress, LessonProgress
from assessments.models import Assignment, AssignmentSubmission, Quiz, QuizAttempt, PracticalProject
from certificates.models import Certificate
from interviews.models import InterviewSession
from interviews.services import InterviewService
from .models import KnowledgeDocument, ChatConversation, ChatMessage


class ChatbotService:
    @classmethod
    def get_gemini_client(cls):
        from core.ai_client import get_gemini_client
        return get_gemini_client()

    @classmethod
    def get_student_learning_profile(cls, user) -> dict:
        """
        Builds a strict per-student academic snapshot using authorized database records only.
        Never reads or exposes data belonging to other users.
        """
        if not user or not getattr(user, 'is_authenticated', False):
            return {}

        enrollments = list(Enrollment.objects.filter(user=user, is_active=True).select_related('course', 'course__category'))
        enrolled_courses = [e.course for e in enrollments]
        enrolled_ids = [c.id for c in enrolled_courses]

        course_summaries = []
        recommended_lessons = []
        completed_lesson_ids = set(
            LessonProgress.objects.filter(user=user, is_completed=True).values_list('lesson_id', flat=True)
        )
        for course in enrolled_courses:
            cp = CourseProgress.objects.filter(user=user, course=course).first()
            pct = float(cp.completion_percentage) if cp else 0.0
            next_lesson = None
            for mod in course.modules.prefetch_related('lessons').all():
                for les in mod.lessons.filter(is_published=True):
                    if les.id not in completed_lesson_ids:
                        next_lesson = les
                        break
                if next_lesson:
                    break
            course_summaries.append({
                'course_id': course.id,
                'title': course.title,
                'slug': course.slug,
                'pct': pct,
                'next_lesson': next_lesson,
            })

        quiz_attempts = list(
            QuizAttempt.objects.filter(student=user).select_related('quiz', 'quiz__course').order_by('-attempted_at')[:15]
        )
        assignment_subs = list(
            AssignmentSubmission.objects.filter(student=user).select_related('assignment', 'assignment__course').order_by('-updated_at')[:15]
        )
        interview_sessions = list(
            InterviewSession.objects.filter(user=user, status=InterviewSession.Status.COMPLETED).order_by('-created_at')[:10]
        )
        certificates = list(Certificate.objects.filter(user=user).select_related('course'))

        weak_topics = []
        recommended_quizzes = []
        recommended_exercises = []
        seen_lesson_ids = set()

        for qa in quiz_attempts:
            if float(qa.percentage) < 70.0 or not qa.passed:
                label = f"{qa.quiz.title} ({qa.quiz.course.title} — Quiz {qa.percentage}%)"
                if label not in weak_topics:
                    weak_topics.append(label)
                recommended_quizzes.append(qa.quiz)
                for les in Lesson.objects.filter(module__course=qa.quiz.course, is_published=True)[:2]:
                    if les.id not in seen_lesson_ids:
                        seen_lesson_ids.add(les.id)
                        recommended_lessons.append(les)

        for sub in assignment_subs:
            if sub.is_graded and sub.assignment.max_marks > 0:
                pct = (sub.marks_obtained or 0) / sub.assignment.max_marks * 100.0
                if pct < 70.0:
                    label = f"{sub.assignment.title} ({sub.assignment.course.title} — {pct:.0f}%)"
                    if label not in weak_topics:
                        weak_topics.append(label)
                    recommended_exercises.append(sub.assignment)

        for sess in interview_sessions:
            if float(sess.overall_score) < 70.0:
                label = f"{sess.get_subject_display()} Mock Interview ({sess.overall_score}%)"
                if label not in weak_topics:
                    weak_topics.append(label)

        # Fallback next uncompleted lesson & practice assignments if no failing scores yet
        if not recommended_lessons:
            for cs in course_summaries:
                if cs['next_lesson'] and cs['next_lesson'].id not in seen_lesson_ids:
                    seen_lesson_ids.add(cs['next_lesson'].id)
                    recommended_lessons.append(cs['next_lesson'])

        pending_assignments = list(
            Assignment.objects.filter(course_id__in=enrolled_ids)
            .exclude(id__in=[s.assignment_id for s in assignment_subs])[:3]
        )
        for pa in pending_assignments:
            if pa not in recommended_exercises:
                recommended_exercises.append(pa)

        # Practice questions tailored to weak topics or enrolled courses
        practice_subject = 'PYTHON'
        weak_joined = " ".join(weak_topics + [c.title for c in enrolled_courses]).lower()
        for code, kw in [
            ('MYSQL', 'mysql'), ('ML', 'machine learning'), ('DEEP_LEARNING', 'deep learning'),
            ('GENAI', 'generative'), ('AGENTIC_AI', 'agentic'), ('PROMPT_ENGINEERING', 'prompt'),
        ]:
            if kw in weak_joined:
                practice_subject = code
                break
        practice_questions = [
            q['text'] for q in InterviewService.get_questions_for_subject(practice_subject, 'INTERMEDIATE', count=3)
        ]

        return {
            'courses': course_summaries,
            'completed_lessons_count': len(completed_lesson_ids),
            'quiz_attempts': quiz_attempts,
            'assignment_subs': assignment_subs,
            'interview_sessions': interview_sessions,
            'certificates': certificates,
            'weak_topics': weak_topics,
            'recommended_lessons': recommended_lessons[:4],
            'recommended_exercises': recommended_exercises[:4],
            'recommended_quizzes': recommended_quizzes[:3],
            'practice_questions': practice_questions,
            'practice_subject': practice_subject,
        }

    @classmethod
    def retrieve_context(cls, user, query: str, course_id: int = None):
        """
        Retrieves relevant public platform knowledge, optional course-specific materials (#9),
        AND authenticated student context. Strictly enforces access boundaries.
        """
        query_lower = query.lower()
        context_chunks = []
        sources = []

        # 0. Course-specific tutor scoping (#9)
        scoped_course = None
        if course_id:
            scoped_course = Course.objects.filter(id=course_id, is_published=True).select_related('category', 'trainer').first()
            if scoped_course:
                has_full_access = bool(
                    user
                    and getattr(user, 'is_authenticated', False)
                    and (
                        user.is_administrator
                        or user.is_trainer
                        or Enrollment.objects.filter(user=user, course=scoped_course, is_active=True).exists()
                    )
                )
                if has_full_access:
                    module_lines = []
                    for mod in scoped_course.modules.prefetch_related('lessons').all():
                        lesson_bits = []
                        for les in mod.lessons.filter(is_published=True):
                            note_tag = f" [Notes: {os.path.basename(les.downloadable_material.name)}]" if les.downloadable_material else ""
                            desc = (les.description or '')[:140]
                            lesson_bits.append(f"{les.order}. {les.title}{note_tag}" + (f" ({desc})" if desc else ""))
                        module_lines.append(f"Module {mod.order}: {mod.title} -> " + ("; ".join(lesson_bits) or "No published lessons yet"))
                    assign_titles = list(Assignment.objects.filter(course=scoped_course).values_list('title', flat=True)[:8])
                    context_chunks.append(
                        f"Selected Course Focus: '{scoped_course.title}' ({scoped_course.category.name}). "
                        f"Description: {scoped_course.description[:400]}. "
                        f"Syllabus Breakdown: {' | '.join(module_lines)}. "
                        f"Course Assignments: {', '.join(assign_titles) or 'None listed'}."
                    )
                    sources.append(f"Course Tutor: {scoped_course.title}")
                else:
                    context_chunks.append(
                        f"Course Preview Only for '{scoped_course.title}': {scoped_course.tagline}. "
                        f"Price ₹{scoped_course.price}. Full module notes and assignment walkthroughs require active enrollment."
                    )
                    sources.append(f"Course Overview: {scoped_course.title}")

        # 1. Structured DB query for personalized student info if authenticated
        if user and user.is_authenticated:
            profile = cls.get_student_learning_profile(user)
            if any(w in query_lower for w in [
                'my ', 'progress', 'enrolled', 'quiz', 'assignment', 'score', 'weak',
                'recommend', 'practice', 'lesson', 'class', 'certificate', 'interview', 'improve', 'study',
            ]):
                if profile['courses']:
                    c_lines = [f"{c['title']} ({c['pct']}%)" for c in profile['courses']]
                    context_chunks.append(f"Enrolled Courses & Progress: {'; '.join(c_lines)}. Completed lessons: {profile['completed_lessons_count']}.")
                else:
                    context_chunks.append("The student is currently not enrolled in any courses.")

                if profile['quiz_attempts']:
                    q_lines = [f"{qa.quiz.title}: {qa.percentage}% ({'Passed' if qa.passed else 'Needs Review'})" for qa in profile['quiz_attempts'][:5]]
                    context_chunks.append(f"Recent Quiz Scores: {'; '.join(q_lines)}.")

                if profile['assignment_subs']:
                    a_lines = [
                        f"{sub.assignment.title}: {sub.marks_obtained}/{sub.assignment.max_marks}"
                        if sub.is_graded else f"{sub.assignment.title}: Pending Grading"
                        for sub in profile['assignment_subs'][:5]
                    ]
                    context_chunks.append(f"Assignment Performance: {'; '.join(a_lines)}.")

                if profile['interview_sessions']:
                    i_lines = [f"{s.get_subject_display()}: {s.overall_score}% (Weaknesses: {s.weaknesses or 'None'})" for s in profile['interview_sessions'][:4]]
                    context_chunks.append(f"Mock Interview History: {'; '.join(i_lines)}.")

                if profile['weak_topics']:
                    context_chunks.append(f"Identified Weak Topics: {'; '.join(profile['weak_topics'])}.")

                if profile['recommended_lessons']:
                    l_lines = [f"{l.title} ({l.module.course.title})" for l in profile['recommended_lessons']]
                    context_chunks.append(f"Recommended Recorded Lessons: {'; '.join(l_lines)}.")

                sources.append("Personalized Student Records")

        # 2. Institute & Trainer Profile context (always sourced from SiteConfiguration)
        site_cfg = SiteConfiguration.get_solo()
        if any(w in query_lower for w in ['trainer', 'instructor', 'vishnu', 'mentor', 'who', 'qualification', 'experience', 'resume', 'contact', 'phone', 'email', 'address', 'location', 'ballari', 'institute', 'map', 'whatsapp']):
            exp_lines = "; ".join(
                f"{e.get('role')} at {e.get('company')} ({e.get('period')})"
                for e in (site_cfg.trainer_experience or [])
            )
            edu = site_cfg.trainer_education or {}
            context_chunks.append(
                f"Institute: {site_cfg.institute_name}. Address: {site_cfg.institute_address.replace(chr(10), ', ')}. "
                f"Official Email: {site_cfg.official_email}. Support Email: {site_cfg.support_email}. "
                f"Trainer Phone / WhatsApp: {site_cfg.phone_number}. "
                f"Founder, CEO & Trainer: {site_cfg.trainer_name} ({site_cfg.trainer_title}). "
                f"Summary: {site_cfg.trainer_summary} "
                f"Experience: {exp_lines}. "
                f"Education: {edu.get('degree', '')} at {edu.get('institution', '')} ({edu.get('period', '')}, CGPA {edu.get('cgpa', '')})."
            )
            sources.append("Verified Trainer & Institute Profile")

        # 3. Course catalog & Pricing queries
        if any(w in query_lower for w in ['price', 'cost', 'fee', 'combo', 'course', 'python', 'mysql', 'agentic', 'ai', 'duration', 'curriculum', 'syllabus', 'enroll', 'payment', 'razorpay', 'timing', 'live', 'recorded', 'job', 'career', 'placement']):
            combo = ComboPackage.objects.filter(is_active=True).first()
            if combo:
                combo_count = combo.courses.filter(is_published=True).count()
                context_chunks.append(
                    f"Platform Combo Package: '{combo.title}' is priced at ₹{combo.price} for 5 months duration. "
                    f"It includes {combo_count} courses (total individual value ₹{combo.total_individual_price}), "
                    f"providing total savings of ₹{combo.total_savings} ({combo.savings_percentage}% discount). "
                    "Individual courses are ₹5,000 each for 1 month duration."
                )
                sources.append("Pricing & Combo Package Policy")

            # Match specific courses mentioned
            for course in Course.objects.filter(is_published=True):
                if course.title.lower() in query_lower or any(word in course.title.lower() for word in query_lower.split() if len(word) > 3):
                    trainer_name = course.trainer.get_full_name() if course.trainer else site_cfg.trainer_name
                    context_chunks.append(
                        f"Course '{course.title}': Category: {course.category.name}, Price: ₹{course.price}, "
                        f"Duration: 1 month ({course.duration_hours} hours), Difficulty: {course.difficulty}, "
                        f"Lead Trainer: {trainer_name}. Description: {course.description} "
                        f"Key Objectives: {', '.join(course.learning_objectives[:4])}"
                    )
                    sources.append(f"Course Catalog: {course.title}")

        # 4. Career & Job Assistance notice
        if any(w in query_lower for w in ['job', 'career', 'placement', 'interview']):
            context_chunks.append(
                "Career Assistance Policy: Students who clear the AI Mock Interview assessment become eligible "
                "for curated job opportunities, resume guidance, and interview support. Job assistance does not "
                "guarantee employment or placement."
            )
            sources.append("Career Assistance & Job Opportunities Policy")

        # 5. Retrieve KnowledgeDocuments matching query keywords
        docs = KnowledgeDocument.objects.all()
        for doc in docs:
            # Simple keyword overlap relevance
            doc_words = set(re.findall(r'\w+', doc.title.lower() + " " + doc.content.lower()))
            query_words = set(re.findall(r'\w+', query_lower))
            overlap = len(doc_words.intersection(query_words))
            if overlap >= 2:
                context_chunks.append(f"[{doc.title}]: {doc.content[:400]}")
                sources.append(doc.title)

        # Remove duplicate sources
        sources = list(dict.fromkeys(sources))[:4]
        return "\n\n".join(context_chunks), sources

    @classmethod
    def answer_query(cls, user, query: str, conversation_history: list = None, course_id: int = None) -> tuple[str, list]:
        """
        Generates source-grounded response using Gemini LLM or dynamic knowledge engine.
        """
        grounded_context, sources = cls.retrieve_context(user, query, course_id=course_id)
        client = cls.get_gemini_client()

        if client:
            system_prompt = (
                "You are the official AI Academic Mentor and Technical Counselor for SkillCraft AI Academy. "
                "You answer student questions accurately, politely, and authoritatively based ONLY on the "
                "provided context below. If answering questions about courses, prices, or schedules, use exact "
                "numbers from the context. If the user asks about their own progress, refer to the student context. "
                "Never disclose private data of other students.\n\n"
                f"--- CONTEXT ---\n{grounded_context}\n--- END CONTEXT ---"
            )
            try:
                model_name = getattr(settings, 'AI_MODEL_NAME', 'gemini-2.5-flash')
                response = client.models.generate_content(
                    model=model_name,
                    contents=[system_prompt, f"Student Query: {query}"]
                )
                if response and response.text:
                    return response.text.strip(), sources
            except Exception:
                pass

        # Intelligent Fallback Engine using grounded context
        return cls._generate_fallback_response(user, query, grounded_context, sources, course_id=course_id)

    @classmethod
    def _generate_fallback_response(cls, user, query: str, context: str, sources: list, course_id: int = None) -> tuple[str, list]:
        query_lower = query.lower()
        site_cfg = SiteConfiguration.get_solo()
        combo = ComboPackage.objects.filter(is_active=True).first()
        combo_count = combo.courses.filter(is_published=True).count() if combo else Course.objects.filter(is_published=True).count()

        if any(w in query_lower for w in ['other student', 'someone else', 'all students score', 'classmates score']):
            return (
                "For student privacy and data protection, I can only access and discuss your own authorized enrollments, scores, and learning progress.",
                ["Student Privacy Policy"],
            )

        if course_id:
            scoped_course = Course.objects.filter(id=course_id, is_published=True).first()
            if scoped_course:
                has_access = bool(
                    user
                    and getattr(user, 'is_authenticated', False)
                    and (
                        user.is_administrator
                        or user.is_trainer
                        or Enrollment.objects.filter(user=user, course=scoped_course, is_active=True).exists()
                    )
                )
                if not has_access:
                    return (
                        f"I can share the public overview of **{scoped_course.title}** (₹{scoped_course.price}, {scoped_course.duration_hours} hours): {scoped_course.tagline or scoped_course.description[:180]}.\n\nEnroll in this course to unlock module-by-module AI tutoring and lesson material walkthroughs.",
                        [f"Course Overview: {scoped_course.title}"],
                    )
                mods = list(scoped_course.modules.prefetch_related('lessons').all()[:5])
                mod_lines = [
                    f"• **Module {m.order}: {m.title}** ({m.lessons.filter(is_published=True).count()} lesson(s))"
                    for m in mods
                ]
                return (
                    f"**Course Tutor — {scoped_course.title}**\n\n"
                    f"{scoped_course.description[:280]}\n\n"
                    f"**Covered Modules:**\n" + ("\n".join(mod_lines) or "• Modules coming soon.") + "\n\nAsk about any specific lesson topic, assignment, or concept in this course!",
                    sources or [f"Course Tutor: {scoped_course.title}"],
                )

        if any(w in query_lower for w in ['weak', 'improve', 'recommend', 'practice', 'study next', 'quiz', 'assignment']):
            if user and user.is_authenticated:
                profile = cls.get_student_learning_profile(user)
                parts = []
                if profile['weak_topics']:
                    parts.append("**Weak Topics Identified:**\n" + "\n".join(f"• {w}" for w in profile['weak_topics']))
                else:
                    parts.append("Great news — you have no failing scores yet! Here is how to level up next:")

                if profile['recommended_lessons']:
                    parts.append(
                        "**Recommended Recorded Lessons:**\n"
                        + "\n".join(f"• {l.title} ({l.module.course.title})" for l in profile['recommended_lessons'])
                    )
                if profile['recommended_exercises']:
                    parts.append(
                        "**Suggested Practical Exercises / Assignments:**\n"
                        + "\n".join(f"• {ex.title} ({ex.course.title})" for ex in profile['recommended_exercises'])
                    )
                if profile['recommended_quizzes']:
                    parts.append(
                        "**Recommended Assessments to Retake:**\n"
                        + "\n".join(f"• {qz.title} ({qz.course.title})" for qz in profile['recommended_quizzes'])
                    )
                if profile['practice_questions']:
                    parts.append(
                        "**Practice Questions for You:**\n"
                        + "\n".join(f"{idx}. {qt}" for idx, qt in enumerate(profile['practice_questions'], 1))
                    )
                return "\n\n".join(parts), ["Personalized Learning Diagnosis"]

        if 'my course' in query_lower or 'my progress' in query_lower or 'enrolled' in query_lower:
            if not user or not user.is_authenticated:
                return "Please log in to your student account to view your enrolled courses and real-time learning progress.", ["Authentication"]
            profile = cls.get_student_learning_profile(user)
            if not profile['courses']:
                return "You are not currently enrolled in any courses. Browse our course catalog or the Complete Combo Package to begin learning!", ["Enrollments"]
            details = [f"• **{c['title']}**: {c['pct']}% completed" for c in profile['courses']]
            extra = ""
            if profile['quiz_attempts']:
                latest_q = profile['quiz_attempts'][0]
                extra += f"\n• **Latest Quiz**: {latest_q.quiz.title} — {latest_q.percentage}%"
            if profile['interview_sessions']:
                latest_i = profile['interview_sessions'][0]
                extra += f"\n• **Latest Mock Interview**: {latest_i.get_subject_display()} — {latest_i.overall_score}%"
            return f"Here is your current learning progress:\n\n" + "\n".join(details) + extra + "\n\nYou can continue watching your next lesson from your Student Dashboard or Learning Planner.", ["Student Records"]

        if any(w in query_lower for w in ['trainer', 'ceo', 'founder', 'vishnu', 'qualification', 'who teaches', 'mentor bio']):
            edu = site_cfg.trainer_education or {}
            return (
                f"SkillCraft.AI is led by Founder, CEO & Trainer **{site_cfg.trainer_name}** ({site_cfg.trainer_title}).\n\n"
                f"• **Experience**: Transvision Software & Data Solutions, Bengaluru (Mar 2023 – Dec 2025) and Techriod Solution, Bengaluru (Mar 2026 – Sep 2026).\n"
                f"• **Education**: {edu.get('degree', 'B.Tech in Computer Science Engineering')}, {edu.get('institution', 'MS Ramaiah University of Applied Sciences')} (CGPA {edu.get('cgpa', '7.17/10')}).\n"
                f"• **Direct Contact**: {site_cfg.phone_number} | {site_cfg.official_email}\n\n"
                "Visit the **About Trainer** page for complete resume details and projects.",
                ["Verified Trainer & Institute Profile"]
            )

        if any(w in query_lower for w in ['address', 'location', 'where', 'ballari', 'contact', 'phone', 'whatsapp']):
            return (
                f"**{site_cfg.institute_name}**\n"
                f"{site_cfg.institute_address}\n\n"
                f"• **Phone / WhatsApp**: {site_cfg.phone_number}\n"
                f"• **Email**: {site_cfg.official_email}\n\n"
                "You can open Google Maps directions or submit an inquiry directly on the **Contact Us** page.",
                ["Institute Contact Details"]
            )

        if any(w in query_lower for w in ['price', 'cost', 'fee', 'combo', 'duration', 'timing']):
            if combo:
                return (
                    "Here is our official pricing and duration structure:\n\n"
                    "• **Individual Courses**: ₹5,000 per course (Duration: **1 month** each).\n"
                    f"• **Complete Combo Package**: Includes **{combo_count} courses** for **₹{combo.price}** (Duration: **5 months**, saving ₹{combo.total_savings} / {combo.savings_percentage}% off total value of ₹{combo.total_individual_price}).\n\n"
                    "Includes live scheduled sessions, recorded masterclasses, assignments, quizzes, AI mock interviews, and verified PDF certificates.",
                    sources or ["Official Pricing Policy"]
                )

        if any(w in query_lower for w in ['enroll', 'payment', 'razorpay', 'register', 'how to join']):
            return (
                "Enrolling is simple:\n"
                "1. **Register** your student account.\n"
                "2. Select any Individual Course (₹5,000) or the Complete Combo Package (₹20,000).\n"
                "3. Complete payment securely via **Razorpay** (UPI, Cards, Net Banking).\n"
                "4. Your courses activate immediately and a verified PDF/email receipt is sent to your registered email.",
                ["Enrollment & Payment Process"]
            )

        if 'python' in query_lower:
            return (
                "Our **Python Programming** course covers modern Python from syntax to OOP, decorators, generators, AsyncIO, and production workflows. Duration: **1 month** (45 hours), Fee: **₹5,000** (or included in the **₹20,000** 5-month Combo Package).",
                ["Course Catalog: Python Programming"]
            )

        if 'agentic' in query_lower:
            return (
                "Our **Agentic AI** program covers autonomous multi-agent architectures, ReAct loops, function/tool calling, episodic memory, and LangChain/LangGraph workflows. Duration: **1 month** (50 hours), Fee: **₹5,000** (or included in the Combo Package).",
                ["Course Catalog: Agentic AI"]
            )

        if any(w in query_lower for w in ['job', 'career', 'placement']):
            return (
                "Students who complete their coursework and clear the **AI Mock Interview** assessment unlock access to curated **Job Opportunities** and career assistance (resume building, soft skills, and interview prep). *Please note: career assistance does not guarantee employment or placement.*",
                ["Career Assistance & Job Opportunities Policy"]
            )

        if 'certificate' in query_lower:
            return (
                "Verified PDF certificates with unique cryptographic verification IDs are awarded upon completing the required course lessons and assessments.",
                ["Certification Policy"]
            )

        if 'interview' in query_lower:
            return (
                "You can practice technical, coding, and behavioral interviews in **Interview Preparation** across Python, MySQL, AI, ML, Deep Learning, Prompt Engineering, GenAI, and Agentic AI with instant scoring and feedback.",
                ["AI Interview Preparation Module"]
            )

        return (
            f"Hello! I am your SkillCraft AI Academic Mentor. We offer {Course.objects.filter(is_published=True).count()} programs across Python, MySQL, AI, ML, Deep Learning, Prompt Engineering, GenAI, Agentic AI, and Career Prep.\n\n"
            f"Individual courses are ₹5,000 (1 month), or all {combo_count} courses in the Combo Package for ₹20,000 (5 months). Ask me about syllabus, trainer credentials, institute address, fees, or enrollment!",
            sources or ["SkillCraft AI Academy Knowledge Base"]
        )

    @classmethod
    def review_code(cls, code: str, language: str = 'python', context_note: str = '') -> dict:
        """
        AI Code Reviewer (#7): runs AST & static quality checks locally and optionally enriches with Gemini.
        """
        import ast
        raw_code = (code or '').rstrip()
        lang = (language or 'python').strip().lower()
        issues = []
        suggestions = []
        quality_score = 88

        if not raw_code.strip():
            return {
                'quality_score': 0,
                'summary': 'No source code was provided for review.',
                'issues': ['Paste Python, SQL, or JS code to analyze.'],
                'suggestions': ['Include a function or complete snippet for complexity and bug analysis.'],
                'complexity_note': 'N/A',
                'engine': 'Static Analyzer',
            }

        lines = raw_code.splitlines()
        func_count = 0
        class_count = 0
        max_loop_depth = 0

        if lang == 'python':
            try:
                tree = ast.parse(raw_code)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        func_count += 1
                        if not ast.get_docstring(node):
                            suggestions.append(f"Add a concise docstring to function `{node.name}` explaining inputs and return value.")
                        body_lines = getattr(node, 'end_lineno', node.lineno) - node.lineno
                        if body_lines > 35:
                            issues.append(f"Function `{node.name}` spans {body_lines} lines; consider splitting into smaller helpers.")
                    elif isinstance(node, ast.ClassDef):
                        class_count += 1
                    elif isinstance(node, ast.ExceptHandler) and node.type is None:
                        issues.append(f"Bare `except:` on line {node.lineno} catches system exits and masks real bugs; catch specific exception types.")
                        quality_score -= 10
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('eval', 'exec'):
                        issues.append(f"Avoid unsafe `{node.func.id}()` call on line {node.lineno}; use safe parsing or explicit dispatch.")
                        quality_score -= 15

                def _loop_depth(node, depth=0):
                    best = depth
                    for child in ast.iter_child_nodes(node):
                        next_d = depth + 1 if isinstance(child, (ast.For, ast.AsyncFor, ast.While)) else depth
                        best = max(best, _loop_depth(child, next_d))
                    return best

                max_loop_depth = _loop_depth(tree)
                if max_loop_depth >= 2:
                    suggestions.append(f"Detected {max_loop_depth}-level nested loop structure (likely O(n^{max_loop_depth}) time); verify if hashing/sets or vectorization can reduce time complexity.")
            except SyntaxError as exc:
                issues.append(f"SyntaxError at line {exc.lineno}: {exc.msg}")
                quality_score = 35
        else:
            if 'select *' in raw_code.lower():
                suggestions.append("Avoid `SELECT *` in production SQL; explicitly list required columns for index coverage and clarity.")
            if 'password' in raw_code.lower() and ('=' in raw_code):
                issues.append("Avoid hardcoding credentials or secret strings directly in source code; load via environment variables.")
                quality_score -= 12

        if len(lines) > 10 and not any(ln.strip().startswith('#') for ln in lines):
            suggestions.append("Add brief inline comments explaining non-obvious business invariants or edge-case guards.")

        if not issues:
            issues.append("No syntax errors or critical anti-patterns detected.")
        if not suggestions:
            suggestions.append("Clean structure! Add unit tests covering empty/edge-case inputs to lock in behavior.")

        quality_score = max(10, min(100, quality_score))
        complexity_note = (
            f"{len(lines)} line(s), {func_count} function(s), {class_count} class(es), max loop depth {max_loop_depth}."
            if lang == 'python'
            else f"{len(lines)} line(s) analyzed in {lang.upper()}."
        )
        result = {
            'quality_score': quality_score,
            'summary': f"Static {lang.upper()} review completed ({quality_score}/100).",
            'issues': issues,
            'suggestions': suggestions,
            'complexity_note': complexity_note,
            'engine': 'Local AST & Static Analyzer',
        }

        client = cls.get_gemini_client()
        if client and quality_score > 35:
            try:
                prompt = (
                    f"Review this {lang} code concisely for a learner.\n"
                    f"Problem Context: {context_note or 'General code quality'}\n"
                    f"Static Findings: {issues}\n\n"
                    f"Code:\n{raw_code[:3000]}\n\n"
                    'Respond ONLY in JSON: {"summary": "...", "suggestions": ["..."], "complexity_note": "..."}'
                )
                resp = client.models.generate_content(
                    model=getattr(settings, 'AI_MODEL_NAME', 'gemini-2.5-flash'),
                    contents=prompt,
                )
                if resp and resp.text:
                    parsed = json.loads(resp.text.strip().removeprefix('```json').removesuffix('```').strip())
                    if parsed.get('summary'):
                        result['summary'] = parsed['summary']
                    if isinstance(parsed.get('suggestions'), list) and parsed['suggestions']:
                        result['suggestions'] = list(dict.fromkeys(result['suggestions'] + parsed['suggestions']))[:6]
                    if parsed.get('complexity_note'):
                        result['complexity_note'] = parsed['complexity_note']
                    result['engine'] = 'Gemini AI + AST Analyzer'
            except Exception:
                pass
        return result

    @classmethod
    def coach_communication(cls, speech_text: str, prompt_topic: str = '') -> dict:
        """
        AI Communication & Presentation Coach (#8): analyzes structure, STAR completeness,
        filler words, sentence clarity, and returns actionable delivery improvements.
        """
        text = (speech_text or '').strip()
        if not text:
            return {
                'overall_score': 0,
                'clarity_score': 0,
                'structure_score': 0,
                'confidence_score': 0,
                'filler_count': 0,
                'fillers_found': [],
                'strengths': [],
                'improvements': ['Enter your interview introduction, project pitch, or answer transcript to receive coaching.'],
                'star_detected': [],
                'engine': 'Communication Heuristic Coach',
            }

        words = re.findall(r"\b[\w']+\b", text.lower())
        word_count = len(words)
        sentences = [s.strip() for s in re.split(r'[.!?]+', text) if s.strip()]
        avg_sentence_len = round(word_count / max(1, len(sentences)), 1)

        filler_terms = ['um', 'uh', 'like', 'basically', 'actually', 'literally', 'you know', 'sort of', 'kind of']
        fillers_found = []
        filler_count = 0
        lower_text = text.lower()
        for ft in filler_terms:
            cnt = len(re.findall(rf'\b{re.escape(ft)}\b', lower_text))
            if cnt:
                filler_count += cnt
                fillers_found.append(f"{ft} ({cnt}x)")

        star_map = {
            'Situation/Context': ['project', 'team', 'company', 'when', 'problem', 'challenge', 'client', 'course'],
            'Action/Ownership': ['built', 'designed', 'implemented', 'developed', 'created', 'led', 'optimized', 'deployed'],
            'Measurable Result': ['improved', 'reduced', 'increased', 'achieved', 'accuracy', '%', 'seconds', 'users', 'result'],
        }
        star_detected = [label for label, kws in star_map.items() if any(k in lower_text for k in kws)]

        hedging = sum(len(re.findall(rf'\b{re.escape(h)}\b', lower_text)) for h in ['maybe', 'i think', 'guess', 'probably', 'trying to'])

        clarity_score = max(35, min(100, 92 - (filler_count * 6) - (12 if avg_sentence_len > 28 else 0)))
        structure_score = min(100, 45 + len(star_detected) * 18 + (8 if word_count >= 45 else 0))
        confidence_score = max(35, min(100, 90 - hedging * 8 - filler_count * 4))
        overall = round((clarity_score + structure_score + confidence_score) / 3)

        strengths = []
        improvements = []
        if star_detected:
            strengths.append(f"STAR storytelling coverage detected: {', '.join(star_detected)}.")
        if filler_count == 0:
            strengths.append("Zero hesitation/filler words detected — crisp professional phrasing.")
        if 10 <= avg_sentence_len <= 22:
            strengths.append(f"Well-paced sentences (average {avg_sentence_len} words per sentence).")

        if word_count < 40:
            improvements.append("Expand slightly (target 60–120 words) so interviewers hear concrete technical actions and measurable outcomes.")
        if filler_count > 0:
            improvements.append(f"Trim filler words ({', '.join(fillers_found)}) by pausing silently for half a second instead.")
        if 'Measurable Result' not in star_detected:
            improvements.append("End with a concrete outcome metric (for example, latency reduction, accuracy gain, or user impact).")
        if hedging > 1:
            improvements.append("Replace tentative phrasing ('maybe', 'I think') with direct ownership verbs ('I designed', 'I measured').")
        if not strengths:
            strengths.append("Clear attempt! Focus on tightening structure and concrete impact.")

        result = {
            'overall_score': overall,
            'clarity_score': clarity_score,
            'structure_score': structure_score,
            'confidence_score': confidence_score,
            'word_count': word_count,
            'avg_sentence_length': avg_sentence_len,
            'filler_count': filler_count,
            'fillers_found': fillers_found,
            'star_detected': star_detected,
            'strengths': strengths,
            'improvements': improvements,
            'engine': 'Communication Heuristic Coach',
        }

        client = cls.get_gemini_client()
        if client:
            try:
                prompt = (
                    f"Act as a Communication & Presentation Coach for a technical interview candidate.\n"
                    f"Topic: {prompt_topic or 'Self Introduction / Project Walkthrough'}\n"
                    f"Transcript: {text[:2500]}\n\n"
                    'Respond ONLY in JSON: {"improvements": ["..."], "sample_opening": "..."}'
                )
                resp = client.models.generate_content(
                    model=getattr(settings, 'AI_MODEL_NAME', 'gemini-2.5-flash'),
                    contents=prompt,
                )
                if resp and resp.text:
                    parsed = json.loads(resp.text.strip().removeprefix('```json').removesuffix('```').strip())
                    if isinstance(parsed.get('improvements'), list) and parsed['improvements']:
                        result['improvements'] = parsed['improvements'][:5]
                    if parsed.get('sample_opening'):
                        result['sample_opening'] = parsed['sample_opening']
                    result['engine'] = 'Gemini Communication Coach'
            except Exception:
                pass
        return result
