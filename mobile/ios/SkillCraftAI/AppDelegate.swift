import UIKit
import FirebaseCore
import FirebaseAuth

/**
 * AppDelegate for SkillCraft-AI iOS Application
 * Bundle ID: com.SkillCraft-AI.appname
 */
@main
class AppDelegate: UIResponder, UIApplicationDelegate {

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        // Initialize Firebase SDK
        FirebaseApp.configure()
        print("✅ [AppDelegate] Firebase configured successfully.")
        return true
    }

    // MARK: UISceneSession Lifecycle

    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        return UISceneConfiguration(name: "Default Configuration", sessionRole: connectingSceneSession.role)
    }

    func application(_ application: UIApplication, didDiscardSceneSessions sceneSessions: Set<UISceneSession>) {}

    // MARK: Fallback Universal Link Interception for pre-iOS 13 / App-Delegate based setups
    func application(
        _ application: UIApplication,
        continue userActivity: NSUserActivity,
        restorationHandler: @escaping ([UIUserActivityRestoring]?) -> Void
    ) -> Bool {
        guard userActivity.activityType == NSUserActivityTypeBrowsingWeb,
              let incomingURL = userActivity.webpageURL else {
            return false
        }

        print("🔗 [AppDelegate] Fallback continueUserActivity: \(incomingURL.absoluteString)")

        if let components = URLComponents(url: incomingURL, resolvingAgainstBaseURL: true),
           let oobCode = components.queryItems?.first(where: { $0.name == "oobCode" })?.value {
            Auth.auth().applyActionCode(oobCode) { error in
                if let error = error {
                    print("❌ [AppDelegate] Verification failed: \(error.localizedDescription)")
                } else {
                    print("✅ [AppDelegate] Verification succeeded!")
                }
            }
            return true
        }
        return false
    }
}
