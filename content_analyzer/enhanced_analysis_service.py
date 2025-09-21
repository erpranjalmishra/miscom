"""
Enhanced Analysis Service for Real-World Content Analysis
This service provides actual functionality for YouTube, Social Media, and Image analysis.
"""

import os
import re
import logging
from io import BytesIO
from typing import Dict, List, Optional, Tuple
import requests
from PIL import Image
import pytesseract
from pytube import YouTube
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

# YouTube Data API imports
try:
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    YOUTUBE_API_AVAILABLE = True
except ImportError:
    YOUTUBE_API_AVAILABLE = False

logger = logging.getLogger(__name__)


class YouTubeAnalysisService:
    """Service for extracting and analyzing YouTube video content."""
    
    def __init__(self):
        self.api_key = getattr(settings, 'YOUTUBE_API_KEY', None)
        if not self.api_key and YOUTUBE_API_AVAILABLE:
            logger.warning("YouTube API key not found in settings. Falling back to pytube only.")
    
    def extract_video_content(self, youtube_url: str) -> Dict:
        """Extract video metadata, description, and comments from YouTube URL."""
        try:
            # Extract video ID
            video_id_match = re.search(r'(?:youtube\.com/watch\?v=|youtu\.be/)([a-zA-Z0-9_-]+)', youtube_url)
            if not video_id_match:
                return {"error": "Invalid YouTube URL format"}
            
            video_id = video_id_match.group(1)
            
            # Try YouTube Data API v3 first (more reliable)
            if self.api_key and YOUTUBE_API_AVAILABLE:
                video_data = self._extract_with_api(video_id, youtube_url)
                if not video_data.get('error'):
                    return video_data
                else:
                    logger.warning(f"YouTube API failed: {video_data.get('error')}. Trying pytube fallback.")
            
            # Fallback to pytube
            return self._extract_with_pytube(youtube_url, video_id)
            
        except Exception as e:
            logger.error(f"Error extracting YouTube content: {str(e)}")
            return {
                "error": f"Failed to extract video content: {str(e)}",
                "extracted_content": f"YouTube Video Analysis for: {youtube_url}\n\nError: Could not extract video details. The video may be private, unavailable, or age-restricted."
            }
    
    def _extract_with_api(self, video_id: str, youtube_url: str) -> Dict:
        """Extract video content using YouTube Data API v3."""
        try:
            # Build YouTube API client
            youtube = build('youtube', 'v3', developerKey=self.api_key)
            
            # Get video details
            video_response = youtube.videos().list(
                part='snippet,statistics,contentDetails',
                id=video_id
            ).execute()
            
            if not video_response['items']:
                return {"error": "Video not found or private"}
            
            video_info = video_response['items'][0]
            snippet = video_info['snippet']
            statistics = video_info['statistics']
            content_details = video_info['contentDetails']
            
            # Parse duration
            duration_str = content_details.get('duration', 'PT0S')
            duration_seconds = self._parse_duration(duration_str)
            
            # Extract data
            video_data = {
                "title": snippet.get('title', 'No title'),
                "description": snippet.get('description', ''),
                "views": int(statistics.get('viewCount', 0)),
                "length": duration_seconds,
                "author": snippet.get('channelTitle', 'Unknown Channel'),
                "publish_date": snippet.get('publishedAt', ''),
                "keywords": snippet.get('tags', []),
                "video_id": video_id,
                "url": youtube_url,
                "like_count": int(statistics.get('likeCount', 0)),
                "comment_count": int(statistics.get('commentCount', 0))
            }
            
            # Get comments (optional, limited to avoid quota issues)
            try:
                comments_response = youtube.commentThreads().list(
                    part='snippet',
                    videoId=video_id,
                    maxResults=5,  # Limit to avoid quota issues
                    order='relevance'
                ).execute()
                
                comments = []
                for item in comments_response.get('items', []):
                    comment = item['snippet']['topLevelComment']['snippet']
                    comments.append({
                        'text': comment['textDisplay'],
                        'author': comment['authorDisplayName'],
                        'likes': comment.get('likeCount', 0)
                    })
                video_data['top_comments'] = comments
            except Exception as e:
                logger.warning(f"Could not fetch comments: {e}")
                video_data['top_comments'] = []
            
            # Combine all text content for analysis
            content_text = f"YouTube Video: {video_data['title']}\n\n"
            content_text += f"Channel: {video_data['author']}\n"
            content_text += f"Views: {video_data['views']:,}\n"
            content_text += f"Duration: {video_data['length']} seconds\n"
            content_text += f"Likes: {video_data['like_count']:,}\n"
            content_text += f"Comments: {video_data['comment_count']:,}\n\n"
            
            if video_data['description']:
                # Limit description length
                description = video_data['description']
                if len(description) > 1000:
                    description = description[:1000] + "..."
                content_text += f"Description:\n{description}\n\n"
            
            if video_data['keywords']:
                content_text += f"Tags: {', '.join(video_data['keywords'][:10])}\n\n"
            
            # Add top comments for context
            if video_data['top_comments']:
                content_text += "Top Comments:\n"
                for i, comment in enumerate(video_data['top_comments'], 1):
                    comment_text = comment['text']
                    if len(comment_text) > 100:
                        comment_text = comment_text[:100] + "..."
                    content_text += f"{i}. {comment['author']}: {comment_text}\n"
                content_text += "\n"
            
            # Add context for analysis
            content_text += f"Video URL: {youtube_url}\n"
            content_text += f"Published: {video_data['publish_date']}\n"
            content_text += f"Video analysis extracted using YouTube Data API v3"
            
            video_data['extracted_content'] = content_text
            return video_data
            
        except HttpError as e:
            error_message = f"YouTube API error: {e}"
            if "quotaExceeded" in str(e):
                error_message = "YouTube API quota exceeded"
            elif "videoNotFound" in str(e):
                error_message = "Video not found or private"
            return {"error": error_message}
        except Exception as e:
            return {"error": f"API extraction failed: {str(e)}"}
    
    def _extract_with_pytube(self, youtube_url: str, video_id: str) -> Dict:
        """Extract video content using pytube as fallback."""
        try:
            # Use pytube to extract video information
            yt = YouTube(youtube_url)
            
            # Extract basic metadata
            video_data = {
                "title": yt.title,
                "description": yt.description,
                "views": yt.views,
                "length": yt.length,
                "author": yt.author,
                "publish_date": str(yt.publish_date) if yt.publish_date else None,
                "keywords": yt.keywords if hasattr(yt, 'keywords') else [],
                "video_id": video_id,
                "url": youtube_url
            }
            
            # Combine all text content for analysis
            content_text = f"YouTube Video: {video_data['title']}\n\n"
            content_text += f"Channel: {video_data['author']}\n"
            content_text += f"Views: {video_data['views']:,}\n"
            content_text += f"Duration: {video_data['length']} seconds\n\n"
            
            if video_data['description']:
                # Limit description length
                description = video_data['description']
                if len(description) > 1000:
                    description = description[:1000] + "..."
                content_text += f"Description:\n{description}\n\n"
            
            if video_data['keywords']:
                content_text += f"Keywords: {', '.join(video_data['keywords'][:10])}\n\n"
            
            # Add context for analysis
            content_text += f"Video URL: {youtube_url}\n"
            content_text += f"Published: {video_data['publish_date']}\n"
            content_text += f"Video analysis extracted using pytube (fallback method)"
            
            video_data['extracted_content'] = content_text
            return video_data
            
        except Exception as e:
            logger.error(f"Error extracting YouTube content with pytube: {str(e)}")
            return {
                "error": f"Could not extract video details. The video may be private, unavailable, or age-restricted.",
                "extracted_content": f"YouTube Video Analysis for: {youtube_url}\n\nError: Could not extract video details. The video may be private, unavailable, or age-restricted."
            }
    
    def _parse_duration(self, duration_str: str) -> int:
        """Parse ISO 8601 duration format (PT1H2M3S) to seconds."""
        import re
        pattern = re.compile(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?')
        match = pattern.match(duration_str)
        if not match:
            return 0
        
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)
        
        return hours * 3600 + minutes * 60 + seconds


class SocialMediaAnalysisService:
    """Service for analyzing social media content."""
    
    def __init__(self):
        pass
    
    def extract_social_content(self, social_url: str, platform: str) -> Dict:
        """Extract content from social media posts."""
        try:
            # Basic URL validation
            platform_domains = {
                'facebook': ['facebook.com', 'fb.com'],
                'linkedin': ['linkedin.com'],
                'twitter': ['twitter.com', 'x.com'],
                'instagram': ['instagram.com']
            }
            
            platform_lower = platform.lower()
            if platform_lower in platform_domains:
                valid_domain = any(domain in social_url for domain in platform_domains[platform_lower])
                if not valid_domain:
                    return {"error": f"URL does not appear to be from {platform}"}
            
            # For now, we'll use web scraping approach
            # Note: In production, you should use official APIs when available
            content_data = self._scrape_social_content(social_url, platform)
            
            return content_data
            
        except Exception as e:
            logger.error(f"Error extracting {platform} content: {str(e)}")
            return {
                "error": f"Failed to extract {platform} content: {str(e)}",
                "extracted_content": f"{platform.title()} Post Analysis for: {social_url}\n\nError: Could not extract post content. The post may be private, deleted, or protected."
            }
    
    def _scrape_social_content(self, url: str, platform: str) -> Dict:
        """Scrape content from social media URLs (basic implementation)."""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract basic metadata
            title = None
            description = None
            
            # Try to get Open Graph data
            og_title = soup.find('meta', property='og:title')
            og_description = soup.find('meta', property='og:description')
            
            if og_title:
                title = og_title.get('content', '')
            if og_description:
                description = og_description.get('content', '')
            
            # Fallback to page title
            if not title:
                title_tag = soup.find('title')
                if title_tag:
                    title = title_tag.get_text()
            
            # Try to extract main content
            content_selectors = [
                '[data-testid*="post"]',  # Facebook/Twitter
                'article',
                '.post-content',
                '.entry-content',
                'main'
            ]
            
            main_content = ""
            for selector in content_selectors:
                elements = soup.select(selector)
                if elements:
                    main_content = ' '.join([elem.get_text().strip() for elem in elements[:3]])
                    break
            
            # Construct analysis content
            content_text = f"{platform.title()} Post Analysis\n\n"
            content_text += f"URL: {url}\n\n"
            
            if title:
                content_text += f"Title/Headline: {title}\n\n"
            
            if description:
                content_text += f"Description: {description}\n\n"
            
            if main_content:
                # Limit content length
                if len(main_content) > 2000:
                    main_content = main_content[:2000] + "..."
                content_text += f"Post Content:\n{main_content}\n\n"
            
            content_text += f"Platform: {platform.title()}\n"
            content_text += "Note: Content extracted via web scraping. Some information may be limited due to platform restrictions."
            
            return {
                "title": title or "No title extracted",
                "description": description or "No description available",
                "content": main_content or "No content extracted",
                "platform": platform,
                "url": url,
                "extracted_content": content_text
            }
            
        except requests.RequestException as e:
            logger.error(f"Error fetching {platform} content: {str(e)}")
            return {
                "error": f"Network error: {str(e)}",
                "extracted_content": f"{platform.title()} Post Analysis for: {url}\n\nError: Could not access the post. It may be private or require authentication."
            }
        except Exception as e:
            logger.error(f"Error parsing {platform} content: {str(e)}")
            return {
                "error": f"Parsing error: {str(e)}",
                "extracted_content": f"{platform.title()} Post Analysis for: {url}\n\nError: Could not parse the post content."
            }


class ImageAnalysisService:
    """Service for analyzing images and screenshots using OCR."""
    
    def __init__(self):
        # Configure Tesseract path if needed (adjust for your system)
        # pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        pass
    
    def extract_text_from_image(self, image_file) -> Dict:
        """Extract text from image using OCR."""
        try:
            # Open and process the image
            image = Image.open(image_file)
            
            # Convert to RGB if necessary
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Try to extract text using Tesseract OCR
            try:
                extracted_text = pytesseract.image_to_string(image)
            except pytesseract.TesseractNotFoundError:
                # Fallback if Tesseract is not installed
                extracted_text = ""
                logger.warning("Tesseract OCR not found. Install Tesseract for text extraction from images.")
            except Exception as ocr_error:
                # Other OCR errors
                extracted_text = ""
                logger.warning(f"OCR processing failed: {str(ocr_error)}")
            
            # Clean up the extracted text
            cleaned_text = self._clean_extracted_text(extracted_text)
            
            # Get image metadata
            image_info = {
                "filename": getattr(image_file, 'name', 'uploaded_image'),
                "format": image.format,
                "size": image.size,
                "mode": image.mode
            }
            
            # Construct analysis content
            content_text = f"Image/Screenshot Analysis\n\n"
            content_text += f"File: {image_info['filename']}\n"
            content_text += f"Format: {image_info['format']}\n"
            content_text += f"Size: {image_info['size'][0]}x{image_info['size'][1]} pixels\n\n"
            
            if cleaned_text.strip():
                content_text += f"Extracted Text:\n{cleaned_text}\n\n"
                content_text += "Analysis: Text extracted from image using OCR technology."
            else:
                content_text += "No readable text found in the image.\n\n"
                content_text += "Analysis: Image appears to contain no text, text is not clearly readable, or OCR is not available."
            
            return {
                "extracted_text": cleaned_text,
                "image_info": image_info,
                "has_text": bool(cleaned_text.strip()),
                "extracted_content": content_text
            }
            
        except Exception as e:
            logger.error(f"Error extracting text from image: {str(e)}")
            return {
                "error": f"Image processing failed: {str(e)}",
                "extracted_content": f"Image Analysis Error\n\nFailed to process the uploaded image. Please ensure the file is a valid image format (JPG, PNG, GIF)."
            }
    
    def _clean_extracted_text(self, text: str) -> str:
        """Clean and normalize extracted text."""
        if not text:
            return ""
        
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove common OCR artifacts
        text = re.sub(r'[^\w\s\.\,\!\?\;\:\-\(\)\[\]\{\}\"\']+', ' ', text)
        
        # Clean up line breaks
        text = text.replace('\n\n+', '\n\n')
        
        return text.strip()


class EnhancedContentAnalysisService:
    """Main service that coordinates all enhanced analysis functionality."""
    
    def __init__(self):
        self.youtube_service = YouTubeAnalysisService()
        self.social_service = SocialMediaAnalysisService()
        self.image_service = ImageAnalysisService()
    
    def analyze_youtube_content(self, youtube_url: str) -> Dict:
        """Analyze YouTube video content."""
        video_data = self.youtube_service.extract_video_content(youtube_url)
        return video_data
    
    def analyze_social_content(self, social_url: str, platform: str) -> Dict:
        """Analyze social media content."""
        social_data = self.social_service.extract_social_content(social_url, platform)
        return social_data
    
    def analyze_image_content(self, image_file) -> Dict:
        """Analyze image content using OCR."""
        image_data = self.image_service.extract_text_from_image(image_file)
        return image_data