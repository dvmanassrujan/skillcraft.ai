from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from .models import CustomUser, StudentProfile, TrainerProfile


class StudentRegistrationForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Create strong password'}),
        validators=[validate_password]
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Confirm your password'})
    )
    first_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Last Name'})
    )
    phone_number = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Phone Number (Optional)'})
    )
    whatsapp_number = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'WhatsApp Number (Optional)'})
    )
    target_job_role = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Target Role e.g. AI Engineer, Python Dev'})
    )
    username = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Choose username (Optional)'})
    )

    class Meta:
        model = CustomUser
        fields = ['email', 'username', 'first_name', 'last_name', 'phone_number', 'whatsapp_number']
        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'name@example.com'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')

        # Auto-generate username from email if not provided
        email = cleaned_data.get('email')
        username = cleaned_data.get('username')
        if email and not username:
            base_uname = email.split('@')[0]
            clean_uname = base_uname
            counter = 1
            while CustomUser.objects.filter(username=clean_uname).exists():
                clean_uname = f"{base_uname}_{counter}"
                counter += 1
            cleaned_data['username'] = clean_uname

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        user.role = CustomUser.Role.STUDENT
        user.is_verified = True  # Instantly verified without OTP or email links
        user.is_active = True
        if not user.username:
            user.username = self.cleaned_data.get('username')
        if commit:
            user.save()
            profile, _ = StudentProfile.objects.get_or_create(user=user)
            target = self.cleaned_data.get('target_job_role')
            if target:
                profile.target_job_role = target
                profile.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control bg-dark text-white border-secondary',
            'placeholder': 'Enter your registered email',
            'autocomplete': 'username email',
            'id': 'studentEmail',
            'required': 'true'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control bg-dark text-white border-secondary',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
            'id': 'studentPassword',
            'required': 'true'
        })
    )


class TrainerLoginForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Trainer email address'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Trainer password'})
    )


TIMEZONE_CHOICES = [
    ('Asia/Kolkata', 'Asia/Kolkata (IST, UTC+05:30)'),
    ('UTC', 'UTC (Coordinated Universal Time)'),
    ('America/New_York', 'America/New_York (ET)'),
    ('America/Los_Angeles', 'America/Los_Angeles (PT)'),
    ('Europe/London', 'Europe/London (GMT/BST)'),
    ('Asia/Dubai', 'Asia/Dubai (GST, UTC+04:00)'),
    ('Asia/Singapore', 'Asia/Singapore (SGT, UTC+08:00)'),
    ('Australia/Sydney', 'Australia/Sydney (AEST/AEDT)'),
]


class StudentProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}))
    phone_number = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}))
    whatsapp_number = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': '+91 9876543210 (defaults to phone if blank)'}))
    whatsapp_opt_in = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))
    timezone = forms.ChoiceField(required=False, choices=TIMEZONE_CHOICES, widget=forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}))
    reminder_minutes_before = forms.IntegerField(required=False, min_value=5, max_value=1440, widget=forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}))
    profile_picture = forms.ImageField(required=False, widget=forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}))

    class Meta:
        model = StudentProfile
        fields = ['headline', 'education', 'target_job_role', 'github_url', 'linkedin_url', 'bio']
        widgets = {
            'headline': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'education': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'target_job_role': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'github_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'linkedin_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'bio': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
        }
