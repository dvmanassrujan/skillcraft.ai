/**
 * SkillCraft-AI Enterprise LMS - Client-Side Firebase Authentication Module
 * Strict TypeScript implementation for Student Registration & Email Verification.
 *
 * Firebase Project ID: skillcraft-ai-61060
 * Authorized Redirect Domain: https://skillcraft-ai-61060.web.app
 */

import {
  initializeApp,
  getApps,
  getApp,
  FirebaseApp,
} from 'firebase/app';
import {
  getAuth,
  createUserWithEmailAndPassword,
  updateProfile,
  sendEmailVerification,
  ActionCodeSettings,
  User,
  Auth,
  UserCredential,
} from 'firebase/auth';

// ============================================================================
// TypeScript Interfaces & Types
// ============================================================================

export interface StudentRegistrationInput {
  email: string;
  password: string;
  displayName: string;
  targetJobRole?: string;
  phoneNumber?: string;
}

export interface StudentAuthResult {
  success: boolean;
  user: {
    uid: string;
    email: string | null;
    displayName: string | null;
    emailVerified: boolean;
  } | null;
  message: string;
  errorCode?: string;
}

export interface RouteGuardStatus {
  isAllowed: boolean;
  reason?: 'UNAUTHENTICATED' | 'EMAIL_NOT_VERIFIED';
  redirectUrl?: string;
}

export interface FirebaseClientConfig {
  apiKey: string;
  authDomain: string;
  projectId: string;
  storageBucket?: string;
  messagingSenderId?: string;
  appId?: string;
}

// ============================================================================
// Firebase Client Initialization
// Note: Client configuration only contains public identifier tokens.
// No raw SMTP credentials or secret keys are ever included here.
// ============================================================================

const DEFAULT_FIREBASE_CONFIG: FirebaseClientConfig = {
  apiKey: typeof process !== 'undefined' && process.env?.FIREBASE_WEB_API_KEY
    ? process.env.FIREBASE_WEB_API_KEY
    : 'AIzaSyCnE6gW1AKtn7cRY6jOKZJTY9CmsWXR2r4',
  authDomain: 'skillcraft-ai-61060.firebaseapp.com',
  projectId: 'skillcraft-ai-61060',
  storageBucket: 'skillcraft-ai-61060.appspot.com',
};

export function getClientAuth(config: FirebaseClientConfig = DEFAULT_FIREBASE_CONFIG): Auth {
  const app: FirebaseApp = getApps().length > 0 ? getApp() : initializeApp(config);
  return getAuth(app);
}

// ============================================================================
// ActionCodeSettings Configuration
// ============================================================================

/**
 * Returns project-authorized ActionCodeSettings directing users to our production
 * domain https://skillcraft-ai-61060.web.app with native mobile support.
 */
export function getActionCodeSettings(): ActionCodeSettings {
  return {
    // Authorized web application redirect endpoint after verification
    url: 'https://skillcraft-ai-61060.web.app/finish-signup',
    // Must be true to allow mobile deep-linking and in-app handler support
    handleCodeInApp: true,
    // iOS Associated Domains integration
    iOS: {
      bundleId: 'com.SkillCraft-AI.appname',
    },
    // Android App Links integration
    android: {
      packageName: 'com.SkillCraftAI.appname',
      installApp: true,
      minimumVersion: '12',
    },
  };
}

// ============================================================================
// Core Student Registration Logic
// ============================================================================

/**
 * Registers a new student using Firebase Auth SDK, sets profile metadata,
 * and immediately triggers the verification email with ActionCodeSettings.
 *
 * @param input Student registration details (email, password, displayName)
 * @param auth Optional Firebase Auth instance (defaults to project auth)
 */
export async function registerStudent(
  input: StudentRegistrationInput,
  auth: Auth = getClientAuth()
): Promise<StudentAuthResult> {
  // 1. Strict Input Sanitization & Validation
  const email = (input.email || '').trim().toLowerCase();
  const password = input.password || '';
  const displayName = (input.displayName || '').trim();

  if (!email || !email.includes('@') || !email.includes('.')) {
    return {
      success: false,
      user: null,
      message: 'Please provide a valid email address.',
      errorCode: 'auth/invalid-email',
    };
  }

  if (!password || password.length < 6) {
    return {
      success: false,
      user: null,
      message: 'Password must be at least 6 characters in length.',
      errorCode: 'auth/weak-password',
    };
  }

  if (!displayName) {
    return {
      success: false,
      user: null,
      message: 'Full name or display name is required.',
      errorCode: 'auth/invalid-display-name',
    };
  }

  try {
    // 2. Create Student Account via Firebase Auth SDK
    const userCredential: UserCredential = await createUserWithEmailAndPassword(
      auth,
      email,
      password
    );

    const user: User = userCredential.user;

    // 3. Set Display Name on Firebase User Profile
    await updateProfile(user, {
      displayName: displayName,
    });

    // 4. Trigger Email Verification Link via SMTP/Firebase ActionCodeSettings
    const actionCodeSettings = getActionCodeSettings();
    await sendEmailVerification(user, actionCodeSettings);

    return {
      success: true,
      user: {
        uid: user.uid,
        email: user.email,
        displayName: user.displayName,
        emailVerified: user.emailVerified, // False until user clicks the link
      },
      message: `Registration successful! A verification email has been sent to ${email}.`,
    };
  } catch (error: any) {
    const errorCode = error?.code || 'auth/unknown-error';
    let userFriendlyMessage = 'Failed to create student account. Please try again.';

    switch (errorCode) {
      case 'auth/email-already-in-use':
        userFriendlyMessage = 'This email address is already registered. Please sign in instead.';
        break;
      case 'auth/invalid-email':
        userFriendlyMessage = 'The email address format is invalid.';
        break;
      case 'auth/weak-password':
        userFriendlyMessage = 'The password is too weak. Please use a stronger combination.';
        break;
      case 'auth/network-request-failed':
        userFriendlyMessage = 'Network connection failed. Please check your internet connectivity.';
        break;
      default:
        userFriendlyMessage = error?.message || userFriendlyMessage;
    }

    return {
      success: false,
      user: null,
      message: userFriendlyMessage,
      errorCode: errorCode,
    };
  }
}

// ============================================================================
// Access Control & Route Guard (Student-Only Areas)
// ============================================================================

/**
 * Guards student-only routes. Strictly blocks access until emailVerified === true.
 *
 * @param user The current Firebase User object or null
 * @param onRedirect Callback function invoked if access is blocked
 * @returns boolean True if authorized, false if blocked
 */
export function requireVerifiedStudent(
  user: User | null,
  onRedirect: (targetUrl: string, reason: string) => void
): boolean {
  // 1. Check if user is authenticated
  if (!user) {
    onRedirect('/accounts/login/', 'Please sign in to access student course materials.');
    return false;
  }

  // 2. Strictly check email verification status
  if (!user.emailVerified) {
    onRedirect(
      `/finish-signup?pending=true&email=${encodeURIComponent(user.email || '')}`,
      'Your email address has not been verified yet. Please check your inbox to activate your account.'
    );
    return false;
  }

  // 3. Access granted
  return true;
}

/**
 * Reloads the user's Firebase token to check if email verification occurred in another tab/window.
 *
 * @param user The current User
 * @returns boolean Whether the user is now verified
 */
export async function refreshEmailVerificationStatus(user: User): Promise<boolean> {
  await user.reload();
  return user.emailVerified;
}
