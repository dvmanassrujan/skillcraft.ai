import UIKit
import FirebaseAuth

/**
 * SceneDelegate for SkillCraft-AI iOS Application
 * Bundle ID: com.SkillCraft-AI.appname
 *
 * Implements iOS Universal Links lifecycle interception:
 *   - https://skillcraft-ai-61060.firebaseapp.com/finish-signup
 *   - https://skillcraft-ai-61060.firebaseapp.com/__/auth/links
 *   - https://skillcraft-ai-61060.web.app/finish-signup
 *
 * Intercepts incoming Universal Links via userActivity, extracts the 'oobCode' parameter,
 * and calls Auth.auth().applyActionCode(oobCode) to complete verification natively.
 */
class SceneDelegate: UIResponder, UIWindowSceneDelegate {

    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let _ = (scene as? UIWindowScene) else { return }

        // Handle Universal Link if the app was launched from cold start via link
        if let userActivity = connectionOptions.userActivities.first(where: { $0.activityType == NSUserActivityTypeBrowsingWeb }) {
            handleUniversalLink(userActivity: userActivity)
        }
    }

    /**
     * Intercepts incoming Universal Links when app is running in background or foreground.
     */
    func scene(_ scene: UIScene, continue userActivity: NSUserActivity) {
        guard userActivity.activityType == NSUserActivityTypeBrowsingWeb else { return }
        handleUniversalLink(userActivity: userActivity)
    }

    /**
     * Extracts 'oobCode' from the Universal Link URL parameters and invokes client-side Firebase Auth.
     */
    private func handleUniversalLink(userActivity: NSUserActivity) {
        guard let incomingURL = userActivity.webpageURL else {
            print("⚠️ [SceneDelegate] Received userActivity with no webpageURL.")
            return
        }

        print("🔗 [SceneDelegate] Intercepted Universal Link: \(incomingURL.absoluteString)")

        // 1. Parse URL components
        guard let components = URLComponents(url: incomingURL, resolvingAgainstBaseURL: true) else {
            print("❌ [SceneDelegate] Unable to parse incoming URL components.")
            return
        }

        // 2. Extract oobCode query parameter
        var oobCode: String? = components.queryItems?.first(where: { $0.name == "oobCode" })?.value

        // Check if the link is a wrapped Firebase Dynamic Link containing an inner 'link' parameter
        if oobCode == nil, let innerLink = components.queryItems?.first(where: { $0.name == "link" })?.value,
           let innerComponents = URLComponents(string: innerLink) {
            oobCode = innerComponents.queryItems?.first(where: { $0.name == "oobCode" })?.value
        }

        // 3. Process email verification if oobCode is present
        guard let code = oobCode, !code.isEmpty else {
            print("⚠️ [SceneDelegate] URL matched authorized domain, but no 'oobCode' query parameter was found.")
            return
        }

        print("🔐 [SceneDelegate] Extracted oobCode: \(code). Invoking Auth.auth().applyActionCode...")
        verifyEmailWithFirebase(oobCode: code)
    }

    /**
     * Calls client-side Firebase Auth applyActionCode
     */
    private func verifyEmailWithFirebase(oobCode: String) {
        Auth.auth().applyActionCode(oobCode) { [weak self] error in
            DispatchQueue.main.async {
                if let error = error {
                    print("❌ [SceneDelegate] Failed to verify email: \(error.localizedDescription)")
                    self?.showVerificationAlert(
                        title: "Verification Failed",
                        message: "The verification link has already been used, is invalid, or has expired."
                    )
                } else {
                    print("✅ [SceneDelegate] Email successfully verified in Firebase Auth!")
                    NotificationCenter.default.post(
                        name: Notification.Name("SkillCraftEmailVerifiedNotification"),
                        object: nil
                    )
                    self?.showVerificationAlert(
                        title: "Account Verified! 🚀",
                        message: "Your email has been confirmed. Welcome to SkillCraft-AI! You can now log in and begin your AI, Full-Stack, and Cloud journey."
                    )
                }
            }
        }
    }

    private func showVerificationAlert(title: String, message: String) {
        guard let topViewController = window?.rootViewController else { return }
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default, handler: nil))
        topViewController.present(alert, animated: true, completion: nil)
    }
}
