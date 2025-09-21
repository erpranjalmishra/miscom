"""
URL configuration for the content_analyzer app
"""

from django.urls import path
from . import views

# Temporarily removed app_name to fix URL resolution issues
# app_name = 'content_analyzer'

urlpatterns = [
    # Main pages
    path('', views.home, name='home'),
    path('analyze/', views.analyze_content, name='analyze'),
    path('analyze/url/', views.analyze_url, name='analyze_url'),
    path('analyze/youtube/', views.analyze_youtube, name='analyze_youtube'),
    path('analyze/social/', views.analyze_social, name='analyze_social'),
    path('analyze/image/', views.analyze_image, name='analyze_image'),
    path('analysis/<uuid:analysis_id>/', views.analysis_detail, name='analysis_detail'),
    path('history/', views.analysis_history, name='analysis_history'),
    path('public/', views.public_analyses, name='public_analyses'),
    path('dashboard/', views.dashboard, name='dashboard'),
    
    # User interaction
    path('feedback/<uuid:analysis_id>/', views.submit_feedback, name='submit_feedback'),
    path('profile/', views.profile_settings, name='profile'),
    path('export/<uuid:analysis_id>/', views.export_analysis, name='export_analysis'),
    
    # Information pages
    path('about/', views.about, name='about'),
    path('help/', views.help_page, name='help'),
    
    # Authentication
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    # API endpoints
    path('api/quick-analysis/', views.api_quick_analysis, name='api_quick_analysis'),
    path('api/source-info/', views.api_source_info, name='api_source_info'),
]