"""
Views for the Misinformation Detection Platform
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.core.paginator import Paginator
from django.db.models import Q, Count, Avg
from django.utils import timezone
from django.conf import settings
import json
import logging

from .models import (
    ContentAnalysis, FactCheck, UserProfile, ContentSource,
    AnalysisReport, UserFeedback, AnalysisTag
)
from .gemini_service import GeminiAnalysisService, extract_claims_from_text, extract_urls_from_text, get_domain_from_url
from .forms import ContentAnalysisForm, UserFeedbackForm, ProfileForm

logger = logging.getLogger(__name__)


def home(request):
    """Home page with platform overview and quick analysis form."""
    context = {
        'total_analyses': ContentAnalysis.objects.count(),
        'high_risk_content': ContentAnalysis.objects.filter(risk_level='HIGH').count(),
        'verified_sources': ContentSource.objects.filter(credibility_rating__in=['HIGH', 'VERY_HIGH']).count(),
    }
    
    if request.user.is_authenticated:
        user_profile, created = UserProfile.objects.get_or_create(user=request.user)
        context['user_analyses'] = ContentAnalysis.objects.filter(user=request.user).count()
        context['user_profile'] = user_profile
    
    return render(request, 'content_analyzer/home.html', context)


@login_required
def analyze_content(request):
    """Content analysis page."""
    if request.method == 'POST':
        form = ContentAnalysisForm(request.POST)
        if form.is_valid():
            # Check user's API usage limit
            user_profile, created = UserProfile.objects.get_or_create(user=request.user)
            
            if not user_profile.can_analyze_content():
                messages.error(request, 'You have reached your monthly analysis limit. Please contact support to increase your limit.')
                return render(request, 'content_analyzer/analyze.html', {'form': form})
            
            try:
                # Create analysis instance
                analysis = form.save(commit=False)
                analysis.user = request.user
                
                # Extract source information from URLs if present
                urls = extract_urls_from_text(analysis.original_content)
                if urls and not analysis.source_url:
                    analysis.source_url = urls[0]
                
                if analysis.source_url:
                    domain = get_domain_from_url(analysis.source_url)
                    try:
                        source = ContentSource.objects.get(domain__icontains=domain)
                        analysis.source = source
                    except ContentSource.DoesNotExist:
                        pass
                
                # Perform AI analysis
                gemini_service = GeminiAnalysisService()
                ai_result = gemini_service.analyze_content_for_misinformation(
                    analysis.original_content, 
                    analysis.content_type
                )
                
                # Store AI analysis results
                analysis.credibility_score = ai_result.get('credibility_score', 50)
                analysis.risk_level = ai_result.get('risk_level', 'MEDIUM')
                analysis.confidence_level = ai_result.get('confidence_level', 0)
                analysis.misinformation_flags = ai_result.get('misinformation_flags', [])
                analysis.bias_analysis = ai_result.get('bias_analysis', {})
                analysis.source_quality_indicators = ai_result.get('source_quality_indicators', [])
                analysis.recommendations = ai_result.get('recommendations', [])
                analysis.fact_check_summary = ai_result.get('fact_check_summary', '')
                analysis.raw_ai_response = ai_result
                
                analysis.save()
                
                # Extract and fact-check claims
                claims = extract_claims_from_text(analysis.original_content)
                if claims:
                    fact_check_result = gemini_service.fact_check_claims(claims)
                    
                    if 'fact_check_results' in fact_check_result:
                        for claim_result in fact_check_result['fact_check_results']:
                            FactCheck.objects.create(
                                content_analysis=analysis,
                                claim_text=claim_result.get('claim_text', ''),
                                verdict=claim_result.get('verdict', 'UNVERIFIABLE'),
                                accuracy_score=claim_result.get('accuracy_score', 50),
                                explanation=claim_result.get('explanation', ''),
                                sources=claim_result.get('sources', []),
                                context=claim_result.get('context', ''),
                                related_misinformation=claim_result.get('related_misinformation', '')
                            )
                
                # Update user statistics
                user_profile.increment_usage()
                
                messages.success(request, 'Content analysis completed successfully!')
                return redirect('analysis_detail', analysis_id=analysis.id)
                
            except Exception as e:
                logger.error(f"Error during content analysis: {str(e)}")
                messages.error(request, f'Analysis failed: {str(e)}')
                return render(request, 'content_analyzer/analyze.html', {'form': form})
    else:
        form = ContentAnalysisForm()
    
    return render(request, 'content_analyzer/analyze.html', {'form': form})


def analysis_detail(request, analysis_id):
    """Detailed view of a content analysis."""
    analysis = get_object_or_404(ContentAnalysis, id=analysis_id)
    
    # Check if user can view this analysis
    if not analysis.is_public and analysis.user != request.user:
        if not request.user.is_staff:
            messages.error(request, 'You do not have permission to view this analysis.')
            return redirect('home')
    
    fact_checks = analysis.fact_checks.all()
    user_feedback = None
    
    if request.user.is_authenticated:
        try:
            user_feedback = UserFeedback.objects.get(
                content_analysis=analysis, 
                user=request.user
            )
        except UserFeedback.DoesNotExist:
            pass
    
    context = {
        'analysis': analysis,
        'fact_checks': fact_checks,
        'user_feedback': user_feedback,
        'can_edit': analysis.user == request.user or request.user.is_staff,
    }
    
    return render(request, 'content_analyzer/analysis_detail.html', context)


@login_required
def analysis_history(request):
    """User's analysis history page."""
    analyses = ContentAnalysis.objects.filter(user=request.user).order_by('-analysis_date')
    
    # Filtering
    risk_filter = request.GET.get('risk_level')
    content_type_filter = request.GET.get('content_type')
    
    if risk_filter:
        analyses = analyses.filter(risk_level=risk_filter)
    if content_type_filter:
        analyses = analyses.filter(content_type=content_type_filter)
    
    # Pagination
    paginator = Paginator(analyses, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Statistics
    stats = {
        'total': analyses.count(),
        'high_risk': analyses.filter(risk_level='HIGH').count(),
        'medium_risk': analyses.filter(risk_level='MEDIUM').count(),
        'low_risk': analyses.filter(risk_level='LOW').count(),
        'avg_credibility': analyses.aggregate(Avg('credibility_score'))['credibility_score__avg'] or 0,
    }
    
    context = {
        'page_obj': page_obj,
        'stats': stats,
        'risk_filter': risk_filter,
        'content_type_filter': content_type_filter,
    }
    
    return render(request, 'content_analyzer/history.html', context)


def public_analyses(request):
    """Public analyses page for browsing community content."""
    analyses = ContentAnalysis.objects.filter(is_public=True).order_by('-analysis_date')
    
    # Filtering
    risk_filter = request.GET.get('risk_level')
    if risk_filter:
        analyses = analyses.filter(risk_level=risk_filter)
    
    # Search
    search_query = request.GET.get('search')
    if search_query:
        analyses = analyses.filter(
            Q(original_content__icontains=search_query) |
            Q(fact_check_summary__icontains=search_query)
        )
    
    # Pagination
    paginator = Paginator(analyses, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'risk_filter': risk_filter,
    }
    
    return render(request, 'content_analyzer/public_analyses.html', context)


@login_required
def submit_feedback(request, analysis_id):
    """Submit feedback on an analysis."""
    analysis = get_object_or_404(ContentAnalysis, id=analysis_id)
    
    if request.method == 'POST':
        form = UserFeedbackForm(request.POST)
        if form.is_valid():
            feedback, created = UserFeedback.objects.get_or_create(
                content_analysis=analysis,
                user=request.user,
                defaults=form.cleaned_data
            )
            
            if not created:
                # Update existing feedback
                for field, value in form.cleaned_data.items():
                    setattr(feedback, field, value)
                feedback.save()
            
            messages.success(request, 'Thank you for your feedback!')
            return redirect('analysis_detail', analysis_id=analysis.id)
    else:
        # Check if user already provided feedback
        try:
            existing_feedback = UserFeedback.objects.get(
                content_analysis=analysis,
                user=request.user
            )
            form = UserFeedbackForm(instance=existing_feedback)
        except UserFeedback.DoesNotExist:
            form = UserFeedbackForm()
    
    context = {
        'form': form,
        'analysis': analysis,
    }
    
    return render(request, 'content_analyzer/submit_feedback.html', context)


@login_required
def dashboard(request):
    """User dashboard with statistics and recent activity."""
    user_profile, created = UserProfile.objects.get_or_create(user=request.user)
    
    # Recent analyses
    recent_analyses_list = ContentAnalysis.objects.filter(user=request.user).order_by('-analysis_date')[:10]
    
    # Total counts
    total_analyses = ContentAnalysis.objects.filter(user=request.user).count()
    recent_analyses = ContentAnalysis.objects.filter(
        user=request.user, 
        analysis_date__gte=timezone.now().replace(day=1)
    ).count()
    
    # Reliability counts
    reliable_count = ContentAnalysis.objects.filter(
        user=request.user, 
        credibility_score__gte=80
    ).count()
    questionable_count = ContentAnalysis.objects.filter(
        user=request.user, 
        credibility_score__gte=60,
        credibility_score__lt=80
    ).count()
    unreliable_count = ContentAnalysis.objects.filter(
        user=request.user, 
        credibility_score__lt=60
    ).count()
    
    # Statistics
    user_stats = {
        'total_analyses': total_analyses,
        'this_month': user_profile.analyses_this_month,
        'api_usage': user_profile.current_api_usage,
        'api_limit': user_profile.api_usage_limit,
        'high_risk_found': ContentAnalysis.objects.filter(
            user=request.user, 
            risk_level='HIGH'
        ).count(),
    }
    
    # Risk level distribution
    risk_distribution = ContentAnalysis.objects.filter(user=request.user).values('risk_level').annotate(
        count=Count('id')
    )
    
    context = {
        'user_profile': user_profile,
        'recent_analyses': recent_analyses,
        'recent_analyses_list': recent_analyses_list,
        'user_stats': user_stats,
        'risk_distribution': list(risk_distribution),
        'total_analyses': total_analyses,
        'reliable_count': reliable_count,
        'questionable_count': questionable_count,
        'unreliable_count': unreliable_count,
    }
    
    return render(request, 'content_analyzer/dashboard.html', context)


@login_required
@login_required
def profile_settings(request):
    """User profile settings page."""
    user_profile, created = UserProfile.objects.get_or_create(user=request.user)
    
    if request.method == 'POST':
        # Handle photo removal
        if request.POST.get('remove_photo') == 'true':
            if user_profile.profile_picture:
                user_profile.profile_picture.delete()
                user_profile.profile_picture = None
                user_profile.save()
                messages.success(request, 'Profile photo removed successfully!')
                return redirect('profile')
        
        # Update user information
        user = request.user
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.save()
        
        # Handle profile picture upload
        if 'profile_picture' in request.FILES:
            profile_picture = request.FILES['profile_picture']
            
            # Validate file size (5MB max)
            if profile_picture.size > 5 * 1024 * 1024:
                messages.error(request, 'Profile picture must be less than 5MB.')
                return redirect('profile')
            
            # Validate file type
            if not profile_picture.content_type.startswith('image/'):
                messages.error(request, 'Please upload a valid image file.')
                return redirect('profile')
            
            # Delete old profile picture if exists
            if user_profile.profile_picture:
                user_profile.profile_picture.delete()
            
            user_profile.profile_picture = profile_picture
        
        # Update bio
        user_profile.bio = request.POST.get('bio', '')[:500]  # Limit to 500 chars
        
        # Update profile settings
        user_profile.default_content_type = request.POST.get('default_content_type', 'text')
        user_profile.preferred_language = request.POST.get('preferred_language', 'en')
        user_profile.email_notifications = 'email_notifications' in request.POST
        user_profile.weekly_digest = 'weekly_digest' in request.POST
        user_profile.allow_public_analyses = 'public_analyses' in request.POST
        user_profile.allow_data_sharing = 'data_sharing' in request.POST
        user_profile.save()
        
        messages.success(request, 'Profile updated successfully!')
        return redirect('profile')
    
    context = {
        'user_profile': user_profile,
    }
    
    return render(request, 'content_analyzer/profile_settings.html', context)


# API Views
@require_http_methods(["POST"])
@csrf_exempt
def api_quick_analysis(request):
    """Quick API endpoint for content analysis."""
    try:
        data = json.loads(request.body)
        content = data.get('content', '').strip()
        
        if not content:
            return JsonResponse({'error': 'Content is required'}, status=400)
        
        if len(content) > 5000:
            return JsonResponse({'error': 'Content too long (max 5000 characters)'}, status=400)
        
        # Perform quick analysis
        gemini_service = GeminiAnalysisService()
        result = gemini_service.analyze_content_for_misinformation(content, 'text')
        
        # Return simplified response
        response_data = {
            'credibility_score': result.get('credibility_score', 50),
            'risk_level': result.get('risk_level', 'MEDIUM'),
            'summary': result.get('fact_check_summary', ''),
            'flags': len(result.get('misinformation_flags', [])),
            'confidence': result.get('confidence_level', 0)
        }
        
        return JsonResponse(response_data)
        
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)
    except Exception as e:
        logger.error(f"API analysis error: {str(e)}")
        return JsonResponse({'error': 'Analysis failed'}, status=500)


@require_http_methods(["GET"])
def api_source_info(request):
    """API endpoint to get source credibility information."""
    domain = request.GET.get('domain', '').strip()
    
    if not domain:
        return JsonResponse({'error': 'Domain parameter is required'}, status=400)
    
    try:
        source = ContentSource.objects.get(domain__icontains=domain)
        data = {
            'name': source.name,
            'credibility_rating': source.credibility_rating,
            'credibility_score': source.credibility_score,
            'source_type': source.source_type,
            'known_biases': source.known_biases,
            'description': source.description,
        }
        return JsonResponse(data)
    except ContentSource.DoesNotExist:
        return JsonResponse({'error': 'Source not found'}, status=404)


# Authentication Views
def register_view(request):
    """User registration view."""
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Create user profile
            UserProfile.objects.create(user=user)
            login(request, user)
            messages.success(request, 'Account created successfully!')
            return redirect('dashboard')
    else:
        form = UserCreationForm()
    
    return render(request, 'registration/register.html', {'form': form})


def logout_view(request):
    """User logout view."""
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('home')


# Utility Views
def about(request):
    """About page explaining the platform."""
    return render(request, 'content_analyzer/about.html')


def help_page(request):
    """Help and documentation page."""
    return render(request, 'content_analyzer/help.html')


@login_required
def export_analysis(request, analysis_id):
    """Export analysis in multiple formats: JSON, PDF, DOCX, PPTX, Excel."""
    analysis = get_object_or_404(ContentAnalysis, id=analysis_id)
    
    # Check permissions
    if analysis.user != request.user and not request.user.is_staff:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    format_type = request.GET.get('format', 'json').lower()
    
    # Prepare base export data
    export_data = {
        'id': str(analysis.id),
        'content': analysis.original_content,
        'content_type': analysis.content_type,
        'source_url': analysis.source_url,
        'credibility_score': analysis.credibility_score,
        'risk_level': analysis.risk_level,
        'confidence_level': analysis.confidence_level,
        'misinformation_flags': analysis.misinformation_flags,
        'bias_analysis': analysis.bias_analysis,
        'recommendations': analysis.recommendations,
        'fact_check_summary': analysis.fact_check_summary,
        'analysis_date': analysis.analysis_date.isoformat(),
        'fact_checks': [
            {
                'claim': fc.claim_text,
                'verdict': fc.verdict,
                'accuracy_score': fc.accuracy_score,
                'explanation': fc.explanation,
                'sources': fc.sources,
            }
            for fc in analysis.fact_checks.all()
        ]
    }
    
    if format_type == 'json':
        return export_as_json(export_data, analysis.id)
    elif format_type == 'pdf':
        try:
            return export_as_pdf(analysis, export_data)
        except ImportError:
            return JsonResponse({'error': 'PDF export not available. ReportLab library not installed.'}, status=500)
        except Exception as e:
            return JsonResponse({'error': f'PDF export failed: {str(e)}'}, status=500)
    elif format_type == 'docx':
        try:
            return export_as_docx(analysis, export_data)
        except ImportError:
            return JsonResponse({'error': 'DOCX export not available. python-docx library not installed.'}, status=500)
        except Exception as e:
            return JsonResponse({'error': f'DOCX export failed: {str(e)}'}, status=500)
    elif format_type == 'pptx':
        try:
            return export_as_pptx(analysis, export_data)
        except ImportError:
            return JsonResponse({'error': 'PPTX export not available. python-pptx library not installed.'}, status=500)
        except Exception as e:
            return JsonResponse({'error': f'PPTX export failed: {str(e)}'}, status=500)
    elif format_type == 'excel' or format_type == 'xlsx':
        try:
            return export_as_excel(analysis, export_data)
        except ImportError:
            return JsonResponse({'error': 'Excel export not available. openpyxl library not installed.'}, status=500)
        except Exception as e:
            return JsonResponse({'error': f'Excel export failed: {str(e)}'}, status=500)
    elif format_type == 'txt' or format_type == 'text':
        return export_as_txt(analysis, export_data)
    else:
        return JsonResponse({'error': 'Unsupported format'}, status=400)


def export_as_json(export_data, analysis_id):
    """Export as JSON format."""
    response = HttpResponse(
        json.dumps(export_data, indent=2),
        content_type='application/json'
    )
    response['Content-Disposition'] = f'attachment; filename="analysis_{analysis_id}.json"'
    return response


def export_as_pdf(analysis, export_data):
    """Export as PDF format."""
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from io import BytesIO
    from datetime import datetime
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch)
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=30,
        textColor=colors.darkblue,
        alignment=1  # Center
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        spaceAfter=12,
        textColor=colors.darkblue
    )
    
    # Build PDF content
    content = []
    
    # Title
    content.append(Paragraph("Misinformation Analysis Report", title_style))
    content.append(Spacer(1, 20))
    
    # Analysis Summary Table
    summary_data = [
        ['Analysis ID', str(analysis.id)[:8] + '...'],
        ['Content Type', analysis.content_type],
        ['Risk Level', analysis.risk_level],
        ['Credibility Score', f"{analysis.credibility_score}%"],
        ['Analysis Date', analysis.analysis_date.strftime('%Y-%m-%d %H:%M')],
    ]
    
    if analysis.source_url:
        summary_data.append(['Source URL', analysis.source_url])
    
    summary_table = Table(summary_data, colWidths=[2*inch, 4*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.lightblue),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('BACKGROUND', (1, 0), (1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    content.append(summary_table)
    content.append(Spacer(1, 20))
    
    # Content Analysis
    content.append(Paragraph("Content Analysis", heading_style))
    content.append(Paragraph(analysis.original_content[:1000] + ('...' if len(analysis.original_content) > 1000 else ''), styles['Normal']))
    content.append(Spacer(1, 15))
    
    # AI Summary
    if analysis.fact_check_summary:
        content.append(Paragraph("AI Analysis Summary", heading_style))
        content.append(Paragraph(analysis.fact_check_summary, styles['Normal']))
        content.append(Spacer(1, 15))
    
    # Recommendations
    if analysis.recommendations:
        content.append(Paragraph("Recommendations", heading_style))
        for i, rec in enumerate(analysis.recommendations[:5], 1):
            content.append(Paragraph(f"{i}. {rec}", styles['Normal']))
        content.append(Spacer(1, 15))
    
    # Misinformation Flags
    if analysis.misinformation_flags:
        content.append(Paragraph("Detected Issues", heading_style))
        for flag in analysis.misinformation_flags[:5]:
            flag_text = f"• {flag.get('type', 'Issue')}: {flag.get('description', 'No description')}"
            content.append(Paragraph(flag_text, styles['Normal']))
    
    # Build PDF
    doc.build(content)
    buffer.seek(0)
    
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="analysis_report_{analysis.id}.pdf"'
    return response


def export_as_docx(analysis, export_data):
    """Export as Word document format."""
    from docx import Document
    from docx.shared import Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from io import BytesIO
    
    doc = Document()
    
    # Title
    title = doc.add_heading('Misinformation Analysis Report', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Analysis Summary
    doc.add_heading('Analysis Summary', level=1)
    
    summary_table = doc.add_table(rows=5, cols=2)
    summary_table.style = 'Table Grid'
    
    summary_data = [
        ('Analysis ID', str(analysis.id)),
        ('Content Type', analysis.content_type),
        ('Risk Level', analysis.risk_level),
        ('Credibility Score', f"{analysis.credibility_score}%"),
        ('Analysis Date', analysis.analysis_date.strftime('%Y-%m-%d %H:%M')),
    ]
    
    for i, (label, value) in enumerate(summary_data):
        summary_table.cell(i, 0).text = label
        summary_table.cell(i, 1).text = value
    
    # Source URL if available
    if analysis.source_url:
        doc.add_paragraph(f"Source URL: {analysis.source_url}")
    
    # Content Analysis
    doc.add_heading('Content Analysis', level=1)
    doc.add_paragraph(analysis.original_content)
    
    # AI Summary
    if analysis.fact_check_summary:
        doc.add_heading('AI Analysis Summary', level=1)
        doc.add_paragraph(analysis.fact_check_summary)
    
    # Recommendations
    if analysis.recommendations:
        doc.add_heading('Recommendations', level=1)
        for i, rec in enumerate(analysis.recommendations, 1):
            doc.add_paragraph(f"{i}. {rec}")
    
    # Misinformation Flags
    if analysis.misinformation_flags:
        doc.add_heading('Detected Issues', level=1)
        for flag in analysis.misinformation_flags:
            flag_text = f"• {flag.get('type', 'Issue')}: {flag.get('description', 'No description')}"
            doc.add_paragraph(flag_text)
    
    # Save to buffer
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )
    response['Content-Disposition'] = f'attachment; filename="analysis_report_{analysis.id}.docx"'
    return response


def export_as_pptx(analysis, export_data):
    """Export as PowerPoint presentation format."""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN
    from io import BytesIO
    
    prs = Presentation()
    
    # Slide 1: Title Slide
    slide_layout = prs.slide_layouts[0]  # Title slide layout
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    subtitle = slide.placeholders[1]
    
    title.text = "Misinformation Analysis Report"
    subtitle.text = f"Analysis ID: {str(analysis.id)[:8]}...\nGenerated: {analysis.analysis_date.strftime('%Y-%m-%d')}"
    
    # Slide 2: Analysis Summary
    slide_layout = prs.slide_layouts[1]  # Title and content layout
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "Analysis Summary"
    content.text = f"""Content Type: {analysis.content_type}
Risk Level: {analysis.risk_level}
Credibility Score: {analysis.credibility_score}%
Confidence Level: {analysis.confidence_level}%

Source: {analysis.source_url or 'N/A'}"""
    
    # Slide 3: Content
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "Content Analysis"
    content.text = analysis.original_content[:500] + ('...' if len(analysis.original_content) > 500 else '')
    
    # Slide 4: AI Summary
    if analysis.fact_check_summary:
        slide_layout = prs.slide_layouts[1]
        slide = prs.slides.add_slide(slide_layout)
        title = slide.shapes.title
        content = slide.placeholders[1]
        
        title.text = "AI Analysis Summary"
        content.text = analysis.fact_check_summary
    
    # Slide 5: Recommendations
    if analysis.recommendations:
        slide_layout = prs.slide_layouts[1]
        slide = prs.slides.add_slide(slide_layout)
        title = slide.shapes.title
        content = slide.placeholders[1]
        
        title.text = "Recommendations"
        recommendations_text = "\n".join([f"• {rec}" for rec in analysis.recommendations[:5]])
        content.text = recommendations_text
    
    # Save to buffer
    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.presentationml.presentation'
    )
    response['Content-Disposition'] = f'attachment; filename="analysis_presentation_{analysis.id}.pptx"'
    return response


def export_as_excel(analysis, export_data):
    """Export as Excel spreadsheet format."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils.dataframe import dataframe_to_rows
    from io import BytesIO
    
    wb = Workbook()
    
    # Summary Sheet
    ws = wb.active
    ws.title = "Analysis Summary"
    
    # Headers
    ws['A1'] = "Misinformation Analysis Report"
    ws['A1'].font = Font(size=16, bold=True)
    ws['A1'].fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    ws['A1'].font = Font(color="FFFFFF", size=16, bold=True)
    
    # Summary data
    summary_data = [
        ("Analysis ID", str(analysis.id)),
        ("Content Type", analysis.content_type),
        ("Risk Level", analysis.risk_level),
        ("Credibility Score", f"{analysis.credibility_score}%"),
        ("Confidence Level", f"{analysis.confidence_level}%"),
        ("Analysis Date", analysis.analysis_date.strftime('%Y-%m-%d %H:%M')),
        ("Source URL", analysis.source_url or "N/A"),
    ]
    
    for i, (label, value) in enumerate(summary_data, start=3):
        ws[f'A{i}'] = label
        ws[f'B{i}'] = value
        ws[f'A{i}'].font = Font(bold=True)
    
    # Content Sheet
    ws2 = wb.create_sheet("Content Analysis")
    ws2['A1'] = "Original Content"
    ws2['A1'].font = Font(bold=True)
    ws2['A2'] = analysis.original_content
    ws2['A2'].alignment = Alignment(wrap_text=True)
    
    ws2['A4'] = "AI Summary"
    ws2['A4'].font = Font(bold=True)
    ws2['A5'] = analysis.fact_check_summary or "No summary available"
    ws2['A5'].alignment = Alignment(wrap_text=True)
    
    # Recommendations Sheet
    if analysis.recommendations:
        ws3 = wb.create_sheet("Recommendations")
        ws3['A1'] = "Recommendations"
        ws3['A1'].font = Font(bold=True)
        
        for i, rec in enumerate(analysis.recommendations, start=2):
            ws3[f'A{i}'] = f"{i-1}. {rec}"
            ws3[f'A{i}'].alignment = Alignment(wrap_text=True)
    
    # Issues Sheet
    if analysis.misinformation_flags:
        ws4 = wb.create_sheet("Detected Issues")
        ws4['A1'] = "Issue Type"
        ws4['B1'] = "Description"
        ws4['C1'] = "Severity"
        
        for i, flag in enumerate(analysis.misinformation_flags, start=2):
            ws4[f'A{i}'] = flag.get('type', 'Unknown')
            ws4[f'B{i}'] = flag.get('description', 'No description')
            ws4[f'C{i}'] = flag.get('severity', 'Unknown')
    
    # Save to buffer
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="analysis_data_{analysis.id}.xlsx"'
    return response


def export_as_txt(analysis, export_data):
    """Export as plain text format."""
    # Create text content
    text_content = []
    
    # Header
    text_content.append("MISINFORMATION ANALYSIS REPORT")
    text_content.append("=" * 50)
    text_content.append("")
    
    # Basic Information
    text_content.append("ANALYSIS DETAILS")
    text_content.append("-" * 20)
    text_content.append(f"Analysis ID: {analysis.id}")
    text_content.append(f"Content Type: {analysis.content_type}")
    text_content.append(f"Analysis Date: {analysis.analysis_date.strftime('%B %d, %Y at %I:%M %p')}")
    if analysis.source_url:
        text_content.append(f"Source URL: {analysis.source_url}")
    text_content.append("")
    
    # Credibility Assessment
    text_content.append("CREDIBILITY ASSESSMENT")
    text_content.append("-" * 25)
    text_content.append(f"Credibility Score: {analysis.credibility_score}/100")
    text_content.append(f"Risk Level: {analysis.risk_level}")
    text_content.append(f"Confidence Level: {analysis.confidence_level}")
    text_content.append("")
    
    # Content Analysis
    text_content.append("ANALYZED CONTENT")
    text_content.append("-" * 18)
    content_preview = analysis.original_content[:1000]
    if len(analysis.original_content) > 1000:
        content_preview += "\n[Content truncated...]"
    text_content.append(content_preview)
    text_content.append("")
    
    # AI Summary
    if analysis.fact_check_summary:
        text_content.append("AI ANALYSIS SUMMARY")
        text_content.append("-" * 21)
        text_content.append(analysis.fact_check_summary)
        text_content.append("")
    
    # Misinformation Flags
    if analysis.misinformation_flags:
        text_content.append("DETECTED ISSUES")
        text_content.append("-" * 16)
        for i, flag in enumerate(analysis.misinformation_flags, 1):
            text_content.append(f"{i}. {flag.get('type', 'Issue')}")
            text_content.append(f"   Severity: {flag.get('severity', 'Unknown')}")
            text_content.append(f"   Description: {flag.get('description', 'No description')}")
            if flag.get('evidence'):
                text_content.append(f"   Evidence: {flag.get('evidence')}")
            text_content.append("")
    
    # Recommendations
    if analysis.recommendations:
        text_content.append("RECOMMENDATIONS")
        text_content.append("-" * 16)
        for i, rec in enumerate(analysis.recommendations, 1):
            text_content.append(f"{i}. {rec}")
        text_content.append("")
    
    # Bias Analysis
    if analysis.bias_analysis:
        text_content.append("BIAS ANALYSIS")
        text_content.append("-" * 14)
        bias = analysis.bias_analysis
        if isinstance(bias, dict):
            for key, value in bias.items():
                text_content.append(f"{key.replace('_', ' ').title()}: {value}")
        text_content.append("")
    
    # Footer
    text_content.append("-" * 50)
    text_content.append("Generated by Misinformation Detection Platform")
    text_content.append(f"Report generated on: {timezone.now().strftime('%B %d, %Y at %I:%M %p')}")
    
    # Join all content
    final_text = "\n".join(text_content)
    
    response = HttpResponse(final_text, content_type='text/plain; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="analysis_report_{analysis.id}.txt"'
    return response


# New view functions for social media analysis

@login_required
def analyze_url(request):
    """Analyze content from a URL (news articles, blog posts, etc.)."""
    if request.method == 'POST':
        url = request.POST.get('url')
        if not url:
            messages.error(request, 'Please provide a valid URL.')
            return redirect('dashboard')
        
        try:
            # Extract content from URL (this would need a web scraping service)
            import requests
            from bs4 import BeautifulSoup
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract title and main content
            title = soup.find('title')
            title_text = title.get_text() if title else ''
            
            # Try to find main content
            content_selectors = ['article', 'main', '.content', '.post-content', '.entry-content']
            content_text = ''
            
            for selector in content_selectors:
                content_elem = soup.select_one(selector)
                if content_elem:
                    content_text = content_elem.get_text()
                    break
            
            if not content_text:
                # Fallback to body text
                content_text = soup.get_text()
            
            # Clean up the text
            content_text = ' '.join(content_text.split())[:5000]  # Limit to 5000 chars
            full_content = f"{title_text}\n\n{content_text}" if title_text else content_text
            
            if not full_content.strip():
                messages.error(request, 'Could not extract content from the provided URL.')
                return redirect('dashboard')
            
            # Create analysis
            gemini_service = GeminiAnalysisService()
            analysis_result = gemini_service.analyze_content_for_misinformation(full_content)
            
            # Save to database
            analysis = ContentAnalysis.objects.create(
                user=request.user,
                original_content=full_content,
                content_type='URL',
                source_url=url,
                credibility_score=analysis_result.get('credibility_score', 50),
                risk_level=analysis_result.get('risk_level', 'MEDIUM'),
                confidence_level=analysis_result.get('confidence_level', 'MEDIUM'),
                misinformation_flags=analysis_result.get('misinformation_flags', []),
                bias_analysis=analysis_result.get('bias_analysis', {}),
                recommendations=analysis_result.get('recommendations', []),
                fact_check_summary=analysis_result.get('fact_check_summary', '')
            )
            
            messages.success(request, 'URL content analyzed successfully!')
            return redirect('analysis_detail', analysis_id=analysis.id)
            
        except Exception as e:
            logger.error(f"Error analyzing URL {url}: {str(e)}")
            messages.error(request, f'Error analyzing URL: {str(e)}')
            return redirect('dashboard')
    
    return redirect('dashboard')


@login_required
def analyze_youtube(request):
    """Analyze YouTube video content (title, description, comments)."""
    if request.method == 'POST':
        youtube_url = request.POST.get('youtube_url')
        if not youtube_url:
            messages.error(request, 'Please provide a valid YouTube URL.')
            return redirect('dashboard')
        
        try:
            # Import enhanced analysis service
            from .enhanced_analysis_service import EnhancedContentAnalysisService
            
            # Extract real video content
            enhanced_service = EnhancedContentAnalysisService()
            video_data = enhanced_service.analyze_youtube_content(youtube_url)
            
            # Handle different types of errors with specific messages
            if "error" in video_data:
                error_msg = video_data['error']
                if "not found or private" in error_msg.lower():
                    messages.error(request, 'The YouTube video is private, deleted, or not found. Please check the URL and try again.')
                elif "quota exceeded" in error_msg.lower():
                    messages.warning(request, 'YouTube API quota exceeded. The analysis will proceed with limited data.')
                elif "invalid youtube url" in error_msg.lower():
                    messages.error(request, 'Invalid YouTube URL format. Please provide a valid YouTube video link.')
                elif "age-restricted" in error_msg.lower():
                    messages.warning(request, 'This video is age-restricted. Analysis may be limited.')
                else:
                    messages.warning(request, f'Could not fully extract video details: {error_msg}. Analysis will proceed with available data.')
                
                content_text = video_data.get('extracted_content', f"Error analyzing YouTube video: {error_msg}")
            else:
                content_text = video_data['extracted_content']
            
            # Create analysis with Gemini AI
            gemini_service = GeminiAnalysisService()
            analysis_result = gemini_service.analyze_content_for_misinformation(content_text)
            
            # Save to database
            analysis = ContentAnalysis.objects.create(
                user=request.user,
                original_content=content_text,
                content_type='YOUTUBE',
                source_url=youtube_url,
                credibility_score=analysis_result.get('credibility_score', 50),
                risk_level=analysis_result.get('risk_level', 'MEDIUM'),
                confidence_level=analysis_result.get('confidence_level', 'MEDIUM'),
                misinformation_flags=analysis_result.get('misinformation_flags', []),
                bias_analysis=analysis_result.get('bias_analysis', {}),
                recommendations=analysis_result.get('recommendations', []),
                fact_check_summary=analysis_result.get('fact_check_summary', '')
            )
            
            # Provide appropriate success message based on extraction quality
            if "error" in video_data:
                success_message = 'YouTube video analysis completed with limitations. Please review the results carefully.'
            else:
                success_message = 'YouTube video analyzed successfully!'
            
            messages.success(request, success_message)
            return redirect('analysis_detail', analysis_id=analysis.id)
            
        except Exception as e:
            logger.error(f"Error analyzing YouTube video {youtube_url}: {str(e)}")
            if "private" in str(e).lower() or "unavailable" in str(e).lower():
                messages.error(request, 'Unable to access the YouTube video. It may be private, deleted, or restricted.')
            elif "quota" in str(e).lower():
                messages.error(request, 'YouTube API service is currently unavailable. Please try again later.')
            else:
                messages.error(request, f'An unexpected error occurred while analyzing the video. Please try again.')
            return redirect('dashboard')
    
    return redirect('dashboard')


@login_required
def analyze_social(request):
    """Analyze social media posts (Facebook, LinkedIn, etc.)."""
    if request.method == 'POST':
        social_url = request.POST.get('social_url')
        platform = request.POST.get('platform', 'social')
        
        if not social_url:
            messages.error(request, 'Please provide a valid social media URL.')
            return redirect('dashboard')
        
        try:
            # Import enhanced analysis service
            from .enhanced_analysis_service import EnhancedContentAnalysisService
            
            # Extract real social media content
            enhanced_service = EnhancedContentAnalysisService()
            social_data = enhanced_service.analyze_social_content(social_url, platform)
            
            if "error" in social_data:
                content_text = social_data.get('extracted_content', f"Error analyzing {platform} post: {social_data['error']}")
            else:
                content_text = social_data['extracted_content']
            
            # Create analysis with Gemini AI
            gemini_service = GeminiAnalysisService()
            analysis_result = gemini_service.analyze_content_for_misinformation(content_text)
            
            # Save to database
            analysis = ContentAnalysis.objects.create(
                user=request.user,
                original_content=content_text,
                content_type=platform.upper(),
                source_url=social_url,
                credibility_score=analysis_result.get('credibility_score', 50),
                risk_level=analysis_result.get('risk_level', 'MEDIUM'),
                confidence_level=analysis_result.get('confidence_level', 'MEDIUM'),
                misinformation_flags=analysis_result.get('misinformation_flags', []),
                bias_analysis=analysis_result.get('bias_analysis', {}),
                recommendations=analysis_result.get('recommendations', []),
                fact_check_summary=analysis_result.get('fact_check_summary', '')
            )
            
            success_message = f'{platform.title()} post analyzed successfully!'
            if "error" in social_data:
                success_message += f" (Note: {social_data['error']})"
            
            messages.success(request, success_message)
            return redirect('analysis_detail', analysis_id=analysis.id)
            
        except Exception as e:
            logger.error(f"Error analyzing {platform} post {social_url}: {str(e)}")
            messages.error(request, f'Error analyzing {platform} post: {str(e)}')
            return redirect('dashboard')
    
    return redirect('dashboard')


@login_required
def analyze_image(request):
    """Analyze uploaded images/screenshots for misinformation."""
    if request.method == 'POST':
        image_file = request.FILES.get('image')
        if not image_file:
            messages.error(request, 'Please upload an image file.')
            return redirect('dashboard')
        
        try:
            # Validate file type
            allowed_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif']
            if image_file.content_type not in allowed_types:
                messages.error(request, 'Please upload a valid image file (JPG, PNG, GIF).')
                return redirect('dashboard')
            
            # Validate file size (10MB limit)
            if image_file.size > 10 * 1024 * 1024:
                messages.error(request, 'Image file too large. Please upload a file smaller than 10MB.')
                return redirect('dashboard')
            
            # Import enhanced analysis service
            from .enhanced_analysis_service import EnhancedContentAnalysisService
            
            # Extract text from image using OCR
            enhanced_service = EnhancedContentAnalysisService()
            image_data = enhanced_service.analyze_image_content(image_file)
            
            if "error" in image_data:
                content_text = image_data.get('extracted_content', f"Error analyzing image: {image_data['error']}")
            else:
                content_text = image_data['extracted_content']
            
            # Create analysis with Gemini AI
            gemini_service = GeminiAnalysisService()
            analysis_result = gemini_service.analyze_content_for_misinformation(content_text)
            
            # Save to database
            analysis = ContentAnalysis.objects.create(
                user=request.user,
                original_content=content_text,
                content_type='IMAGE',
                credibility_score=analysis_result.get('credibility_score', 50),
                risk_level=analysis_result.get('risk_level', 'MEDIUM'),
                confidence_level=analysis_result.get('confidence_level', 'MEDIUM'),
                misinformation_flags=analysis_result.get('misinformation_flags', []),
                bias_analysis=analysis_result.get('bias_analysis', {}),
                recommendations=analysis_result.get('recommendations', []),
                fact_check_summary=analysis_result.get('fact_check_summary', '')
            )
            
            success_message = 'Image analyzed successfully!'
            if "error" in image_data:
                success_message += f" (Note: {image_data['error']})"
            elif image_data.get('has_text'):
                success_message += ' Text was extracted and analyzed for misinformation.'
            else:
                success_message += ' No text found in image.'
            
            messages.success(request, success_message)
            return redirect('analysis_detail', analysis_id=analysis.id)
            
        except Exception as e:
            logger.error(f"Error analyzing image {image_file.name}: {str(e)}")
            messages.error(request, f'Error analyzing image: {str(e)}')
            return redirect('dashboard')
    
    return redirect('dashboard')


def custom_logout(request):
    """Custom logout view that handles both GET and POST requests."""
    if request.user.is_authenticated:
        logout(request)
        messages.success(request, 'You have been successfully logged out.')
    return redirect(settings.LOGOUT_REDIRECT_URL or '/')
