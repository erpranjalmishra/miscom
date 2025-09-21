"""
Django models for the Misinformation Detection Platform
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
import uuid


class ContentSource(models.Model):
    """Model to track different content sources and their credibility ratings."""
    
    CREDIBILITY_CHOICES = [
        ('VERY_HIGH', 'Very High'),
        ('HIGH', 'High'),
        ('MEDIUM', 'Medium'),
        ('LOW', 'Low'),
        ('VERY_LOW', 'Very Low'),
        ('UNKNOWN', 'Unknown'),
    ]
    
    SOURCE_TYPE_CHOICES = [
        ('mainstream_media', 'Mainstream Media'),
        ('alternative_media', 'Alternative Media'),
        ('academic', 'Academic'),
        ('government', 'Government'),
        ('social_media', 'Social Media'),
        ('blog', 'Blog'),
        ('unknown', 'Unknown'),
    ]
    
    name = models.CharField(max_length=200)
    domain = models.URLField(unique=True)
    source_type = models.CharField(max_length=50, choices=SOURCE_TYPE_CHOICES, default='unknown')
    credibility_rating = models.CharField(max_length=20, choices=CREDIBILITY_CHOICES, default='UNKNOWN')
    credibility_score = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        default=50
    )
    description = models.TextField(blank=True)
    known_biases = models.JSONField(default=list, blank=True)
    last_updated = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-credibility_score', 'name']
    
    def __str__(self):
        return f"{self.name} ({self.credibility_rating})"


class ContentAnalysis(models.Model):
    """Model to store content analysis results from Gemini AI."""
    
    RISK_LEVEL_CHOICES = [
        ('LOW', 'Low Risk'),
        ('MEDIUM', 'Medium Risk'),
        ('HIGH', 'High Risk'),
    ]
    
    CONTENT_TYPE_CHOICES = [
        ('text', 'Plain Text'),
        ('article', 'News Article'),
        ('social_media', 'Social Media Post'),
        ('headline', 'Headline'),
        ('email', 'Email'),
        ('URL', 'Website/URL'),
        ('YOUTUBE', 'YouTube Video'),
        ('FACEBOOK', 'Facebook Post'),
        ('LINKEDIN', 'LinkedIn Post'),
        ('INSTAGRAM', 'Instagram Post'),
        ('TWITTER', 'Twitter/X Post'),
        ('IMAGE', 'Image/Screenshot'),
        ('other', 'Other'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='content_analyses')
    
    # Content Information
    original_content = models.TextField()
    content_type = models.CharField(max_length=50, choices=CONTENT_TYPE_CHOICES, default='text')
    source_url = models.URLField(blank=True, null=True)
    source = models.ForeignKey(ContentSource, on_delete=models.SET_NULL, blank=True, null=True)
    
    # Analysis Results
    credibility_score = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    risk_level = models.CharField(max_length=10, choices=RISK_LEVEL_CHOICES)
    confidence_level = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        default=0
    )
    
    # Detailed Analysis Data (JSON fields for flexibility)
    misinformation_flags = models.JSONField(default=list, blank=True)
    bias_analysis = models.JSONField(default=dict, blank=True)
    source_quality_indicators = models.JSONField(default=list, blank=True)
    recommendations = models.JSONField(default=list, blank=True)
    fact_check_summary = models.TextField(blank=True)
    
    # AI Response Data
    raw_ai_response = models.JSONField(default=dict, blank=True)
    ai_model_version = models.CharField(max_length=50, default='gemini-pro')
    
    # Metadata
    analysis_date = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_public = models.BooleanField(default=False)
    is_flagged_for_review = models.BooleanField(default=False)
    
    class Meta:
        ordering = ['-analysis_date']
        indexes = [
            models.Index(fields=['user', '-analysis_date']),
            models.Index(fields=['risk_level', '-analysis_date']),
            models.Index(fields=['credibility_score']),
        ]
    
    def __str__(self):
        return f"Analysis {str(self.id)[:8]} - {self.risk_level} ({self.credibility_score}%)"
    
    @property
    def content_preview(self):
        """Return a preview of the analyzed content."""
        return self.original_content[:100] + "..." if len(self.original_content) > 100 else self.original_content
    
    @property
    def has_high_risk_flags(self):
        """Check if analysis has any high-risk misinformation flags."""
        for flag in self.misinformation_flags:
            if flag.get('severity') == 'HIGH':
                return True
        return False


class FactCheck(models.Model):
    """Model to store fact-checking results for specific claims."""
    
    VERDICT_CHOICES = [
        ('TRUE', 'True'),
        ('MOSTLY_TRUE', 'Mostly True'),
        ('MIXED', 'Mixed'),
        ('MOSTLY_FALSE', 'Mostly False'),
        ('FALSE', 'False'),
        ('UNVERIFIABLE', 'Unverifiable'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content_analysis = models.ForeignKey(
        ContentAnalysis, 
        on_delete=models.CASCADE, 
        related_name='fact_checks'
    )
    
    claim_text = models.TextField()
    verdict = models.CharField(max_length=20, choices=VERDICT_CHOICES)
    accuracy_score = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    explanation = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    context = models.TextField(blank=True)
    related_misinformation = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Fact Check: {self.verdict} - {self.claim_text[:50]}..."


class UserProfile(models.Model):
    """Extended user profile for the platform."""
    
    ROLE_CHOICES = [
        ('user', 'Regular User'),
        ('moderator', 'Content Moderator'),
        ('admin', 'Administrator'),
        ('analyst', 'Content Analyst'),
    ]
    
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='user')
    
    # Profile Information
    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        null=True,
        blank=True,
        help_text="Upload a profile picture (JPG, PNG, max 5MB)"
    )
    bio = models.TextField(max_length=500, blank=True, help_text="Tell us about yourself")
    
    # User Preferences
    email_notifications = models.BooleanField(default=True)
    auto_analyze_links = models.BooleanField(default=False)
    default_content_type = models.CharField(
        max_length=50, 
        choices=ContentAnalysis.CONTENT_TYPE_CHOICES, 
        default='text'
    )
    
    # Statistics
    total_analyses = models.IntegerField(default=0)
    analyses_this_month = models.IntegerField(default=0)
    accuracy_feedback_score = models.FloatField(default=0.0)  # User feedback on accuracy
    
    # Account Information
    date_joined = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField(default=timezone.now)
    is_verified = models.BooleanField(default=False)
    api_usage_limit = models.IntegerField(default=100)  # Monthly API usage limit
    current_api_usage = models.IntegerField(default=0)
    
    def __str__(self):
        return f"{self.user.username} ({self.role})"
    
    def can_analyze_content(self):
        """Check if user can perform content analysis based on usage limits."""
        return self.current_api_usage < self.api_usage_limit
    
    def increment_usage(self):
        """Increment API usage counter."""
        self.current_api_usage += 1
        self.total_analyses += 1
        self.analyses_this_month += 1
        self.last_activity = timezone.now()
        self.save()


class AnalysisReport(models.Model):
    """Model for generating and storing analysis reports."""
    
    REPORT_TYPE_CHOICES = [
        ('individual', 'Individual Analysis'),
        ('batch', 'Batch Analysis'),
        ('source_analysis', 'Source Credibility Report'),
        ('trend_analysis', 'Trend Analysis'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='analysis_reports')
    
    title = models.CharField(max_length=200)
    report_type = models.CharField(max_length=20, choices=REPORT_TYPE_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Report Configuration
    date_range_start = models.DateTimeField(blank=True, null=True)
    date_range_end = models.DateTimeField(blank=True, null=True)
    content_analyses = models.ManyToManyField(ContentAnalysis, blank=True)
    filters = models.JSONField(default=dict, blank=True)  # Store filter criteria
    
    # Report Results
    summary_statistics = models.JSONField(default=dict, blank=True)
    detailed_findings = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    report_data = models.JSONField(default=dict, blank=True)
    
    # File exports
    pdf_report = models.FileField(upload_to='reports/pdf/', blank=True, null=True)
    csv_export = models.FileField(upload_to='reports/csv/', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Report: {self.title} ({self.status})"


class UserFeedback(models.Model):
    """Model to collect user feedback on analysis accuracy."""
    
    ACCURACY_CHOICES = [
        (1, 'Very Inaccurate'),
        (2, 'Inaccurate'),
        (3, 'Neutral'),
        (4, 'Accurate'),
        (5, 'Very Accurate'),
    ]
    
    USEFULNESS_CHOICES = [
        (1, 'Not Useful'),
        (2, 'Slightly Useful'),
        (3, 'Moderately Useful'),
        (4, 'Very Useful'),
        (5, 'Extremely Useful'),
    ]
    
    content_analysis = models.ForeignKey(
        ContentAnalysis, 
        on_delete=models.CASCADE, 
        related_name='user_feedback'
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    
    accuracy_rating = models.IntegerField(choices=ACCURACY_CHOICES)
    usefulness_rating = models.IntegerField(choices=USEFULNESS_CHOICES)
    additional_comments = models.TextField(blank=True)
    
    # Specific feedback on analysis components
    credibility_score_feedback = models.IntegerField(choices=ACCURACY_CHOICES, blank=True, null=True)
    bias_analysis_feedback = models.IntegerField(choices=ACCURACY_CHOICES, blank=True, null=True)
    fact_check_feedback = models.IntegerField(choices=ACCURACY_CHOICES, blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['content_analysis', 'user']
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Feedback from {self.user.username} - Accuracy: {self.accuracy_rating}/5"


class AnalysisTag(models.Model):
    """Model for tagging and categorizing content analyses."""
    
    name = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=7, default='#007bff')  # Hex color code
    is_system_tag = models.BooleanField(default=False)  # System vs user-created tags
    
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.name


class ContentAnalysisTag(models.Model):
    """Many-to-many relationship between ContentAnalysis and AnalysisTag."""
    
    content_analysis = models.ForeignKey(ContentAnalysis, on_delete=models.CASCADE)
    tag = models.ForeignKey(AnalysisTag, on_delete=models.CASCADE)
    added_by = models.ForeignKey(User, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['content_analysis', 'tag']
    
    def __str__(self):
        return f"{self.content_analysis} - {self.tag}"
