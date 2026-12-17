/**
 * SkillCraft-AI Enterprise LMS - Custom 6-Digit Email OTP Cloud Function / Backend Service
 * Strict TypeScript implementation using Firebase Admin SDK and Nodemailer.
 *
 * Firebase Project ID: skillcraft-ai-61060
 * Generates, stores, and dispatches custom 6-digit OTP codes via SMTP,
 * and programmatically updates user.emailVerified = true upon successful entry.
 */

import * as admin from 'firebase-admin';
import nodemailer, { Transporter } from 'nodemailer';
import * as crypto from 'crypto';

// ============================================================================
// TypeScript Interfaces & Types
// ============================================================================

export interface OtpRecord {
  email: string;
  otpCode: string;
  uid: string;
  createdAt: number;
  expiresAt: number;
  isUsed: boolean;
  attempts: number;
}

export interface SendOtpResult {
  success: boolean;
  message: string;
  expiresInMinutes: number;
  email: string;
  debugOtp?: string; // Only populated in non-production environments
}

export interface VerifyOtpResult {
  success: boolean;
  message: string;
  userVerified: boolean;
  uid?: string;
}

export interface SmtpConfig {
  host: string;
  port: number;
  secure: boolean;
  user: string;
  pass: string;
  from: string;
}

// ============================================================================
// SMTP Configuration & Transporter Factory
// Credentials are strictly loaded from environment variables and never exposed to the client.
// ============================================================================

export function getSmtpConfig(): SmtpConfig {
  return {
    host: process.env.SMTP_HOST || 'smtp.gmail.com',
    port: parseInt(process.env.SMTP_PORT || '587', 10),
    secure: process.env.SMTP_SECURE === 'true' || process.env.SMTP_PORT === '465',
    user: process.env.SMTP_USER || process.env.EMAIL_HOST_USER || '',
    pass: process.env.SMTP_PASSWORD || process.env.EMAIL_HOST_PASSWORD || '',
    from: process.env.SMTP_FROM || 'SkillCraft-AI Support <support@skillcraft-ai.com>',
  };
}

export function createSmtpTransporter(customConfig?: Partial<SmtpConfig>): Transporter {
  const config = { ...getSmtpConfig(), ...customConfig };

  return nodemailer.createTransport({
    host: config.host,
    port: config.port,
    secure: config.secure,
    auth: {
      user: config.user,
      pass: config.pass,
    },
    tls: {
      rejectUnauthorized: process.env.NODE_ENV === 'production',
    },
  });
}

// ============================================================================
// Branded HTML Email Template Builder
// ============================================================================

export function renderOtpEmailHtml(displayName: string, otpCode: string): string {
  const safeName = displayName?.trim() || 'Learner';

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Your SkillCraft.AI Verification Code</title>
</head>
<body style="margin: 0; padding: 0; background-color: #070B14; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #E2E8F0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color: #070B14; padding: 40px 15px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width: 540px; background-color: #0E1626; border-radius: 16px; border: 1px solid rgba(59, 130, 246, 0.25); box-shadow: 0 20px 40px rgba(0,0,0,0.5); overflow: hidden;">
          
          <!-- Header -->
          <tr>
            <td style="padding: 32px 32px 20px 32px; text-align: center; border-bottom: 1px solid rgba(59, 130, 246, 0.15);">
              <div style="display: inline-block; padding: 8px 16px; background: rgba(59, 130, 246, 0.15); border-radius: 10px; border: 1px solid rgba(59, 130, 246, 0.3); margin-bottom: 12px;">
                <span style="font-size: 20px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.5px;">SkillCraft<span style="color: #3B82F6;">.AI</span></span>
              </div>
              <p style="margin: 0; font-size: 11px; text-transform: uppercase; letter-spacing: 0.15em; color: #60A5FA; font-weight: 700;">Enterprise LMS & Talent Acceleration</p>
            </td>
          </tr>

          <!-- Main Content -->
          <tr>
            <td style="padding: 32px;">
              <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Verify Your Student Account</h1>
              <p style="margin: 0 0 24px 0; font-size: 14px; line-height: 1.6; color: #94A3B8; text-align: center;">
                Hello <strong style="color: #F8FAFC;">${safeName}</strong>, thank you for joining SkillCraft.AI. Please use the 6-digit verification code below to verify your email address.
              </p>

              <!-- OTP Code Box -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin: 24px 0;">
                <tr>
                  <td align="center">
                    <div style="background: #070B14; border: 2px solid #3B82F6; border-radius: 12px; padding: 18px 24px; display: inline-block; text-align: center;">
                      <div style="font-size: 36px; font-weight: 800; letter-spacing: 0.35em; color: #60A5FA; font-family: 'Courier New', Courier, monospace; margin-left: 0.35em;">
                        ${otpCode}
                      </div>
                    </div>
                  </td>
                </tr>
              </table>

              <p style="margin: 16px 0 0 0; font-size: 13px; color: #94A3B8; text-align: center;">
                ⏱ This code is valid for <strong>10 minutes</strong>. For your security, never share this code with anyone.
              </p>

              <div style="margin-top: 32px; padding-top: 24px; border-top: 1px solid rgba(255,255,255,0.08); font-size: 12px; color: #64748B; text-align: center; line-height: 1.5;">
                If you did not request this verification code, you can safely disregard this email.
              </div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding: 20px 32px; background-color: #070B14; text-align: center; font-size: 11px; color: #475569; border-top: 1px solid rgba(255,255,255,0.05);">
              &copy; 2026 SkillCraft.AI Enterprise LMS (Project: skillcraft-ai-61060). All rights reserved.
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>`;
}

// ============================================================================
// Core OTP Service Functions
// ============================================================================

/**
 * Generates a cryptographically secure 6-digit OTP, stores it in Firestore,
 * and dispatches a branded email via custom SMTP.
 *
 * @param email The recipient student email address
 * @param displayName The student's display name
 * @param db Optional Firestore instance (for testing or dependency injection)
 * @param transporter Optional Nodemailer transporter
 */
export async function sendCustomEmailOtp(
  email: string,
  displayName?: string,
  db: FirebaseFirestore.Firestore = admin.firestore(),
  transporter: Transporter = createSmtpTransporter()
): Promise<SendOtpResult> {
  const cleanEmail = email.trim().toLowerCase();

  // 1. Validate user existence in Firebase Authentication
  let uid = '';
  try {
    const userRecord = await admin.auth().getUserByEmail(cleanEmail);
    uid = userRecord.uid;
  } catch (err: any) {
    if (err?.code === 'auth/user-not-found') {
      throw new Error(`No Firebase account exists for ${cleanEmail}. Please register first.`);
    }
    throw err;
  }

  // 2. Rate-limiting check: enforce 30s cooldown
  const docRef = db.collection('email_otp_verifications').doc(cleanEmail);
  const existingDoc = await docRef.get();

  if (existingDoc.exists) {
    const existingData = existingDoc.data() as OtpRecord;
    const now = Date.now();
    if (existingData && (now - existingData.createdAt) < 30 * 1000) {
      const waitSeconds = Math.ceil((30 * 1000 - (now - existingData.createdAt)) / 1000);
      throw new Error(`Please wait ${waitSeconds} seconds before requesting a new verification code.`);
    }
  }

  // 3. Cryptographically Secure 6-Digit OTP Generation
  const secureRandomNumber = crypto.randomInt(100000, 1000000);
  const otpCode = secureRandomNumber.toString();
  const now = Date.now();
  const expiresAt = now + 10 * 60 * 1000; // 10 minutes

  const otpData: OtpRecord = {
    email: cleanEmail,
    otpCode: otpCode,
    uid: uid,
    createdAt: now,
    expiresAt: expiresAt,
    isUsed: false,
    attempts: 0,
  };

  // 4. Store OTP in Firestore
  await docRef.set(otpData);

  // 5. Dispatch email via Custom SMTP Transporter
  const smtpConfig = getSmtpConfig();
  const htmlContent = renderOtpEmailHtml(displayName || cleanEmail.split('@')[0], otpCode);
  const textContent = `Your SkillCraft.AI verification code is: ${otpCode}. Valid for 10 minutes.`;

  await transporter.sendMail({
    from: smtpConfig.from,
    to: cleanEmail,
    subject: `Your SkillCraft.AI Verification Code: ${otpCode}`,
    text: textContent,
    html: htmlContent,
  });

  return {
    success: true,
    message: `Verification code sent to ${cleanEmail}.`,
    expiresInMinutes: 10,
    email: cleanEmail,
    debugOtp: process.env.NODE_ENV !== 'production' ? otpCode : undefined,
  };
}

/**
 * Validates the entered 6-digit OTP code against Firestore.
 * If valid, marks the OTP as used and activates the student's account
 * by setting user.emailVerified = true via Firebase Admin SDK.
 *
 * @param email The student's email address
 * @param enteredCode The 6-digit OTP entered by the student
 * @param db Optional Firestore instance
 */
export async function verifyCustomEmailOtp(
  email: string,
  enteredCode: string,
  db: FirebaseFirestore.Firestore = admin.firestore()
): Promise<VerifyOtpResult> {
  const cleanEmail = email.trim().toLowerCase();
  const cleanCode = (enteredCode || '').trim();

  const docRef = db.collection('email_otp_verifications').doc(cleanEmail);
  const docSnapshot = await docRef.get();

  if (!docSnapshot.exists) {
    return {
      success: false,
      message: 'No active verification code found for this email. Please request a new code.',
      userVerified: false,
    };
  }

  const otpData = docSnapshot.data() as OtpRecord;

  // 1. Check if already used
  if (otpData.isUsed) {
    return {
      success: false,
      message: 'This verification code has already been used. Please request a new code.',
      userVerified: false,
    };
  }

  // 2. Check expiration
  if (Date.now() > otpData.expiresAt) {
    return {
      success: false,
      message: 'This verification code has expired. Please request a fresh code.',
      userVerified: false,
    };
  }

  // 3. Check brute-force attempts
  if (otpData.attempts >= 5) {
    return {
      success: false,
      message: 'Maximum attempts exceeded for security. Please request a new verification code.',
      userVerified: false,
    };
  }

  // 4. Validate Code
  if (otpData.otpCode !== cleanCode) {
    const newAttempts = (otpData.attempts || 0) + 1;
    await docRef.update({ attempts: newAttempts });
    const remaining = Math.max(0, 5 - newAttempts);
    return {
      success: false,
      message: `Invalid verification code. ${remaining} attempt(s) remaining.`,
      userVerified: false,
    };
  }

  // 5. Code is valid! Mark as used
  await docRef.update({ isUsed: true });

  // 6. Programmatically activate student in Firebase Authentication
  await admin.auth().updateUser(otpData.uid, {
    emailVerified: true,
  });

  // 7. Optional: Set custom user claims for role-based security
  await admin.auth().setCustomUserClaims(otpData.uid, {
    studentVerified: true,
    role: 'student',
  });

  return {
    success: true,
    message: 'Email verified successfully! Your student account is now active.',
    userVerified: true,
    uid: otpData.uid,
  };
}
