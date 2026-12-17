import ast
import json
import os
import subprocess
import sys
import tempfile
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from .models import InterviewSession, InterviewQuestion, InterviewAnswer, EvaluationConfig

try:
    import resource
except ImportError:  # pragma: no cover - non-POSIX fallback
    resource = None


def _apply_sandbox_limits():
    """Apply OS-level CPU, file-size, core-dump, and data limits inside child subprocesses."""
    if resource is None:
        return
    limits = [
        (resource.RLIMIT_CPU, (2, 2)),
        (resource.RLIMIT_FSIZE, (0, 0)),
        (resource.RLIMIT_CORE, (0, 0)),
        (resource.RLIMIT_DATA, (128 * 1024 * 1024, 128 * 1024 * 1024)),
    ]
    for limit_type, bounds in limits:
        try:
            resource.setrlimit(limit_type, bounds)
        except (ValueError, OSError):
            pass


class CodeExecutionService:
    """Safely executes Python or SQLite solutions inside isolated, resource-limited subprocesses."""

    BANNED_MODULES = {
        'os', 'subprocess', 'socket', 'shutil', 'pathlib', 'sys', 'ctypes',
        'urllib', 'http', 'resource', 'signal', 'gc', 'importlib', 'sysconfig',
        'builtins', 'pty', 'fcntl', 'multiprocessing', 'threading', 'tempfile', 'sqlite3',
    }
    BANNED_CALLS = {
        'open', 'eval', 'exec', 'compile', '__import__', 'input', 'exit', 'quit',
        'getattr', 'setattr', 'delattr', 'globals', 'locals', 'vars', 'breakpoint',
    }
    EXECUTION_TIMEOUT_SECONDS = 3

    @classmethod
    def _validate_python_ast(cls, code: str):
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split('.')[0]
                    if root in cls.BANNED_MODULES:
                        raise ValueError(f"Blocked import '{root}' in coding sandbox.")
            elif isinstance(node, ast.ImportFrom):
                root = (node.module or '').split('.')[0]
                if root in cls.BANNED_MODULES:
                    raise ValueError(f"Blocked import '{root}' in coding sandbox.")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in cls.BANNED_CALLS:
                    raise ValueError(f"Blocked call '{node.func.id}()' in coding sandbox.")

    @classmethod
    def _run_isolated_subprocess(cls, script: str, timeout: int = None) -> subprocess.CompletedProcess:
        timeout = timeout or cls.EXECUTION_TIMEOUT_SECONDS
        preexec = _apply_sandbox_limits if os.name == 'posix' else None
        with tempfile.TemporaryDirectory() as tmpdir:
            return subprocess.run(
                [sys.executable, '-I', '-S', '-c', script],
                cwd=tmpdir,
                env={},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
                preexec_fn=preexec,
            )

    @classmethod
    def run_tests(cls, code: str, test_cases: list, language: str = 'python') -> dict:
        code = (code or '').strip()
        if not code:
            return {'passed': 0, 'total': len(test_cases or []), 'output': 'No code submitted.', 'error': 'Empty code'}

        if language == 'sqlite':
            return cls._run_sqlite_tests(code, test_cases or [])
        return cls._run_python_tests(code, test_cases or [])

    @classmethod
    def _run_python_tests(cls, code: str, test_cases: list) -> dict:
        try:
            cls._validate_python_ast(code)
        except SyntaxError as exc:
            return {'passed': 0, 'total': len(test_cases), 'output': f'SyntaxError: {exc}', 'error': str(exc)}
        except ValueError as exc:
            return {'passed': 0, 'total': len(test_cases), 'output': f'SecurityPolicyError: {exc}', 'error': str(exc)}

        if not test_cases:
            try:
                proc = cls._run_isolated_subprocess(code)
                out = (proc.stdout or proc.stderr or 'Code executed successfully.').strip()
                return {'passed': 1 if proc.returncode == 0 else 0, 'total': 1, 'output': out[:800], 'error': '' if proc.returncode == 0 else out[:400]}
            except subprocess.TimeoutExpired:
                return {'passed': 0, 'total': 1, 'output': 'Execution timed out (limit 3s).', 'error': 'Timeout'}

        runner_script = (
            "import json\n"
            + code
            + "\n_tests = "
            + json.dumps(test_cases)
            + "\n_passed = 0\n_logs = []\n"
            "for idx, tc in enumerate(_tests, 1):\n"
            "    expr = tc.get('assert')\n"
            "    label = tc.get('label', f'Test {idx}')\n"
            "    try:\n"
            "        ok = bool(eval(expr, globals()))\n"
            "        if ok:\n"
            "            _passed += 1\n"
            "            _logs.append(f'PASS {label}')\n"
            "        else:\n"
            "            _logs.append(f'FAIL {label}: {expr}')\n"
            "    except Exception as exc:\n"
            "        _logs.append(f'ERROR {label}: {exc}')\n"
            "print(json.dumps({'passed': _passed, 'total': len(_tests), 'output': '\\n'.join(_logs)}))\n"
        )
        try:
            proc = cls._run_isolated_subprocess(runner_script)
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or 'Runtime failure').strip()
                return {'passed': 0, 'total': len(test_cases), 'output': err[:800], 'error': err[:400]}
            lines = [ln.strip() for ln in proc.stdout.strip().splitlines() if ln.strip()]
            payload = json.loads(lines[-1])
            payload['error'] = ''
            return payload
        except subprocess.TimeoutExpired:
            return {'passed': 0, 'total': len(test_cases), 'output': 'Execution timed out (limit 3s).', 'error': 'Timeout'}
        except Exception as exc:
            return {'passed': 0, 'total': len(test_cases), 'output': f'Execution error: {exc}', 'error': str(exc)}

    @classmethod
    def _run_sqlite_tests(cls, query: str, test_cases: list) -> dict:
        normalized = query.strip().lower()
        for forbidden in ('attach ', 'detach ', 'pragma ', 'drop ', 'alter '):
            if forbidden in normalized:
                return {'passed': 0, 'total': len(test_cases) or 1, 'output': f'Blocked SQL statement: {forbidden.strip()}', 'error': 'Forbidden SQL'}

        runner_script = (
            "import json, sqlite3\n"
            f"_query = {json.dumps(query)}\n"
            f"_tests = {json.dumps(test_cases)}\n"
            "_BLOCKED_ACTIONS = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA}\n"
            "def _authorizer(action, arg1, arg2, dbname, source):\n"
            "    if action in _BLOCKED_ACTIONS:\n"
            "        return sqlite3.SQLITE_DENY\n"
            "    return sqlite3.SQLITE_OK\n"
            "if not _tests:\n"
            "    conn = sqlite3.connect(':memory:')\n"
            "    conn.set_authorizer(_authorizer)\n"
            "    rows = [list(r) for r in conn.execute(_query).fetchall()]\n"
            "    conn.close()\n"
            "    print(json.dumps({'passed': 1, 'total': 1, 'output': f'Returned {len(rows)} row(s): {rows[:5]}', 'error': ''}))\n"
            "else:\n"
            "    passed, logs = 0, []\n"
            "    for idx, tc in enumerate(_tests, 1):\n"
            "        setup_sql = tc.get('setup_sql', '')\n"
            "        expected = tc.get('expected')\n"
            "        label = tc.get('label', f'SQL Test {idx}')\n"
            "        c_test = sqlite3.connect(':memory:')\n"
            "        try:\n"
            "            c_test.executescript(setup_sql)\n"
            "            c_test.set_authorizer(_authorizer)\n"
            "            rows = [list(r) for r in c_test.execute(_query).fetchall()]\n"
            "            if rows == expected:\n"
            "                passed += 1\n"
            "                logs.append(f'PASS {label}: {rows}')\n"
            "            else:\n"
            "                logs.append(f'FAIL {label}: expected {expected}, got {rows}')\n"
            "        finally:\n"
            "            c_test.close()\n"
            "    print(json.dumps({'passed': passed, 'total': len(_tests), 'output': '\\n'.join(logs), 'error': ''}))\n"
        )
        total = max(1, len(test_cases))
        try:
            proc = cls._run_isolated_subprocess(runner_script)
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or 'SQL execution error').strip()
                return {'passed': 0, 'total': total, 'output': f'SQL Error: {err[:600]}', 'error': err[:400]}
            lines = [ln.strip() for ln in proc.stdout.strip().splitlines() if ln.strip()]
            return json.loads(lines[-1])
        except subprocess.TimeoutExpired:
            return {'passed': 0, 'total': total, 'output': 'SQL execution timed out (limit 3s).', 'error': 'Timeout'}
        except Exception as exc:
            return {'passed': 0, 'total': total, 'output': f'SQL Error: {exc}', 'error': str(exc)}


class InterviewService:
    QUESTION_BANK = {
        'PYTHON': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': True,
                'coding_language': 'python',
                'text': 'Write a Python function `second_largest(nums)` that returns the second largest distinct integer in a list, or `None` if fewer than two distinct integers exist.',
                'code': "def second_largest(nums):\n    # Return the second largest distinct integer or None\n    pass",
                'starter_code': "def second_largest(nums):\n    unique = sorted(set(nums))\n    return unique[-2] if len(unique) >= 2 else None\n",
                'test_cases': [
                    {'label': 'Standard list', 'assert': 'second_largest([10, 20, 4, 20, 5]) == 10'},
                    {'label': 'Duplicates only', 'assert': 'second_largest([7, 7, 7]) is None'},
                    {'label': 'Negative numbers', 'assert': 'second_largest([-5, -2, -9]) == -5'},
                ],
                'ideal': "Deduplicate with set(), track largest and second_largest in O(n) single pass or sort unique values and handle lists with fewer than 2 unique items cleanly returning None."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'Explain the difference between Python decorators and closures. How does @functools.wraps preserve function metadata?',
                'code': "def my_decorator(f):\n    def wrapper(*args, **kwargs):\n        return f(*args, **kwargs)\n    return wrapper",
                'ideal': "A closure is a nested function that retains access to variables in its enclosing scope even after the outer function finishes executing. A decorator wraps another function to extend behavior without modifying it directly. @functools.wraps copies __name__, __doc__, and annotations from the original function."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': True,
                'coding_language': 'python',
                'text': 'Implement `word_freq(text)` to return a case-insensitive dictionary of word frequencies stripping basic punctuation (.,!?).',
                'code': "def word_freq(text):\n    pass",
                'starter_code': "def word_freq(text):\n    counts = {}\n    for raw in text.lower().split():\n        w = raw.strip('.,!?')\n        if w:\n            counts[w] = counts.get(w, 0) + 1\n    return counts\n",
                'test_cases': [
                    {'label': 'Case insensitive', 'assert': "word_freq('Python, python AI!') == {'python': 2, 'ai': 1}"},
                    {'label': 'Empty string', 'assert': "word_freq('') == {}"},
                ],
                'ideal': "Normalize case with lower(), split on whitespace, strip punctuation characters, and accumulate counts in a hash map (dict) in O(n) time."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'Compare AsyncIO vs Multiprocessing in Python. How does CPython reference counting interact with the Global Interpreter Lock (GIL)?',
                'code': "",
                'ideal': "AsyncIO uses single-threaded cooperative multitasking on an event loop for high-concurrency I/O-bound workloads. Multiprocessing spawns separate OS processes with separate Python interpreters to parallelize CPU-bound work across cores despite the GIL, which protects CPython reference counting state."
            },
        ],
        'MYSQL': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': True,
                'coding_language': 'sqlite',
                'text': 'Given table `enrollments(id INT, student_name TEXT, fee INT)`, write a SQL SELECT query returning `(student_name, fee)` for students with `fee >= 5000`, ordered by `fee DESC, student_name ASC`.',
                'code': "-- Table: enrollments(id, student_name, fee)\nSELECT student_name, fee FROM enrollments ...",
                'starter_code': "SELECT student_name, fee FROM enrollments WHERE fee >= 5000 ORDER BY fee DESC, student_name ASC;",
                'test_cases': [
                    {
                        'label': 'Filter and sort enrollments',
                        'setup_sql': "CREATE TABLE enrollments(id INT, student_name TEXT, fee INT); INSERT INTO enrollments VALUES (1,'Asha',5000),(2,'Bala',3000),(3,'Chandra',20000);",
                        'expected': [['Chandra', 20000], ['Asha', 5000]],
                    }
                ],
                'ideal': "Use WHERE fee >= 5000 to filter qualifying rows and ORDER BY fee DESC, student_name ASC for deterministic sorting."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'Explain B-Tree indexing in MySQL InnoDB. Why is column ordering crucial in composite indexes (the leftmost prefix rule)?',
                'code': "CREATE INDEX idx_user_status_date ON users (tenant_id, status, created_at);",
                'ideal': "InnoDB uses clustered B+Tree indexes on primary keys and secondary B+Trees storing PK pointers. In composite index (A, B, C), queries can use (A), (A, B), or (A, B, C), because entries are sorted lexicographically by leftmost columns first."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'What are the four ANSI SQL transaction isolation levels? Explain Dirty Reads, Non-Repeatable Reads, and Phantom Reads in InnoDB MVCC.',
                'code': "",
                'ideal': "Read Uncommitted, Read Committed, Repeatable Read (InnoDB default using MVCC snapshots + next-key locks), and Serializable. MVCC gives consistent snapshots while locking reads prevent phantoms."
            },
        ],
        'ML': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': True,
                'coding_language': 'python',
                'text': 'Implement `accuracy_score(y_true, y_pred)` in pure Python returning classification accuracy rounded to 4 decimal places.',
                'code': "def accuracy_score(y_true, y_pred):\n    pass",
                'starter_code': "def accuracy_score(y_true, y_pred):\n    if not y_true:\n        return 0.0\n    correct = sum(1 for a, b in zip(y_true, y_pred) if a == b)\n    return round(correct / len(y_true), 4)\n",
                'test_cases': [
                    {'label': '75% match', 'assert': 'accuracy_score([1, 0, 1, 1], [1, 0, 0, 1]) == 0.75'},
                    {'label': 'Perfect match', 'assert': 'accuracy_score([1, 1], [1, 1]) == 1.0'},
                ],
                'ideal': "Compare element-wise predictions against ground truth labels and divide correct count by len(y_true), guarding against empty inputs."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'What is the mathematical difference between L1 (Lasso) and L2 (Ridge) regularization? Why does L1 yield sparse feature weights?',
                'code': "Loss_L1 = MSE + lambda * sum(|w_i|)\nLoss_L2 = MSE + lambda * sum(w_i^2)",
                'ideal': "L1 penalizes absolute weight magnitudes (diamond constraint surface intersecting axes to produce zero/sparse weights), whereas L2 penalizes squared magnitudes shrinking weights smoothly."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'Explain the Bias-Variance tradeoff. How do Random Forests reduce variance while Gradient Boosted Trees reduce bias?',
                'code': "",
                'ideal': "Random Forests average deep unpruned trees built on bootstrapped samples and random feature subsets (bagging) to cut variance. Gradient Boosting fits shallow trees sequentially to pseudo-residuals to iteratively reduce bias."
            },
        ],
        'AI': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': False,
                'text': 'Differentiate Narrow AI, Generative AI, and Agentic AI with one concrete real-world software engineering example for each.',
                'code': "",
                'ideal': "Narrow AI optimizes a single predictive task (spam detection); Generative AI synthesizes novel text/code/media from learned distributions; Agentic AI plans multi-step tool calls, observes outputs, and acts autonomously toward a goal."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'Compare the A* search algorithm with Dijkstra. What makes a heuristic function "admissible" and "consistent" (monotonic)?',
                'code': "f(n) = g(n) + h(n)",
                'ideal': "A* minimizes f(n) = g(n) + h(n). Admissible heuristics never overestimate true remaining cost; consistent heuristics satisfy the triangle inequality h(n) <= c(n, n') + h(n') guaranteeing optimal first expansion."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'Explain Alpha-Beta pruning in adversarial Minimax search. Under what move ordering does it achieve maximum time efficiency?',
                'code': "",
                'ideal': "Alpha tracks maximizer lower bound; Beta tracks minimizer upper bound. Pruning happens when beta <= alpha. Best-move-first ordering reduces effective branching factor from b^d to O(b^(d/2))."
            },
        ],
        'DEEP_LEARNING': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': False,
                'text': 'Why do neural networks require non-linear activation functions such as ReLU, GELU, or Sigmoid between linear layers?',
                'code': "",
                'ideal': "Compositions of purely linear matrix multiplications collapse into a single linear transformation regardless of depth. Non-linear activations allow universal function approximation and complex decision boundaries."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'Explain the Vanishing Gradient problem during backpropagation. How do residual skip connections (ResNet) mitigate this issue?',
                'code': "y = F(x, {W_i}) + x",
                'ideal': "Multiplying many small local derivatives shrinks early-layer gradients toward zero. Skip connections y = F(x) + x introduce an additive identity gradient path d(y)/dx = d(F)/dx + 1."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'How does scaled dot-product self-attention work in Transformers? Why is scaling by sqrt(d_k) necessary?',
                'code': "Attention(Q, K, V) = softmax((Q * K^T) / sqrt(d_k)) * V",
                'ideal': "Without scaling by sqrt(d_k), dot-product variance grows proportionally to d_k, pushing softmax logits into saturation regions where gradients nearly vanish."
            },
        ],
        'PROMPT_ENGINEERING': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': False,
                'text': 'Contrast Zero-Shot, Few-Shot, and Role-Based prompting. When should you provide structured output schemas alongside few-shot examples?',
                'code': "",
                'ideal': "Zero-shot relies solely on instruction clarity; few-shot anchors style, edge cases, and schema through concrete input/output pairs; structured schemas enforce deterministic JSON parsing in production."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'What is Chain-of-Thought (CoT) prompting? How does Self-Consistency decoding improve factual accuracy over greedy decoding?',
                'code': "Prompt: Let's think step by step...",
                'ideal': "CoT allocates test-time tokens for step-by-step intermediate reasoning. Self-Consistency samples multiple reasoning trajectories at T > 0 and selects the majority consensus outcome."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'How do you defend against Direct and Indirect Prompt Injections in production LLM applications?',
                'code': "",
                'ideal': "Separate untrusted data with delimiters, enforce strict Pydantic/JSON output schemas, apply guardrail classification, and enforce least-privilege tool authorization outside the model prompt."
            },
        ],
        'GENAI': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': True,
                'coding_language': 'python',
                'text': 'Implement `chunk_text(text, size, overlap)` returning overlapping character chunks of a document for a RAG ingestion pipeline.',
                'code': "def chunk_text(text, size=100, overlap=20):\n    pass",
                'starter_code': "def chunk_text(text, size=100, overlap=20):\n    if size <= overlap:\n        raise ValueError('size must exceed overlap')\n    chunks, i = [], 0\n    while i < len(text):\n        chunks.append(text[i:i+size])\n        if i + size >= len(text):\n            break\n        i += (size - overlap)\n    return chunks\n",
                'test_cases': [
                    {'label': 'Overlapping slices', 'assert': "chunk_text('abcdefghij', 4, 1) == ['abcd', 'defg', 'ghij']"},
                    {'label': 'Short string', 'assert': "chunk_text('abc', 5, 1) == ['abc']"},
                ],
                'ideal': "Slide a window of width `size` stepping by `size - overlap`, stopping once the end of the text is covered and guarding against size <= overlap."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'What is the role of the Cross-Encoder Reranker in modern RAG pipelines? Why not rely solely on dense vector bi-encoder retrieval?',
                'code': "",
                'ideal': "Bi-encoders precompute embeddings separately for fast vector ANN retrieval but miss token-level cross-attention. Cross-encoders jointly encode query+passage pairs to rerank the top-K candidates with higher precision."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'Explain Parameter-Efficient Fine-Tuning (PEFT) using LoRA (Low-Rank Adaptation). How does it reduce VRAM consumption during training?',
                'code': "W_new = W_0 + (B * A) * (alpha / r)",
                'ideal': "LoRA freezes base weights W_0 and optimizes low-rank adapters A and B (rank r << d, k), cutting trainable parameters and Adam optimizer state memory dramatically."
            },
        ],
        'AGENTIC_AI': [
            {
                'difficulty': 'BEGINNER',
                'is_coding': False,
                'text': 'Explain Tool Calling (Function Calling) in Agentic AI. Why must the host application validate tool arguments before execution?',
                'code': "",
                'ideal': "LLMs emit structured JSON requesting host-side tool execution rather than executing code directly. Host validation guarantees schema safety, authorization, and injection defense."
            },
            {
                'difficulty': 'INTERMEDIATE',
                'is_coding': False,
                'text': 'Deconstruct the ReAct (Reason + Act) prompting loop in autonomous AI agents. How does the agent recover from tool timeouts or validation errors?',
                'code': "Thought: ...\nAction: run_query\nObservation: Database timeout",
                'ideal': "ReAct interleaves Thought, Action, and Observation traces. On error observations, the reasoning step inspects the failure, adjusts arguments or picks a fallback tool, and bounds retries."
            },
            {
                'difficulty': 'ADVANCED',
                'is_coding': False,
                'text': 'How do you design persistent memory (working, episodic, semantic) and human-in-the-loop checkpoints for multi-agent workflows?',
                'code': "",
                'ideal': "Combine bounded working context windows, vector-backed episodic history, structured semantic knowledge graphs, and explicit state checkpoints requiring human approval before high-risk actions."
            },
        ],
    }

    @classmethod
    def check_retake_allowed(cls, user, subject: str, difficulty: str) -> tuple:
        """Checks administrator-configured retake and cooldown rules."""
        cfg = EvaluationConfig.get_active()
        completed = InterviewSession.objects.filter(
            user=user,
            subject=subject,
            difficulty=difficulty,
            status=InterviewSession.Status.COMPLETED,
        ).order_by('-created_at')
        count = completed.count()
        if cfg.max_retakes > 0 and count >= cfg.max_retakes:
            return False, f"Retake limit reached ({count}/{cfg.max_retakes} attempts) for {subject} ({difficulty})."
        if cfg.retake_cooldown_hours > 0 and completed.exists():
            last_dt = completed.first().created_at
            next_allowed = last_dt + timedelta(hours=cfg.retake_cooldown_hours)
            if timezone.now() < next_allowed:
                return False, f"Cooldown active: next retake available after {next_allowed.strftime('%d %b %Y %H:%M UTC')}."
        return True, f"Attempt #{count + 1}"

    @classmethod
    def get_questions_for_subject(cls, subject: str, difficulty: str, count: int = 3, mode: str = 'TECHNICAL_THEORY'):
        pool = list(cls.QUESTION_BANK.get(subject, cls.QUESTION_BANK['PYTHON']))
        if mode == 'PRACTICAL_CODING':
            # Prioritize coding challenges first, then other items in subject
            coding_first = [q for q in pool if q.get('is_coding')]
            non_coding = [q for q in pool if not q.get('is_coding')]
            pool = coding_first + non_coding
        elif difficulty in ('BEGINNER', 'INTERMEDIATE', 'ADVANCED'):
            matching = [q for q in pool if q.get('difficulty') == difficulty]
            others = [q for q in pool if q.get('difficulty') != difficulty]
            pool = matching + others
        # Always guarantee at least `count` items (pad safely from Python pool if subject has fewer)
        if len(pool) < count:
            for extra in cls.QUESTION_BANK['PYTHON']:
                if extra not in pool:
                    pool.append(extra)
                if len(pool) >= count:
                    break
        return pool[:count]

    @classmethod
    def evaluate_answer(cls, question: InterviewQuestion, user_answer: str, submitted_code: str = '') -> dict:
        """
        Evaluates candidate answer + optional coding submission using administrator-configured rubric weights.
        """
        cfg = EvaluationConfig.get_active()
        exec_result = None
        if question.is_coding and (submitted_code or '').strip():
            exec_result = CodeExecutionService.run_tests(
                submitted_code,
                question.test_cases or [],
                language=question.coding_language or 'python',
            )

        base = cls._heuristic_eval(question, user_answer, submitted_code=submitted_code, exec_result=exec_result, cfg=cfg)

        from core.ai_client import get_gemini_client
        client = get_gemini_client()
        if client:
            try:
                prompt = (
                    f"Evaluate this technical interview response:\n"
                    f"Question ({question.session.subject} / {question.difficulty_level}): {question.question_text}\n"
                    f"Ideal Concept: {question.ideal_concept}\n"
                    f"Explanation Answer: {user_answer}\n"
                    f"Submitted Code: {submitted_code or 'None'}\n"
                    f"Automated Test Result: {exec_result or 'N/A'}\n\n"
                    f"Respond ONLY in valid JSON:\n"
                    f'{{"technical_score": 0-100, "problem_solving_score": 0-100, "coding_score": 0-100, '
                    f'"communication_score": 0-100, "explanation_score": 0-100, '
                    f'"conceptual_errors": "...", "explanation": "...", "ideal_answer": "...", "improvement_tips": "..."}}'
                )
                response = client.models.generate_content(
                    model=getattr(settings, 'AI_MODEL_NAME', 'gemini-2.5-flash'),
                    contents=prompt,
                )
                if response and response.text:
                    cleaned = response.text.strip().removeprefix('```json').removesuffix('```').strip()
                    ai_data = json.loads(cleaned)
                    for key in ('technical_score', 'problem_solving_score', 'coding_score', 'communication_score', 'explanation_score'):
                        if key in ai_data:
                            base[key] = max(0, min(100, int(ai_data[key])))
                    # Preserve factual test-case grounding if tests ran
                    if exec_result and exec_result.get('total', 0) > 0:
                        test_ratio = int((exec_result['passed'] / exec_result['total']) * 100)
                        base['coding_score'] = int((base['coding_score'] + test_ratio) / 2)
                    base['score'] = cls._compute_weighted_score(base, cfg)
                    for txt_key in ('conceptual_errors', 'explanation', 'ideal_answer', 'improvement_tips'):
                        if ai_data.get(txt_key):
                            base[txt_key] = ai_data[txt_key]
            except Exception:
                pass

        return base

    @classmethod
    def _compute_weighted_score(cls, metrics: dict, cfg: EvaluationConfig) -> int:
        total_weight = (
            cfg.technical_weight
            + cfg.problem_solving_weight
            + cfg.coding_weight
            + cfg.communication_weight
            + cfg.explanation_weight
        ) or 100
        weighted = (
            metrics['technical_score'] * cfg.technical_weight
            + metrics['problem_solving_score'] * cfg.problem_solving_weight
            + metrics['coding_score'] * cfg.coding_weight
            + metrics['communication_score'] * cfg.communication_weight
            + metrics['explanation_score'] * cfg.explanation_weight
        ) / total_weight
        return max(0, min(100, int(round(weighted))))

    @classmethod
    def _heuristic_eval(cls, question: InterviewQuestion, answer: str, submitted_code: str = '', exec_result: dict = None, cfg: EvaluationConfig = None) -> dict:
        if cfg is None:
            cfg = EvaluationConfig.get_active()
        answer_clean = (answer or '').strip()
        answer_words = answer_clean.lower().split()
        word_count = len(answer_words)

        ideal_tokens = set(question.ideal_concept.lower().split()) if question.ideal_concept else set()
        meaningful_ideal = {t.strip('.,():;') for t in ideal_tokens if len(t) > 3}
        ans_set = {w.strip('.,():;') for w in answer_words}
        overlap = len(ans_set.intersection(meaningful_ideal))

        if word_count < 8 and not (submitted_code or '').strip():
            technical = 25
            problem_solving = 25
            coding = 20
            communication = 30
            explanation = 25
            conceptual_errors = "Answer is too brief to demonstrate technical mastery."
            expl_text = "The response lacks technical depth, core terminology, and concrete architectural or code reasoning."
            tips = "Explain core mechanisms, time/space complexity, edge cases, and include working code or SQL."
        else:
            technical = min(96, 48 + min(24, word_count // 2) + (overlap * 5))
            problem_solving = min(95, 50 + min(22, word_count // 3) + (overlap * 4))
            communication = min(95, 55 + min(25, word_count // 2))
            explanation = min(95, 50 + min(25, word_count // 2) + (overlap * 3))

            if question.is_coding:
                if exec_result and exec_result.get('total', 0) > 0:
                    coding = int(round((exec_result['passed'] / exec_result['total']) * 100))
                    if word_count >= 10:
                        technical = max(technical, int(40 + coding * 0.5))
                        problem_solving = max(problem_solving, int(45 + coding * 0.5))
                elif (submitted_code or '').strip():
                    coding = 55
                else:
                    coding = 25
            else:
                coding = min(95, technical)

            conceptual_errors = (
                "No major conceptual errors detected; edge-case discussion can be sharpened further."
                if technical >= 70
                else "Core mechanisms or edge cases were only partially covered."
            )
            expl_text = (
                f"Analyzed {word_count} words with {overlap} core concept match(es)."
                + (f" Code tests passed: {exec_result['passed']}/{exec_result['total']}." if exec_result else "")
            )
            tips = "Structure your response clearly (concept -> implementation -> edge cases/complexity) and double-check all test cases."

        scores = {
            'technical_score': int(technical),
            'problem_solving_score': int(problem_solving),
            'coding_score': int(coding),
            'communication_score': int(communication),
            'explanation_score': int(explanation),
        }
        overall = cls._compute_weighted_score(scores, cfg)

        return {
            'score': overall,
            **scores,
            'tests_passed': exec_result.get('passed', 0) if exec_result else 0,
            'tests_total': exec_result.get('total', 0) if exec_result else 0,
            'code_execution_output': exec_result.get('output', '') if exec_result else '',
            'conceptual_errors': conceptual_errors,
            'explanation': expl_text,
            'ideal_answer': question.ideal_concept or "Comprehensive explanation with concrete code/architecture tradeoffs.",
            'improvement_tips': tips,
        }

    @classmethod
    def summarize_session(cls, session: InterviewSession) -> InterviewSession:
        answers = list(InterviewAnswer.objects.filter(question__session=session))
        if not answers:
            return session

        n = len(answers)
        avg_overall = sum(a.score for a in answers) / n
        avg_tech = sum(a.technical_score for a in answers) / n
        avg_ps = sum(a.problem_solving_score for a in answers) / n
        avg_coding = sum(a.coding_score for a in answers) / n
        avg_comm = sum(a.communication_score for a in answers) / n
        avg_expl = sum(a.explanation_score for a in answers) / n

        sub_map = {
            'Technical Knowledge': avg_tech,
            'Problem Solving': avg_ps,
            'Coding Ability': avg_coding,
            'Communication': avg_comm,
            'Concept Explanation': avg_expl,
        }
        strong = [k for k, v in sub_map.items() if v >= 70]
        weak = [k for k, v in sub_map.items() if v < 65]

        session.overall_score = Decimal(f"{avg_overall:.2f}")
        session.technical_score = Decimal(f"{avg_tech:.2f}")
        session.problem_solving_score = Decimal(f"{avg_ps:.2f}")
        session.coding_score = Decimal(f"{avg_coding:.2f}")
        session.communication_score = Decimal(f"{avg_comm:.2f}")
        session.explanation_score = Decimal(f"{avg_expl:.2f}")
        session.strengths = ", ".join(strong) if strong else "Consistent baseline participation across questions"
        session.weaknesses = ", ".join(weak) if weak else "No major weak areas detected; focus on advanced edge cases"
        session.improvement_plan = (
            f"Focus next practice on: {', '.join(weak)}. Review ideal concepts and run all coding test cases before final submission."
            if weak
            else "Ready for advanced timed mock rounds and system design scenarios."
        )
        session.status = InterviewSession.Status.COMPLETED
        cfg = EvaluationConfig.get_active()
        passed = Decimal(f"{avg_overall:.2f}") >= cfg.passing_score
        session.feedback_summary = (
            f"Session completed ({session.get_subject_display()} - {session.get_difficulty_display()}) with overall score {avg_overall:.1f}/100. "
            + ("Passed configurable interview threshold." if passed else f"Below configured pass score ({cfg.passing_score}%). Retake recommended.")
        )
        session.save()
        return session
