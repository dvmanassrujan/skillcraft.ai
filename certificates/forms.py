from django import forms

from .models import CertificateRequirement


class CertificateRequirementForm(forms.ModelForm):
    class Meta:
        model = CertificateRequirement
        fields = [
            'is_enabled',
            'required_lesson_completion_percentage',
            'require_mandatory_assignments',
            'minimum_quiz_score',
            'require_final_assessment',
            'require_final_project_approval',
        ]
        widgets = {
            'required_lesson_completion_percentage': forms.NumberInput(attrs={'min': 0, 'max': 100, 'step': '0.01'}),
            'minimum_quiz_score': forms.NumberInput(attrs={'min': 0, 'max': 100, 'step': '0.01'}),
        }
