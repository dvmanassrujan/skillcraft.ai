import os
import json
import base64
import logging
from pathlib import Path
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
import firebase_admin
from firebase_admin import credentials, auth

logger = logging.getLogger(__name__)

_firebase_app = None


def get_firebase_app():
    """
    Securely initializes and returns the singleton Firebase Admin App.
    Supports 5 production & development credential strategies (in order of priority):
      1. FIREBASE_SERVICE_ACCOUNT_JSON / FIREBASE_SERVICE_ACCOUNT_KEY (Raw JSON string in env var)
      2. FIREBASE_SERVICE_ACCOUNT_BASE64 (Base64-encoded JSON string in env var)
      3. FIREBASE_PROJECT_ID, FIREBASE_CLIENT_EMAIL, FIREBASE_PRIVATE_KEY (Discrete env vars)
      4. GOOGLE_APPLICATION_CREDENTIALS or local firebase-service-account.json (File path)
      5. Application Default Credentials (GCP / Cloud Run / App Engine environment)
    """
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app

    if len(firebase_admin._apps) > 0:
        _firebase_app = firebase_admin.get_app()
        return _firebase_app

    project_id = getattr(settings, 'FIREBASE_PROJECT_ID', None) or os.getenv('FIREBASE_PROJECT_ID', 'skillcraft-ai-61060')

    # 1. Direct JSON String in Environment Variable (Ideal for Render, Heroku, Railway)
    raw_json = os.getenv('FIREBASE_SERVICE_ACCOUNT_JSON') or os.getenv('FIREBASE_SERVICE_ACCOUNT_KEY')
    if raw_json and raw_json.strip():
        try:
            from .ai_client import parse_json_env
            cert_dict = parse_json_env(raw_json, 'FIREBASE_SERVICE_ACCOUNT_JSON')
            if cert_dict:
                cred = credentials.Certificate(cert_dict)
                _firebase_app = firebase_admin.initialize_app(cred, {'projectId': project_id})
                logger.info("Firebase Admin initialized using FIREBASE_SERVICE_ACCOUNT_JSON.")
                return _firebase_app
        except Exception as e:
            logger.warning("Failed parsing FIREBASE_SERVICE_ACCOUNT_JSON: %s", e)

    # 2. Base64-Encoded JSON String (Ideal for systems that sanitize multiline strings)
    b64_json = os.getenv('FIREBASE_SERVICE_ACCOUNT_BASE64')
    if b64_json and b64_json.strip():
        try:
            decoded = base64.b64decode(b64_json.strip()).decode('utf-8')
            cert_dict = json.loads(decoded)
            cred = credentials.Certificate(cert_dict)
            _firebase_app = firebase_admin.initialize_app(cred, {'projectId': project_id})
            logger.info("Firebase Admin initialized using FIREBASE_SERVICE_ACCOUNT_BASE64.")
            print("✅ Firebase Admin SDK initialized using FIREBASE_SERVICE_ACCOUNT_BASE64 env var.")
            return _firebase_app
        except Exception as e:
            logger.warning("Failed parsing FIREBASE_SERVICE_ACCOUNT_BASE64: %s", e)

    # 3. Discrete Environment Variables
    client_email = os.getenv('FIREBASE_CLIENT_EMAIL')
    private_key = os.getenv('FIREBASE_PRIVATE_KEY')
    if client_email and private_key:
        try:
            formatted_key = private_key.replace('\\n', '\n')
            cert_dict = {
                "type": "service_account",
                "project_id": project_id,
                "private_key": formatted_key,
                "client_email": client_email,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
            cred = credentials.Certificate(cert_dict)
            _firebase_app = firebase_admin.initialize_app(cred, {'projectId': project_id})
            logger.info("Firebase Admin initialized using discrete environment variables.")
            print("✅ Firebase Admin SDK initialized using discrete environment variables.")
            return _firebase_app
        except Exception as e:
            logger.warning("Failed to initialize Firebase Admin with discrete env vars: %s", e)

    # 4. JSON File Path (Local development or mounted Docker volumes)
    cred_path = getattr(settings, 'GOOGLE_APPLICATION_CREDENTIALS', None) or os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    if not cred_path:
        default_json = Path(settings.BASE_DIR) / 'firebase-service-account.json'
        if default_json.exists():
            cred_path = str(default_json)

    if cred_path and os.path.exists(cred_path):
        try:
            cred = credentials.Certificate(cred_path)
            _firebase_app = firebase_admin.initialize_app(cred, {'projectId': project_id})
            logger.info("Firebase Admin initialized using key file: %s", cred_path)
            print(f"✅ Firebase Admin SDK initialized using key file: {cred_path}")
            return _firebase_app
        except Exception as e:
            logger.error("Failed to initialize Firebase Admin with certificate file: %s", e)
            print(f"❌ Firebase Admin initialization error with {cred_path}: {e}")
            raise e

    # 5. Fallback to Google Cloud Application Default Credentials
    try:
        cred = credentials.ApplicationDefault()
        _firebase_app = firebase_admin.initialize_app(cred, {'projectId': project_id})
        logger.info("Firebase Admin SDK initialized using Application Default Credentials.")
        print("✅ Firebase Admin SDK initialized using Application Default Credentials.")
        return _firebase_app
    except Exception as e:
        logger.warning("Could not initialize Firebase Admin SDK: %s", e)
        return None


def get_auth_client():
    """Returns the Firebase Auth module with active app initialized."""
    app = get_firebase_app()
    if app:
        return auth
    return None


def create_firebase_user(email: str, password: str, display_name: str = None):
    """
    Registers a new user in Firebase Auth using the Firebase Admin SDK.
    """
    app = get_firebase_app()
    clean_name = (display_name or email.split('@')[0]).strip()
    user_record = auth.create_user(
        email=email.strip().lower(),
        password=password,
        display_name=clean_name,
        email_verified=False,
        app=app
    )
    return user_record


def generate_verification_link(email: str) -> str:
    """
    Generates a secure email verification link with custom ActionCodeSettings
    bypassing the Firebase Console email template lock.
    """
    app = get_firebase_app()
    action_code_settings = auth.ActionCodeSettings(
        url="https://skillcraft-ai-61060.web.app/finish-signup",
        handle_code_in_app=True,
        ios_bundle_id="com.SkillCraft-AI.appname",
        android_package_name="com.SkillCraftAI.appname",
        android_install_app=True,
    )
    link = auth.generate_email_verification_link(
        email.strip().lower(),
        action_code_settings,
        app=app
    )
    return link


def build_plain_text_email(display_name: str, verification_link: str) -> str:
    """Plain-text body matching SkillCraft-AI branding specifications."""
    name = (display_name or 'Learner').strip()
    return f"""Hello {name},

Welcome to SkillCraft-AI! Verify your account by clicking this secure link: {verification_link}

Happy learning!
The SkillCraft-AI Team"""


def build_html_email(display_name: str, verification_link: str) -> str:
    """SkillCraft-AI branded dark navy glassmorphic HTML email template."""
    name = (display_name or 'Learner').strip()
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Welcome to SkillCraft-AI</title>
  <style>
    body {{
      margin: 0;
      padding: 0;
      background-color: #070B14;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      color: #F8FAFC;
    }}
    .wrapper {{
      width: 100%;
      background-color: #070B14;
      padding: 40px 15px;
    }}
    .container {{
      max-width: 580px;
      margin: 0 auto;
      background: #0E1626;
      border: 1px solid rgba(59, 130, 246, 0.25);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
    }}
    .header {{
      background: linear-gradient(135deg, #1E3A8A 0%, #0F172A 100%);
      padding: 30px;
      text-align: center;
      border-bottom: 1px solid rgba(59, 130, 246, 0.2);
    }}
    .logo-text {{
      font-size: 24px;
      font-weight: 800;
      color: #FFFFFF;
      letter-spacing: -0.5px;
    }}
    .logo-accent {{
      color: #3B82F6;
    }}
    .badge {{
      display: inline-block;
      margin-top: 6px;
      font-size: 11px;
      letter-spacing: 1px;
      color: #93C5FD;
      text-transform: uppercase;
      font-weight: 600;
    }}
    .content {{
      padding: 35px 30px;
      color: #CBD5E1;
      font-size: 15px;
      line-height: 1.7;
    }}
    .greeting {{
      font-size: 18px;
      font-weight: 700;
      color: #FFFFFF;
      margin-bottom: 16px;
    }}
    .btn-container {{
      text-align: center;
      margin: 32px 0;
    }}
    .btn-verify {{
      display: inline-block;
      background: linear-gradient(135deg, #2563EB 0%, #6366F1 100%);
      color: #FFFFFF !important;
      text-decoration: none;
      font-weight: 700;
      font-size: 15px;
      padding: 14px 34px;
      border-radius: 10px;
      box-shadow: 0 4px 20px rgba(59, 130, 246, 0.4);
    }}
    .link-fallback {{
      font-size: 12px;
      color: #94A3B8;
      word-break: break-all;
      margin-top: 20px;
      background: #070B14;
      padding: 12px;
      border-radius: 8px;
      border: 1px solid rgba(255, 255, 255, 0.08);
    }}
    .link-fallback a {{
      color: #60A5FA;
      text-decoration: none;
    }}
    .footer {{
      background: #070B14;
      padding: 24px;
      text-align: center;
      border-top: 1px solid rgba(255, 255, 255, 0.08);
      font-size: 12px;
      color: #64748B;
    }}
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="container">
      <div class="header">
        <div class="logo-text">SkillCraft<span class="logo-accent">.AI</span></div>
        <div class="badge">Next-Gen AI & Tech Learning Platform</div>
      </div>
      <div class="content">
        <div class="greeting">Hello {name},</div>
        <p>Welcome to <strong>SkillCraft-AI</strong>! We are thrilled to help you master modern AI, full-stack, and backend engineering.</p>
        <p>Please verify your account by clicking the secure button below to activate your learning dashboard:</p>
        
        <div class="btn-container">
          <a href="{verification_link}" class="btn-verify" target="_blank">Verify My Account 🚀</a>
        </div>

        <p style="margin-bottom: 6px;">If the button above does not work, copy and paste this secure link into your browser:</p>
        <div class="link-fallback">
          <a href="{verification_link}" target="_blank">{verification_link}</a>
        </div>

        <p style="margin-top: 28px; margin-bottom: 0;">Happy learning!<br><strong>The SkillCraft-AI Team</strong></p>
      </div>
      <div class="footer">
        &copy; SkillCraft-AI. All rights reserved.<br>
        If you did not sign up for SkillCraft-AI, you can safely ignore this email.
      </div>
    </div>
  </div>
</body>
</html>"""


def send_custom_verification_email(to_email: str, display_name: str, verification_link: str) -> bool:
    """
    Sends the custom branded verification email.
    Subject: Welcome to SkillCraft-AI! Verify your email to get started 🚀
    Body: Hello [displayName], Welcome to SkillCraft-AI! Verify your account by clicking this secure link: [generated link]. Happy learning! The SkillCraft-AI Team
    """
    subject = "Welcome to SkillCraft-AI! Verify your email to get started 🚀"
    text_content = build_plain_text_email(display_name, verification_link)
    html_content = build_html_email(display_name, verification_link)
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'SkillCraft.AI <SkillCraftAIHub@gmail.com>')

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=[to_email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)
        logger.info("Custom branded verification email dispatched to %s", to_email)
        return True
    except Exception as e:
        logger.error("Failed to send verification email to %s: %s", to_email, e)
        # Attempt fallback to console logging so developer can verify
        print(f"📧 [Email Dispatch Fallback] To: {to_email} | Link: {verification_link} | Error: {e}")
        return False
