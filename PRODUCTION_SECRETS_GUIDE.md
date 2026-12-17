# 🔐 SkillCraft-AI Production Secrets & Deployment Guide

This guide provides step-by-step instructions for inputting environment variables and credentials into your production host dashboard (Render, Firebase Hosting, Railway, Heroku, Docker) without hardcoding secrets or committing them to Git.

---

## 1. Firebase Service Account Credentials

Never commit `firebase-service-account.json` to version control (it is strictly ignored in `.gitignore`).

Your backend automatically supports **5 production credential loading strategies** in order of priority:

| Strategy | Environment Variable | Recommended For |
|---|---|---|
| **1. Direct JSON String** | `FIREBASE_SERVICE_ACCOUNT_JSON` | **Render**, **Railway**, **Heroku**, **Vercel** |
| **2. Base64 String** | `FIREBASE_SERVICE_ACCOUNT_BASE64` | Environments that strip newlines or multiline strings |
| **3. Discrete Variables** | `FIREBASE_CLIENT_EMAIL`<br>`FIREBASE_PRIVATE_KEY`<br>`FIREBASE_PROJECT_ID` | Standard 12-factor cloud platforms |
| **4. File Path** | `GOOGLE_APPLICATION_CREDENTIALS` | Local development or mounted Docker volumes |
| **5. Application Default** | Default GCP credentials | Google Cloud Run, Google App Engine |

---

## 2. Setting Up Secrets in Render Dashboard

1. Log in to your [Render Dashboard](https://dashboard.render.com/).
2. Select your Web Service: **`skillcraft-ai-lms`**.
3. In the left navigation sidebar, click **Environment**.
4. Click **Add Environment Variable** (or **Add Secret File**):

### Required Environment Variables on Render:

```env
# 1. Firebase Project Identification
FIREBASE_PROJECT_ID=skillcraft-ai-61060
FIREBASE_WEB_API_KEY=AIzaSyCnE6gW1AKtn7cRY6jOKZJTY9CmsWXR2r4

# 2. Firebase Service Account JSON (Copy & paste the raw JSON text from firebase-service-account.json)
FIREBASE_SERVICE_ACCOUNT_JSON={"type":"service_account","project_id":"skillcraft-ai-61060","private_key_id":"...","private_key":"-----BEGIN PRIVATE KEY-----\n...","client_email":"firebase-adminsdk-fbsvc@skillcraft-ai-61060.iam.gserviceaccount.com",...}

# 3. Transactional Email Provider (SendGrid Example)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.sendgrid.net
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=apikey
EMAIL_HOST_PASSWORD=SG.your_sendgrid_api_key_here
DEFAULT_FROM_EMAIL=SkillCraft.AI <SkillCraftAIHub@gmail.com>

# 4. Core Django Production Settings
DEBUG=False
SECRET_KEY=generate_or_paste_a_secure_50_character_random_string
ALLOWED_HOSTS=.onrender.com,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://*.onrender.com
```

5. Click **Save Changes**. Render will automatically trigger a zero-downtime deployment.

---

## 3. Deploying Frontend to Firebase Hosting

Your web frontend SPA and `/finish-signup` route are pre-configured in `firebase.json` and `.firebaserc`.

### Step 1: Install Firebase CLI (if not already installed)
```bash
npm install -g firebase-tools
```

### Step 2: Authenticate with Firebase
```bash
firebase login
```

### Step 3: Deploy Hosting
```bash
firebase deploy --only hosting
```
Or simply run our unified script:
```bash
./deploy.sh --hosting-only
```

Once deployed, your frontend and email verification deep link:
`https://skillcraft-ai-61060.web.app/finish-signup`
will instantly handle incoming query parameters (`oobCode` and `apiKey`), call `applyActionCode(auth, oobCode)`, and provide your students with the celebration screen.

---

## 4. Alternative Hosts

### Railway / Heroku
Run via CLI:
```bash
railway variables set FIREBASE_SERVICE_ACCOUNT_JSON="$(cat firebase-service-account.json)"
# or Heroku:
heroku config:set FIREBASE_SERVICE_ACCOUNT_JSON="$(cat firebase-service-account.json)"
```

### Docker
Mount your secret file or pass via `.env.production`:
```bash
docker run -e FIREBASE_SERVICE_ACCOUNT_JSON="$(cat firebase-service-account.json)" -p 8000:8000 skillcraft-ai
```

---

## 5. Security Checklist Before Launch

- [x] `firebase-service-account.json` is listed in `.gitignore` (untracked).
- [x] `DEBUG=False` in production.
- [x] `SECRET_KEY` is randomized.
- [x] `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` include your live production domains.
- [x] Outgoing verification links point to `https://skillcraft-ai-61060.web.app/finish-signup`.
