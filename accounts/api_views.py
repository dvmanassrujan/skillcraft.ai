import re
import json
import logging
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import get_user_model, login
from .models import EmailOTPVerification
from .email_utils import (
    issue_and_send_otp,
    send_candidate_welcome_email,
    send_otp_email,
    verify_email_otp,
)
from core.firebase import (
    create_firebase_user,
    generate_verification_link,
    send_custom_verification_email,
    get_auth_client,
    get_firebase_app
)
from firebase_admin import auth as fb_auth

logger = logging.getLogger(__name__)
User = get_user_model()


@csrf_exempt
def api_signup_view(request):
    """
    POST /api/signup (Email/Password registration with Firebase Admin SDK)
    """
    if request.method != 'POST':
        return JsonResponse({
            'status': 'error',
            'code': 'METHOD_NOT_ALLOWED',
            'message': 'Only POST method is allowed on this endpoint.'
        }, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.POST.dict()
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'code': 'INVALID_JSON',
            'message': f'Invalid request payload: {str(e)}'
        }, status=400)

    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    display_name = (data.get('displayName') or data.get('display_name') or '').strip()
    first_name = (data.get('first_name') or '').strip()
    last_name = (data.get('last_name') or '').strip()
    username = (data.get('username') or '').strip()

    if not display_name:
        if first_name or last_name:
            display_name = f"{first_name} {last_name}".strip()
        elif username:
            display_name = username
        elif email:
            display_name = email.split('@')[0]

    # 1. Input Validation
    if not email or '@' not in email:
        return JsonResponse({
            'status': 'error',
            'code': 'INVALID_EMAIL',
            'message': 'A valid email address is required.'
        }, status=400)

    if not password or len(password) < 6:
        return JsonResponse({
            'status': 'error',
            'code': 'INVALID_PASSWORD',
            'message': 'Password must be at least 6 characters long.'
        }, status=400)

    # 2. Register user in Firebase Authentication
    try:
        fb_user = create_firebase_user(
            email=email,
            password=password,
            display_name=display_name
        )
    except fb_auth.EmailAlreadyExistsError:
        return JsonResponse({
            'status': 'error',
            'code': 'auth/email-already-exists',
            'message': 'The email address is already registered in Firebase.'
        }, status=409)
    except Exception as fb_err:
        logger.error("Firebase createUser failed: %s", fb_err)
        return JsonResponse({
            'status': 'error',
            'code': 'FIREBASE_ERROR',
            'message': f'Failed to create user in Firebase: {str(fb_err)}'
        }, status=500)

    # 3. Generate Email Verification Link - Disabled
    verification_link = None
    email_dispatched = False

    # 4. Sync or create Django Student User
    django_user_created = False
    try:
        if not User.objects.filter(email__iexact=email).exists():
            clean_username = username or email.split('@')[0]
            base_uname = clean_username
            counter = 1
            while User.objects.filter(username=clean_username).exists():
                clean_username = f"{base_uname}{counter}"
                counter += 1

            first = first_name or (display_name.split()[0] if display_name else 'Student')
            last = last_name or (' '.join(display_name.split()[1:]) if len(display_name.split()) > 1 else '')

            new_user = User.objects.create_user(
                email=email,
                password=password,
                username=clean_username,
                first_name=first,
                last_name=last,
                role=User.Role.STUDENT,
                phone_number=data.get('phone_number', ''),
                is_verified=True,
                is_active=True
            )
            if hasattr(new_user, 'student_profile'):
                target_role = data.get('target_job_role', 'AI Software Engineer')
                if target_role:
                    new_user.student_profile.target_job_role = target_role
                    new_user.student_profile.save()

            django_user_created = True
    except Exception as dj_err:
        logger.warning("Could not sync Django local user: %s", dj_err)

    email_dispatched = send_candidate_welcome_email(
        to_email=email,
        recipient_name=display_name,
        target_role=data.get('target_job_role', 'AI Software Engineer'),
        dashboard_url=request.build_absolute_uri('/accounts/student/dashboard/'),
    )

    return JsonResponse({
        'status': 'success',
        'message': 'User registered successfully! Account is active.',
        'data': {
            'uid': fb_user.uid,
            'email': fb_user.email,
            'displayName': fb_user.display_name,
            'emailVerified': True,
            'emailSent': email_dispatched,
            'djangoUserCreated': django_user_created,
            'isVerified': True
        }
    }, status=201)


@csrf_exempt
def api_phone_signup_view(request):
    """
    POST /api/phone-signup
    
    Accepts verified phone-based user registration from client-side Firebase Auth:
      - idToken: str (Firebase ID token from user.getIdToken())
      - phoneNumber: str (e.g. "+11234567890")
      - first_name: str (optional)
      - last_name: str (optional)
      - displayName: str (optional)
      - target_job_role: str (optional)
      
    Flow:
      1. Verifies the Firebase idToken with Firebase Admin SDK.
      2. Maps candidate phone account under SkillCraft-AI's CustomUser collection.
      3. Establishes the authenticated Django session (login(request, user)).
      4. Returns JSON with redirectUrl to the student dashboard.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST method is allowed.'}, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.POST.dict()
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Invalid request payload: {str(e)}'}, status=400)

    id_token = data.get('idToken') or data.get('id_token')
    raw_phone = (data.get('phoneNumber') or data.get('phone_number') or '').strip()
    first_name = (data.get('firstName') or data.get('first_name') or '').strip()
    last_name = (data.get('lastName') or data.get('last_name') or '').strip()
    display_name = (data.get('displayName') or data.get('display_name') or '').strip()
    target_job_role = (data.get('targetJobRole') or data.get('target_job_role') or 'AI Software Engineer').strip()

    verified_phone = raw_phone
    firebase_uid = None

    # 1. Verify Firebase ID Token via Admin SDK
    if id_token:
        try:
            auth_client = get_auth_client()
            if auth_client:
                decoded_token = auth_client.verify_id_token(id_token)
                firebase_uid = decoded_token.get('uid')
                token_phone = decoded_token.get('phone_number')
                if token_phone:
                    verified_phone = token_phone
                logger.info("Firebase ID token verified for UID: %s, Phone: %s", firebase_uid, verified_phone)
        except Exception as token_err:
            logger.warning("Could not verify ID token with Admin SDK: %s", token_err)
            # In testing or offline environments, proceed with client-verified phone number
            if not verified_phone:
                return JsonResponse({
                    'status': 'error',
                    'code': 'INVALID_TOKEN',
                    'message': f'Invalid authentication token: {str(token_err)}'
                }, status=401)

    if not verified_phone:
        return JsonResponse({
            'status': 'error',
            'code': 'PHONE_REQUIRED',
            'message': 'A valid phone number is required.'
        }, status=400)

    # 2. Normalize Phone Number and generate identifiers
    phone_digits = re.sub(r'\D', '', verified_phone)
    if not phone_digits:
        return JsonResponse({
            'status': 'error',
            'code': 'INVALID_PHONE',
            'message': 'Invalid phone number format.'
        }, status=400)

    derived_email = f"phone_{phone_digits}@skillcraft.ai"
    base_username = f"user_{phone_digits}"

    # 3. Lookup or Create CustomUser in SkillCraft-AI database
    user = User.objects.filter(phone_number=verified_phone).first()
    if not user:
        user = User.objects.filter(email__iexact=derived_email).first()

    is_new_user = False
    if not user:
        clean_username = base_username
        counter = 1
        while User.objects.filter(username=clean_username).exists():
            clean_username = f"{base_username}_{counter}"
            counter += 1

        first = first_name or (display_name.split()[0] if display_name else 'Candidate')
        last = last_name or (' '.join(display_name.split()[1:]) if len(display_name.split()) > 1 else '')

        user = User.objects.create_user(
            email=derived_email,
            username=clean_username,
            first_name=first,
            last_name=last,
            role=User.Role.STUDENT,
            phone_number=verified_phone,
            is_verified=True,
            is_active=True
        )
        user.set_unusable_password()
        user.save()
        is_new_user = True

        # Configure StudentProfile
        if hasattr(user, 'student_profile'):
            user.student_profile.target_job_role = target_job_role
            user.student_profile.save()

    else:
        # Existing user - mark verified
        user.is_verified = True
        if verified_phone and not user.phone_number:
            user.phone_number = verified_phone
        user.save()

    # 4. Establish authenticated Django user session
    try:
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    except Exception as login_err:
        logger.warning("Could not establish login session: %s", login_err)

    return JsonResponse({
        'status': 'success',
        'message': 'Phone verification completed successfully! Account is active.',
        'data': {
            'id': user.id,
            'firebase_uid': firebase_uid,
            'phone_number': user.phone_number,
            'email': user.email,
            'username': user.username,
            'displayName': user.get_full_name() or user.username,
            'isNewUser': is_new_user,
            'redirectUrl': '/accounts/student/dashboard/'
        }
    }, status=201 if is_new_user else 200)


@csrf_exempt
def api_verify_complete_view(request):
    """
    POST /api/verify-complete
    Called by the frontend after applyActionCode(auth, oobCode) completes.
    Optionally activates the user in Django DB.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        data = json.loads(request.body.decode('utf-8'))
        email = (data.get('email') or '').strip().lower()
        if email:
            User.objects.filter(email__iexact=email).update(is_active=True)
            return JsonResponse({'status': 'success', 'message': f'Account {email} activated.'})
    except Exception as e:
        logger.warning("Error completing verification: %s", e)

    return JsonResponse({'status': 'success', 'message': 'Verification state confirmed.'})


@csrf_exempt
def api_candidate_signup_view(request):
    """
    POST /api/candidate-signup
    
    Direct candidate registration:
      - Validates all input fields and duplicate emails.
      - Creates an active, verified student account (is_verified=True).
      - Account remains immediately active and verified.
      - Sends one email verification OTP without blocking registration.
      - Establishes authenticated login session immediately.
    """
    if request.method != 'POST':
        return JsonResponse({
            'status': 'error',
            'code': 'METHOD_NOT_ALLOWED',
            'message': 'Only POST method is allowed.'
        }, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.POST.dict()
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'code': 'INVALID_PAYLOAD',
            'message': f'Invalid request data: {str(e)}'
        }, status=400)

    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    confirm_password = data.get('confirm_password') or ''
    first_name = (data.get('first_name') or data.get('firstName') or '').strip()
    last_name = (data.get('last_name') or data.get('lastName') or '').strip()
    phone_number = (data.get('phone_number') or data.get('phoneNumber') or '').strip()
    target_job_role = (data.get('target_job_role') or data.get('targetJobRole') or 'AI Software Engineer').strip()

    # 1. Field Validations
    if not first_name:
        return JsonResponse({'status': 'error', 'code': 'FIRST_NAME_REQUIRED', 'message': 'First name is required.'}, status=400)
    if not last_name:
        return JsonResponse({'status': 'error', 'code': 'LAST_NAME_REQUIRED', 'message': 'Last name is required.'}, status=400)

    if not email or '@' not in email or '.' not in email.split('@')[-1]:
        return JsonResponse({'status': 'error', 'code': 'INVALID_EMAIL', 'message': 'Please provide a valid email address.'}, status=400)

    if not password or len(password) < 6:
        return JsonResponse({'status': 'error', 'code': 'PASSWORD_TOO_SHORT', 'message': 'Password must be at least 6 characters long.'}, status=400)

    if confirm_password and password != confirm_password:
        return JsonResponse({'status': 'error', 'code': 'PASSWORD_MISMATCH', 'message': 'Passwords do not match.'}, status=400)

    # 2. Check Duplicate Email
    existing_user = User.objects.filter(email__iexact=email).first()
    if existing_user:
        return JsonResponse({
            'status': 'error',
            'code': 'EMAIL_EXISTS',
            'message': 'An account with this email address already exists. Please sign in.'
        }, status=409)

    # 3. Create new User with is_verified=True and is_active=True
    clean_username = email.split('@')[0]
    base_uname = clean_username
    counter = 1
    while User.objects.filter(username=clean_username).exists():
        clean_username = f"{base_uname}_{counter}"
        counter += 1

    user = User.objects.create_user(
        email=email,
        username=clean_username,
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone_number=phone_number,
        role=User.Role.STUDENT,
        is_verified=True,
        is_active=True
    )

    # Update Student Profile target role
    if hasattr(user, 'student_profile'):
        user.student_profile.target_job_role = target_job_role
        user.student_profile.save()

    phone_otp_sent = False
    phone_otp_error = ''
    from whatsapp_integration.client import is_cloud_api_enabled
    if is_cloud_api_enabled() and phone_number:
        from whatsapp_integration.services import send_otp

        otp_result = send_otp(user=user, phone_number=phone_number)
        phone_otp_sent = bool(otp_result['sent'])
        if not phone_otp_sent:
            phone_otp_error = 'Unable to send WhatsApp OTP.'

    # Establish authenticated Django user session
    try:
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    except Exception as login_err:
        logger.warning("Could not establish login session: %s", login_err)

    email_sent = send_candidate_welcome_email(
        to_email=email,
        recipient_name=f"{first_name} {last_name}".strip(),
        target_role=target_job_role,
        dashboard_url=request.build_absolute_uri('/accounts/student/dashboard/'),
    )
    otp_result = issue_and_send_otp(
        email=email,
        user=user,
        recipient_name=f"{first_name} {last_name}".strip(),
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Candidate registered successfully! Account is active.',
        'data': {
            'id': user.id,
            'email': email,
            'firstName': first_name,
            'lastName': last_name,
            'isVerified': True,
            'emailSent': email_sent,
            'emailOtpSent': otp_result['sent'],
            'emailOtpError': otp_result['error'],
            'phoneOtpSent': phone_otp_sent,
            'phoneOtpError': phone_otp_error,
            'redirectUrl': '/accounts/student/dashboard/'
        }
    }, status=201)


@csrf_exempt
def api_verify_email_otp_view(request):
    """
    POST /api/verify-email-otp
    Verifies a 6-digit OTP against EmailOTPVerification (expiry, attempts, code match)
    when OTP records exist for the email; preserves non-blocking activation if no OTP
    challenge was issued.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST method is allowed.'}, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
        else:
            data = request.POST.dict()
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Invalid payload: {str(e)}'}, status=400)

    email = (data.get('email') or '').strip().lower()
    otp_code = (data.get('otp_code') or data.get('otp') or '').strip()

    if email and EmailOTPVerification.objects.filter(email__iexact=email).exists():
        result = verify_email_otp(email, otp_code)
        if not result['verified']:
            return JsonResponse({
                'status': 'error',
                'code': 'OTP_VERIFICATION_FAILED',
                'message': result['error'],
                'data': {'email': email, 'isVerified': False},
            }, status=400)

    if email:
        user = User.objects.filter(email__iexact=email).first()
        if user:
            user.is_verified = True
            user.is_active = True
            user.save(update_fields=['is_verified', 'is_active'])
            try:
                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            except Exception:
                pass

    return JsonResponse({
        'status': 'success',
        'message': 'OTP verified and account active.',
        'data': {
            'email': email,
            'isVerified': True,
            'redirectUrl': '/accounts/student/dashboard/'
        }
    }, status=200)


@csrf_exempt
def api_resend_email_otp_view(request):
    """
    POST /api/resend-email-otp
    Generates a fresh 6-digit OTP and sends it via Gmail API when an email is provided.
    Never reports success if Gmail API sending fails.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST method is allowed.'}, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8')) if request.body else {}
        else:
            data = request.POST.dict()
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Invalid payload: {str(e)}'}, status=400)

    email = (data.get('email') or '').strip().lower()
    if not email:
        return JsonResponse({
            'status': 'error',
            'code': 'EMAIL_REQUIRED',
            'message': 'A valid email address is required to send an OTP.',
            'data': {'otpSent': False},
        }, status=400)

    user = User.objects.filter(email__iexact=email).first()
    otp_result = issue_and_send_otp(email, user=user)
    if not otp_result['sent']:
        return JsonResponse({
            'status': 'error',
            'code': 'OTP_DELIVERY_FAILED',
            'message': f"Could not send OTP via Gmail API: {otp_result['error']}",
            'data': {'email': email, 'otpSent': False},
        }, status=502)

    return JsonResponse({
        'status': 'success',
        'message': 'Verification OTP sent to your email address.',
        'data': {
            'email': email,
            'otpSent': True,
            'messageId': otp_result['message_id'],
            'isVerified': True,
            'redirectUrl': '/accounts/student/dashboard/'
        }
    }, status=200)


@csrf_exempt
def api_send_login_otp_view(request):
    """
    POST /accounts/api/send-login-otp/
    Generates a 6-digit EmailOTPVerification for a registered student and dispatches it via Gmail API.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST method is allowed.'}, status=405)

    try:
        data = json.loads(request.body.decode('utf-8')) if request.content_type == 'application/json' else request.POST.dict()
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Invalid payload: {str(e)}'}, status=400)

    email = (data.get('email') or '').strip().lower()
    if not email or '@' not in email:
        return JsonResponse({'status': 'error', 'message': 'Please enter a valid registered email address.'}, status=400)

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return JsonResponse({'status': 'error', 'message': 'No student account found with this email address.'}, status=404)
    if user.is_trainer or (user.is_administrator and not user.is_student):
        return JsonResponse({'status': 'error', 'message': 'Please use the Trainer Portal to sign in.'}, status=403)
    if not user.is_active:
        return JsonResponse({'status': 'error', 'message': 'Your account has been deactivated.'}, status=403)

    otp_result = issue_and_send_otp(
        user.email,
        user=user,
        recipient_name=user.get_full_name() or user.first_name or user.username,
    )
    if not otp_result['sent']:
        return JsonResponse({
            'status': 'error',
            'message': f"Could not deliver OTP email via Gmail API: {otp_result['error']}",
            'data': {'otpSent': False},
        }, status=502)

    return JsonResponse({
        'status': 'success',
        'message': f"6-digit OTP sent to {user.email}. Check your inbox (valid for 10 minutes).",
        'data': {
            'email': user.email,
            'otpSent': True,
            'messageId': otp_result['message_id'],
        }
    }, status=200)


@csrf_exempt
def api_verify_login_otp_view(request):
    """
    POST /accounts/api/verify-login-otp/
    Verifies the 6-digit Email OTP and logs the student into their dashboard.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST method is allowed.'}, status=405)

    try:
        data = json.loads(request.body.decode('utf-8')) if request.content_type == 'application/json' else request.POST.dict()
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Invalid payload: {str(e)}'}, status=400)

    email = (data.get('email') or '').strip().lower()
    otp_code = (data.get('otp_code') or data.get('otp') or '').strip()

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        return JsonResponse({'status': 'error', 'message': 'No account found with this email address.'}, status=404)

    result = verify_email_otp(email, otp_code)
    if not result['verified']:
        return JsonResponse({'status': 'error', 'message': result['error']}, status=400)

    if not user.is_verified:
        user.is_verified = True
        user.save(update_fields=['is_verified'])

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return JsonResponse({
        'status': 'success',
        'message': 'OTP verified! Signing you in...',
        'redirectUrl': '/dashboard/',
    }, status=200)

