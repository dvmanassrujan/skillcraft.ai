from django.core.management.base import BaseCommand
from django.db import transaction

from assessments.models import Assignment, CodingAssessment, CodingProblem, PracticalProject, ProjectMilestone, Quiz, QuizQuestion
from courses.models import ContentStatus, Course, CourseCategory, LearningLevel, Lesson, Module


COURSES = {
    "Python Programming": ("python-programming", "Programming & Database", 19),
    "MySQL Database": ("mysql", "Programming & Database", 15),
    "Artificial Intelligence": ("artificial-intelligence-ai", "AI & Machine Learning", 12),
    "Machine Learning": ("machine-learning-ml", "AI & Machine Learning", 14),
    "Deep Learning": ("deep-learning-dl", "AI & Machine Learning", 14),
    "Prompt Engineering": ("prompt-engineering", "AI & Machine Learning", 11),
    "Generative AI": ("generative-ai-genai", "AI & Machine Learning", 8),
    "Large Language Models (LLMs)": ("large-language-models-llms", "AI & Machine Learning", 10),
    "Agentic AI": ("agentic-ai", "AI & Machine Learning", 9),
    "Career Preparation": ("technical-interview-preparation", "Career Development", 8),
    "Resume Building": ("resume-building", "Career Development", 9),
    "Soft Skills": ("soft-skills-and-communication", "Career Development", 8),
    "Interview Preparation": ("mock-interviews", "Career Development", 10),
}

LEVEL_RANGES = {
    "Python Programming": [(1,5,"BEGINNER"),(6,12,"INTERMEDIATE"),(13,19,"ADVANCED")],
    "MySQL Database": [(1,4,"BEGINNER"),(5,11,"INTERMEDIATE"),(12,15,"ADVANCED")],
    "Artificial Intelligence": [(1,4,"BEGINNER"),(5,9,"INTERMEDIATE"),(10,12,"ADVANCED")],
    "Machine Learning": [(1,4,"BEGINNER"),(5,11,"INTERMEDIATE"),(12,14,"ADVANCED")],
    "Deep Learning": [(1,4,"BEGINNER"),(5,10,"INTERMEDIATE"),(11,14,"ADVANCED")],
    "Prompt Engineering": [(1,3,"BEGINNER"),(4,7,"INTERMEDIATE"),(8,11,"ADVANCED")],
    "Generative AI": [(1,2,"BEGINNER"),(3,5,"INTERMEDIATE"),(6,8,"ADVANCED")],
    "Large Language Models (LLMs)": [(1,2,"BEGINNER"),(3,6,"INTERMEDIATE"),(7,10,"ADVANCED")],
    "Agentic AI": [(1,3,"BEGINNER"),(4,6,"INTERMEDIATE"),(7,9,"ADVANCED")],
    "Career Preparation": [(1,3,"BEGINNER"),(4,6,"INTERMEDIATE"),(7,8,"ADVANCED")],
    "Resume Building": [(1,3,"BEGINNER"),(4,7,"INTERMEDIATE"),(8,9,"ADVANCED")],
    "Soft Skills": [(1,3,"BEGINNER"),(4,6,"INTERMEDIATE"),(7,8,"ADVANCED")],
    "Interview Preparation": [(1,3,"BEGINNER"),(4,7,"INTERMEDIATE"),(8,10,"ADVANCED")],
}

EXTRA_TITLES = {
    "Python Programming": [
        "Python Internals and Performance","Testing and Code Quality","Python Web Development","Data and Deployment",
    ],
    "MySQL Database": ["Advanced SQL","Query Optimization","Security and Administration"],
    "Artificial Intelligence": ["Probabilistic Reasoning","Advanced AI Methods"],
    "Machine Learning": ["Ensemble Learning","Advanced ML Applications","ML Deployment and MLOps"],
    "Deep Learning": ["Advanced CNN Applications","Generative Deep Learning","Attention and Transformers","Advanced Training and Deployment"],
    "Prompt Engineering": ["Prompt Security","Production Prompt Engineering"],
    "Resume Building": [
        "Resume Fundamentals","Resume Sections","Resume Formatting","Project and Experience Writing","ATS Fundamentals",
        "Role-Specific Resumes","Professional Documents","Resume Optimization","Advanced Resume Scenarios",
    ],
    "Soft Skills": [
        "Soft Skills Fundamentals","Communication","Personal Effectiveness","Speaking Skills","Teamwork and Leadership",
        "Workplace Communication","Advanced Communication","Leadership and Professionalism",
    ],
    "Interview Preparation": [
        "Interview Fundamentals","HR Interview","Interview Etiquette","Programming Interviews","Technical Foundations",
        "AI/ML Technical Interviews","Project Interviews","Advanced Technical Interviews","Professional Interviews","Mock Interviews",
    ],
}

TECHNICAL = {
    "Python Programming","MySQL Database","Artificial Intelligence","Machine Learning","Deep Learning",
    "Prompt Engineering","Generative AI","Large Language Models (LLMs)","Agentic AI",
}


def level_for(title, order):
    for start, end, level in LEVEL_RANGES[title]:
        if start <= order <= end:
            return level
    return "ADVANCED"


def lesson_text(subject, module):
    topics = module.topics or [module.title]
    return (
        f"INTRODUCTION\n{module.title} introduces the required concepts for {subject}.\n\n"
        f"LEARNING OBJECTIVES\n" + "\n".join(f"- Explain and apply {topic}" for topic in topics[:3]) + "\n\n"
        f"TOPICS\n" + "\n".join(f"- {topic}" for topic in topics) + "\n\n"
        "STEP-BY-STEP DEMONSTRATION\n1. Review each definition.\n2. Work through a small example.\n3. Verify the result.\n"
        "4. Apply the concept to a real-world scenario.\n\nCOMMON MISTAKES\nValidate inputs, check assumptions and test edge cases.\n\n"
        "PRACTICAL EXERCISE\nComplete one small example, document expected output and explain the result.\n\n"
        "LESSON SUMMARY\nReview the topics and explain each concept in your own words."
    )


def quiz_data(module):
    topics = module.topics or [module.title]
    generic = ["An unrelated concept","A different subject","A non-curriculum topic"]
    result = []
    for i in range(10):
        correct = topics[i % len(topics)]
        distractors = [x for x in topics if x != correct][:3] or generic
        options = [correct] + (distractors + generic)[:3]
        result.append({
            "question_text": f"Which topic belongs to {module.title}?",
            "option_a": options[0], "option_b": options[1],
            "option_c": options[2], "option_d": options[3],
            "correct_option": "A",
            "explanation": f"{correct} is listed in this module's syllabus.",
        })
    return result


class Command(BaseCommand):
    help = "Integrate 13 subjects, levels, modules, lessons, assessments and projects."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {}
        for title, (_, category, _) in COURSES.items():
            categories[category], _ = CourseCategory.objects.get_or_create(name=category)

        courses = {}
        for title, (slug, category, _) in COURSES.items():
            course = Course.objects.filter(slug=slug).first()
            if course is None:
                course = Course.objects.filter(title__iexact=title).first()
            if course is None:
                course = Course.objects.create(title=title, slug=slug, category=categories[category], description=f"Complete {title} curriculum.")
            course.title = title
            course.category = categories[category]
            course.description = f"Complete beginner-to-advanced {title} curriculum with practical projects and assessments."
            course.tagline = f"Learn, practise and build with {title}"
            course.learning_objectives = ["Understand fundamentals", "Apply concepts practically", "Build a final project"]
            course.skills_covered = [title]
            course.prerequisites = "Complete the preceding level before advancing."
            course.is_published = True
            course.content_status = ContentStatus.PUBLISHED
            course.completion_lesson_weight = 20
            course.completion_assignment_weight = 20
            course.completion_quiz_weight = 20
            course.completion_project_weight = 30
            course.completion_assessment_weight = 10
            course.save()
            courses[title] = course

        self.ensure_levels(courses)
        self.ensure_modules(courses)
        self.ensure_lessons(courses)
        self.ensure_assessments(courses)
        self.ensure_projects(courses)
        if options["dry_run"]:
            transaction.set_rollback(True)
        self.stdout.write(self.style.SUCCESS(f"Integrated {len(courses)} subjects and curriculum records."))

    def ensure_levels(self, courses):
        for course in courses.values():
            for name, order in [("BEGINNER",1),("INTERMEDIATE",2),("ADVANCED",3)]:
                level, _ = LearningLevel.objects.get_or_create(course=course, name=name)
                level.order = order
                level.description = f"{name.title()} learning level."
                level.content_status = ContentStatus.PUBLISHED
                level.save(update_fields=["order","description","content_status"])

    def ensure_modules(self, courses):
        for title, course in courses.items():
            required = COURSES[title][2]
            levels = {x.name:x for x in course.learning_levels.all()}
            exact = list(course.modules.filter(title__startswith="Module ").order_by("order","id"))
            existing = {m.order:m for m in (exact or course.modules.order_by("order","id"))}
            extra_titles = EXTRA_TITLES.get(title, [])
            missing_offset = required - len(extra_titles)
            for order in range(1, required + 1):
                module = existing.get(order)
                if module is None:
                    extra_index = order - missing_offset - 1 if exact else order - 1
                    if 0 <= extra_index < len(extra_titles):
                        module = Module.objects.create(course=course, title=extra_titles[extra_index], order=order)
                    else:
                        module = Module.objects.create(course=course, title=f"{title} - Module {order}", order=order)
                elif not exact and order <= len(extra_titles):
                    module.title = extra_titles[order - 1]
                level = level_for(title, order)
                module.level = level
                module.learning_level = levels[level]
                module.topics = module.topics or [module.title]
                module.description = f"Study and practise {module.title}."
                module.learning_objectives = [f"Explain and apply {topic}" for topic in module.topics[:3]]
                module.prerequisites = "Complete the preceding module."
                module.is_published = True
                module.content_status = ContentStatus.PUBLISHED
                module.save()
            for module in course.modules.all():
                if module.order > required:
                    module.is_published = False
                    module.content_status = ContentStatus.ARCHIVED
                    module.save(update_fields=["is_published","content_status"])

    def ensure_lessons(self, courses):
        for subject, course in courses.items():
            for module in course.modules.filter(is_published=True).order_by("order","id"):
                lessons = list(module.lessons.order_by("order","id"))
                lesson = lessons[0] if lessons else Lesson.objects.create(module=module,title=module.title,order=1)
                lesson.title = module.title
                lesson.description = module.description
                lesson.learning_objectives = module.learning_objectives
                lesson.prerequisites = module.prerequisites
                lesson.topics = module.topics
                lesson.content = lesson_text(subject, module)
                lesson.exercises = [{"prompt": "Complete a practical example and document expected output."}]
                lesson.exercise_solution = "Use a small example, verify each step and explain the result."
                lesson.quiz_data = quiz_data(module)
                lesson.duration_seconds = 900
                lesson.is_published = True
                lesson.content_status = ContentStatus.PUBLISHED
                lesson.save()
                for extra in lessons[1:]:
                    extra.is_published = False
                    extra.content_status = ContentStatus.ARCHIVED
                    extra.save(update_fields=["is_published","content_status"])

    def ensure_assessments(self, courses):
        for subject, course in courses.items():
            for module in course.modules.filter(is_published=True):
                quiz, _ = Quiz.objects.get_or_create(course=course,module=module,title=f"{module.title} - Quiz")
                quiz.pass_percentage = 60
                quiz.save()
                for order, item in enumerate(quiz_data(module),1):
                    question, _ = QuizQuestion.objects.get_or_create(quiz=quiz,order=order)
                    for field, value in item.items():
                        setattr(question, field, value)
                    question.save()
                assignment, _ = Assignment.objects.get_or_create(
                    course=course,module=module,title=f"{module.title} - Assignment",
                    defaults={"instructions":"Complete the practical exercise and submit evidence."},
                )
                assignment.instructions = f"Apply {', '.join(module.topics)} and submit expected output and explanation."
                assignment.evaluation_criteria = "Correctness, clarity, testing and documentation."
                assignment.save()

            final, _ = Quiz.objects.get_or_create(course=course,module=None,title="Final Subject Assessment")
            final.pass_percentage = 60
            final.save()
            titles = list(course.modules.filter(is_published=True).values_list("title",flat=True))
            for order in range(1,11):
                q, _ = QuizQuestion.objects.get_or_create(quiz=final,order=order)
                q.question_text = f"Which concept belongs to {subject}?"
                q.option_a = titles[(order-1) % len(titles)] if titles else subject
                q.option_b, q.option_c, q.option_d = "Unrelated topic","Different subject","Non-curriculum concept"
                q.correct_option = "A"
                q.explanation = "This concept is included in the subject curriculum."
                q.save()

            if subject in TECHNICAL:
                coding, _ = CodingAssessment.objects.get_or_create(course=course,title=f"{subject} - Final Coding Assessment")
                coding.is_published = True
                coding.save()
                for order, title in enumerate(["Core concept","Input validation","Edge cases","Refactoring","Explanation"],1):
                    problem, _ = CodingProblem.objects.get_or_create(assessment=coding,order=order,defaults={"title":title,"prompt":title})
                    problem.title = title
                    problem.prompt = f"Implement and test {title.lower()} for the subject."
                    problem.marks = 20
                    problem.save()

    def ensure_projects(self, courses):
        specs = [
            ("Beginner Practical Activity", PracticalProject.Level.BEGINNER),
            ("Intermediate Practical Activity", PracticalProject.Level.INTERMEDIATE),
            ("Advanced Practical Activity", PracticalProject.Level.ADVANCED),
            ("Final Subject Project", PracticalProject.Level.FINAL),
        ]
        for subject, course in courses.items():
            for title, level in specs:
                project, _ = PracticalProject.objects.get_or_create(course=course,title=title)
                project.level = level
                project.description = f"Complete the {level.lower()} project for {subject}."
                project.deliverables = "Source or document, expected output, test evidence and explanation."
                project.save()
                for order, name in enumerate(["Plan","Implement","Test and demonstrate"],1):
                    milestone, _ = ProjectMilestone.objects.get_or_create(project=project,order=order,defaults={"title":name})
                    milestone.title = name
                    milestone.save()