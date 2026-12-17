/**
 * SkillCraft-AI Enterprise LMS - Web Phone Number Authentication Module
 * Strict TypeScript implementation for Candidate Phone Registration (OTP via SMS).
 *
 * Project ID: skillcraft-ai-61060
 * App Stack: TypeScript Web / React / Vanilla JS
 * Handles reCAPTCHA verification, E.164 normalization, local mocking, and signInWithCredential.
 */

import { initializeApp, getApps, getApp, FirebaseApp } from 'firebase/app';
import {
  getAuth,
  RecaptchaVerifier,
  signInWithPhoneNumber,
  PhoneAuthProvider,
  signInWithCredential,
  ConfirmationResult,
  UserCredential,
  User,
  Auth,
} from 'firebase/auth';

// ============================================================================
// TypeScript Interfaces & Types
// ============================================================================

export interface PhoneAuthSession {
  phoneNumber: string;
  confirmationResult: ConfirmationResult | null;
  verificationId?: string;
  isMockTesting: boolean;
}

export interface SendOtpResult {
  success: boolean;
  message: string;
  phoneNumber: string;
  errorCode?: string;
}

export interface VerifyOtpResult {
  success: boolean;
  user: User | null;
  idToken?: string;
  message: string;
  errorCode?: string;
}

// ============================================================================
// Firebase Auth Initialization & Local Mock Support
// ============================================================================

const firebaseConfig = {
  apiKey: process.env.FIREBASE_WEB_API_KEY || 'AIzaSyCnE6gW1AKtn7cRY6jOKZJTY9CmsWXR2r4',
  authDomain: 'skillcraft-ai-61060.firebaseapp.com',
  projectId: 'skillcraft-ai-61060',
  storageBucket: 'skillcraft-ai-61060.appspot.com',
};

export function getPhoneAuth(): Auth {
  const app: FirebaseApp = getApps().length > 0 ? getApp() : initializeApp(firebaseConfig);
  return getAuth(app);
}

// Default fictional numbers for testing on Firebase Spark plan without billing
export const MOCK_DEVELOPMENT_PHONE = '+16505553434';
export const MOCK_DEVELOPMENT_OTP = '123456';

/**
 * Enables local mocking in development environments.
 * When enabled, test phone numbers set in the Firebase Console bypass SMS gateways and carrier fees.
 */
export function configureLocalMocking(auth: Auth = getPhoneAuth(), enable: boolean = true): void {
  if (process.env.NODE_ENV !== 'production' || window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
    auth.settings.appVerificationDisabledForTesting = enable;
    console.log(`🛠 [PhoneAuth] appVerificationDisabledForTesting set to: ${enable}`);
  }
}

// ============================================================================
// E.164 Phone Formatting
// ============================================================================

/**
 * Validates and formats a phone number into strict E.164 international format (+1234567890).
 */
export function formatToE164(rawPhone: string, defaultCountryPrefix: string = '+1'): string | null {
  const clean = rawPhone.replace(/[\s\-\(\)\.]/g, '').trim();
  const formatted = clean.startsWith('+') ? clean : `${defaultCountryPrefix}${clean}`;

  // Strict E.164 regex: leading '+', country code, and up to 15 digits
  const e164Regex = /^\+[1-9]\d{1,14}$/;
  return e164Regex.test(formatted) ? formatted : null;
}

// ============================================================================
// reCAPTCHA App Verification
// ============================================================================

let globalRecaptchaVerifier: RecaptchaVerifier | null = null;

/**
 * Initializes the client reCAPTCHA verifier required by Firebase for Web Phone Auth.
 *
 * @param containerId DOM element ID (e.g. 'recaptcha-container')
 * @param invisible Whether to use invisible reCAPTCHA (default true)
 */
export function initRecaptchaVerifier(
  containerId: string = 'recaptcha-container',
  invisible: boolean = true,
  auth: Auth = getPhoneAuth()
): RecaptchaVerifier {
  if (globalRecaptchaVerifier) {
    return globalRecaptchaVerifier;
  }

  globalRecaptchaVerifier = new RecaptchaVerifier(auth, containerId, {
    size: invisible ? 'invisible' : 'normal',
    callback: () => {
      console.log('✅ reCAPTCHA verification passed.');
    },
    'expired-callback': () => {
      console.warn('⚠️ reCAPTCHA expired. Resetting verifier.');
      if (globalRecaptchaVerifier) {
        globalRecaptchaVerifier.clear();
        globalRecaptchaVerifier = null;
      }
    },
  });

  return globalRecaptchaVerifier;
}

// ============================================================================
// Active Session State
// ============================================================================

let currentSession: PhoneAuthSession | null = null;

export function getActiveSession(): PhoneAuthSession | null {
  return currentSession;
}

// ============================================================================
// Step 1: Send OTP via SMS
// ============================================================================

/**
 * Normalizes phone number, verifies app via reCAPTCHA, and triggers signInWithPhoneNumber.
 */
export async function sendPhoneOtp(
  rawPhone: string,
  containerId: string = 'recaptcha-container',
  auth: Auth = getPhoneAuth()
): Promise<SendOtpResult> {
  const e164Phone = formatToE164(rawPhone);

  if (!e164Phone) {
    return {
      success: false,
      phoneNumber: rawPhone,
      message: 'Invalid phone number format. Please provide full international format (e.g., +16505553434 or +919876543210).',
      errorCode: 'auth/invalid-phone-number',
    };
  }

  // Check if testing with fictional number on local dev
  const isMock = e164Phone === MOCK_DEVELOPMENT_PHONE;
  if (isMock) {
    configureLocalMocking(auth, true);
  }

  try {
    const verifier = initRecaptchaVerifier(containerId, true, auth);
    console.log(`📱 Triggering Firebase signInWithPhoneNumber for: ${e164Phone}`);

    const confirmationResult: ConfirmationResult = await signInWithPhoneNumber(auth, e164Phone, verifier);

    currentSession = {
      phoneNumber: e164Phone,
      confirmationResult: confirmationResult,
      verificationId: confirmationResult.verificationId,
      isMockTesting: isMock,
    };

    return {
      success: true,
      phoneNumber: e164Phone,
      message: `Verification code sent via SMS to ${e164Phone}.`,
    };
  } catch (error: any) {
    console.error('❌ signInWithPhoneNumber failed:', error);

    // Reset reCAPTCHA on error
    if (globalRecaptchaVerifier) {
      try {
        globalRecaptchaVerifier.clear();
      } catch (_) {}
      globalRecaptchaVerifier = null;
    }

    const code = error?.code || 'auth/unknown-error';
    let friendlyMessage = 'Failed to send SMS verification code.';

    switch (code) {
      case 'auth/quota-exceeded':
        friendlyMessage = 'Daily SMS quota exceeded. Project is on Spark tier. Use test numbers (+1 650-555-3434) or upgrade to Blaze plan.';
        break;
      case 'auth/invalid-phone-number':
        friendlyMessage = 'Invalid phone number format.';
        break;
      case 'auth/too-many-requests':
        friendlyMessage = 'Too many attempts from this IP/device. Please wait a few minutes before retrying.';
        break;
      case 'auth/captcha-check-failed':
        friendlyMessage = 'reCAPTCHA check failed. Please refresh the page and try again.';
        break;
      default:
        friendlyMessage = error?.message || friendlyMessage;
    }

    return {
      success: false,
      phoneNumber: e164Phone,
      message: friendlyMessage,
      errorCode: code,
    };
  }
}

// ============================================================================
// Step 2 & 3: Submit 6-Digit Code & Sign In with Credential
// ============================================================================

/**
 * Validates the 6-digit code, constructs the credential, and executes signInWithCredential.
 */
export async function submitPhoneOtp(
  verificationCode: string,
  auth: Auth = getPhoneAuth(),
  session: PhoneAuthSession | null = currentSession
): Promise<VerifyOtpResult> {
  const code = (verificationCode || '').trim();

  if (!session || (!session.confirmationResult && !session.verificationId)) {
    return {
      success: false,
      user: null,
      message: 'No active verification session found. Please request a verification SMS first.',
      errorCode: 'auth/session-expired',
    };
  }

  if (code.length !== 6 || !/^\d{6}$/.test(code)) {
    return {
      success: false,
      user: null,
      message: 'Please enter a valid 6-digit verification code.',
      errorCode: 'auth/invalid-verification-code',
    };
  }

  try {
    let userCredential: UserCredential;

    if (session.confirmationResult) {
      // Approach A: confirmationResult.confirm()
      console.log('🔐 Confirming OTP via confirmationResult...');
      userCredential = await session.confirmationResult.confirm(code);
    } else {
      // Approach B: PhoneAuthProvider.credential + signInWithCredential
      console.log('🔐 Constructing PhoneAuthCredential via PhoneAuthProvider...');
      const credential = PhoneAuthProvider.credential(session.verificationId!, code);
      userCredential = await signInWithCredential(auth, credential);
    }

    const user = userCredential.user;
    const idToken = await user.getIdToken();

    console.log(`🎉 Phone Authentication successful! UID: ${user.uid}, Phone: ${user.phoneNumber}`);

    // Optional: Synchronize user with SkillCraft-AI backend collection
    try {
      await syncWithBackend({
        idToken,
        phoneNumber: user.phoneNumber || session.phoneNumber,
      });
    } catch (syncErr) {
      console.warn('Backend profile sync non-blocking warning:', syncErr);
    }

    return {
      success: true,
      user,
      idToken,
      message: 'Phone verification successful! You are now logged in.',
    };
  } catch (error: any) {
    console.error('❌ OTP verification failed:', error);
    const code = error?.code || 'auth/unknown-error';
    let friendlyMessage = 'Failed to verify code.';

    switch (code) {
      case 'auth/invalid-verification-code':
        friendlyMessage = 'The verification code entered is incorrect. Please check and try again.';
        break;
      case 'auth/code-expired':
        friendlyMessage = 'The verification code has expired. Please request a new code.';
        break;
      default:
        friendlyMessage = error?.message || friendlyMessage;
    }

    return {
      success: false,
      user: null,
      message: friendlyMessage,
      errorCode: code,
    };
  }
}

/**
 * Syncs the verified phone account with SkillCraft-AI backend collection (/api/phone-signup/).
 */
async function syncWithBackend(payload: { idToken: string; phoneNumber: string }): Promise<void> {
  const response = await fetch('/api/phone-signup/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    console.warn(`Backend sync responded with HTTP ${response.status}`);
  }
}
