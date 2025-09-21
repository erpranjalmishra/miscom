"""
Django forms for the Misinformation Detection Platform
"""

from django import forms
from django.contrib.auth.models import User
from .models import ContentAnalysis, UserFeedback, UserProfile


class ContentAnalysisForm(forms.ModelForm):
    """Form for submitting content for analysis."""
    
    class Meta:
        model = ContentAnalysis
        fields = ['original_content', 'content_type', 'source_url']
        widgets = {
            'original_content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 10,
                'placeholder': 'Paste the content you want to analyze for misinformation...',
                'maxlength': 5000
            }),
            'content_type': forms.Select(attrs={
                'class': 'form-select'
            }),
            'source_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://example.com/article (optional)'
            })
        }
        labels = {
            'original_content': 'Content to Analyze',
            'content_type': 'Content Type',
            'source_url': 'Source URL (Optional)'
        }
        help_texts = {
            'original_content': 'Enter the text content you want to analyze. Maximum 5,000 characters.',
            'content_type': 'Select the type of content you are analyzing.',
            'source_url': 'If available, provide the original source URL for additional context.'
        }
    
    def clean_original_content(self):
        content = self.cleaned_data.get('original_content', '')
        
        if len(content.strip()) < 20:
            raise forms.ValidationError("Content must be at least 20 characters long.")
        
        if len(content) > 5000:
            raise forms.ValidationError("Content cannot exceed 5,000 characters.")
        
        return content.strip()


class UserFeedbackForm(forms.ModelForm):
    """Form for user feedback on analysis results."""
    
    class Meta:
        model = UserFeedback
        fields = [
            'accuracy_rating', 'usefulness_rating', 'additional_comments',
            'credibility_score_feedback', 'bias_analysis_feedback', 'fact_check_feedback'
        ]
        widgets = {
            'accuracy_rating': forms.Select(attrs={
                'class': 'form-select'
            }),
            'usefulness_rating': forms.Select(attrs={
                'class': 'form-select'
            }),
            'additional_comments': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Please provide any additional feedback about the analysis...'
            }),
            'credibility_score_feedback': forms.Select(attrs={
                'class': 'form-select'
            }),
            'bias_analysis_feedback': forms.Select(attrs={
                'class': 'form-select'
            }),
            'fact_check_feedback': forms.Select(attrs={
                'class': 'form-select'
            })
        }
        labels = {
            'accuracy_rating': 'Overall Accuracy',
            'usefulness_rating': 'How Useful Was This Analysis?',
            'additional_comments': 'Additional Comments',
            'credibility_score_feedback': 'Credibility Score Accuracy',
            'bias_analysis_feedback': 'Bias Analysis Accuracy',
            'fact_check_feedback': 'Fact-Check Accuracy'
        }
        help_texts = {
            'accuracy_rating': 'How accurate do you think this analysis was overall?',
            'usefulness_rating': 'How useful was this analysis for understanding the content?',
            'credibility_score_feedback': 'How accurate was the credibility score (0-100)?',
            'bias_analysis_feedback': 'How accurate was the bias analysis?',
            'fact_check_feedback': 'How accurate were the fact-checking results?'
        }


class ProfileForm(forms.ModelForm):
    """Form for user profile settings."""
    
    # Additional fields for the User model
    first_name = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    
    class Meta:
        model = UserProfile
        fields = [
            'email_notifications', 'auto_analyze_links', 'default_content_type'
        ]
        widgets = {
            'email_notifications': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'auto_analyze_links': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'default_content_type': forms.Select(attrs={
                'class': 'form-select'
            })
        }
        labels = {
            'email_notifications': 'Receive Email Notifications',
            'auto_analyze_links': 'Auto-analyze Links (when available)',
            'default_content_type': 'Default Content Type'
        }
        help_texts = {
            'email_notifications': 'Receive notifications about analysis results and platform updates.',
            'auto_analyze_links': 'Automatically analyze links when URLs are detected in content.',
            'default_content_type': 'The default content type to use when analyzing content.'
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
    
    def save(self, commit=True):
        profile = super().save(commit=False)
        
        if commit:
            # Update User model fields
            user = profile.user
            user.first_name = self.cleaned_data.get('first_name', '')
            user.last_name = self.cleaned_data.get('last_name', '')
            user.email = self.cleaned_data.get('email', '')
            user.save()
            
            profile.save()
        
        return profile


class QuickAnalysisForm(forms.Form):
    """Quick analysis form for the homepage."""
    
    content = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 5,
            'placeholder': 'Enter text to quickly check for misinformation...',
            'maxlength': 1000
        }),
        max_length=1000,
        help_text='Enter up to 1,000 characters for quick analysis.'
    )
    
    def clean_content(self):
        content = self.cleaned_data.get('content', '')
        
        if len(content.strip()) < 10:
            raise forms.ValidationError("Content must be at least 10 characters long.")
        
        return content.strip()


class SearchForm(forms.Form):
    """Form for searching public analyses."""
    
    query = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Search analyses...'
        })
    )
    
    risk_level = forms.ChoiceField(
        choices=[('', 'All Risk Levels')] + ContentAnalysis.RISK_LEVEL_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    content_type = forms.ChoiceField(
        choices=[('', 'All Content Types')] + ContentAnalysis.CONTENT_TYPE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class BatchAnalysisForm(forms.Form):
    """Form for batch analysis of multiple content pieces."""
    
    content_list = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 15,
            'placeholder': 'Enter multiple pieces of content, one per line...'
        }),
        help_text='Enter multiple pieces of content, separated by line breaks. Maximum 50 items.'
    )
    
    content_type = forms.ChoiceField(
        choices=ContentAnalysis.CONTENT_TYPE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    def clean_content_list(self):
        content_list = self.cleaned_data.get('content_list', '')
        
        lines = [line.strip() for line in content_list.split('\n') if line.strip()]
        
        if not lines:
            raise forms.ValidationError("Please enter at least one piece of content.")
        
        if len(lines) > 50:
            raise forms.ValidationError("Maximum 50 pieces of content allowed.")
        
        # Validate each piece of content
        for i, line in enumerate(lines, 1):
            if len(line) < 10:
                raise forms.ValidationError(f"Line {i}: Content must be at least 10 characters long.")
            if len(line) > 1000:
                raise forms.ValidationError(f"Line {i}: Content cannot exceed 1,000 characters.")
        
        return lines


class ReportGenerationForm(forms.Form):
    """Form for generating analysis reports."""
    
    REPORT_TYPE_CHOICES = [
        ('user_summary', 'User Analysis Summary'),
        ('risk_assessment', 'Risk Assessment Report'),
        ('source_analysis', 'Source Credibility Report'),
        ('trend_analysis', 'Trend Analysis'),
    ]
    
    report_type = forms.ChoiceField(
        choices=REPORT_TYPE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'class': 'form-control',
            'type': 'date'
        }),
        help_text='Leave blank to include all data from the beginning.'
    )
    
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'class': 'form-control',
            'type': 'date'
        }),
        help_text='Leave blank to include data up to today.'
    )
    
    include_details = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        help_text='Include detailed analysis data in the report.'
    )
    
    export_format = forms.ChoiceField(
        choices=[
            ('pdf', 'PDF Report'),
            ('csv', 'CSV Data Export'),
            ('json', 'JSON Data Export'),
        ],
        initial='pdf',
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    def clean(self):
        cleaned_data = super().clean()
        date_from = cleaned_data.get('date_from')
        date_to = cleaned_data.get('date_to')
        
        if date_from and date_to and date_from > date_to:
            raise forms.ValidationError("Start date must be before end date.")
        
        return cleaned_data