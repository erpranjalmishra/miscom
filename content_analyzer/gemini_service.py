"""
Google Gemini API Service for Misinformation Detection
This service handles all interactions with the Google Gemini API for analyzing content.
"""

import google.generativeai as genai
from django.conf import settings
import logging
import json
import re
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class GeminiAnalysisService:
    """Service class for interacting with Google Gemini API to analyze content for misinformation."""
    
    def __init__(self):
        """Initialize the Gemini API client."""
        if settings.GEMINI_API_KEY:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.model = genai.GenerativeModel('gemini-1.5-flash')
        else:
            logger.warning("Gemini API key not configured")
            self.model = None
    
    def analyze_content_for_misinformation(self, content: str, content_type: str = "text") -> Dict:
        """
        Analyze content for potential misinformation using Gemini AI.
        
        Args:
            content (str): The content to analyze
            content_type (str): Type of content (text, article, social_media, etc.)
            
        Returns:
            Dict: Analysis results containing credibility score, flags, and explanations
        """
        if not self.model:
            return self._get_fallback_response("API not configured")
        
        try:
            prompt = self._create_analysis_prompt(content, content_type)
            response = self.model.generate_content(prompt)
            
            if response.text:
                return self._parse_analysis_response(response.text)
            else:
                return self._get_fallback_response("No response from API")
                
        except Exception as e:
            logger.error(f"Error analyzing content with Gemini: {str(e)}")
            return self._get_fallback_response(f"Analysis failed: {str(e)}")
    
    def fact_check_claims(self, claims: List[str]) -> Dict:
        """
        Fact-check specific claims using Gemini AI.
        
        Args:
            claims (List[str]): List of claims to fact-check
            
        Returns:
            Dict: Fact-checking results for each claim
        """
        if not self.model:
            return {"error": "API not configured"}
        
        try:
            prompt = self._create_fact_check_prompt(claims)
            response = self.model.generate_content(prompt)
            
            if response.text:
                return self._parse_fact_check_response(response.text)
            else:
                return {"error": "No response from API"}
                
        except Exception as e:
            logger.error(f"Error fact-checking claims: {str(e)}")
            return {"error": f"Fact-checking failed: {str(e)}"}
    
    def analyze_source_credibility(self, source_url: str, source_domain: str) -> Dict:
        """
        Analyze the credibility of a news source or website.
        
        Args:
            source_url (str): URL of the source
            source_domain (str): Domain of the source
            
        Returns:
            Dict: Source credibility analysis
        """
        if not self.model:
            return {"error": "API not configured"}
        
        try:
            prompt = self._create_source_analysis_prompt(source_url, source_domain)
            response = self.model.generate_content(prompt)
            
            if response.text:
                return self._parse_source_analysis_response(response.text)
            else:
                return {"error": "No response from API"}
                
        except Exception as e:
            logger.error(f"Error analyzing source credibility: {str(e)}")
            return {"error": f"Source analysis failed: {str(e)}"}
    
    def _create_analysis_prompt(self, content: str, content_type: str) -> str:
        """Create a comprehensive prompt for misinformation analysis."""
        prompt = f"""
You are an expert fact-checker and misinformation analyst. Analyze the following {content_type} content for potential misinformation, bias, and credibility issues.

Content to analyze:
"{content}"

Please provide a comprehensive analysis in the following JSON format:

{{
    "credibility_score": <integer from 0-100, where 100 is most credible>,
    "risk_level": "<LOW|MEDIUM|HIGH>",
    "misinformation_flags": [
        {{
            "type": "<type of issue: factual_error, bias, misleading_headline, etc.>",
            "severity": "<LOW|MEDIUM|HIGH>",
            "description": "<detailed explanation>",
            "evidence": "<supporting evidence or reasoning>"
        }}
    ],
    "fact_check_summary": "<overall assessment of factual accuracy>",
    "bias_analysis": {{
        "political_bias": "<LEFT|CENTER|RIGHT|UNKNOWN>",
        "bias_strength": "<SLIGHT|MODERATE|STRONG>",
        "emotional_language": "<LOW|MEDIUM|HIGH>",
        "sensationalism": "<LOW|MEDIUM|HIGH>"
    }},
    "source_quality_indicators": [
        "<list of positive or negative source quality indicators>"
    ],
    "recommendations": [
        "<actionable recommendations for readers>"
    ],
    "confidence_level": <integer from 0-100 indicating confidence in the analysis>
}}

Focus on:
1. Factual accuracy and verifiability
2. Logical consistency and reasoning
3. Source credibility and citations
4. Emotional manipulation tactics
5. Missing context or cherry-picked data
6. Conspiracy theories or unfounded claims
7. Misleading headlines or framing

Provide specific, actionable insights that help users understand potential issues with the content.
"""
        return prompt
    
    def _create_fact_check_prompt(self, claims: List[str]) -> str:
        """Create a prompt for fact-checking specific claims."""
        claims_text = "\n".join([f"{i+1}. {claim}" for i, claim in enumerate(claims)])
        
        prompt = f"""
As an expert fact-checker, please verify the following claims and provide detailed fact-checking results:

Claims to verify:
{claims_text}

For each claim, provide analysis in this JSON format:

{{
    "fact_check_results": [
        {{
            "claim_number": <integer>,
            "claim_text": "<original claim>",
            "verdict": "<TRUE|MOSTLY_TRUE|MIXED|MOSTLY_FALSE|FALSE|UNVERIFIABLE>",
            "accuracy_score": <integer from 0-100>,
            "explanation": "<detailed explanation of the verdict>",
            "sources": [
                "<list of reliable sources that support or contradict the claim>"
            ],
            "context": "<important context or nuance>",
            "related_misinformation": "<common misconceptions related to this claim>"
        }}
    ],
    "overall_assessment": "<summary of all claims>",
    "confidence_level": <integer from 0-100>
}}

Use reliable sources and provide clear reasoning for each verdict.
"""
        return prompt
    
    def _create_source_analysis_prompt(self, source_url: str, source_domain: str) -> str:
        """Create a prompt for analyzing source credibility."""
        prompt = f"""
Analyze the credibility and reliability of this news source/website:

URL: {source_url}
Domain: {source_domain}

Provide analysis in this JSON format:

{{
    "credibility_rating": "<VERY_HIGH|HIGH|MEDIUM|LOW|VERY_LOW>",
    "credibility_score": <integer from 0-100>,
    "source_type": "<mainstream_media|alternative_media|blog|academic|government|social_media|unknown>",
    "known_biases": [
        "<list of known political, ideological, or other biases>"
    ],
    "reliability_factors": {{
        "fact_checking_record": "<EXCELLENT|GOOD|FAIR|POOR|UNKNOWN>",
        "transparency": "<HIGH|MEDIUM|LOW>",
        "editorial_standards": "<HIGH|MEDIUM|LOW>",
        "correction_policy": "<STRONG|ADEQUATE|WEAK|NONE>"
    }},
    "red_flags": [
        "<list of concerning indicators>"
    ],
    "positive_indicators": [
        "<list of positive credibility indicators>"
    ],
    "recommendation": "<overall recommendation for users>",
    "additional_context": "<any relevant background information>"
}}

Consider factors like:
- Publication history and reputation
- Editorial standards and fact-checking practices
- Financial backing and potential conflicts of interest
- Known instances of misinformation
- Expert opinions and media literacy organization ratings
"""
        return prompt
    
    def _parse_analysis_response(self, response_text: str) -> Dict:
        """Parse the analysis response from Gemini."""
        try:
            # Try to extract JSON from the response
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group()
                return json.loads(json_str)
            else:
                # Fallback: create structured response from text
                return self._create_structured_response_from_text(response_text)
        except json.JSONDecodeError:
            return self._create_structured_response_from_text(response_text)
    
    def _parse_fact_check_response(self, response_text: str) -> Dict:
        """Parse the fact-check response from Gemini."""
        try:
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            else:
                return {"error": "Could not parse response", "raw_response": response_text}
        except json.JSONDecodeError:
            return {"error": "Invalid JSON response", "raw_response": response_text}
    
    def _parse_source_analysis_response(self, response_text: str) -> Dict:
        """Parse the source analysis response from Gemini."""
        try:
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            else:
                return {"error": "Could not parse response", "raw_response": response_text}
        except json.JSONDecodeError:
            return {"error": "Invalid JSON response", "raw_response": response_text}
    
    def _create_structured_response_from_text(self, text: str) -> Dict:
        """Create a structured response when JSON parsing fails."""
        # Basic sentiment analysis based on keywords
        risk_keywords = ['false', 'misleading', 'unverified', 'conspiracy', 'bias', 'propaganda']
        credible_keywords = ['accurate', 'verified', 'reliable', 'factual', 'credible', 'trustworthy']
        
        text_lower = text.lower()
        risk_count = sum(1 for keyword in risk_keywords if keyword in text_lower)
        credible_count = sum(1 for keyword in credible_keywords if keyword in text_lower)
        
        if risk_count > credible_count:
            credibility_score = max(20, 60 - (risk_count * 10))
            risk_level = "HIGH" if risk_count >= 3 else "MEDIUM"
        else:
            credibility_score = min(90, 70 + (credible_count * 5))
            risk_level = "LOW"
        
        return {
            "credibility_score": credibility_score,
            "risk_level": risk_level,
            "fact_check_summary": text[:500] + "..." if len(text) > 500 else text,
            "misinformation_flags": [],
            "bias_analysis": {
                "political_bias": "UNKNOWN",
                "bias_strength": "UNKNOWN",
                "emotional_language": "MEDIUM",
                "sensationalism": "MEDIUM"
            },
            "source_quality_indicators": ["Analysis based on text content"],
            "recommendations": ["Further verification recommended"],
            "confidence_level": 60,
            "raw_response": text
        }
    
    def _get_fallback_response(self, error_message: str) -> Dict:
        """Get a fallback response when API is unavailable."""
        return {
            "credibility_score": 50,
            "risk_level": "MEDIUM",
            "fact_check_summary": f"Unable to analyze content: {error_message}",
            "misinformation_flags": [],
            "bias_analysis": {
                "political_bias": "UNKNOWN",
                "bias_strength": "UNKNOWN",
                "emotional_language": "UNKNOWN",
                "sensationalism": "UNKNOWN"
            },
            "source_quality_indicators": ["API unavailable"],
            "recommendations": ["Manual verification recommended"],
            "confidence_level": 0,
            "error": error_message
        }


# Utility functions for content preprocessing
def extract_claims_from_text(text: str) -> List[str]:
    """Extract potential factual claims from text."""
    # Simple claim extraction based on sentence patterns
    sentences = re.split(r'[.!?]+', text)
    claims = []
    
    claim_indicators = [
        r'\b(according to|studies show|research indicates|data shows)\b',
        r'\b(scientists|experts|officials) (say|claim|report)\b',
        r'\b\d+%\b',  # Percentage claims
        r'\b(increased|decreased|rose|fell) by\b',
        r'\b(causes|leads to|results in)\b'
    ]
    
    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) > 20:  # Filter out very short sentences
            for pattern in claim_indicators:
                if re.search(pattern, sentence, re.IGNORECASE):
                    claims.append(sentence)
                    break
    
    return claims[:5]  # Limit to 5 claims to avoid overloading


def extract_urls_from_text(text: str) -> List[str]:
    """Extract URLs from text content."""
    url_pattern = r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
    return re.findall(url_pattern, text)


def get_domain_from_url(url: str) -> str:
    """Extract domain from URL."""
    import urllib.parse
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.netloc
    except:
        return url