from django import forms
from .models import LiveClass


class LiveClassScheduleForm(forms.ModelForm):
    class Meta:
        model = LiveClass
        fields = [
            'course', 'module', 'provider', 'external_meeting_id',
            'title', 'description', 'scheduled_start_time', 'duration_minutes',
            'meeting_link', 'status',
        ]
        widgets = {
            'course': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'module': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'provider': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'external_meeting_id': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Optional Zoom / Teams meeting ID'}),
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'scheduled_start_time': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'duration_minutes': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'meeting_link': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'https://meet.google.com/xxx-xxxx-xxx'}),
            'status': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['provider'].required = False
        self.fields['external_meeting_id'].required = False

    def clean_provider(self):
        return self.cleaned_data.get('provider') or LiveClass.Provider.GOOGLE_MEET
