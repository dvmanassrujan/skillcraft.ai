<<<<<<< HEAD
# SkillCraft AI — Enterprise EdTech Learning Management System (LMS)

A production-ready, full-stack EdTech Learning Management System (LMS) built with **Django**, **PostgreSQL**, **Cloudflare R2**, **Razorpay**, and **Google Gemini AI**. Designed for technical training businesses to deliver high-definition video masterclasses, live mentorship, AI student assistance, and automated credential issuance.

---

## 🌟 Key Capabilities & Features

### 1. Training Programs & Course Catalog
- **13 Complete Curricula in 3 Primary Tracks**:
  - **Programming & Database**: Python Programming, MySQL.
  - **AI & Machine Learning**: Artificial Intelligence (AI), Machine Learning (ML), Deep Learning (DL), Prompt Engineering, Generative AI (GenAI), Large Language Models (LLMs), Agentic AI.
  - **Career Development**: Resume Building, Soft Skills & Communication, Career Preparation, Interview Preparation.
- **Structured Syllabuses**: Multi-module hierarchy, individual published lectures, duration tracking, learning objectives, prerequisites, and student ratings.

### 2. Pricing Architecture & Combo Package
- **Individual Courses**: ₹5,000 per program.
- **Complete Combo Package**: ₹20,000 for all 13 courses (total value ₹65,000 — **69% savings of ₹45,000**).
- **Backend-Validated Pricing**: All checkout charges and enrollment permissions are enforced strictly server-side.
- **Complimentary Enrollments**: Admin-authorized free access for scholarship or offline students.

### 3. Role-Based Authentication & Portals
- **Student Portal**:
  - Course enrollment, progress tracking, resume-from-last-watched video player.
  - Live classes schedule, downloadable materials, lab assignments, and MCQs.
  - Cryptographically verifiable completion certificates (PDF).
  - 24/7 AI Academic Mentor & AI Mock Interviewer.
- **Trainer Faculty Portal**:
  - Dedicated dashboard with curriculum overview and student progress telemetry.
  - Direct Cloudflare R2 / S3 multipart video uploads with progress indicators.
  - Lesson draft/publish controls and live session scheduling.
  - Assignment evaluation and feedback.
- **Master Administrator Control Center**:
  - Transaction monitoring, revenue metrics, user management, and combo package configuration.

### 4. Cloud Video Upload & Streaming Architecture
- **Cloudflare R2 / S3 Presigned Uploads**: Browser streams video directly to cloud storage; large video files never block or route through the Django application server.
- **Resumable Multipart Uploads**: Supports multi-gigabyte lecture video files.
- **Short-Lived Signed Playback URLs**: Server verifies active enrollment before generating time-limited streaming URLs.
- **Dynamic Playback Telemetry**: Player saves seconds watched and automatically marks lessons/modules complete at 90% watch threshold.

### 5. AI Student Chatbot (RAG Architecture)
- Grounded on the official curriculum catalog, course syllabuses, pricing policies, and the authenticated student's enrolled courses and progress percentage.
- Powered by **Google Gemini API** (`gemini-2.5-flash`) with dynamic heuristic retrieval fallback.

### 6. AI Technical Interview Preparation
- Realistic technical interview simulator covering Python, MySQL, AI/ML, Prompt Engineering, GenAI, and Agentic AI across Beginner, Intermediate, and Advanced modes.
- One-question-at-a-time evaluation providing scores (0–100), conceptual errors, detailed explanations, and senior-engineer model answers.

### 7. Automated Certificate Issuance & Verification
- Automatic trigger upon 100% course completion.
- Professional landscape vector PDF generation via **ReportLab**.
- Public verification endpoint at `/certificates/verify/<certificate_code>/`.

### 8. Razorpay Payment Gateway Integration
- Backend order creation in INR paise.
- Cryptographic SHA256 HMAC signature verification (`razorpay_order_id`, `razorpay_payment_id`, `razorpay_signature`).
- Idempotent enrollment activation preventing duplicate charges.

### 9. Advanced 3D Dark Navy UI
- **Three.js** interactive 3D hero scene with geometric polyhedra and ambient particle starfield.
- Glassmorphism design system (`backdrop-blur`, subtle translucent borders, electric blue and purple gradient glows).

---

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| **Backend Framework** | Python 3.14+, Django 6.1+, Django REST Framework |
| **Database** | PostgreSQL (Production on Render) / SQLite (Local Dev fallback) |
| **Object Storage** | Cloudflare R2 (S3-compatible via Boto3) |
| **Payments** | Razorpay Python SDK |
| **AI / LLM** | Google Gemini API (`google-genai` SDK) |
| **PDF Generation** | ReportLab 5.1+ |
| **Frontend** | Django Templates, Bootstrap 5.3, Three.js, GSAP |
| **Static & WSGI** | WhiteNoise, Gunicorn |
| **Deployment** | Render Web Service & Render PostgreSQL |

---

## 🚀 Local Development Setup

### 1. Clone & Set Up Environment
```bash
# Clone the repository
git clone <your-repo-url>
cd "AI-Powered Online Learning Management Platform – Django"

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Fill in your credentials or leave defaults for local sandbox testing.

### 3. Run Migrations & Seed Initial Curricula
```bash
python manage.py migrate
python manage.py seed_lms_data
```

### 4. Run Development Server
```bash
python manage.py runserver
```
Visit `http://127.0.0.1:8000/` in your browser.

---

## 🔑 Default Seeded Accounts

The `seed_lms_data` management command creates 3 testing accounts:

| Role | Email | Password |
|---|---|---|
| **Administrator** | `admin@skillcraft.com` | `Admin@12345` |
| **Faculty Trainer** | `vishnunandan@skillcraft.com` (Chilukur Vishnu Nandan) | `VishnuNandan@12345` |
| **Student** | `student@skillcraft.com` | `Student@12345` |

---

## 🧪 Running Automated Test Suite

Run the automated test suite covering authentication, course management, Razorpay payment verification, Cloudflare R2 video workflows, chatbot RAG isolation, and certificate generation:
```bash
python manage.py test accounts courses payments videos chatbot interviews certificates
```

---

## ☁️ Render Production Deployment

### 1. Render Blueprint Deployment
This repository includes a `render.yaml` specification that automates provisioning:
1. Log in to [Render](https://dashboard.render.com/).
2. Click **New +** > **Blueprint**.
3. Connect your GitHub repository.
4. Render will automatically detect `render.yaml` and provision:
   - **Render Web Service** (`skillcraft-ai-lms`).
   - **Render Managed PostgreSQL Database** (`skillcraft-postgres`).

### 2. Configure Cloud Credentials in Render Dashboard
Under **Environment Variables** of your web service, configure:
- `CLOUDFLARE_R2_ACCOUNT_ID`
- `CLOUDFLARE_R2_ACCESS_KEY_ID`
- `CLOUDFLARE_R2_SECRET_ACCESS_KEY`
- `CLOUDFLARE_R2_BUCKET_NAME`
- `CLOUDFLARE_R2_ENDPOINT_URL`
- `RAZORPAY_KEY_ID`
- `RAZORPAY_KEY_SECRET`
- `RAZORPAY_WEBHOOK_SECRET`
- `GEMINI_API_KEY`

### 3. Production Build & Static Assets
Render will automatically run `./build.sh` on deployment:
- Installs `requirements.txt`.
- Collects static files via WhiteNoise with compression.
- Applies database migrations to Render PostgreSQL.
- Seeds all 13 courses and knowledge base documents.
- Launches Gunicorn workers.

# SkillCraftAIHUB
# SkillCraftAIHUB
=======
# skillcraft.ai
>>>>>>> 126dc6958dca0823e8041afb4a61123b16980357
