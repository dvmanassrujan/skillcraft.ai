import UIKit
import FirebaseAuth

/**
 * PhoneAuthManager for SkillCraft-AI iOS Application
 * Bundle ID: com.SkillCraft-AI.appname
 *
 * Implements complete production-grade Firebase Phone Authentication in Swift:
 * 1. E.164 phone number formatting and validation.
 * 2. Silent APNs push notifications for background app verification with reCAPTCHA fallback.
 * 3. Local mocking & testing support for fictional numbers (e.g., +1 650-555-3434 / 123456)
 *    to bypass quotas and carrier fees on Spark tier.
 * 4. 6-digit OTP verification and signInWithCredential authentication.
 * 5. Comprehensive error handling for invalid/expired codes, quota limits, and network errors.
 */
public class PhoneAuthManager: NSObject {

    public static let shared = PhoneAuthManager()

    public static let mockPhoneNumber = "+16505553434"
    public static let mockVerificationCode = "123456"

    private var storedVerificationID: String?

    private override init() {
        super.init()
    }

    // MARK: - E.164 Formatting & Validation

    /**
     * Converts a raw phone number into strict E.164 format (+[countryCode][number]).
     */
    public func formatToE164(rawPhone: String, defaultCountryPrefix: String = "+1") -> String? {
        let clean = rawPhone
            .replacingOccurrences(of: " ", with: "")
            .replacingOccurrences(of: "-", with: "")
            .replacingOccurrences(of: "(", with: "")
            .replacingOccurrences(of: ")", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)

        let formatted = clean.hasPrefix("+") ? clean : "\(defaultCountryPrefix)\(clean)"
        let e164Regex = "^\\+[1-9]\\d{1,14}$"
        let predicate = NSPredicate(format: "SELF MATCHES %@", e164Regex)
        return predicate.evaluate(with: formatted) ? formatted : nil
    }

    // MARK: - Local Mocking & Testing Support

    /**
     * Disables app verification (APNs/reCAPTCHA) during local development or unit testing.
     * Allows test phone numbers registered in the Firebase Console (like +1 650-555-3434)
     * to immediately proceed without burning SMS quotas.
     */
    public func configureLocalTesting(enabled: Bool = true) {
        #if DEBUG
        Auth.auth().settings?.isAppVerificationDisabledForTesting = enabled
        print("🛠 [PhoneAuthManager] isAppVerificationDisabledForTesting set to: \(enabled)")
        #endif
    }

    // MARK: - Step 1: Send SMS OTP

    /**
     * Sends a 6-digit OTP to the specified phone number via Firebase PhoneAuthProvider.
     */
    public func sendVerificationCode(
        rawPhone: String,
        uiDelegate: AuthUIDelegate? = nil,
        completion: @escaping (Result<String, Error>) -> Void
    ) {
        guard let e164Phone = formatToE164(rawPhone: rawPhone) else {
            let error = NSError(
                domain: "SkillCraftPhoneAuth",
                code: 400,
                userInfo: [NSLocalizedDescriptionKey: "Please enter a valid phone number with country code (e.g., +16505553434)."]
            )
            completion(.failure(error))
            return
        }

        print("📱 [PhoneAuthManager] Dispatching phone verification for: \(e164Phone)")

        PhoneAuthProvider.provider().verifyPhoneNumber(e164Phone, uiDelegate: uiDelegate) { [weak self] verificationID, error in
            if let error = error {
                print("❌ [PhoneAuthManager] verifyPhoneNumber failed: \(error.localizedDescription)")
                let userFriendlyError = self?.mapFirebaseError(error) ?? error
                completion(.failure(userFriendlyError))
                return
            }

            guard let verificationID = verificationID else {
                let error = NSError(
                    domain: "SkillCraftPhoneAuth",
                    code: 500,
                    userInfo: [NSLocalizedDescriptionKey: "Verification ID was not returned by server."]
                )
                completion(.failure(error))
                return
            }

            print("✅ [PhoneAuthManager] Verification code sent! VerificationID: \(verificationID)")
            self?.storedVerificationID = verificationID
            UserDefaults.standard.set(verificationID, forKey: "authVerificationID")
            completion(.success(verificationID))
        }
    }

    // MARK: - Step 2: Submit 6-Digit Verification Code

    /**
     * Constructs the credential from the verificationID and user-entered 6-digit code,
     * and authenticates the student session via signIn(with: credential).
     */
    public func submitVerificationCode(
        code: String,
        customVerificationID: String? = nil,
        completion: @escaping (Result<User, Error>) -> Void
    ) {
        let vID = customVerificationID ?? storedVerificationID ?? UserDefaults.standard.string(forKey: "authVerificationID")

        guard let verificationID = vID else {
            let error = NSError(
                domain: "SkillCraftPhoneAuth",
                code: 400,
                userInfo: [NSLocalizedDescriptionKey: "No active verification session found. Please request a new code."]
            )
            completion(.failure(error))
            return
        }

        let cleanCode = code.trimmingCharacters(in: .whitespacesAndNewlines)
        guard cleanCode.count == 6, cleanCode.allSatisfy({ $0.isNumber }) else {
            let error = NSError(
                domain: "SkillCraftPhoneAuth",
                code: 400,
                userInfo: [NSLocalizedDescriptionKey: "Please enter the complete 6-digit numeric verification code."]
            )
            completion(.failure(error))
            return
        }

        print("🔐 [PhoneAuthManager] Constructing credential with verificationID: \(verificationID)")
        let credential = PhoneAuthProvider.provider().credential(
            withVerificationID: verificationID,
            verificationCode: cleanCode
        )

        Auth.auth().signIn(with: credential) { [weak self] authResult, error in
            if let error = error {
                print("❌ [PhoneAuthManager] signInWithCredential failed: \(error.localizedDescription)")
                let userFriendlyError = self?.mapFirebaseError(error) ?? error
                completion(.failure(userFriendlyError))
                return
            }

            guard let user = authResult?.user else {
                let error = NSError(
                    domain: "SkillCraftPhoneAuth",
                    code: 500,
                    userInfo: [NSLocalizedDescriptionKey: "User object returned nil after authentication."]
                )
                completion(.failure(error))
                return
            }

            print("🎉 [PhoneAuthManager] Successfully signed in! User UID: \(user.uid), Phone: \(user.phoneNumber ?? "")")
            completion(.success(user))
        }
    }

    // MARK: - Error Mapping

    private func mapFirebaseError(_ error: Error) -> Error {
        let nsError = error as NSError
        var message = error.localizedDescription

        switch nsError.code {
        case AuthErrorCode.invalidVerificationCode.rawValue:
            message = "The 6-digit verification code entered is incorrect. Please try again."
        case AuthErrorCode.sessionExpired.rawValue:
            message = "This verification code has expired. Please request a new code."
        case AuthErrorCode.quotaExceeded.rawValue:
            message = "SMS quota exceeded for today. Please test with mock numbers or upgrade to Blaze plan."
        case AuthErrorCode.invalidPhoneNumber.rawValue:
            message = "The mobile phone number format is invalid. Include country code prefix (e.g., +16505553434)."
        default:
            break
        }

        return NSError(domain: nsError.domain, code: nsError.code, userInfo: [NSLocalizedDescriptionKey: message])
    }
}
