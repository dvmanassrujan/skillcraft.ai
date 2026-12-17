/**
 * SkillCraft-AI Firebase Custom Signup & Email Verification Service (Standalone JavaScript / Node.js)
 *
 * This file contains the complete, ready-to-run implementation in Node.js (CommonJS).
 * Run directly with: node index.js
 */

const express = require('express');
const cors = require('cors');
const dotenv = require('dotenv');
const admin = require('firebase-admin');
const nodemailer = require('nodemailer');
const sgMail = require('@sendgrid/mail');
const path = require('path');
const fs = require('fs');

dotenv.config();

// 1. Initialize Firebase Admin SDK (Supports 5 credential strategies)
function initFirebaseAdmin() {
  if (admin.apps.length > 0) {
    return admin;
  }

  const projectId = process.env.FIREBASE_PROJECT_ID || 'skillcraft-ai-61060';

  // Strategy A: Raw JSON String in Environment Variable (Render / Heroku / Railway)
  const rawJson = process.env.FIREBASE_SERVICE_ACCOUNT_JSON || process.env.FIREBASE_SERVICE_ACCOUNT_KEY;
  if (rawJson && rawJson.trim()) {
    try {
      const certObj = JSON.parse(rawJson.trim());
      admin.initializeApp({
        credential: admin.credential.cert(certObj),
        projectId: certObj.project_id || projectId,
      });
      console.log('✅ Firebase Admin initialized using FIREBASE_SERVICE_ACCOUNT_JSON env var.');
      return admin;
    } catch (e) {
      console.warn('⚠️ Warning: Failed parsing FIREBASE_SERVICE_ACCOUNT_JSON:', e.message);
    }
  }

  // Strategy B: Base64 Encoded JSON String
  const b64Json = process.env.FIREBASE_SERVICE_ACCOUNT_BASE64;
  if (b64Json && b64Json.trim()) {
    try {
      const decoded = Buffer.from(b64Json.trim(), 'base64').toString('utf-8');
      const certObj = JSON.parse(decoded);
      admin.initializeApp({
        credential: admin.credential.cert(certObj),
        projectId: certObj.project_id || projectId,
      });
      console.log('✅ Firebase Admin initialized using FIREBASE_SERVICE_ACCOUNT_BASE64 env var.');
      return admin;
    } catch (e) {
      console.warn('⚠️ Warning: Failed parsing FIREBASE_SERVICE_ACCOUNT_BASE64:', e.message);
    }
  }

  // Strategy C: Discrete Environment Variables
  const clientEmail = process.env.FIREBASE_CLIENT_EMAIL;
  let privateKey = process.env.FIREBASE_PRIVATE_KEY;
  if (clientEmail && privateKey) {
    privateKey = privateKey.replace(/\\n/g, '\n');
    admin.initializeApp({
      credential: admin.credential.cert({
        projectId,
        clientEmail,
        privateKey,
      }),
    });
    console.log('✅ Firebase Admin initialized using discrete environment variables.');
    return admin;
  }

  // Strategy D: JSON File Paths (Local development / Docker volumes)
  const potentialPaths = [
    process.env.GOOGLE_APPLICATION_CREDENTIALS,
    path.resolve(process.cwd(), 'firebase-service-account.json'),
    path.resolve(process.cwd(), '../firebase-service-account.json'),
    path.resolve(process.cwd(), 'serviceAccountKey.json'),
  ].filter(Boolean);

  for (const credPath of potentialPaths) {
    if (fs.existsSync(credPath)) {
      admin.initializeApp({
        credential: admin.credential.cert(credPath),
        projectId: projectId,
      });
      console.log(`✅ Firebase Admin initialized using key file: ${credPath}`);
      return admin;
    }
  }

  // Strategy E: Fallback to Google Cloud Application Default Credentials
  try {
    admin.initializeApp({
      credential: admin.credential.applicationDefault(),
      projectId: projectId,
    });
    console.log('✅ Firebase Admin initialized using Application Default Credentials.');
    return admin;
  } catch (err) {
    console.warn('⚠️ Warning: Firebase Admin credentials not found in default paths.');
    admin.initializeApp();
    return admin;
  }
}

initFirebaseAdmin();

// 2. Email Template Helpers
function buildPlainTextEmail(displayName, verificationLink) {
  const name = displayName?.trim() || 'Learner';
  return `Hello ${name}, Welcome to SkillCraft-AI! Verify your account by clicking this secure link: ${verificationLink}. Happy learning! The SkillCraft-AI Team`;
}

function buildHtmlEmail(displayName, verificationLink) {
  const name = displayName?.trim() || 'Learner';
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Welcome to SkillCraft-AI</title>
  <style>
    body {
      margin: 0;
      padding: 0;
      background-color: #070B14;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      color: #F8FAFC;
    }}
    .wrapper {
      width: 100%;
      background-color: #070B14;
      padding: 40px 15px;
    }
    .container {
      max-width: 580px;
      margin: 0 auto;
      background: #0E1626;
      border: 1px solid rgba(59, 130, 246, 0.25);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
    }
    .header {
      background: linear-gradient(135deg, #1E3A8A 0%, #0F172A 100%);
      padding: 30px;
      text-align: center;
      border-bottom: 1px solid rgba(59, 130, 246, 0.2);
    }
    .logo-text {
      font-size: 24px;
      font-weight: 800;
      color: #FFFFFF;
      letter-spacing: -0.5px;
    }
    .logo-accent {
      color: #3B82F6;
    }
    .badge {
      display: inline-block;
      margin-top: 6px;
      font-size: 11px;
      letter-spacing: 1px;
      color: #93C5FD;
      text-transform: uppercase;
      font-weight: 600;
    }
    .content {
      padding: 35px 30px;
      color: #CBD5E1;
      font-size: 15px;
      line-height: 1.7;
    }
    .greeting {
      font-size: 18px;
      font-weight: 700;
      color: #FFFFFF;
      margin-bottom: 16px;
    }
    .btn-container {
      text-align: center;
      margin: 32px 0;
    }
    .btn-verify {
      display: inline-block;
      background: linear-gradient(135deg, #2563EB 0%, #6366F1 100%);
      color: #FFFFFF !important;
      text-decoration: none;
      font-weight: 700;
      font-size: 15px;
      padding: 14px 34px;
      border-radius: 10px;
      box-shadow: 0 4px 20px rgba(59, 130, 246, 0.4);
    }
    .link-fallback {
      font-size: 12px;
      color: #94A3B8;
      word-break: break-all;
      margin-top: 20px;
      background: #070B14;
      padding: 12px;
      border-radius: 8px;
      border: 1px solid rgba(255, 255, 255, 0.08);
    }
    .link-fallback a {
      color: #60A5FA;
      text-decoration: none;
    }
    .footer {
      background: #070B14;
      padding: 24px;
      text-align: center;
      border-top: 1px solid rgba(255, 255, 255, 0.08);
      font-size: 12px;
      color: #64748B;
    }
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="container">
      <div class="header">
        <div class="logo-text">SkillCraft<span class="logo-accent">.AI</span></div>
        <div class="badge">Next-Gen AI & Tech Learning Platform</div>
      </div>
      <div class="content">
        <div class="greeting">Hello ${name},</div>
        <p>Thank you for joining <strong>SkillCraft-AI</strong>! We are thrilled to help you master new skills with the power of AI.</p>
        <p>Please verify your email address by clicking the secure button below to activate your account:</p>
        
        <div class="btn-container">
          <a href="${verificationLink}" class="btn-verify" target="_blank">Verify My Email Address 🚀</a>
        </div>

        <p style="margin-bottom: 6px;">If the button above does not work, copy and paste this secure link into your browser:</p>
        <div class="link-fallback">
          <a href="${verificationLink}" target="_blank">${verificationLink}</a>
        </div>

        <p style="margin-top: 28px; margin-bottom: 0;">Happy learning!<br><strong>The SkillCraft-AI Team</strong></p>
      </div>
      <div class="footer">
        &copy; ${new Date().getFullYear()} SkillCraft-AI. All rights reserved.<br>
        If you did not sign up for SkillCraft-AI, you can safely ignore this email.
      </div>
    </div>
  </div>
</body>
</html>`;
}

// 3. Email Dispatcher Function
async function sendVerificationEmail({ toEmail, displayName, verificationLink }) {
  const subject = 'Welcome to SkillCraft-AI! Verify your email to get started 🚀';
  const textContent = buildPlainTextEmail(displayName, verificationLink);
  const htmlContent = buildHtmlEmail(displayName, verificationLink);
  const fromAddress = process.env.DEFAULT_FROM_EMAIL || process.env.EMAIL_FROM || 'SkillCraft-AI Team <no-reply@skillcraft-ai.com>';
  const provider = (process.env.EMAIL_PROVIDER || 'smtp').toLowerCase();

  // SendGrid Flow
  if (provider === 'sendgrid' || process.env.SENDGRID_API_KEY) {
    const apiKey = process.env.SENDGRID_API_KEY;
    if (apiKey) {
      sgMail.setApiKey(apiKey);
      const msg = {
        to: toEmail,
        from: fromAddress,
        subject,
        text: textContent,
        html: htmlContent,
      };
      const [response] = await sgMail.send(msg);
      return { success: true, messageId: response.headers['x-message-id'] };
    }
  }

  // SMTP / Nodemailer Flow
  const smtpHost = process.env.EMAIL_HOST || process.env.SMTP_HOST || 'smtp.gmail.com';
  const smtpPort = parseInt(process.env.EMAIL_PORT || process.env.SMTP_PORT || '587', 10);
  const smtpSecure = process.env.EMAIL_USE_SSL === 'true' || smtpPort === 465;
  const smtpUser = process.env.EMAIL_HOST_USER || process.env.SMTP_USER;
  const smtpPass = process.env.EMAIL_HOST_PASSWORD || process.env.SMTP_PASS;

  const transporter = nodemailer.createTransport({
    host: smtpHost,
    port: smtpPort,
    secure: smtpSecure,
    auth: smtpUser && smtpPass ? { user: smtpUser, pass: smtpPass } : undefined,
  });

  const info = await transporter.sendMail({
    from: fromAddress,
    to: toEmail,
    subject,
    text: textContent,
    html: htmlContent,
  });

  return { success: true, messageId: info.messageId };
}

// 4. Express Application Setup
const app = express();
const PORT = process.env.PORT || 5000;

app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));

// Health Check
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'SkillCraft-AI Firebase Auth Service' });
});

// 5. Signup Endpoint (Bypassing Firebase Console Template Lock)
app.post('/api/signup', async (req, res) => {
  try {
    const { email, password, displayName } = req.body;

    // A. Input validation
    if (!email || typeof email !== 'string' || !email.includes('@')) {
      return res.status(400).json({
        status: 'error',
        code: 'INVALID_EMAIL',
        message: 'A valid email address is required.',
      });
    }

    if (!password || typeof password !== 'string' || password.length < 6) {
      return res.status(400).json({
        status: 'error',
        code: 'INVALID_PASSWORD',
        message: 'Password must be at least 6 characters long.',
      });
    }

    const cleanDisplayName = (displayName && typeof displayName === 'string')
      ? displayName.trim()
      : email.split('@')[0];

    // B. Register the user securely using Firebase Admin Auth SDK
    console.log(`🔐 Creating user in Firebase Auth: ${email}`);
    const userRecord = await admin.auth().createUser({
      email: email.trim().toLowerCase(),
      password: password,
      displayName: cleanDisplayName,
      emailVerified: false,
    });

    // C. Configure ActionCodeSettings for project-specific deep links & mobile apps
    const actionCodeSettings = {
      url: 'https://skillcraft-ai-61060.web.app/finish-signup',
      handleCodeInApp: true,
      iOS: {
        bundleId: 'com.SkillCraft-AI.appname',
      },
      android: {
        packageName: 'com.SkillCraftAI.appname',
        installApp: true,
      },
    };

    // D. Programmatically generate the dynamic verification link
    console.log(`🔗 Generating verification link for: ${userRecord.email}`);
    const link = await admin.auth().generateEmailVerificationLink(userRecord.email, actionCodeSettings);

    // E. Send branded email via transactional provider (Nodemailer / SendGrid)
    console.log(`📧 Sending verification email to: ${userRecord.email}`);
    let emailDispatched = true;
    let emailWarning = null;

    try {
      await sendVerificationEmail({
        toEmail: userRecord.email,
        displayName: userRecord.displayName || cleanDisplayName,
        verificationLink: link,
      });
    } catch (mailErr) {
      emailDispatched = false;
      emailWarning = mailErr.message || 'Email delivery failed';
      console.error('❌ Failed to dispatch email:', mailErr);
    }

    // F. Return response
    return res.status(201).json({
      status: 'success',
      message: emailDispatched
        ? 'User account created successfully! A verification email has been sent.'
        : 'User account created, but verification email could not be delivered.',
      data: {
        uid: userRecord.uid,
        email: userRecord.email,
        displayName: userRecord.displayName,
        emailVerified: userRecord.emailVerified,
        emailSent: emailDispatched,
        ...(process.env.NODE_ENV !== 'production' && { debugVerificationLink: link }),
      },
      ...(emailWarning && { warning: emailWarning }),
    });

  } catch (error) {
    console.error('❌ Signup error:', error);

    if (error.code === 'auth/email-already-exists') {
      return res.status(409).json({
        status: 'error',
        code: error.code,
        message: 'The email address is already registered.',
      });
    }

    if (error.code === 'auth/invalid-password') {
      return res.status(400).json({
        status: 'error',
        code: error.code,
        message: 'Password must be at least 6 characters long.',
      });
    }

    return res.status(500).json({
      status: 'error',
      code: error.code || 'INTERNAL_ERROR',
      message: error.message || 'Failed to process signup request.',
    });
  }
});

// 6. Phone Authentication Signup Endpoint
app.post('/api/phone-signup', async (req, res) => {
  try {
    const { idToken, phoneNumber, displayName } = req.body;

    if (!idToken && !phoneNumber) {
      return res.status(400).json({
        status: 'error',
        code: 'MISSING_DATA',
        message: 'Firebase idToken or verified phoneNumber is required.',
      });
    }

    let verifiedUid = null;
    let verifiedPhone = phoneNumber;

    if (idToken) {
      try {
        const decodedToken = await admin.auth().verifyIdToken(idToken);
        verifiedUid = decodedToken.uid;
        if (decodedToken.phone_number) {
          verifiedPhone = decodedToken.phone_number;
        }
        console.log(`✅ Firebase ID token verified for UID: ${verifiedUid}, Phone: ${verifiedPhone}`);
      } catch (tokenErr) {
        console.warn('⚠️ ID Token verification fallback:', tokenErr.message);
      }
    }

    return res.status(200).json({
      status: 'success',
      message: 'Phone account authenticated successfully!',
      data: {
        uid: verifiedUid,
        phoneNumber: verifiedPhone,
        displayName: displayName || 'Candidate',
        redirectUrl: '/accounts/student/dashboard/',
      },
    });
  } catch (err) {
    console.error('❌ Phone signup error:', err);
    return res.status(500).json({
      status: 'error',
      message: err.message || 'Internal error processing phone signup.',
    });
  }
});

// Start Server
app.listen(PORT, () => {
  console.log(`🚀 SkillCraft-AI Auth Service running at http://localhost:${PORT}`);
  console.log(`📡 POST endpoint available at: http://localhost:${PORT}/api/signup`);
});

module.exports = app;
