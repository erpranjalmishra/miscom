# Enhanced Analysis Setup Guide

## Overview
The platform now includes enhanced analysis capabilities for:
- **YouTube Videos**: Real content extraction using pytube
- **Social Media Posts**: Web scraping for Facebook, LinkedIn, Twitter
- **Images/Screenshots**: OCR text extraction using Tesseract

## Required Packages (Already Installed)
```bash
pip install pytube pillow pytesseract selenium webdriver-manager
```

## Optional: Tesseract OCR Installation

### For Windows:
1. Download Tesseract from: https://github.com/UB-Mannheim/tesseract/wiki
2. Install to default location (usually `C:\Program Files\Tesseract-OCR\`)
3. Add to system PATH or update the path in `enhanced_analysis_service.py`

### For Linux/Mac:
```bash
# Ubuntu/Debian
sudo apt-get install tesseract-ocr

# macOS with Homebrew
brew install tesseract
```

## Enhanced Features

### 1. YouTube Analysis
- Extracts video title, description, metadata
- Analyzes view count, duration, keywords
- Works with public YouTube videos
- Handles private/unavailable videos gracefully

### 2. Social Media Analysis
- Supports Facebook, LinkedIn, Twitter/X, Instagram
- Extracts post content using web scraping
- Respects robots.txt and rate limiting
- Handles private/protected posts

### 3. Image/Screenshot Analysis
- OCR text extraction from uploaded images
- Supports JPG, PNG, GIF formats
- Analyzes extracted text for misinformation
- Works without Tesseract (with reduced functionality)

## Platform Features

### Export Functionality
- **PDF**: Professional analysis reports
- **DOCX**: Editable Word documents
- **PPTX**: PowerPoint presentations
- **XLSX**: Excel spreadsheets
- **JSON**: Raw data export
- **TXT**: Plain text reports

### Missing Templates (Created)
- Analysis History (`/history/`)
- Public Analyses (`/public/`)
- User Feedback (`/feedback/`)

## Usage Examples

### YouTube Analysis
```
https://www.youtube.com/watch?v=VIDEO_ID
https://youtu.be/VIDEO_ID
```

### Social Media URLs
```
Facebook: https://www.facebook.com/user/posts/123456
LinkedIn: https://www.linkedin.com/posts/user_activity-123456
Twitter: https://twitter.com/user/status/123456
```

### Image Upload
- Drag and drop or browse for images
- Automatic text extraction and analysis
- Support for screenshots with text content

## Notes
- Enhanced analysis may take longer than demo mode
- Some content may be inaccessible due to privacy settings
- OCR accuracy depends on image quality and text clarity
- Social media scraping respects platform policies