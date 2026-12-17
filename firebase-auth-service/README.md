# 🚀 SkillCraft-AI Firebase Custom Signup & Email Verification Service

A secure, production-ready backend microservice built with **Node.js, Express, and Firebase Admin SDK** that registers users and **completely bypasses the Firebase Console email template lock**.

---

## 💡 Why This Pattern Bypasses the Template Lock

In standard client-side Firebase Auth (`sendEmailVerification(user)`), Firebase dispatches an email using its fixed, generic email template hosted on Google's default email servers (`firebaseapp.com`). Customizing that template is strictly locked in the Firebase Console unless you configure custom domain records or pay for higher tiers.

**The Solution:**
1. Your backend registers the user using `admin.auth().createUser({ email, password, displayName })`.
2. Instead of letting Firebase send the generic email, your backend programmatically requests the raw dynamic verification URL using:
   ```javascript
   const link = await admin.auth().generateEmailVerificationLink(email, actionCodeSettings);
   ```
3. Your backend sends a **100% custom-branded SkillCraft-AI HTML email** with your own design, sender address, and copy using **Nodemailer (SMTP)** or **SendGrid**.

---

## 📂 Project Structure

```
firebase-auth-service/
├── .env.example              # Template environment variables
├── package.json              # NPM dependencies & scripts
├── tsconfig.json             # TypeScript compiler configuration
├── index.js                  # Standalone CommonJS execution (node index.js)
├── README.md                 # Complete setup guide
└── src/
    ├── firebase.ts           # Firebase Admin SDK initialization
    ├── emailService.ts       # Custom SkillCraft-AI email generator (Nodemailer / SendGrid)
    ├── routes/
    │   └── signup.ts         # POST /api/signup route handler
    └── server.ts             # Express server & CORS configuration
```

---

## ⚙️ Environment Variables Setup

Create a `.env` file inside `firebase-auth-service/` by copying `.env.example`:

```bash
cp .env.example .env
```

### 1. Firebase Admin Credentials

You can authenticate Firebase Admin in either of two ways:

#### Option A: Service Account JSON File (Recommended for Local Dev)
1. Go to the [Firebase Console](https://console.firebase.google.com/) -> Select **skillcraft-ai-61060**.
2. Click **Project Settings (⚙️)** -> **Service accounts** tab.
3. Click **Generate new private key**.
4. Rename the downloaded file to `serviceAccountKey.json` and place it inside `firebase-auth-service/`.
5. In `.env`:
   ```env
   GOOGLE_APPLICATION_CREDENTIALS=./serviceAccountKey.json
   ```

#### Option B: Environment Variables (Recommended for Render / Cloud Hosting)
In `.env`:
```env
FIREBASE_PROJECT_ID=skillcraft-ai-61060
FIREBASE_CLIENT_EMAIL=firebase-adminsdk-xxxxx@skillcraft-ai-61060.iam.gserviceaccount.com
FIREBASE_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\nMIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQC...\n-----END PRIVATE KEY-----\n"
```

---

### 2. Transactional Email Configuration

Choose your preferred email provider in `.env`:

#### Option A: Nodemailer (SMTP - Gmail, Zoho, or Custom SMTP)
```env
EMAIL_PROVIDER=smtp
EMAIL_FROM="SkillCraft-AI Team <no-reply@skillcraft-ai.com>"

SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURE=false
SMTP_USER=your-email@gmail.com
# For Gmail, create a 16-character App Password under Google Account -> Security -> 2-Step Verification -> App passwords
SMTP_PASS=your-gmail-app-password
```

#### Option B: SendGrid (@sendgrid/mail)
```env
EMAIL_PROVIDER=sendgrid
EMAIL_FROM="SkillCraft-AI Team <verified-sender@skillcraft-ai.com>"
SENDGRID_API_KEY=SG.your_actual_sendgrid_api_key_here
```

---

## 🔒 Firebase Console Domain Whitelisting

For the verification link (`https://skillcraft-ai-61060.web.app/finish-signup`) to function correctly:
1. Open [Firebase Console](https://console.firebase.google.com/) -> Select `skillcraft-ai-61060`.
2. Go to **Authentication** -> **Settings** tab -> **Authorized domains**.
3. Confirm that `skillcraft-ai-61060.web.app` and `localhost` are listed.

---

## 🚀 Running the Service

### 1. Install Dependencies
```bash
cd firebase-auth-service
npm install
```

### 2. Start in Development Mode (TypeScript with Live Reload)
```bash
npm run dev
```

### 3. Build & Run in Production Mode
```bash
npm run build
npm start
```

### 4. Or Run Directly with Pure JavaScript (Zero Build Step)
```bash
node index.js
```

The service will start on: **`http://localhost:5000`**

---

## 📡 API Endpoint Reference

### `POST /api/signup`

Creates a new user account in Firebase Authentication, generates a project-specific verification link with deep links for iOS and Android, and sends a branded email.

#### Request Headers:
```http
Content-Type: application/json
```

#### Request Body:
```json
{
  "email": "learner@example.com",
  "password": "SecurePassword123!",
  "displayName": "Alex Chen"
}
```

#### Success Response (`201 Created`):
```json
{
  "status": "success",
  "message": "User registered successfully! A verification email has been sent.",
  "data": {
    "uid": "ABcd1234EFgh5678IJkl90",
    "email": "learner@example.com",
    "displayName": "Alex Chen",
    "emailVerified": false,
    "emailSent": true
  }
}
```

#### Error Responses:
* **`400 Bad Request`**: Password less than 6 characters or invalid email format.
* **`409 Conflict`**: Email already registered (`auth/email-already-exists`).
* **`500 Internal Server Error`**: Unexpected Firebase or server error.

---

## 🧪 Testing with cURL

```bash
curl -X POST http://localhost:5000/api/signup \
  -H "Content-Type: application/json" \
  -d '{
    "email": "teststudent@skillcraft-ai.com",
    "password": "Password@12345",
    "displayName": "Test Student"
  }'
```

---

## ✉️ Outgoing Email Design (SkillCraft-AI Branded)

* **Subject:** `Welcome to SkillCraft-AI! Verify your email to get started 🚀`
* **Plain Text Body:**
  ```text
  Hello Alex Chen,

  Thank you for joining SkillCraft-AI! We are thrilled to help you master new skills with the power of AI.

  Please verify your email address by clicking this secure link: https://skillcraft-ai-61060.firebaseapp.com/__/auth/action?mode=verifyEmail&apiKey=...

  Happy learning!
  The SkillCraft-AI Team
  ```
* **HTML Version:** Includes dark navy glassmorphism header, electric blue verification button, mobile-optimized responsive layout, and fallback link text.
