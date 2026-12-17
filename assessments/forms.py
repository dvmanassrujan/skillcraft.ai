from django import forms
from .models import (
    AssignmentSubmission,
    Assignment,
    Quiz,
    QuizQuestion,
    PracticalProject,
    StudentProjectSubmission,
)


class AssignmentCreateForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = [
            'course', 'module', 'title', 'instructions',
            'evaluation_criteria', 'reference_file', 'due_date',
            'release_at', 'release_days_after_enrollment',
            'max_marks', 'allow_resubmission',
        ]
        widgets = {
            'course': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'module': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'instructions': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'evaluation_criteria': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'reference_file': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'due_date': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'release_at': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'release_days_after_enrollment': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'max_marks': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'allow_resubmission': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['release_days_after_enrollment'].required = False

    def clean_release_days_after_enrollment(self):
        return self.cleaned_data.get('release_days_after_enrollment') or 0


class AssignmentSubmissionForm(forms.ModelForm):
    class Meta:
        model = AssignmentSubmission
        fields = ['submission_text', 'github_url', 'submitted_file']
        widgets = {
            'submission_text': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 5, 'placeholder': 'Paste your solution, architecture explanation, or code snippet here...'}),
            'github_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'https://github.com/username/repository'}),
            'submitted_file': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
        }


class GradeSubmissionForm(forms.ModelForm):
    class Meta:
        model = AssignmentSubmission
        fields = ['marks_obtained', 'trainer_feedback', 'resubmission_requested']
        widgets = {
            'marks_obtained': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 0}),
            'trainer_feedback': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'resubmission_requested': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, max_marks=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_marks = max_marks if max_marks is not None else getattr(getattr(self.instance, 'assignment', None), 'max_marks', 100)
        self.fields['marks_obtained'].required = False
        self.fields['marks_obtained'].widget.attrs['max'] = self.max_marks

    def clean(self):
        cleaned = super().clean()
        marks = cleaned.get('marks_obtained')
        resub = cleaned.get('resubmission_requested')
        feedback = (cleaned.get('trainer_feedback') or '').strip()

        if marks is not None:
            if marks < 0:
                self.add_error('marks_obtained', 'Marks cannot be negative.')
            elif self.max_marks is not None and marks > self.max_marks:
                self.add_error('marks_obtained', f'Marks cannot exceed maximum marks ({self.max_marks}).')
        elif not resub:
            self.add_error('marks_obtained', 'Enter marks obtained or check Request Resubmission.')

        if resub and not feedback:
            self.add_error('trainer_feedback', 'Please provide clear trainer feedback explaining what to revise for resubmission.')
        return cleaned


class QuizCreateForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = [
            'course', 'module', 'title', 'description',
            'pass_percentage', 'time_limit_minutes', 'is_diagnostic',
            'release_at', 'release_days_after_enrollment',
        ]
        widgets = {
            'course': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'module': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'pass_percentage': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 1, 'max': 100}),
            'time_limit_minutes': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 1, 'max': 300}),
            'is_diagnostic': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'release_at': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'release_days_after_enrollment': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['release_days_after_enrollment'].required = False
        self.fields['module'].required = False

    def clean_release_days_after_enrollment(self):
        return self.cleaned_data.get('release_days_after_enrollment') or 0

    def clean_pass_percentage(self):
        val = self.cleaned_data.get('pass_percentage') or 60
        return max(1, min(100, val))

    def clean_time_limit_minutes(self):
        val = self.cleaned_data.get('time_limit_minutes') or 20
        return max(1, min(300, val))


class QuizQuestionForm(forms.ModelForm):
    class Meta:
        model = QuizQuestion
        fields = [
            'question_text', 'option_a', 'option_b', 'option_c', 'option_d',
            'correct_option', 'explanation', 'topic_tag', 'marks', 'order',
        ]
        widgets = {
            'question_text': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'option_a': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'option_b': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'option_c': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'option_d': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'correct_option': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'explanation': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2}),
            'topic_tag': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'e.g. Decorators, SQL Joins'}),
            'marks': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 1}),
            'order': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'min': 1}),
        }


class PracticalProjectForm(forms.ModelForm):
    class Meta:
        model = PracticalProject
        fields = ['course', 'domain', 'title', 'description', 'deliverables', 'due_date', 'max_marks']
        widgets = {
            'course': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'domain': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'deliverables': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'due_date': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'max_marks': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
        }


class StudentProjectSubmissionForm(forms.ModelForm):
    class Meta:
        model = StudentProjectSubmission
        fields = ['github_url', 'solution_notes', 'artifact_file']
        widgets = {
            'github_url': forms.URLInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'https://github.com/username/project-repo'}),
            'solution_notes': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4, 'placeholder': 'Summarize implementation, model metrics, and deployment notes...'}),
            'artifact_file': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
        }

