from django import forms
from .models import ContactInquiry, SiteConfiguration


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactInquiry
        fields = ['name', 'email', 'phone', 'subject', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Your Full Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Your Email Address'}),
            'phone': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Your Phone Number (Optional)'}),
            'subject': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Inquiry Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4, 'placeholder': 'How can our mentorship team help you?'}),
        }


class SiteConfigurationForm(forms.ModelForm):
    class Meta:
        model = SiteConfiguration
        fields = [
            'institute_name',
            'institute_tagline',
            'institute_address',
            'google_maps_url',
            'google_maps_embed_url',
            'official_email',
            'support_email',
            'phone_number',
            'whatsapp_number',
            'trainer_name',
            'trainer_title',
            'trainer_location',
            'trainer_summary',
            'trainer_mentoring_experience',
            'trainer_certifications',
            'trainer_internships',
            'trainer_hackathons',
            'trainer_achievements',
            'trainer_linkedin_url',
            'trainer_github_url',
            'trainer_portfolio_url',
            'instagram_url',
            'youtube_url',
            'facebook_url',
        ]
        widgets = {
            'institute_name': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'institute_tagline': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'institute_address': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'google_maps_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'google_maps_embed_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'official_email': forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'support_email': forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'whatsapp_number': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_name': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_location': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_summary': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'trainer_mentoring_experience': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'trainer_certifications': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'Optional: List verified certifications (one per line)'}),
            'trainer_internships': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'Optional: List verified internships'}),
            'trainer_hackathons': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'Optional: List verified hackathons'}),
            'trainer_achievements': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'Optional: List verified achievements'}),
            'trainer_linkedin_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_github_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'trainer_portfolio_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'instagram_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'youtube_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'facebook_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
        }
