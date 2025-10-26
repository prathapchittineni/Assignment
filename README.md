# TalkToDocs - AI Document Analyzer with OpenRouter

A FastAPI-based document analysis application that uses OpenRouter's Gemini API to analyze documents, images, and URLs.

## Features

- **Multi-format Support**: PDF, DOCX, PPTX, TXT, MD, PNG, JPG, MP3, MP4
- **URL Analysis**: Analyze content from web URLs
- **AI-Powered**: Uses Google's Gemini 2.0 Flash model via OpenRouter
- **Fallback Processing**: Local text extraction when API fails
- **Modern UI**: Clean, responsive web interface
- **CORS Support**: Ready for frontend integration

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Get OpenRouter API Key

1. Go to [OpenRouter.ai](https://openrouter.ai/)
2. Sign up for an account
3. Navigate to the API Keys section
4. Create a new API key
5. Copy the API key

### 3. Configure Environment Variables

Create a `.env` file in the project root:

```bash
# Copy the example file
cp .env.example .env
```

Edit the `.env` file and add your OpenRouter API key:

```env
OPENROUTER_API_KEY=your_actual_api_key_here
SITE_URL=http://localhost:8000
SITE_NAME=TalkToDocs
```

### 4. Run the Application

```bash
# Start the server
python app/main.py

# Or using uvicorn directly
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The application will be available at `http://localhost:8000`

## Usage

### Web Interface

1. Open your browser and go to `http://localhost:8000`
2. Choose between "File Upload" or "URL" analysis
3. Upload a file or enter a URL
4. Ask your question about the content
5. Click "Analyze" to get AI-powered insights

### API Endpoints

#### POST /analyze

Analyze a file or URL with a question.

**Parameters:**
- `question` (string, required): Your question about the content
- `file` (file, optional): File to analyze (if using file upload)
- `url` (string, optional): URL to analyze (if using URL analysis)

**Example with file:**
```bash
curl -X POST "http://localhost:8000/analyze" \
  -F "question=What is the main topic of this document?" \
  -F "file=@document.pdf"
```

**Example with URL:**
```bash
curl -X POST "http://localhost:8000/analyze" \
  -F "question=Summarize the key points" \
  -F "url=https://example.com/article"
```

**Response:**
```json
{
  "source_type": "file",
  "extracted_content": "Extracted text content...",
  "answer": "AI-generated answer to your question",
  "model": "google/gemini-2.0-flash-exp:free"
}
```

#### GET /healthz

Check application health and configuration.

**Response:**
```json
{
  "status": "ok",
  "model": "google/gemini-2.0-flash-exp:free",
  "publicDirExists": true
}
```

## Supported File Types

- **Documents**: PDF, DOCX, PPTX, TXT, MD
- **Images**: PNG, JPG, JPEG (with OCR)
- **Media**: MP3, MP4 (requires API support)

## Architecture

### Key Components

1. **FastAPI Application** (`app/main.py`): Main application with API endpoints
2. **OpenRouter Client** (`app/openrouter_client.py`): Handles communication with OpenRouter API
3. **Local Extraction**: Fallback text extraction for unsupported formats
4. **Web Interface** (`public/index.html`): Modern, responsive frontend

### API Flow

1. **File Upload**: File is validated and processed
2. **OpenRouter Analysis**: File is sent to OpenRouter's Gemini API
3. **Fallback**: If API fails, local extraction is used
4. **Response**: Structured response with extracted content and AI answer

## Error Handling

The application includes comprehensive error handling:

- **API Failures**: Automatic retries with exponential backoff
- **File Validation**: Size and format validation
- **Fallback Processing**: Local extraction when API fails
- **User-Friendly Errors**: Clear error messages in the UI

## Development

### Project Structure

```
Assignment/
├── app/
│   ├── __init__.py.py
│   ├── main.py              # FastAPI application
│   └── openrouter_client.py # OpenRouter API client
├── public/
│   └── index.html           # Web interface
├── requirements.txt         # Python dependencies
├── .env.example            # Environment variables template
└── README.md               # This file
```

### Adding New Features

1. **New File Types**: Add MIME type mapping in `openrouter_client.py`
2. **API Endpoints**: Add new routes in `main.py`
3. **UI Components**: Modify `public/index.html`

## Troubleshooting

### Common Issues

1. **API Key Error**: Ensure `OPENROUTER_API_KEY` is set in `.env`
2. **File Upload Fails**: Check file size (max 20MB) and format
3. **Analysis Fails**: Check OpenRouter API status and credits
4. **Dependencies**: Run `pip install -r requirements.txt`

### Logs

The application logs important events. Check the console output for:
- API request/response details
- Error messages
- Fallback processing notifications

## License

This project is open source and available under the MIT License.

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review OpenRouter API documentation
3. Check application logs for detailed error messages
