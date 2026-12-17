import * as admin from 'firebase-admin';
import * as path from 'path';
import * as fs from 'fs';
import dotenv from 'dotenv';

dotenv.config();

/**
 * Initializes and exports the Firebase Admin instance.
 * Supports:
 *  1. Direct credentials from environment variables (FIREBASE_PROJECT_ID, FIREBASE_CLIENT_EMAIL, FIREBASE_PRIVATE_KEY)
 *  2. Service account JSON file path (GOOGLE_APPLICATION_CREDENTIALS or ./serviceAccountKey.json)
 *  3. Default Application Credentials (GCP / Firebase Cloud Functions environment)
 */
export function initFirebase(): typeof admin {
  if (admin.apps.length > 0) {
    return admin;
  }

  const projectId = process.env.FIREBASE_PROJECT_ID;
  const clientEmail = process.env.FIREBASE_CLIENT_EMAIL;
  let privateKey = process.env.FIREBASE_PRIVATE_KEY;

  if (projectId && clientEmail && privateKey) {
    // Replace escaped newlines if passed in via string env var
    privateKey = privateKey.replace(/\\n/g, '\n');

    admin.initializeApp({
      credential: admin.credential.cert({
        projectId,
        clientEmail,
        privateKey,
      }),
    });
    console.log('✅ Firebase Admin initialized using environment variables.');
    return admin;
  }

  const potentialPaths = [
    process.env.GOOGLE_APPLICATION_CREDENTIALS,
    path.resolve(process.cwd(), 'firebase-service-account.json'),
    path.resolve(process.cwd(), '../firebase-service-account.json'),
    path.resolve(process.cwd(), 'serviceAccountKey.json'),
  ].filter(Boolean) as string[];

  for (const credPath of potentialPaths) {
    if (fs.existsSync(credPath)) {
      admin.initializeApp({
        credential: admin.credential.cert(credPath),
        projectId: projectId || 'skillcraft-ai-61060',
      });
      console.log(`✅ Firebase Admin initialized using key file: ${credPath}`);
      return admin;
    }
  }

  // Fallback to Google Cloud Application Default Credentials (e.g., inside GCP/Firebase Functions)
  try {
    admin.initializeApp({
      credential: admin.credential.applicationDefault(),
      projectId: process.env.FIREBASE_PROJECT_ID || 'skillcraft-ai-61060',
    });
    console.log('✅ Firebase Admin initialized using Application Default Credentials.');
    return admin;
  } catch (err) {
    console.warn(
      '⚠️ Warning: Firebase Admin credentials not found. Make sure to set up serviceAccountKey.json or .env variables.'
    );
    admin.initializeApp();
    return admin;
  }
}

export default initFirebase();
