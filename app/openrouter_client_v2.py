"""
OpenRouter API Client Module - Updated with Better Rate Limit Handling
Handles communication with OpenRouter's Gemini API for document analysis
"""

import requests
import json
import base64
import logging
from typing import Optional, Dict, Any, List
import time

logger = logging.getLogger(__name__)


class OpenRouterClient:
    """Client for interacting with OpenRouter's Gemini API"""
    
    def __init__(self, api_key: str, site_url: Optional[str] = None, site_name: Optional[str] = None):
        self.api_key = api_key
        self.site_url = site_url or "http://localhost:8000"
        self.site_name = site_name or "TalkToDocs"
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"
        
        # Try multiple models in order of preference (working models)
        self.models = [
            "meta-llama/llama-3.2-3b-instruct",      # Working Llama model
            "microsoft/phi-3-mini-128k-instruct",     # Working Phi model  
            "anthropic/claude-3-haiku",               # Working Claude model
            "google/gemini-2.0-flash-exp:free",       # Free but rate-limited
        ]
        
    def _get_headers(self) -> Dict[str, str]:
        """Get headers for API requests"""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.site_url,
            "X-Title": self.site_name,
        }
    
    def _encode_file_to_base64(self, file_data: bytes) -> str:
        """Encode file data to base64 for API transmission"""
        return base64.b64encode(file_data).decode('utf-8')
    
    def _get_mime_type(self, filename: str) -> str:
        """Get MIME type based on file extension"""
        mime_types = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'txt': 'text/plain',
            'md': 'text/markdown',
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'mp3': 'audio/mpeg',
            'mp4': 'video/mp4',
        }
        
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        return mime_types.get(ext, 'application/octet-stream')
    
    def _try_models(self, payload: dict, max_retries: int = 2) -> Dict[str, Any]:
        """Try different models if one fails due to rate limiting"""
        last_error = None
        
        for model in self.models:
            payload["model"] = model
            
            for attempt in range(max_retries):
                try:
                    response = requests.post(
                        url=self.base_url,
                        headers=self._get_headers(),
                        data=json.dumps(payload),
                        timeout=30
                    )
                    
                    if response.status_code == 200:
                        result = response.json()
                        return {
                            "success": True,
                            "answer": result.get("choices", [{}])[0].get("message", {}).get("content", ""),
                            "model": model,
                            "usage": result.get("usage", {})
                        }
                    elif response.status_code == 429:
                        # Rate limited - try next model
                        logger.warning(f"Model {model} is rate limited, trying next model...")
                        break
                    elif response.status_code in [500, 502, 503, 504] and attempt < max_retries - 1:
                        # Server error - retry same model
                        wait_time = 1
                        logger.warning(f"Server error {response.status_code} with {model}, retrying in {wait_time}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        error_msg = f"API request failed with status {response.status_code}: {response.text}"
                        logger.error(error_msg)
                        last_error = error_msg
                        break
                        
                except requests.exceptions.RequestException as e:
                    last_error = e
                    if attempt < max_retries - 1:
                        wait_time = 1
                        logger.warning(f"Request failed with {model}, retrying in {wait_time}s: {e}")
                        time.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Request failed after {max_retries} attempts with {model}: {e}")
                        break
        
        return {
            "success": False,
            "error": f"All models failed. Last error: {last_error}",
            "status_code": None
        }
    
    def analyze_file(self, file_data: bytes, filename: str, question: str, max_retries: int = 2) -> Dict[str, Any]:
        """
        Analyze a file using OpenRouter's API with local text extraction
        
        Args:
            file_data: Raw file bytes
            filename: Name of the file
            question: Question to ask about the file
            max_retries: Maximum number of retry attempts per model
            
        Returns:
            Dictionary containing the analysis results
        """
        # First try to extract text locally
        extracted_text = self._extract_text_local(file_data, filename)
        
        if extracted_text:
            # Use text analysis instead of file upload
            messages = [
                {
                    "role": "user",
                    "content": f"Please analyze this document content and answer the following question: {question}\n\nDocument content:\n{extracted_text}"
                }
            ]
            
            payload = {
                "messages": messages,
                "max_tokens": 2000,
                "temperature": 0.1
            }
            
            result = self._try_models(payload, max_retries)
            if result["success"]:
                result["extracted_content"] = extracted_text
            return result
        else:
            # Fallback: try direct file upload for images
            mime_type = self._get_mime_type(filename)
            if mime_type.startswith('image/'):
                base64_data = self._encode_file_to_base64(file_data)
                
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": f"Please analyze this image and answer the following question: {question}"
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{base64_data}"
                                }
                            }
                        ]
                    }
                ]
                
                payload = {
                    "messages": messages,
                    "max_tokens": 2000,
                    "temperature": 0.1
                }
                
                return self._try_models(payload, max_retries)
            else:
                return {
                    "success": False,
                    "error": f"Could not extract text from {filename} and file upload not supported for this file type",
                    "status_code": None
                }
    
    def _extract_text_local(self, file_data: bytes, filename: str) -> str:
        """Extract text locally from supported file types"""
        import io
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        if ext == 'jpeg':
            ext = 'jpg'
        
        try:
            if ext == 'pptx':
                from pptx import Presentation
                prs = Presentation(io.BytesIO(file_data))
                texts = []
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text:
                            texts.append(shape.text)
                return "\n".join(texts).strip()
            
            elif ext == 'docx':
                from docx import Document
                doc = Document(io.BytesIO(file_data))
                return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()
            
            elif ext == 'pdf':
                from PyPDF2 import PdfReader
                reader = PdfReader(io.BytesIO(file_data))
                texts = []
                for page in reader.pages:
                    txt = page.extract_text()
                    if txt:
                        texts.append(txt)
                return "\n".join(texts).strip()
            
            elif ext in ('txt', 'md'):
                return file_data.decode("utf-8", errors="ignore").strip()
            
            elif ext in ('png', 'jpg'):
                from PIL import Image
                import pytesseract
                img = Image.open(io.BytesIO(file_data))
                text = pytesseract.image_to_string(img)
                return text.strip() if text else ""
            
        except Exception as e:
            logger.warning(f"Local extraction failed for {filename}: {e}")
        
        return ""
    
    def analyze_url(self, url: str, question: str, max_retries: int = 2) -> Dict[str, Any]:
        """
        Analyze content from a URL using OpenRouter's API
        
        Args:
            url: URL to analyze
            question: Question to ask about the URL content
            max_retries: Maximum number of retry attempts per model
            
        Returns:
            Dictionary containing the analysis results
        """
        messages = [
            {
                "role": "user",
                "content": f"Please analyze the content at this URL and answer the following question: {question}\n\nURL: {url}"
            }
        ]
        
        payload = {
            "messages": messages,
            "max_tokens": 2000,
            "temperature": 0.1
        }
        
        return self._try_models(payload, max_retries)
    
    def extract_text_from_file(self, file_data: bytes, filename: str, max_retries: int = 2) -> Dict[str, Any]:
        """
        Extract text content from a file using OpenRouter's API
        
        Args:
            file_data: Raw file bytes
            filename: Name of the file
            max_retries: Maximum number of retry attempts per model
            
        Returns:
            Dictionary containing the extracted text
        """
        mime_type = self._get_mime_type(filename)
        base64_data = self._encode_file_to_base64(file_data)
        
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Please extract all the textual content from this file. Return only the text content, no additional commentary."
                    },
                    {
                        "type": "image_url" if mime_type.startswith('image/') else "file",
                        "image_url" if mime_type.startswith('image/') else "file_url": {
                            "url": f"data:{mime_type};base64,{base64_data}"
                        }
                    }
                ]
            }
        ]
        
        payload = {
            "messages": messages,
            "max_tokens": 2000,
            "temperature": 0.0
        }
        
        return self._try_models(payload, max_retries)
