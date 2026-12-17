package com.SkillCraftAI.appname

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseAuthActionCodeException

/**
 * MainActivity for SkillCraft-AI Android Application
 * Package: com.SkillCraftAI.appname
 *
 * Implements Android App Links deep link interception for:
 *   - https://skillcraft-ai-61060.firebaseapp.com/finish-signup
 *   - https://skillcraft-ai-61060.firebaseapp.com/__/auth/links
 *   - https://skillcraft-ai-61060.web.app/finish-signup
 *
 * Automatically extracts the 'oobCode' parameter from the incoming Intent Uri
 * and invokes client-side Firebase Auth applyActionCode() to complete email verification.
 */
class MainActivity : AppCompatActivity() {

    companion object {
        private const val TAG = "SkillCraftDeepLink"
    }

    private lateinit var auth: FirebaseAuth

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        auth = FirebaseAuth.getInstance()

        // Handle deep link when app is launched from cold start
        handleDeepLink(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)

        // Handle deep link when app is already running in background / warm start
        handleDeepLink(intent)
    }

    /**
     * Intercepts incoming Intent data, extracts the 'oobCode' query parameter,
     * and calls client-side FirebaseAuth.applyActionCode() to verify the email.
     */
    private fun handleDeepLink(intent: Intent?) {
        val appLinkData: Uri? = intent?.data
        if (appLinkData == null) {
            Log.d(TAG, "No deep link Uri present in incoming intent.")
            return
        }

        Log.i(TAG, "Incoming Deep Link received: $appLinkData")

        // 1. Extract oobCode from URL parameters
        var oobCode: String? = appLinkData.getQueryParameter("oobCode")

        // Handle nested Dynamic Link URL (where the verification target is passed in 'link' param)
        if (oobCode.isNullOrEmpty()) {
            val nestedLink = appLinkData.getQueryParameter("link")
            if (!nestedLink.isNullOrEmpty()) {
                val nestedUri = Uri.parse(nestedLink)
                oobCode = nestedUri.getQueryParameter("oobCode")
            }
        }

        // 2. Process Email Verification
        if (!oobCode.isNullOrEmpty()) {
            Log.i(TAG, "Extracted oobCode: $oobCode. Invoking applyActionCode...")
            verifyEmailWithFirebase(oobCode)
        } else {
            Log.w(TAG, "Deep link matched finish-signup path, but no 'oobCode' was found in URL query parameters.")
        }
    }

    /**
     * Invokes Firebase Auth client SDK applyActionCode(oobCode)
     */
    private fun verifyEmailWithFirebase(oobCode: String) {
        // Show non-blocking progress or toast
        Toast.makeText(this, "Verifying your SkillCraft-AI account...", Toast.LENGTH_SHORT).show()

        auth.applyActionCode(oobCode)
            .addOnSuccessListener {
                Log.i(TAG, "✅ Email successfully verified in Firebase Auth!")
                showVerificationSuccessDialog()
            }
            .addOnFailureListener { exception ->
                Log.e(TAG, "❌ Failed to verify email with Firebase Auth: ${exception.message}", exception)
                val errorMessage = when (exception) {
                    is FirebaseAuthActionCodeException -> {
                        "This verification link has already been used, is malformed, or has expired."
                    }
                    else -> {
                        exception.localizedMessage ?: "Failed to verify email address. Please try again."
                    }
                }
                showVerificationErrorDialog(errorMessage)
            }
    }

    private fun showVerificationSuccessDialog() {
        AlertDialog.Builder(this)
            .setTitle("Account Verified! 🚀")
            .setMessage("Your email address has been verified. Welcome to SkillCraft-AI! You can now log in and begin your AI, Full-Stack, and Cloud journey.")
            .setPositiveButton("Continue to Sign In") { dialog, _ ->
                dialog.dismiss()
                navigateToLogin()
            }
            .setCancelable(false)
            .show()
    }

    private fun showVerificationErrorDialog(message: String) {
        AlertDialog.Builder(this)
            .setTitle("Verification Failed")
            .setMessage(message)
            .setPositiveButton("OK") { dialog, _ -> dialog.dismiss() }
            .show()
    }

    private fun navigateToLogin() {
        // Broadcast or navigate to Login Activity / Screen
        Log.i(TAG, "Navigating to LoginActivity / Auth Dashboard...")
    }
}
