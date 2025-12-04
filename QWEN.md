# longlichi - Professional Room Inspection API

## Project Overview

The `longlichi` project is an AI-powered room inspection system that leverages computer vision and large language models to perform professional real estate inspections. It provides an API for analyzing room images and generating detailed inspection reports focusing on structural integrity, safety, maintenance, and aesthetic conditions.

The system consists of:
- A FastAPI server (`server.py`) that handles image uploads and processes them through an LLM
- A configuration system (`room_inspection_config.yaml`) that defines inspection parameters and prompts
- A web interface (`index.html`) for user interaction with the inspection system
- A modular inspection framework supporting various room types and customizable checklists

## Key Features

- **Image-based Room Inspection**: Upload images of rooms for AI-powered inspection
- **Customizable Inspection Items**: Define specific items to inspect (walls, floors, ceilings, etc.)
- **Severity-based Filtering**: Filter issues by severity level (GOOD, MINOR, MODERATE, MAJOR, CRITICAL)
- **Detailed Reporting**: Generate comprehensive inspection reports with recommendations
- **Multi-room Support**: Support for various room types (kitchen, bathroom, bedroom, etc.)
- **Batch Processing**: Process multiple images in a single request
- **Configurable Prompts**: Customize inspection criteria through YAML configuration

## Architecture

1. **Frontend**: HTML interface with JavaScript for user interaction and API communication
2. **Backend**: FastAPI server with endpoints for single and batch image inspections
3. **AI Processing**: Integration with LLaMA server for computer vision and analysis
4. **Configuration**: YAML-based system for prompts, settings, and severity classifications

## Building and Running

### Prerequisites
- Python 3.8+
- A running LLaMA server (configured to run on http://127.0.0.1:8080 by default)
- Required Python packages (FastAPI, uvicorn, Pillow, PyYAML, requests)

### Installation
1. Install Python dependencies:
   ```bash
   # Install required packages manually or create a requirements.txt file
   pip install fastapi uvicorn pillow pyyaml requests python-multipart
   ```

2. Ensure the LLaMA server is running on the configured endpoint:
   - Default: `http://127.0.0.1:8080/v1/chat/completions`
   - Default model: `longlichi.gguf`

### Running the Server
```bash
python server.py
```

Or with uvicorn directly:
```bash
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### Running the Web Interface
Open `index.html` in a web browser and ensure the API server is running on `http://localhost:8000` (configurable in the JavaScript).

## API Endpoints

- `GET /` - Health check and API status
- `GET /severity-levels` - Get available severity levels
- `POST /inspect` - Single image inspection
- `POST /inspect-batch` - Batch image inspection

### Example API Usage
```bash
curl -X POST "http://localhost:8000/inspect" \
  -F "image=@room.jpg" \
  -F "room_type=Living Room" \
  -F "inspection_items=wall condition,floor condition,ceiling condition" \
  -F "severity_filter=MINOR" \
  -F "include_recommendations=true"
```

## Configuration

The system is configured through `room_inspection_config.yaml` which includes settings for:
- Server configuration (host, port, etc.)
- LLaMA server connection details
- Image processing parameters (resize, quality, etc.)
- Generation parameters (temperature, max tokens, etc.)
- Severity levels and assessment criteria
- Prompt templates for the AI system
- Logging and performance settings
- Security and error handling

## Development Conventions

- The API follows REST principles with JSON responses
- The code uses Pydantic models for request/response validation
- The configuration system supports flexible customization without code changes
- Error handling includes appropriate HTTP status codes
- The system supports image validation and preprocessing before analysis
- Logging is implemented for debugging and monitoring purposes

## Security Considerations

- CORS is enabled and allows all origins by default (should be configured for production)
- Input validation is performed on image uploads and parameters
- The system should implement rate limiting in production deployments
- File upload size is limited by configuration

## Technologies Used

- **Backend**: Python, FastAPI
- **Image Processing**: Pillow (PIL)
- **Configuration**: YAML
- **HTTP Client**: Requests
- **Web Interface**: HTML, CSS, JavaScript
- **AI Integration**: LLaMA (through API)

## Use Cases

The system is designed for real estate professionals, property managers, and inspectors who need:
- Quick visual assessments of property conditions
- Standardized inspection reports
- Identification of maintenance issues
- Recommendations for repairs
- Documentation for property transactions