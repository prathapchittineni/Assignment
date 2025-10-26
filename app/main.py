from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import logging
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import os
from dotenv import load_dotenv
import time
import mimetypes
import io
import requests
import json
import base64
from pptx import Presentation
from docx import Document
from PyPDF2 import PdfReader
from PIL import Image
import pytesseract

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gemini-analyzer")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
if not OPENROUTER_API_KEY:
    raise RuntimeError("OPENROUTER_API_KEY is not set. Add it to your environment or .env file.")

# OpenRouter configuration
SITE_URL = os.getenv("SITE_URL", "http://localhost:8000")
SITE_NAME = os.getenv("SITE_NAME", "TalkToDocs")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"

# Available models in order of preference
AVAILABLE_MODELS = [
    "meta-llama/llama-3.2-3b-instruct",
    "microsoft/phi-3-mini-128k-instruct", 
    "anthropic/claude-3-haiku",
    "google/gemini-2.0-flash-exp:free",
]

MODEL_NAME = AVAILABLE_MODELS[0]

ALLOWED_EXTENSIONS = {
    "pdf", "docx", "pptx", "md", "txt", "png", "jpg", "jpeg", "mp3", "mp4"
}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


class AnalyzeResponse(BaseModel):
    source_type: str
    extracted_content: str
    answer: str
    model: str


app = FastAPI(title="TalkToDocs - AI Document Analyzer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

# Serve static files (e.g., CSS/JS) if any under /public
app.mount("/public", StaticFiles(directory=PUBLIC_DIR), name="public")


@app.get("/")
async def get_index():
    index_path = os.path.join(PUBLIC_DIR, "index.html")
    if not os.path.exists(index_path):
        raise HTTPException(status_code=404, detail="index.html not found")
    return FileResponse(index_path)


@app.get("/healthz")
async def healthz():
    # Basic health: confirms server is running and config loaded
    info = {
        "status": "ok",
        "model": MODEL_NAME,
        "publicDirExists": os.path.exists(PUBLIC_DIR),
    }
    return info


def _validate_file(file: UploadFile) -> None:
    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "jpeg":
        ext = "jpg"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")


async def _read_limited(file: UploadFile, limit: int) -> bytes:
    data = await file.read()
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="File too large (max 20 MB)")
    return data


def _get_openrouter_headers() -> Dict[str, str]:
    """Get headers for OpenRouter API requests"""
    return {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": SITE_URL,
        "X-Title": SITE_NAME,
    }


def _try_openrouter_models(payload: dict, max_retries: int = 2) -> Dict[str, Any]:
    """Try different OpenRouter models if one fails"""
    last_error = None
    
    for model in AVAILABLE_MODELS:
        payload["model"] = model
        
        for attempt in range(max_retries):
            try:
                response = requests.post(
                    url=OPENROUTER_BASE_URL,
                    headers=_get_openrouter_headers(),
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


def _extract_text_local(data: bytes, filename: str) -> Optional[str]:
    """Extract text locally from all supported types"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "jpeg":
        ext = "jpg"
    
    try:
        if ext == "pptx":
            prs = Presentation(io.BytesIO(data))
            texts = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text:
                        texts.append(shape.text)
            return "\n".join(texts).strip()
        
        elif ext == "docx":
            doc = Document(io.BytesIO(data))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()
        
        elif ext == "pdf":
            reader = PdfReader(io.BytesIO(data))
            texts = []
            for page in reader.pages:
                txt = page.extract_text()
                if txt:
                    texts.append(txt)
            return "\n".join(texts).strip()
        
        elif ext in ("txt", "md"):
            # Plain text or markdown: decode directly
            return data.decode("utf-8", errors="ignore").strip()
        
        elif ext in ("png", "jpg"):
            # OCR for images
            img = Image.open(io.BytesIO(data))
            text = pytesseract.image_to_string(img)
            return text.strip() if text else None
        
        elif ext in ("mp3", "mp4"):
            # Audio/video: return a note that transcription is not available locally
            return f"[Audio/video file: {filename}. Automatic transcription requires API support.]"
    
    except Exception as e:
        logger.warning(f"Local extraction failed for {filename}: {e}")
    return None


def _analyze_with_openrouter(file_data: bytes, filename: str, question: str) -> dict:
    """Analyze file using OpenRouter API with local text extraction"""
    # First try to extract text locally
    extracted_text = _extract_text_local(file_data, filename)
    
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
        
        result = _try_openrouter_models(payload, 2)
        if result["success"]:
            result["extracted_content"] = extracted_text
        return result
    else:
        # For images, try direct upload
        mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if mime_type.startswith('image/'):
            base64_data = base64.b64encode(file_data).decode('utf-8')
            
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
            
            return _try_openrouter_models(payload, 2)
        else:
            raise Exception(f"Could not extract text from {filename} and file upload not supported for this file type")


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    question: str = Form(...),
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
):
    if (file is None and not url) or (file is not None and url):
        raise HTTPException(status_code=400, detail="Provide exactly one of: file or url")

    try:
        if file is not None:
            _validate_file(file)
            data = await _read_limited(file, MAX_FILE_SIZE_BYTES)
            
            # Use OpenRouter for file analysis
            result = _analyze_with_openrouter(data, file.filename or "unknown", question)
            
            if not result["success"]:
                raise HTTPException(status_code=500, detail=f"Analysis failed: {result.get('error', 'Unknown error')}")
            
            return AnalyzeResponse(
                source_type="file",
                extracted_content=result.get("extracted_content", ""),
                answer=result["answer"],
                model=result["model"],
            )

        # URL path: use OpenRouter for URL analysis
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
        
        result = _try_openrouter_models(payload, 2)
        if not result["success"]:
            raise HTTPException(status_code=500, detail=f"URL analysis failed: {result.get('error', 'Unknown error')}")
        
        return AnalyzeResponse(
            source_type="url",
            extracted_content=result["answer"],
            answer=result["answer"],
            model=result["model"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unhandled error in /analyze")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    # Optional: allow running `python app/main.py` directly
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)