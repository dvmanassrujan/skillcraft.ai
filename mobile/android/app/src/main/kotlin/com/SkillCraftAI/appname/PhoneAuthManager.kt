package com.SkillCraftAI.appname

import android.app.Activity
import android.util.Log
import com.google.firebase.FirebaseException
import com.google.firebase.FirebaseTooManyRequestsException
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseAuthInvalidCredentialsException
import com.google.firebase.auth.FirebaseUser
import com.google.firebase.auth.PhoneAuthCredential
import com.google.firebase.auth.PhoneAuthOptions
import com.google.firebase.auth.PhoneAuthProvider
import java.util.concurrent.TimeUnit
import java.util.regex.Pattern

/**
 * PhoneAuthManager for SkillCraft-AI Android Application
 * Package: com.SkillCraftAI.appname
 *
 * Implements complete production-grade Firebase Phone Number Authentication:
 * 1. E.164 phone number formatting and validation.
 * 2. Play Integrity / SafetyNet client verification.
 * 3. Local mocking & testing support for fictional numbers (e.g., +1 650-555-3434) to bypass quota on Spark tier.
 * 4. Automatic SMS retrieval (Instant Verification) and manual 6-digit OTP submission.
 * 5. Complete error handling for invalid credentials, quota exhaustion, and expired codes.
 */
class PhoneAuthManager(
    private val activity: Activity,
    private val auth: FirebaseAuth = FirebaseAuth.getInstance()
) {

    companion object {
        private const val TAG = "PhoneAuthManager"
        private const val TIMEOUT_SECONDS = 60L

        // E.164 international standard regex: +[country code][subscriber number]
        private val E164_PATTERN = Pattern.compile("^\\+[1-9]\\d{1,14}$")

        // Fictional test numbers configured for local development on Firebase Console
        const val MOCK_PHONE_NUMBER = "+16505553434"
        const val MOCK_SMS_CODE = "123456"
    }

    interface AuthCallback {
        fun onCodeSent(verificationId: String, resendToken: PhoneAuthProvider.ForceResendingToken)
        fun onAutoVerified(user: FirebaseUser)
        fun onAuthSuccess(user: FirebaseUser)
        fun onError(message: String, exception: Exception?)
    }

    private var storedVerificationId: String? = null
    private var resendToken: PhoneAuthProvider.ForceResendingToken? = null

    /**
     * Formats and validates input phone number into E.164 format.
     */
    fun formatToE164(rawPhone: String, defaultCountryPrefix: String = "+1"): String? {
        val clean = rawPhone.trim().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        val formatted = if (clean.startsWith("+")) clean else "$defaultCountryPrefix$clean"
        return if (E164_PATTERN.matcher(formatted).matches()) formatted else null
    }

    /**
     * Enables or disables app verification for local testing.
     * When enabled, test phone numbers configured in the Firebase Console
     * (like +1 650-555-3434 with code 123456) bypass SMS quotas and Play Integrity.
     */
    fun enableLocalMockSupport(enable: Boolean = true) {
        try {
            if (enable) {
                // Configures auto-retrieval bypass for mock phone numbers during testing
                auth.firebaseAuthSettings.setAutoRetrievedSmsCodeForPhoneNumber(MOCK_PHONE_NUMBER, MOCK_SMS_CODE)
                Log.d(TAG, "Local mock support enabled for $MOCK_PHONE_NUMBER with code $MOCK_SMS_CODE")
            }
        } catch (e: Exception) {
            Log.w(TAG, "Could not set mock auto-retrieval setting: ${e.message}")
        }
    }

    /**
     * Step 1: Send SMS OTP Code using Firebase PhoneAuthProvider.verifyPhoneNumber
     */
    fun sendVerificationCode(
        rawPhone: String,
        callback: AuthCallback,
        isResend: Boolean = false
    ) {
        val e164Phone = formatToE164(rawPhone)
        if (e164Phone == null) {
            callback.onError("Invalid phone number format. Please provide a valid E.164 number (e.g., +16505553434).", null)
            return
        }

        Log.i(TAG, "Initiating phone verification for: $e164Phone (isResend=$isResend)")

        val callbacks = object : PhoneAuthProvider.OnVerificationStateChangedCallbacks() {

            // Automatic SMS retrieval on supported devices (zero-interaction login)
            override fun onVerificationCompleted(credential: PhoneAuthCredential) {
                Log.i(TAG, "Instant verification completed automatically.")
                signInWithPhoneCredential(credential, callback, isInstant = true)
            }

            override fun onVerificationFailed(e: FirebaseException) {
                Log.e(TAG, "Phone verification failed: ${e.message}", e)
                val errorMessage = when (e) {
                    is FirebaseAuthInvalidCredentialsException -> "The phone number entered is invalid or rejected by carrier."
                    is FirebaseTooManyRequestsException -> "SMS quota exceeded or too many attempts. Please try again later or upgrade to Blaze plan."
                    else -> e.localizedMessage ?: "Verification failed. Please try again."
                }
                callback.onError(errorMessage, e)
            }

            override fun onCodeSent(
                verificationId: String,
                token: PhoneAuthProvider.ForceResendingToken
            ) {
                Log.i(TAG, "SMS OTP dispatched successfully. VerificationId: $verificationId")
                storedVerificationId = verificationId
                resendToken = token
                callback.onCodeSent(verificationId, token)
            }
        }

        val optionsBuilder = PhoneAuthOptions.newBuilder(auth)
            .setPhoneNumber(e164Phone)
            .setTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .setActivity(activity)
            .setCallbacks(callbacks)

        // Pass resend token if user clicked 'Resend SMS'
        if (isResend && resendToken != null) {
            optionsBuilder.setForceResendingToken(resendToken!!)
        }

        PhoneAuthProvider.verifyPhoneNumber(optionsBuilder.build())
    }

    /**
     * Step 2: Submit 6-digit verification code entered by user
     */
    fun submitVerificationCode(
        verificationCode: String,
        callback: AuthCallback,
        customVerificationId: String? = null
    ) {
        val vId = customVerificationId ?: storedVerificationId
        if (vId == null) {
            callback.onError("Verification session expired or not initialized. Please request a new code.", null)
            return
        }

        val code = verificationCode.trim()
        if (code.length != 6 || !code.all { it.isDigit() }) {
            callback.onError("Please enter a valid 6-digit numeric verification code.", null)
            return
        }

        Log.i(TAG, "Constructing PhoneAuthCredential with verificationId: $vId")
        val credential = PhoneAuthProvider.getCredential(vId, code)
        signInWithPhoneCredential(credential, callback, isInstant = false)
    }

    /**
     * Step 3: Sign in with constructed credential via auth.signInWithCredential()
     */
    private fun signInWithPhoneCredential(
        credential: PhoneAuthCredential,
        callback: AuthCallback,
        isInstant: Boolean
    ) {
        auth.signInWithCredential(credential)
            .addOnCompleteListener(activity) { task ->
                if (task.isSuccessful) {
                    val user = task.result?.user
                    if (user != null) {
                        Log.i(TAG, "Firebase phone sign-in successful! UID: ${user.uid}")
                        if (isInstant) {
                            callback.onAutoVerified(user)
                        } else {
                            callback.onAuthSuccess(user)
                        }
                    } else {
                        callback.onError("User session returned null after authentication.", null)
                    }
                } else {
                    val ex = task.exception
                    Log.e(TAG, "signInWithCredential failed: ${ex?.message}", ex)
                    val errorMsg = when (ex) {
                        is FirebaseAuthInvalidCredentialsException -> "The verification code entered is incorrect. Please check and try again."
                        else -> ex?.localizedMessage ?: "Failed to verify code. Please request a new one."
                    }
                    callback.onError(errorMsg, ex)
                }
            }
    }
}
