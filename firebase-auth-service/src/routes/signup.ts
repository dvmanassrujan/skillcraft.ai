import { Router, Request, Response } from 'express';
import admin from '../firebase';
import { sendVerificationEmail } from '../emailService';

const router = Router();

interface SignupRequestBody {
  email?: string;
  password?: string;
  displayName?: string;
}

/**
 * POST /api/signup
 *
 * Flow:
 * 1. Validates incoming request payload (email, password, displayName).
 * 2. Creates the user record securely via Firebase Admin Auth SDK: admin.auth().createUser().
 * 3. Builds ActionCodeSettings with project-specific mobile & web parameters.
 * 4. Generates a custom verification link: admin.auth().generateEmailVerificationLink().
 * 5. Dispatches a custom branded verification email via Nodemailer SMTP or SendGrid.
 * 6. Returns a sanitized response containing the newly created user's public metadata.
 */
router.post('/signup', async (req: Request<{}, {}, SignupRequestBody>, res: Response): Promise<void> => {
  try {
    const { email, password, displayName } = req.body;

    // 1. Input Validation
    if (!email || typeof email !== 'string' || !email.includes('@')) {
      res.status(400).json({
        status: 'error',
        code: 'INVALID_EMAIL',
        message: 'A valid email address is required.',
      });
      return;
    }

    if (!password || typeof password !== 'string' || password.length < 6) {
      res.status(400).json({
        status: 'error',
        code: 'INVALID_PASSWORD',
        message: 'Password must be at least 6 characters long.',
      });
      return;
    }

    const cleanDisplayName = (displayName && typeof displayName === 'string')
      ? displayName.trim()
      : email.split('@')[0];

    // 2. Register user securely in Firebase Authentication
    console.log(`🔐 Creating Firebase user for: ${email}`);
    const userRecord = await admin.auth().createUser({
      email: email.trim().toLowerCase(),
      password,
      displayName: cleanDisplayName,
      emailVerified: false,
    });

    console.log(`✅ Firebase user created with UID: ${userRecord.uid}`);

    // 3. Configure ActionCodeSettings for the verification link
    const actionCodeSettings: admin.auth.ActionCodeSettings = {
      // URL the user is redirected to after clicking the link in web browser
      url: 'https://skillcraft-ai-61060.web.app/finish-signup',
      // Determines whether to handle the code in-app or in a browser
      handleCodeInApp: true,
      // iOS application parameters
      iOS: {
        bundleId: 'com.SkillCraft-AI.appname',
      },
      // Android application parameters
      android: {
        packageName: 'com.SkillCraftAI.appname',
        installApp: true,
      },
    };

    // 4. Programmatically generate the dynamic verification link
    console.log(`🔗 Generating email verification link for: ${userRecord.email}`);
    const verificationLink = await admin.auth().generateEmailVerificationLink(
      userRecord.email!,
      actionCodeSettings
    );

    // 5. Send the branded verification email via backend transactional email service
    console.log(`📧 Sending branded email to ${userRecord.email}...`);
    let emailDispatched = true;
    let emailError: string | null = null;

    try {
      await sendVerificationEmail({
        toEmail: userRecord.email!,
        displayName: userRecord.displayName || cleanDisplayName,
        verificationLink,
      });
    } catch (err: any) {
      emailDispatched = false;
      emailError = err?.message || 'Failed to dispatch email';
      console.error('❌ Error sending verification email:', err);
      // We don't delete the user because the link can be regenerated or resent, but we notify the client
    }

    // 6. Return successful response
    res.status(201).json({
      status: 'success',
      message: emailDispatched
        ? 'User created successfully! A verification email has been sent.'
        : 'User created successfully, but there was an issue sending the verification email.',
      data: {
        uid: userRecord.uid,
        email: userRecord.email,
        displayName: userRecord.displayName,
        emailVerified: userRecord.emailVerified,
        emailSent: emailDispatched,
        // In local development or testing mode, expose the link for quick debugging
        ...(process.env.NODE_ENV !== 'production' && { debugVerificationLink: verificationLink }),
      },
      ...(emailError && { warning: emailError }),
    });
  } catch (error: any) {
    console.error('❌ Error in /api/signup endpoint:', error);

    // Specific Firebase Auth error codes
    if (error.code === 'auth/email-already-exists') {
      res.status(409).json({
        status: 'error',
        code: error.code,
        message: 'The email address is already in use by an existing account.',
      });
      return;
    }

    if (error.code === 'auth/invalid-password') {
      res.status(400).json({
        status: 'error',
        code: error.code,
        message: 'The password must be at least 6 characters long.',
      });
      return;
    }

    if (error.code === 'auth/invalid-email') {
      res.status(400).json({
        status: 'error',
        code: error.code,
        message: 'The email address provided is not a valid email.',
      });
      return;
    }

    // Default error
    res.status(500).json({
      status: 'error',
      code: error.code || 'INTERNAL_SERVER_ERROR',
      message: error.message || 'An unexpected error occurred during signup.',
    });
  }
});

export default router;
