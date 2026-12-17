from datetime import date
from django.core.management.base import BaseCommand
from core.models import BlogPost
from courses.models import Course


ARTICLES = [
    {
        "title": "Introduction to Python Programming",
        "slug": "introduction-to-python-programming",
        "category": "Programming & Databases",
        "course_slug": "python-programming",
        "summary": "A beginner-friendly guide to Python syntax, core data types, control flow, functions, and why Python powers backend engineering and AI systems.",
        "meta_description": "Learn the fundamentals of Python programming, variables, loops, functions, and real-world software & AI use cases with SkillCraftAIHub.",
        "keywords": "Introduction to Python Programming, Python Training in Ballari, SkillCraftAIHub, Learn Python",
        "content": """Python is one of the most widely adopted programming languages across backend web engineering, automation, data analysis, and Artificial Intelligence. Its readable syntax lets beginners focus on problem-solving rather than boilerplate syntax.

## Core Building Blocks of Python
- Variables and dynamic typing (`int`, `float`, `str`, `bool`)
- Built-in collections including lists, tuples, dictionaries, and sets
- Conditional branching (`if`, `elif`, `else`) and loops (`for`, `while`)
- Reusable functions, modules, and virtual environments

## Practical Example: Filtering Study Scores
Writing clean logic in Python takes only a few lines. For example, computing passing scores with a list comprehension keeps code expressive and readable while eliminating repetitive loops.

## Where Python Leads Next
After mastering Python fundamentals, learners transition naturally into MySQL database integration, Django REST backends, Machine Learning pipelines, and Generative AI workflows.""",
    },
    {
        "title": "Why Students Should Learn Python",
        "slug": "why-students-should-learn-python",
        "category": "Programming & Databases",
        "course_slug": "python-programming",
        "summary": "Discover why Python is the strongest first programming language for engineering students targeting software development, data roles, and AI careers.",
        "meta_description": "Explore why students should learn Python for software engineering, automation, machine learning, and technical interviews at SkillCraftAIHub.",
        "keywords": "Why Students Should Learn Python, Python Course, Technical Training in Ballari, SkillCraftAIHub",
        "content": """For computer science and engineering students, choosing a first language shapes how quickly you move from classroom theory to working software projects. Python stands out because the same language powers beginner scripts and production AI platforms.

## Top Reasons Students Benefit from Python
- Fast learning curve with clear, English-like readability
- Huge ecosystem: Django and FastAPI for web apps, SQL connectors for databases, and PyTorch/scikit-learn for AI
- Ideal for coding interviews, automation utilities, and final-year academic projects
- Smooth bridge from backend APIs to Prompt Engineering and Agentic AI systems

## Building Momentum with Real Projects
Instead of memorizing syntax passively, students build confidence by creating REST APIs, database-backed tools, and automated workflows that demonstrate practical engineering judgment.""",
    },
    {
        "title": "Artificial Intelligence Explained for Beginners",
        "slug": "artificial-intelligence-explained-for-beginners",
        "category": "Artificial Intelligence",
        "course_slug": "artificial-intelligence-ai",
        "summary": "Understand what Artificial Intelligence actually means, how intelligent software makes decisions, and the core concepts every beginner should know.",
        "meta_description": "Artificial Intelligence explained simply for beginners: core concepts, search, reasoning, machine learning, and real-world applications.",
        "keywords": "Artificial Intelligence Explained for Beginners, AI Training in Ballari, SkillCraftAIHub",
        "content": """Artificial Intelligence (AI) refers to computer systems designed to perform tasks that traditionally require human reasoning—such as understanding text, recognizing patterns, recommending actions, and solving structured problems.

## How Modern AI Systems Work
- Rule-based logic and search algorithms for well-defined problems
- Statistical and Machine Learning models that learn patterns from historical data
- Neural networks and Deep Learning for images, speech, and natural language
- Foundation models and Generative AI for reasoning, synthesis, and tool use

## Getting Started Without Overwhelm
Beginners do not need advanced mathematics on day one. Starting with Python, SQL data handling, and clear problem framing builds a solid foundation before diving deeper into neural architectures.""",
    },
    {
        "title": "AI vs Machine Learning vs Deep Learning",
        "slug": "ai-vs-machine-learning-vs-deep-learning",
        "category": "Artificial Intelligence",
        "course_slug": "machine-learning-ml",
        "summary": "Clear comparison of Artificial Intelligence, Machine Learning, and Deep Learning—how they relate, differ, and where each approach works best.",
        "meta_description": "Understand the exact differences between Artificial Intelligence, Machine Learning, and Deep Learning with practical examples.",
        "keywords": "AI vs Machine Learning vs Deep Learning, Machine Learning Course, SkillCraftAIHub",
        "content": """Students often hear AI, Machine Learning (ML), and Deep Learning (DL) used interchangeably, yet each represents a distinct layer of capability.

## Understanding the Hierarchy
- Artificial Intelligence: The broad goal of building software capable of intelligent behavior
- Machine Learning: Algorithms (such as regression, decision trees, and clustering) that learn patterns directly from structured datasets
- Deep Learning: Multi-layered artificial neural networks suited for unstructured data like images, audio, and natural language text

## Choosing the Right Approach
Classical Machine Learning often outperforms Deep Learning on tabular business datasets while requiring less compute, whereas Deep Learning excels at vision, speech, and transformer language models.""",
    },
    {
        "title": "Introduction to Generative AI",
        "slug": "introduction-to-generative-ai",
        "category": "Generative AI",
        "course_slug": "generative-ai-genai",
        "summary": "Learn how Generative AI creates text, code, and structured outputs using foundation models, embeddings, and Retrieval-Augmented Generation (RAG).",
        "meta_description": "Introduction to Generative AI, foundation models, prompt design, embeddings, and RAG architecture for modern software developers.",
        "keywords": "Introduction to Generative AI, Generative AI Training in Ballari, RAG, SkillCraftAIHub",
        "content": """Generative AI moves beyond classifying existing records to producing new, context-aware outputs—including technical documentation, SQL queries, software code, and conversational explanations.

## Key Pillars of Applied Generative AI
- Foundation and transformer models trained on large text corpora
- Prompt Engineering for reliable formatting, tone, and constraints
- Vector embeddings and semantic search to retrieve accurate domain facts
- Retrieval-Augmented Generation (RAG) to ground answers in verified course or enterprise documents

## Engineering Reliable GenAI Apps
Production Generative AI combines clean Python backend APIs, input validation, citation grounding, and evaluation metrics rather than relying on one-off prompts.""",
    },
    {
        "title": "What is Agentic AI?",
        "slug": "what-is-agentic-ai",
        "category": "Agentic AI",
        "course_slug": "agentic-ai",
        "summary": "An engineering overview of Agentic AI systems: planning, tool invocation, memory, state graphs, and safe multi-step execution.",
        "meta_description": "What is Agentic AI? Learn how autonomous AI agents plan tasks, call APIs, use tools, and operate with guardrails in production.",
        "keywords": "What is Agentic AI, Agentic AI Training, Multi-Agent Systems, SkillCraftAIHub",
        "content": """While single-turn chatbots respond once to a prompt, Agentic AI systems can break an objective into steps, invoke external tools or databases, inspect results, and iterate safely toward completion.

## Core Components of an AI Agent
- Reasoning loop and task decomposition
- Tool calling: executing API requests, SQL lookups, or Python utilities
- Short-term workflow state and long-term retrieval memory
- Guardrails, human-in-the-loop approvals, and deterministic validation

## Where Agentic AI Matters
Developers use multi-step workflows across research assistants, automated testing helpers, customer support routing, and backend workflow orchestration.""",
    },
    {
        "title": "Understanding Large Language Models",
        "slug": "understanding-large-language-models",
        "category": "Generative AI",
        "course_slug": "large-language-models-llms",
        "summary": "Explore how Large Language Models (LLMs) tokenize text, use transformer attention, manage context windows, and integrate via APIs.",
        "meta_description": "Understanding Large Language Models (LLMs): tokenization, transformers, context windows, temperature, and API integration.",
        "keywords": "Understanding Large Language Models, LLM Course, Prompt Engineering, SkillCraftAIHub",
        "content": """Large Language Models (LLMs) are transformer-based neural networks trained to predict and generate coherent language across reasoning, summarization, translation, and coding tasks.

## Practical Concepts Every Developer Should Know
- Tokenization: how text breaks into sub-word units that affect cost and context limits
- Context windows: managing conversation history and retrieved documents cleanly
- Decoding controls: temperature and structured JSON schema outputs
- Evaluation: checking hallucination risks, latency, and grounding accuracy

## Integrating LLMs into Real Backends
With Python, Django, and FastAPI, developers wrap LLM calls behind authenticated APIs with caching, retries, and clean fallback handling.""",
    },
    {
        "title": "Career Opportunities in Artificial Intelligence",
        "slug": "career-opportunities-in-artificial-intelligence",
        "category": "Career Development",
        "course_slug": "technical-interview-preparation",
        "summary": "Overview of practical software and AI career paths—from Python Backend Developer and ML Engineer to GenAI Application Developer.",
        "meta_description": "Explore career opportunities in Artificial Intelligence, Python backend engineering, ML, and GenAI development for students and freshers.",
        "keywords": "Career Opportunities in Artificial Intelligence, AI Careers India, SkillCraftAIHub",
        "content": """Demand for engineers who can combine solid software fundamentals with applied AI continues to expand across startups, product engineering teams, and IT services companies.

## Common Role Pathways
- Python & Django Backend Developer integrating AI endpoints
- Data & Machine Learning Engineer building training and evaluation pipelines
- Generative AI & RAG Application Developer creating knowledge assistants and workflows
- AI QA, Prompt Systems, and Integration Specialist

## What Employers Consistently Evaluate
Hiring teams prioritize verifiable GitHub projects, clean SQL and API skills, clear system explanations during technical interviews, and honest problem-solving over buzzwords.""",
    },
    {
        "title": "How to Build an ATS-Friendly Resume",
        "slug": "how-to-build-an-ats-friendly-resume",
        "category": "Career Development",
        "course_slug": "resume-building",
        "summary": "Practical rules for formatting an engineering resume that Applicant Tracking Systems parse cleanly and recruiters can scan in seconds.",
        "meta_description": "Learn how to build an ATS-friendly technical resume with clear sections, measurable project bullets, and honest skills alignment.",
        "keywords": "How to Build an ATS-Friendly Resume, Resume Building Course, SkillCraftAIHub",
        "content": """Most technology companies filter initial job applications using Applicant Tracking Systems (ATS) before a hiring manager reviews them. Complex multi-column graphics or unlabelled icons often break text extraction.

## Essential ATS Formatting Practices
- Use a clean single-column layout with standard section headings (Education, Skills, Experience, Projects)
- Write action-oriented bullet points explaining what you built, which stack you used, and why it mattered
- Match genuine skills to the target job description without keyword stuffing
- Export as a clean, text-selectable PDF

## Highlighting Projects Effectively
For freshers and early-career engineers, 2 to 4 well-documented technical projects covering Python, SQL, REST APIs, and AI integrations carry far more weight than generic course lists.""",
    },
    {
        "title": "Technical Interview Preparation for Freshers",
        "slug": "technical-interview-preparation-for-freshers",
        "category": "Career Development",
        "course_slug": "mock-interviews",
        "summary": "A structured preparation checklist covering Python fundamentals, SQL queries, project deep dives, system logic, and mock interview practice.",
        "meta_description": "Complete technical interview preparation roadmap for freshers: Python, SQL, project walkthroughs, and mock interview practice.",
        "keywords": "Technical Interview Preparation for Freshers, Mock Interviews, SkillCraftAIHub",
        "content": """Technical interviews test clarity of thought under time constraints, not just memorized definitions. A structured preparation routine reduces anxiety and improves answer quality.

## Four Areas to Prepare Systematically
- Core Programming: writing bug-free loops, string/list manipulation, and clean functions in Python
- Database Queries: SQL joins, filtering, aggregation, and schema relationships in MySQL or PostgreSQL
- Project Walkthrough: explaining architecture, trade-offs, and debugging steps from your own projects
- Communication & Mock Practice: thinking aloud clearly and asking clarifying questions

## Practicing Before Real Interviews
Timed coding assessments combined with realistic AI or mentor-led mock interviews uncover weak explanations early while there is time to refine them.""",
    },
    {
        "title": "Importance of Project-Based Learning",
        "slug": "importance-of-project-based-learning",
        "category": "Learning Methodology",
        "course_slug": "python-programming",
        "summary": "Why building end-to-end working software—from database schema to deployment—bridges the gap between tutorials and real engineering roles.",
        "meta_description": "Learn why project-based learning accelerates retention, debugging confidence, and interview readiness for software and AI learners.",
        "keywords": "Importance of Project-Based Learning, Practical Coding Training, SkillCraftAIHub",
        "content": """Watching lecture videos alone creates an illusion of mastery until you face a blank editor. Project-based learning forces you to connect syntax, databases, edge cases, and error handling into a working system.

## How Project-Based Training Builds Skill
- Translates isolated syntax concepts into real APIs, data models, and user workflows
- Teaches debugging, reading stack traces, and writing automated tests
- Builds concrete portfolio evidence you can demonstrate in technical interviews
- Encourages architectural thinking around security, validation, and maintainability

## The SkillCraftAIHub Approach: Learn. Build. Grow.
Every module pairs structured conceptual explanations with practical assignments, quizzes, and real-world engineering exercises.""",
    },
    {
        "title": "Technical Education Opportunities in Ballari",
        "slug": "technical-education-opportunities-in-ballari",
        "category": "Community & Training",
        "course_slug": None,
        "summary": "How students and graduates in Ballari, Karnataka can access structured Python, AI, and career training online today ahead of our upcoming local classroom centre.",
        "meta_description": "Explore technical education opportunities in Ballari, Karnataka with SkillCraftAIHub online training and our upcoming classroom centre.",
        "keywords": "Technical Education Opportunities in Ballari, SkillCraftAIHub Ballari, Python Training in Ballari, AI Training in Ballari",
        "content": """Engineering students and graduates in Ballari, Karnataka often feel forced to relocate to metro cities just to learn modern Python backend development, Machine Learning, Generative AI, and interview skills.

## Bridging the Regional Skill Gap Today
- Live and recorded online training lets students in Ballari start immediately without relocation costs
- Structured 13-subject roadmap covering Python, MySQL, AI, ML, Deep Learning, Prompt Engineering, GenAI, LLMs, Agentic AI, and Career Readiness
- Practical resume projects, coding labs, AI mentor assistance, and mock interview practice

## Looking Ahead in Ballari
While learners can enroll in online courses on SkillCraftAIHub right now, a dedicated physical classroom training centre is also upcoming in Ballari to strengthen local peer mentorship and in-person technical workshops.""",
    },
]


class Command(BaseCommand):
    help = "Seeds the 12 core SkillCraftAIHub educational blog articles idempotently."

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        today = date(2026, 12, 15)

        for idx, item in enumerate(ARTICLES):
            course = None
            if item["course_slug"]:
                course = Course.objects.filter(slug=item["course_slug"]).first()

            post, created = BlogPost.objects.get_or_create(
                slug=item["slug"],
                defaults={
                    "title": item["title"],
                    "category": item["category"],
                    "summary": item["summary"],
                    "meta_description": item["meta_description"],
                    "keywords": item["keywords"],
                    "content": item["content"],
                    "related_course": course,
                    "author_name": "SkillCraftAIHub Editorial Team",
                    "is_author_verified": False,
                    "is_published": True,
                    "published_at": today,
                },
            )
            if created:
                created_count += 1
            else:
                changed = False
                if course and post.related_course_id != course.id:
                    post.related_course = course
                    changed = True
                if not post.content:
                    post.content = item["content"]
                    changed = True
                if changed:
                    post.save()
                    updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Blog seeding complete: {created_count} created, {updated_count} updated."
            )
        )
