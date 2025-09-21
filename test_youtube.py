#!/usr/bin/env python3
"""
Test script for YouTube analysis functionality
"""
import os
import sys
import django

# Setup Django environment
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'misinformation_detector.settings')
django.setup()

from content_analyzer.enhanced_analysis_service import EnhancedContentAnalysisService

def test_youtube_analysis():
    """Test YouTube analysis with the provided URL."""
    test_url = "https://www.youtube.com/watch?v=onr80iOoEXs"
    
    print(f"Testing YouTube analysis with URL: {test_url}")
    print("-" * 60)
    
    try:
        service = EnhancedContentAnalysisService()
        result = service.analyze_youtube_content(test_url)
        
        if "error" in result:
            print(f"❌ Error occurred: {result['error']}")
            print(f"📄 Content extracted: {result.get('extracted_content', 'None')[:200]}...")
        else:
            print("✅ Successfully extracted video data!")
            print(f"🎬 Title: {result.get('title', 'N/A')}")
            print(f"👤 Author: {result.get('author', 'N/A')}")
            print(f"👀 Views: {result.get('views', 0):,}")
            print(f"⏱️ Duration: {result.get('length', 0)} seconds")
            print(f"📝 Description: {result.get('description', 'N/A')[:100]}...")
            print(f"🏷️ Keywords: {result.get('keywords', [])[:5]}")
            
            # Show extracted content preview
            content = result.get('extracted_content', '')
            print(f"\n📄 Extracted content ({len(content)} chars):")
            print(content[:500] + "..." if len(content) > 500 else content)
        
    except Exception as e:
        print(f"❌ Exception occurred: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_youtube_analysis()