import json
from django import forms
from .models import Course, Module, Lesson, ComboPackage, CourseReview


def _parse_list_input(val):
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return []
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
        return [line.strip().lstrip('-*•0123456789. ') for line in val.replace(',', '\n').split('\n') if line.strip()]
    return []


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = [
            'title', 'category', 'tagline', 'description', 'thumbnail',
            'price', 'duration_hours', 'difficulty', 'learning_format',
            'access_duration_days', 'max_capacity', 'waitlist_acceptance_hours',
            'min_completion_for_review',
            'learning_objectives', 'skills_covered', 'prerequisites',
            'prerequisite_courses', 'required_skill_level', 'prerequisite_skills',
            'final_outcome', 'final_project', 'content_status',
            'completion_lesson_weight', 'completion_assignment_weight',
            'completion_quiz_weight', 'completion_project_weight',
            'completion_assessment_weight',
            'is_published', 'is_featured'
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'category': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'tagline': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'thumbnail': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'price': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'step': '0.01'}),
            'duration_hours': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'difficulty': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'learning_format': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'access_duration_days': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Leave blank for lifetime'}),
            'max_capacity': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': 'Blank = unlimited seats'}),
            'waitlist_acceptance_hours': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'min_completion_for_review': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'learning_objectives': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'JSON list or comma separated points'}),
            'skills_covered': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2, 'placeholder': 'Comma-separated verified skills'}),
            'prerequisites': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2}),
            'prerequisite_courses': forms.SelectMultiple(attrs={'class': 'form-select bg-dark text-white border-secondary', 'size': 4}),
            'required_skill_level': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'prerequisite_skills': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2, 'placeholder': 'Comma-separated foundational skills'}),
            'final_outcome': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'final_project': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'content_status': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'completion_lesson_weight': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'completion_assignment_weight': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'completion_quiz_weight': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'completion_project_weight': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'completion_assessment_weight': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_featured': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['learning_format'].required = False
        self.fields['waitlist_acceptance_hours'].required = False
        self.fields['min_completion_for_review'].required = False

    def clean_min_completion_for_review(self):
        return self.cleaned_data.get('min_completion_for_review') or 0

    def clean_learning_format(self):
        return self.cleaned_data.get('learning_format') or 'HYBRID'

    def clean_waitlist_acceptance_hours(self):
        return self.cleaned_data.get('waitlist_acceptance_hours') or 24

    def clean_learning_objectives(self):
        return _parse_list_input(self.cleaned_data.get('learning_objectives'))

    def clean_skills_covered(self):
        return _parse_list_input(self.cleaned_data.get('skills_covered'))

    def clean_prerequisite_skills(self):
        return _parse_list_input(self.cleaned_data.get('prerequisite_skills'))

    def clean(self):
        cleaned = super().clean()
        weight_fields = [
            'completion_lesson_weight',
            'completion_assignment_weight',
            'completion_quiz_weight',
            'completion_project_weight',
            'completion_assessment_weight',
        ]
        total = sum(int(cleaned.get(field) or 0) for field in weight_fields)
        if total != 100:
            raise forms.ValidationError("Completion weights must total exactly 100%.")
        return cleaned


class ModuleForm(forms.ModelForm):
    class Meta:
        model = Module
        fields = [
            'title', 'description', 'order', 'level', 'topics',
            'learning_objectives', 'prerequisites', 'content_status',
            'is_published', 'release_mode', 'release_at',
            'release_days_after_enrollment',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'order': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'level': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'topics': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4, 'placeholder': 'JSON list or comma separated topics'}),
            'learning_objectives': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'JSON list or comma separated objectives'}),
            'prerequisites': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2}),
            'content_status': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'release_mode': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'release_at': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'release_days_after_enrollment': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['release_mode'].required = False
        self.fields['release_days_after_enrollment'].required = False

    def clean_release_mode(self):
        return self.cleaned_data.get('release_mode') or Module.ReleaseMode.IMMEDIATE

    def clean_release_days_after_enrollment(self):
        return self.cleaned_data.get('release_days_after_enrollment') or 0

    def clean_topics(self):
        return _parse_list_input(self.cleaned_data.get('topics'))

    def clean_learning_objectives(self):
        return _parse_list_input(self.cleaned_data.get('learning_objectives'))


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = [
            'title', 'description', 'learning_objectives', 'prerequisites',
            'topics', 'content', 'code_examples', 'exercises',
            'exercise_solution', 'quiz_data', 'order', 'duration_seconds',
            'is_free_preview', 'is_published', 'content_status',
            'downloadable_material',
            'release_at', 'release_days_after_enrollment', 'prerequisite_lesson',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'learning_objectives': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3}),
            'prerequisites': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 2}),
            'topics': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'content': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 8}),
            'code_examples': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 5}),
            'exercises': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 5}),
            'exercise_solution': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 5}),
            'quiz_data': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 5}),
            'order': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'duration_seconds': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'is_free_preview': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'content_status': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'downloadable_material': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'release_at': forms.DateTimeInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'type': 'datetime-local'}),
            'release_days_after_enrollment': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'prerequisite_lesson': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
        }

    def __init__(self, *args, course=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['release_days_after_enrollment'].required = False
        if course is not None:
            qs = Lesson.objects.filter(module__course=course).order_by('module__order', 'order', 'id')
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            self.fields['prerequisite_lesson'].queryset = qs

    def clean_release_days_after_enrollment(self):
        return self.cleaned_data.get('release_days_after_enrollment') or 0

    def clean_learning_objectives(self):
        return _parse_list_input(self.cleaned_data.get('learning_objectives'))

    def clean_topics(self):
        return _parse_list_input(self.cleaned_data.get('topics'))


class ComboPackageForm(forms.ModelForm):
    class Meta:
        model = ComboPackage
        fields = ['title', 'tagline', 'description', 'price', 'courses', 'thumbnail', 'is_active']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'tagline': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'description': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 4}),
            'price': forms.NumberInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'courses': forms.SelectMultiple(attrs={'class': 'form-select bg-dark text-white border-secondary', 'size': 8}),
            'thumbnail': forms.FileInput(attrs={'class': 'form-control bg-dark text-white border-secondary'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class CourseReviewForm(forms.ModelForm):
    class Meta:
        model = CourseReview
        fields = ['rating', 'issue_category', 'comment']
        widgets = {
            'rating': forms.Select(choices=[(i, f"{i} Stars") for i in range(5, 0, -1)], attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'issue_category': forms.Select(attrs={'class': 'form-select bg-dark text-white border-secondary'}),
            'comment': forms.Textarea(attrs={'class': 'form-control bg-dark text-white border-secondary', 'rows': 3, 'placeholder': 'Share your experience with this course...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['issue_category'].required = False

    def clean_issue_category(self):
        return self.cleaned_data.get('issue_category') or ''
