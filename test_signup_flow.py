#!/usr/bin/env python3
"""
Automated Integration Test Script: Custom Firebase Signup & Verification Flow
Platform: SkillCraft-AI LMS
Author: SkillCraft-AI Core Team

This script automates:
1. Generation of unique mock credentials (email, password, displayName).
2. Dispatch of a POST request to the local backend /api/signup endpoint.
3. Assertion that the user was created (HTTP 200 or 201).
4. Extraction and display of the Firebase verification link and local finish-signup link.
"""

import sys
import time
import json
import urllib.parse
import requests

DEFAULT_URL = "http://127.0.0.1:8000/api/signup"


def check_server(url: str, timeout: int = 3) -> bool:
    """Checks if the local backend server is reachable."""
    parsed = urllib.parse.urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}/"
    try:
        r = requests.get(base, timeout=timeout)
        return r.status_code in [200, 301, 302, 404]
    except Exception:
        return False


def run_test(endpoint: str = DEFAULT_URL):
    timestamp = int(time.time())
    mock_email = f"testuser_{timestamp}@example.com"
    mock_password = f"SkillCraft!{timestamp}"
    mock_name = f"Test Learner {timestamp}"

    print("\n" + "=" * 70)
    print("🚀 SkillCraft-AI: Running Automated Signup Integration Test")
    print("=" * 70)
    print(f"📡 Target Endpoint: {endpoint}")
    print(f"👤 Mock User Email: {mock_email}")
    print(f"🔑 Mock Password:   {mock_password}")
    print(f"🏷️  Display Name:    {mock_name}")
    print("-" * 70)

    # 1. Health check
    if not check_server(endpoint):
        print("⚠️ Warning: Local server does not appear to be responding.")
        print("   Ensure Django or Node auth server is running (e.g. python manage.py runserver).")
        print("   Attempting POST request anyway...\n")

    payload = {
        "email": mock_email,
        "password": mock_password,
        "displayName": mock_name,
        "first_name": "Test",
        "last_name": f"Learner{timestamp}",
        "phone_number": "+15550192834",
        "target_job_role": "AI Engineer"
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    # 2. Send POST request
    start_time = time.time()
    try:
        response = requests.post(endpoint, json=payload, headers=headers, timeout=15)
        elapsed = time.time() - start_time
    except requests.exceptions.ConnectionError:
        print(f"\n❌ Connection Error: Could not connect to {endpoint}")
        print("   Please start your server with:")
        print("   ./venv/bin/python manage.py runserver 127.0.0.1:8000\n")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Request failed with error: {e}")
        sys.exit(1)

    print(f"📥 Received Response in {elapsed:.2f}s | HTTP Status: {response.status_code}")

    # 3. Assertions
    if response.status_code not in [200, 201]:
        print(f"\n❌ Test Failed: Expected HTTP 200 or 201, got {response.status_code}")
        print(f"Response Body:\n{response.text}")
        sys.exit(1)

    try:
        data = response.json()
    except json.JSONDecodeError:
        print(f"\n❌ Test Failed: Response is not valid JSON:\n{response.text}")
        sys.exit(1)

    assert data.get("status") == "success", f"Expected status 'success', got {data.get('status')}"
    user_data = data.get("data", {})
    uid = user_data.get("uid")
    verification_link = user_data.get("debugVerificationLink")

    assert uid, "Firebase UID was not returned in response"

    print("\n✅ ASSERTION PASSED: User successfully registered in Firebase Admin Auth!")
    print(f"   • Firebase UID:  {uid}")
    print(f"   • User Email:    {user_data.get('email')}")
    print(f"   • Display Name:  {user_data.get('displayName')}")
    print(f"   • Email Sent:    {user_data.get('emailSent')}")
    print(f"   • Django Synced: {user_data.get('djangoUserCreated')}")

    # 4. Extract and format verification links
    local_finish_url = None
    if verification_link:
        parsed_link = urllib.parse.urlparse(verification_link)
        query_params = urllib.parse.parse_qs(parsed_link.query)

        # Firebase deep links usually wrap the target inside 'link' query parameter
        inner_link = query_params.get("link", [None])[0]
        oob_code = None
        api_key = None

        if inner_link:
            inner_parsed = urllib.parse.urlparse(inner_link)
            inner_query = urllib.parse.parse_qs(inner_parsed.query)
            oob_code = inner_query.get("oobCode", [None])[0]
            api_key = inner_query.get("apiKey", [None])[0]
        else:
            oob_code = query_params.get("oobCode", [None])[0]
            api_key = query_params.get("apiKey", [None])[0]

        if oob_code:
            api_key_str = f"&apiKey={api_key}" if api_key else ""
            local_finish_url = f"http://127.0.0.1:8000/finish-signup?oobCode={oob_code}{api_key_str}"

    print("\n" + "=" * 70)
    print("🔗 GENERATED VERIFICATION LINKS")
    print("=" * 70)

    if verification_link:
        print("\n1️⃣  RAW FIREBASE VERIFICATION LINK (Dispatched in branded email):")
        print(f"    {verification_link}")

    if local_finish_url:
        print("\n2️⃣  DIRECT LOCAL WEB TEST LINK (Opens local frontend /finish-signup):")
        print(f"    {local_finish_url}")

    print("\n" + "=" * 70)
    print("🎉 SUCCESS: Custom Signup & Verification Integration Test PASSED!")
    print("=" * 70 + "\n")

    return {
        "status": "success",
        "uid": uid,
        "email": mock_email,
        "verification_link": verification_link,
        "local_finish_url": local_finish_url
    }


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    run_test(url)
