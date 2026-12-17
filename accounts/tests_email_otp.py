import json
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from accounts.models import StudentProfile, TrainerProfile

User = get_user_model()


class DirectCandidateAuthenticationTests(TestCase):
    """
    Tests verifying that SMS/OTP and Email verification are completely disabled.
    Candidates register and are immediately verified, active, and can log in without verification hurdles.
    """
    def setUp(self):
        self.client = Client()
        self.signup_url = '/api/candidate-signup/'
        self.verify_url = '/api/verify-email-otp/'
        self.resend_url = '/api/resend-email-otp/'
        self.login_url = reverse('accounts:login')

    def test_01_candidate_signup_instant_verification(self):
        """Test candidate registration creates immediately verified & active account with no OTP required."""
        payload = {
            'first_name': 'Sarah',
            'last_name': 'Connor',
            'email': 'sarah.connor@example.com',
            'phone_number': '+14155552671',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
            'target_job_role': 'AI Software Engineer'
        }
        response = self.client.post(self.signup_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['data']['email'], 'sarah.connor@example.com')
        self.assertTrue(data['data']['isVerified'])

        # Check DB user - must be verified and active immediately
        user = User.objects.get(email='sarah.connor@example.com')
        self.assertTrue(user.is_verified)
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password('SecurePassword123!'))
        self.assertEqual(user.first_name, 'Sarah')
        self.assertEqual(user.student_profile.target_job_role, 'AI Software Engineer')

    def test_02_candidate_signup_validation_failures(self):
        """Test input validations: missing name, invalid email, password mismatch."""
        # Missing first name
        res = self.client.post(self.signup_url, json.dumps({
            'first_name': '',
            'last_name': 'Test',
            'email': 'valid@example.com',
            'password': 'password123'
        }), content_type='application/json')
        self.assertEqual(res.status_code, 400)

        # Invalid email
        res = self.client.post(self.signup_url, json.dumps({
            'first_name': 'First',
            'last_name': 'Test',
            'email': 'invalid-email-string',
            'password': 'password123'
        }), content_type='application/json')
        self.assertEqual(res.status_code, 400)

        # Password mismatch
        res = self.client.post(self.signup_url, json.dumps({
            'first_name': 'First',
            'last_name': 'Test',
            'email': 'mismatch@example.com',
            'password': 'password123',
            'confirm_password': 'different_password'
        }), content_type='application/json')
        self.assertEqual(res.status_code, 400)

    def test_03_verification_endpoints_return_success_without_blocking(self):
        """Test that legacy verification endpoints return instant success and do not block the user."""
        email = 'verify.test@example.com'
        user = User.objects.create_user(
            email=email,
            username='verify_test',
            password='Password123!',
            first_name='Alex',
            role=User.Role.STUDENT
        )
        self.assertTrue(user.is_verified)

        res = self.client.post(self.verify_url, json.dumps({
            'email': email,
            'otp_code': '123456'
        }), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['data']['isVerified'])

        res_resend = self.client.post(self.resend_url, json.dumps({
            'email': email
        }), content_type='application/json')
        self.assertEqual(res_resend.status_code, 200)

    def test_04_duplicate_email_rejected(self):
        """Test duplicate registration returns 409 Conflict."""
        email = 'already.registered@example.com'
        User.objects.create_user(
            email=email,
            username='verified_user',
            password='Password123!'
        )

        res = self.client.post(self.signup_url, json.dumps({
            'first_name': 'Copy',
            'last_name': 'Cat',
            'email': email,
            'password': 'NewPassword123!'
        }), content_type='application/json')
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()['code'], 'EMAIL_EXISTS')

    def test_05_student_login_validation(self):
        """Test student sign in rules: unregistered email, trainer account, incorrect password, success."""
        # 1. Unregistered email
        res = self.client.post(self.login_url, {'email': 'nonexistent@example.com', 'password': 'password'})
        self.assertContains(res, 'No account found with this email address')

        # 2. Trainer account trying to log in at student login
        trainer_email = 'instructor@skillcraft.com'
        User.objects.create_user(
            email=trainer_email,
            username='trainer_u',
            password='TrainerPassword123!',
            role=User.Role.TRAINER
        )
        res = self.client.post(self.login_url, {'email': trainer_email, 'password': 'TrainerPassword123!'})
        self.assertContains(res, 'Instructor/Trainer')

        # 3. Incorrect password
        student_email = 'active.student@example.com'
        User.objects.create_user(
            email=student_email,
            username='good_student',
            password='ValidPassword123!',
            role=User.Role.STUDENT
        )
        res = self.client.post(self.login_url, {'email': student_email, 'password': 'WrongPassword!'})
        self.assertContains(res, 'Incorrect password')

        # 4. Correct student credentials -> logs in and redirects immediately
        res = self.client.post(self.login_url, {'email': student_email, 'password': 'ValidPassword123!'})
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, '/dashboard/')
