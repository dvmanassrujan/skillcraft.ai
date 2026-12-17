import json
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from courses.models import CourseCategory, Course, Module, Lesson, ComboPackage
from core.models import FAQItem
from chatbot.models import KnowledgeDocument

User = get_user_model()


class Command(BaseCommand):
    help = 'Seeds initial 13 courses, modules, lessons, combo package, and knowledge documents'

    def handle(self, *args, **options):
        self.stdout.write("Seeding LMS Database...")

        # 1. Create Default Users (Admin, Trainer, Student)
        admin_user, _ = User.objects.get_or_create(
            email='admin@skillcraft.com',
            defaults={
                'username': 'admin',
                'first_name': 'Admin',
                'last_name': 'Director',
                'role': User.Role.ADMIN,
                'is_staff': True,
                'is_superuser': True,
                'is_verified': True,
            }
        )
        admin_user.set_password('Admin@12345')
        admin_user.save()

        trainer_user, _ = User.objects.get_or_create(
            email='vishnunandan@skillcraft.com',
            defaults={
                'username': 'vishnunandan',
                'first_name': 'Chilukur',
                'last_name': 'Vishnu Nandan',
                'role': User.Role.TRAINER,
                'is_staff': True,
                'is_verified': True,
            }
        )
        trainer_user.set_password('VishnuNandan@12345')
        trainer_user.save()

        student_user, _ = User.objects.get_or_create(
            email='student@skillcraft.com',
            defaults={
                'username': 'alexstudent',
                'first_name': 'Alex',
                'last_name': 'Chen',
                'role': User.Role.STUDENT,
                'is_verified': True,
            }
        )
        student_user.set_password('Student@12345')
        student_user.save()

        # 2. Create Categories
        cat_prog, _ = CourseCategory.objects.get_or_create(
            name='Programming and Database Technologies',
            defaults={'description': 'Core fundamentals of software engineering, backend systems, and database architecture.', 'order': 1, 'icon_name': 'bi-code-square'}
        )
        cat_ai, _ = CourseCategory.objects.get_or_create(
            name='Artificial Intelligence and Machine Learning',
            defaults={'description': 'State-of-the-art AI, Generative AI, Large Language Models, and Autonomous Agent systems.', 'order': 2, 'icon_name': 'bi-cpu'}
        )
        cat_career, _ = CourseCategory.objects.get_or_create(
            name='Career Development and Professional Training',
            defaults={'description': 'High-impact career coaching, resume engineering, and rigorous technical interview mastery.', 'order': 3, 'icon_name': 'bi-briefcase'}
        )

        # 3. Define 13 Courses
        course_catalog_data = [
            # Category A
            {
                'category': cat_prog,
                'title': 'Python Programming',
                'tagline': 'Master Modern Python from Fundamentals to Advanced Object-Oriented Architecture',
                'description': 'A comprehensive, industry-aligned training program in Python. Covers data structures, functional paradigms, OOP, memory management, concurrency, decorators, generators, testing, and production package development.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ALL_LEVELS,
                'duration_hours': 45,
                'objectives': [
                    'Master Python syntax, idioms, and PEP-8 best practices',
                    'Implement custom data structures, iterators, and generators',
                    'Architect robust object-oriented systems with design patterns',
                    'Handle concurrent workflows with threading and asyncio',
                    'Write production-grade unit and integration tests with pytest'
                ],
                'modules': [
                    ('Python Foundations & Syntax', ['Variables, Data Types, and Type Hinting', 'Control Flow, Pattern Matching, and Loops', 'Functions, Closures, and Scope']),
                    ('Object-Oriented Design', ['Classes, Magic Methods, and Encapsulation', 'Inheritance, Polymorphism, and Abstract Base Classes', 'Metaclasses and Dynamic Class Creation']),
                    ('Advanced Python & Concurrency', ['Decorators and Context Managers', 'Generators and Memory Optimization', 'Multithreading vs AsyncIO in Python']),
                ]
            },
            {
                'category': cat_prog,
                'title': 'MySQL',
                'tagline': 'Relational Database Architecture, SQL Optimization, and High-Performance Scaling',
                'description': 'Deep dive into MySQL relational database design, ACID transactions, complex joins, subqueries, window functions, indexing strategies, query execution plans, and replication.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.INTERMEDIATE,
                'duration_hours': 35,
                'objectives': [
                    'Design normalized third-normal-form relational database schemas',
                    'Write advanced SQL queries using CTEs and Window Functions',
                    'Optimize queries using EXPLAIN plans and B-Tree indexing',
                    'Manage transaction isolation levels and concurrency locks',
                    'Implement high-availability replication and backup strategies'
                ],
                'modules': [
                    ('Relational Schema Design & DDL', ['Entity Relationship Modeling & Normalization', 'Data Types, Constraints, and Foreign Keys']),
                    ('Advanced SQL Querying', ['Complex Joins and Subqueries', 'Window Functions & Common Table Expressions (CTEs)']),
                    ('Performance Tuning & Administration', ['Indexing Strategies & EXPLAIN Plan Analysis', 'Transactions, Locking & ACID Guarantees', 'Backup, Restore & High Availability']),
                ]
            },
            # Category B: AI & ML
            {
                'category': cat_ai,
                'title': 'Artificial Intelligence (AI)',
                'tagline': 'Foundations of Modern AI: Search Algorithms, Knowledge Systems, and Probabilistic Models',
                'description': 'Explore classical and modern artificial intelligence, heuristic search, game playing (Minimax/Alpha-Beta), constraint satisfaction problems, probabilistic reasoning, and knowledge graphs.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.INTERMEDIATE,
                'duration_hours': 40,
                'objectives': [
                    'Understand intelligent agent architectures and environment models',
                    'Implement A* search and adversarial Minimax algorithms',
                    'Formulate constraint satisfaction problems (CSP)',
                    'Build probabilistic belief networks and Markov Decision Processes',
                    'Bridge symbolic AI with modern statistical representations'
                ],
                'modules': [
                    ('Intelligent Agents & Problem Solving', ['Agent Types and State Space Formulation', 'Uninformed vs Heuristic Search (A*, Greedy)']),
                    ('Adversarial Search & Games', ['Minimax Algorithm & Alpha-Beta Pruning', 'Evaluation Functions & Game Trees']),
                    ('Probabilistic Reasoning', ['Bayesian Networks & Inference', 'Markov Decision Processes (MDPs) & Bellman Equation']),
                ]
            },
            {
                'category': cat_ai,
                'title': 'Machine Learning (ML)',
                'tagline': 'End-to-End Supervised & Unsupervised Machine Learning with Scikit-Learn',
                'description': 'Master regression, classification, clustering, dimensionality reduction, cross-validation, regularization (Lasso/Ridge), ensemble learning (Random Forest, XGBoost), and ML pipeline deployment.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.INTERMEDIATE,
                'duration_hours': 50,
                'objectives': [
                    'Formulate supervised regression and classification problems',
                    'Prevent overfitting using L1/L2 regularization and cross-validation',
                    'Build high-performance ensemble models with XGBoost & LightGBM',
                    'Perform unsupervised clustering (K-Means, DBSCAN) and PCA',
                    'Deploy trained ML models via REST APIs and Docker'
                ],
                'modules': [
                    ('Supervised Learning Algorithms', ['Linear & Logistic Regression with Gradient Descent', 'Decision Trees, Random Forests & Gradient Boosted Trees']),
                    ('Unsupervised Learning & Feature Engineering', ['Clustering Algorithms: K-Means & Hierarchical', 'Principal Component Analysis (PCA) & Dimensionality Reduction']),
                    ('Model Validation & Production Deployment', ['Cross Validation, Hyperparameter Tuning & ROC/AUC Metrics', 'Building Production ML Pipelines with Scikit-Learn']),
                ]
            },
            {
                'category': cat_ai,
                'title': 'Deep Learning (DL)',
                'tagline': 'Neural Architectures, Computer Vision, and Sequence Modeling with PyTorch',
                'description': 'Understand backpropagation from scratch, feedforward networks, Convolutional Neural Networks (CNNs), Recurrent Neural Networks (RNN/LSTM), attention mechanisms, and transfer learning in PyTorch.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ADVANCED,
                'duration_hours': 55,
                'objectives': [
                    'Derive and code backpropagation and optimizers (Adam, SGD)',
                    'Build deep convolutional architectures (ResNet, EfficientNet)',
                    'Model sequential data using LSTMs and Self-Attention layers',
                    'Fine-tune vision and audio models with PyTorch',
                    'Accelerate deep learning workloads with GPU CUDA tensor operations'
                ],
                'modules': [
                    ('Neural Network Fundamentals', ['Perceptrons, Activation Functions & Loss Landscapes', 'Backpropagation and Computation Graphs in PyTorch']),
                    ('Convolutional Neural Networks (CNNs)', ['Convolution, Pooling, and Receptive Fields', 'Modern CNN Architectures & Transfer Learning']),
                    ('Sequence Models & Attention', ['RNNs, LSTMs, and Vanishing Gradients', 'The Self-Attention Mechanism & PyTorch Implementation']),
                ]
            },
            {
                'category': cat_ai,
                'title': 'Prompt Engineering',
                'tagline': 'Advanced LLM Steering, Few-Shot Techniques, Chain-of-Thought, and Output Control',
                'description': 'The art and science of instructing Large Language Models. Learn Zero-shot, Few-shot, Chain-of-Thought, Tree-of-Thoughts, ReAct, XML tagging, system prompt guardrails, and structured JSON output schema enforcement.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.BEGINNER,
                'duration_hours': 25,
                'objectives': [
                    'Construct deterministic prompt templates for enterprise production',
                    'Implement Chain-of-Thought and Tree-of-Thoughts reasoning paths',
                    'Enforce structured JSON output formats using Pydantic schemas',
                    'Mitigate prompt injection, jailbreaks, and hallucinations',
                    'Evaluate prompt variations systematically using automated evals'
                ],
                'modules': [
                    ('Foundations of Prompt Construction', ['Tokenization, Temperature & Top-P Sampling', 'Zero-Shot vs Few-Shot Prompt Patterns']),
                    ('Advanced Reasoning Frameworks', ['Chain-of-Thought (CoT) & Self-Consistency', 'ReAct: Synergizing Reasoning & Action']),
                    ('Enterprise Production Steering', ['Structured JSON Schema Enforcement', 'Prompt Security: Injection Defense & Guardrails']),
                ]
            },
            {
                'category': cat_ai,
                'title': 'Generative AI (GenAI)',
                'tagline': 'Building Production RAG Systems, Vector Databases, and LLM Applications',
                'description': 'Architect production Generative AI applications. Deep dive into Transformers, embedding spaces, vector retrieval (ChromaDB, Pinecone, FAISS), RAG chunking strategies, hybrid search, reranking, and fine-tuning LoRA/QLoRA.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ADVANCED,
                'duration_hours': 60,
                'objectives': [
                    'Understand Transformer self-attention, encoder-decoder, and decoder-only architectures',
                    'Implement dense vector embeddings and semantic search pipelines',
                    'Build production RAG with hybrid search and Cross-Encoder reranking',
                    'Fine-tune open-source models using LoRA and QLoRA quantization',
                    'Monitor token latency, hallucinations, and inference cost in production'
                ],
                'modules': [
                    ('The Transformer Architecture', ['Attention Is All You Need: QKV Projections', 'Token Embeddings & Positional Encodings']),
                    ('Retrieval-Augmented Generation (RAG)', ['Document Parsing, Chunking & Embedding Strategies', 'Vector Databases, Hybrid Keyword-Dense Search & Reranking']),
                    ('Parameter-Efficient Fine-Tuning (PEFT)', ['Quantization: 4-bit and 8-bit Models', 'LoRA & QLoRA Fine-Tuning Hands-On']),
                ]
            },
            {
                'category': cat_ai,
                'title': 'Agentic AI',
                'tagline': 'Autonomous Multi-Agent Architectures, Tool Use, Memory Systems, and Task Planning',
                'description': 'The forefront of AI engineering. Build autonomous multi-agent swarms that plan, execute code, browse the web, verify facts, collaborate, utilize dynamic tools, and maintain persistent episodic and semantic memories.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ADVANCED,
                'duration_hours': 50,
                'objectives': [
                    'Design goal-directed autonomous agents with reflection loops',
                    'Implement dynamic function calling and API tool integration',
                    'Architect multi-agent collaboration patterns (supervisor, peer, swarm)',
                    'Manage short-term, long-term, and episodic memory persistence',
                    'Build self-correcting agents with sandbox execution environments'
                ],
                'modules': [
                    ('Agent Foundations & Tool Calling', ['The ReAct Agent Loop: Observation, Thought, Action', 'Function Calling & Schema Validation with LLMs']),
                    ('Memory & Cognitive Architectures', ['Episodic, Semantic, and Working Memory for Agents', 'Planning & Decomposition: Hierarchical Task Networks']),
                    ('Multi-Agent Systems & Swarms', ['Collaborative Multi-Agent Networks & Supervisor Patterns', 'Building Autonomous Coding & Research Agents']),
                ]
            },
            # Category C: Career & Professional Training
            {
                'category': cat_career,
                'title': 'Resume Building',
                'tagline': 'ATS-Optimized Engineering Resumes That Guarantee Tier-1 Tech Interviews',
                'description': 'Transform your technical resume into a high-converting portfolio. Learn Applicant Tracking System (ATS) parsing algorithms, quantified impact phrasing (Google XYZ formula), GitHub showcase presentation, and project framing.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ALL_LEVELS,
                'duration_hours': 20,
                'objectives': [
                    'Format resumes to achieve 95%+ ATS parse scores',
                    'Frame projects using the Google XYZ impact formula',
                    'Highlight modern AI and software engineering skills credibly',
                    'Optimize LinkedIn and GitHub profiles for inbound recruiter traffic'
                ],
                'modules': [
                    ('ATS Mechanics & Architecture', ['How Enterprise ATS Works (Workday, Greenhouse, Lever)', 'Optimal Formatting, Fonts & Keyword Density']),
                    ('Bullet Point Engineering', ['The Google XYZ Formula: Quantifying Technical Achievements', 'Framing Complex AI & Backend Engineering Projects']),
                ]
            },
            {
                'category': cat_career,
                'title': 'Soft Skills and Communication',
                'tagline': 'Executive Presence, Stakeholder Communication, and Cross-Functional Leadership',
                'description': 'Master high-stakes workplace communication for tech professionals. Learn architectural decision presentations, conflict resolution, cross-functional collaboration with product teams, sprint negotiation, and active listening.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ALL_LEVELS,
                'duration_hours': 25,
                'objectives': [
                    'Present complex technical architectures to non-technical stakeholders',
                    'Lead effective sprint planning and design review sessions',
                    'Negotiate timelines, technical debt, and scope confidently',
                    'Deliver constructive feedback and navigate team disagreements'
                ],
                'modules': [
                    ('Technical Communication & Presentations', ['Explaining Architecture to Product & Executive Teams', 'Writing Clear RFCs, Design Docs & Technical Proposals']),
                    ('Leadership & Conflict Management', ['Negotiating Deadlines and Technical Debt', 'Influence Without Authority in High-Velocity Teams']),
                ]
            },
            {
                'category': cat_career,
                'title': 'Technical Interview Preparation',
                'tagline': 'Systematic Problem Solving, Data Structures, and System Design Mastery',
                'description': 'Rigorous preparation for coding and system design interviews. Covers problem decomposition, time/space complexity analysis, high-concurrency architecture, distributed caching, and clean code under pressure.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ADVANCED,
                'duration_hours': 45,
                'objectives': [
                    'Deconstruct algorithmic problems using the UMPIRE framework',
                    'Analyze Big-O time and space complexity with precision',
                    'Design scalable distributed systems handling millions of QPS',
                    'Communicate thought processes out loud during live whiteboard coding'
                ],
                'modules': [
                    ('Algorithmic Patterns', ['Two Pointers, Sliding Window & Fast/Slow Pointers', 'Graph Traversal, Dynamic Programming & Backtracking']),
                    ('System Design at Scale', ['Load Balancing, Consistent Hashing & Distributed Caching', 'Database Sharding, Replication & Message Queues']),
                ]
            },
            {
                'category': cat_career,
                'title': 'Mock Interviews',
                'tagline': 'Live Interactive Simulators with Detailed Feedback from Former Tech Leads',
                'description': 'Simulate real FAANG/tier-1 technical interviews under realistic time constraints. Receive immediate, actionable evaluation on algorithmic efficiency, code readability, problem clarification, and composure.',
                'price': Decimal('5000.00'),
                'difficulty': Course.Difficulty.ALL_LEVELS,
                'duration_hours': 30,
                'objectives': [
                    'Overcome interview anxiety with timed simulation drills',
                    'Master live coding etiquette and real-time debugging',
                    'Handle tricky edge cases and ambiguous interview prompts',
                    'Address behavioral culture-fit questions using the STAR method'
                ],
                'modules': [
                    ('Live Coding Simulation', ['45-Minute Algorithmic Coding Drill', 'Edge Case Verification & Complexity Walkthrough']),
                    ('Behavioral & Cultural Rounds', ['STAR Method Mastery for Amazon Leadership Principles', 'Discussing Failures, Tradeoffs, and Mentorship Experiences']),
                ]
            },
        ]

        created_courses = []
        for cdata in course_catalog_data:
            course, created = Course.objects.get_or_create(
                title=cdata['title'],
                defaults={
                    'category': cdata['category'],
                    'trainer': trainer_user,
                    'tagline': cdata['tagline'],
                    'description': cdata['description'],
                    'price': cdata['price'],
                    'difficulty': cdata['difficulty'],
                    'duration_hours': cdata['duration_hours'],
                    'learning_objectives': cdata['objectives'],
                    'is_published': True,
                    'is_featured': True,
                }
            )
            created_courses.append(course)

            # Create modules and lessons without attaching demo videos.
            for mod_idx, (mod_title, lesson_titles) in enumerate(cdata['modules'], 1):
                module, _ = Module.objects.get_or_create(
                    course=course,
                    title=mod_title,
                    defaults={'order': mod_idx, 'description': f"Comprehensive curriculum covering {mod_title}."}
                )
                for les_idx, les_title in enumerate(lesson_titles, 1):
                    lesson, _ = Lesson.objects.get_or_create(
                        module=module,
                        title=les_title,
                        defaults={
                            'order': les_idx,
                            'duration_seconds': 1800,  # 30 mins
                            'is_published': True,
                            'is_free_preview': (mod_idx == 1 and les_idx == 1),
                            'description': f"Detailed lecture and practical walkthrough on {les_title}."
                        }
                    )

        # 4. Create Complete Combo Package
        combo, _ = ComboPackage.objects.get_or_create(
            title='Complete Tech & AI Mastery Combo Package',
            defaults={
                'tagline': 'All 13 Comprehensive Courses – Complete Career Track from Python to Agentic AI',
                'description': 'The ultimate all-in-one engineering track. Gain full lifetime access to all 13 courses, including Python, MySQL, AI, Machine Learning, Deep Learning, Prompt Engineering, Generative AI, LLMs, Agentic AI, Resume Building, Soft Skills, Career Preparation, and Interview Preparation. Includes live classes, assignments, AI chatbot mentorship, and recognized certificates.',
                'price': Decimal('20000.00'),
                'is_active': True,
            }
        )
        combo.courses.set(created_courses)
        combo.save()

        # 5. Seed Knowledge Documents for RAG Chatbot
        for course in created_courses:
            KnowledgeDocument.objects.get_or_create(
                title=f"Course Overview: {course.title}",
                category=KnowledgeDocument.Category.COURSE,
                defaults={
                    'content': f"Course Title: {course.title}\nCategory: {course.category.name}\nPrice: ₹{course.price}\nDuration: {course.duration_hours} hours\nDifficulty: {course.difficulty}\nTagline: {course.tagline}\nDescription: {course.description}\nObjectives: {', '.join(course.learning_objectives)}",
                    'metadata': {'course_id': course.id, 'slug': course.slug, 'price': float(course.price)}
                }
            )

        KnowledgeDocument.objects.get_or_create(
            title="Complete Combo Package Details",
            category=KnowledgeDocument.Category.POLICY,
            defaults={
                'content': "The Complete Tech & AI Mastery Combo Package costs ₹20,000 and includes all 13 courses. Purchasing individually would cost ₹65,000 (13 courses at ₹5,000 each), giving students a total savings of ₹45,000 (69% discount). The combo includes Python, MySQL, AI, ML, Deep Learning, Prompt Engineering, Generative AI, Agentic AI, and all Career Development programs.",
                'metadata': {'combo_id': combo.id, 'price': 20000.00, 'savings': 45000.00}
            }
        )

        # 6. Seed FAQs
        faq_data = [
            ("Are the courses self-paced or live?", "The platform offers a blend of self-paced high-definition video masterclasses, interactive coding exercises, and regularly scheduled live interactive mentoring sessions with industry trainers."),
            ("What is the cost of individual courses vs the combo package?", "Each individual course is priced at ₹5,000. The Complete Tech & AI Mastery Combo Package includes all 13 courses for just ₹20,000, saving you ₹45,000 compared to individual purchases."),
            ("Will I receive a verified certificate?", "Yes! Upon successfully completing a course's lessons and passing the assessments, you will be automatically issued a verified digital certificate with a unique verification code and downloadable PDF."),
            ("How does the AI Interview Preparation work?", "Our AI Technical Interviewer conducts realistic mock interviews across Python, MySQL, Machine Learning, Generative AI, and Agentic AI. It provides real-time scoring, explains conceptual mistakes, and offers ideal answers."),
            ("What payment methods are supported?", "We securely process payments via Razorpay, supporting all major credit/debit cards, UPI (Google Pay, PhonePe, Paytm), Net Banking, and popular wallets with instant enrollment activation."),
        ]
        for q, a in faq_data:
            FAQItem.objects.get_or_create(question=q, defaults={'answer': a, 'is_active': True})

        self.stdout.write(self.style.SUCCESS(f"Successfully seeded {len(created_courses)} courses and combo package!"))
