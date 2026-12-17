"""
SkillCraft-AI LMS - Verification Disabled Test Suite
Validates that:
1. Candidate registration requires NO SMS OTP, NO Email OTP, and NO Firebase verification links.
2. Newly registered users are immediately active and marked is_verified=True.
3. Student registration logs the student in immediately and redirects to the student dashboard.
4. Student dashboard has NO phone number or email verification gates (student_required passes).
5. Student sign-in allows immediate login with email and password without unverified account errors.
6. API candidate signup creates active, verified users with no OTPs dispatched.
"""

import os
import sys
import django
import json

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.test import Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from accounts.models import CustomUser

User = get_user_model()


def run_tests():
    passed = 0
    failed = 0

    def assert_test(condition, name):
        nonlocal passed, failed
        if condition:
            print(f"  ✅ PASS: {name}")
            passed += 1
        else:
            print(f"  ❌ FAIL: {name}")
            failed += 1

    print("\n" + "=" * 65)
    print("🧪 Running Verification Disabled (Instant Onboarding) Test Suite")
    print("=" * 65 + "\n")

    client = Client(SERVER_NAME='127.0.0.1')

    # -------------------------------------------------------------
    # 1. UI Registration Page (Clean, no Firebase, no reCAPTCHA)
    # -------------------------------------------------------------
    print("🔹 Testing Registration UI Rendering...")
    res = client.get('/accounts/register/')
    assert_test(res.status_code == 200, "Registration page returns HTTP 200")
    content = res.content.decode('utf-8')
    assert_test('recaptcha' not in content.lower(), "reCAPTCHA container completely removed from page")
    assert_test('firebasejs' not in content.lower(), "Firebase Auth Modular SDK scripts removed from page")
    assert_test('otp' not in content.lower(), "OTP input fields removed from registration template")
    assert_test('Spark' not in content, "Spark plan notice banner removed from page")

    # -------------------------------------------------------------
    # 2. Form Submission & Direct Student Onboarding
    # -------------------------------------------------------------
    print("\n🔹 Testing Direct Form Submission (Instant Activation)...")
    email = "direct.candidate@skillcraft.ai"
    User.objects.filter(email=email).delete()

    res_post = client.post('/accounts/register/', {
        'first_name': 'Direct',
        'last_name': 'Candidate',
        'email': email,
        'phone_number': '+916363023483',
        'target_job_role': 'AI Software Engineer',
        'password': 'StrongPassword123!',
        'confirm_password': 'StrongPassword123!'
    })
    assert_test(res_post.status_code == 302, "Registration redirects on success (HTTP 302)")
    assert_test(res_post.url == '/accounts/student/dashboard/', "Redirects directly to student dashboard")

    # Verify user in database
    user = User.objects.get(email=email)
    assert_test(user.is_verified is True, "User is automatically is_verified=True upon creation")
    assert_test(user.is_active is True, "User is active immediately")
    assert_test(user.role == CustomUser.Role.STUDENT, "User role is STUDENT")
    assert_test(user.student_profile.target_job_role == 'AI Software Engineer', "Student profile created with target role")

    # -------------------------------------------------------------
    # 3. Direct Access to Protected Student Dashboard (No Gates)
    # -------------------------------------------------------------
    print("\n🔹 Testing Protected Student Dashboard Access...")
    res_dash = client.get('/accounts/student/dashboard/')
    assert_test(res_dash.status_code == 200, "Student has immediate access to dashboard (HTTP 200, no OTP gate)")
    assert_test('finish-signup' not in getattr(res_dash, 'url', ''), "Does not redirect to finish_signup")

    # -------------------------------------------------------------
    # 4. Student Sign In (No Email or Phone Verification Blocks)
    # -------------------------------------------------------------
    print("\n🔹 Testing Student Sign In...")
    # Log out current session
    client.get('/accounts/logout/')

    res_login = client.post('/accounts/login/', {
        'email': email,
        'password': 'StrongPassword123!'
    })
    assert_test(res_login.status_code == 302, "Student signs in successfully with password (HTTP 302)")
    assert_test(res_login.url == '/dashboard/', "Student routed to dashboard")

    # -------------------------------------------------------------
    # 5. API Candidate Registration (/api/candidate-signup/)
    # -------------------------------------------------------------
    print("\n🔹 Testing Candidate API Signup (/api/candidate-signup/)...")
    api_email = "api.candidate@skillcraft.ai"
    User.objects.filter(email=api_email).delete()

    api_payload = {
        'first_name': 'API',
        'last_name': 'Tester',
        'email': api_email,
        'password': 'ApiPassword123!',
        'confirm_password': 'ApiPassword123!',
        'phone_number': '+16505559999',
        'target_job_role': 'Full-Stack Engineer'
    }
    res_api = client.post('/api/candidate-signup/', json.dumps(api_payload), content_type='application/json')
    assert_test(res_api.status_code == 201, "API signup returns HTTP 201 Created")
    data = res_api.json()
    assert_test(data['status'] == 'success', "Response status is success")
    assert_test(data['data']['isVerified'] is True, "Response data confirms isVerified=True")
    assert_test(data['data']['redirectUrl'] == '/accounts/student/dashboard/', "Redirects to dashboard")

    api_user = User.objects.get(email=api_email)
    assert_test(api_user.is_verified is True, "API created user is verified in DB")

    # -------------------------------------------------------------
    # 6. Legacy /finish-signup Endpoint
    # -------------------------------------------------------------
    print("\n🔹 Testing /finish-signup Endpoint...")
    res_finish = client.get('/finish-signup/')
    assert_test(res_finish.status_code == 302, "/finish-signup automatically redirects (no holding page)")

    print("\n" + "=" * 65)
    print(f"📊 Test Results: {passed} Passed, {failed} Failed")
    print("=" * 65 + "\n")

    if failed > 0:
        sys.exit(1)

if __name__ == '__main__':
    run_tests()
