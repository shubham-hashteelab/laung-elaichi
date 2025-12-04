#!/usr/bin/env python3
"""
FastAPI server for Professional Room Inspection API
Configurable prompts and flexible inspection system
"""

import base64
import json
import re
import time
from io import BytesIO
from pathlib import Path
from typing import List, Optional, Dict, Any

import requests
import yaml
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image
from pydantic import BaseModel, Field


# Configuration Models
class InspectionRequest(BaseModel):
    room_type: Optional[str] = Field(default="General Room", description="Type of room being inspected")
    inspection_items: List[str] = Field(..., description="List of specific items to inspect")
    severity_filter: Optional[str] = Field(default="MINOR", description="Minimum severity level to report")
    include_recommendations: Optional[bool] = Field(default=True, description="Include repair recommendations")
    temperature: Optional[float] = Field(default=0.1, ge=0.0, le=1.0, description="Generation temperature")
    max_tokens: Optional[int] = Field(default=2048, ge=512, le=4096, description="Maximum response tokens")


class InspectionItem(BaseModel):
    item: str
    condition: str
    description: str
    location: Optional[str] = None
    issues_found: List[str] = []


class InspectionSummary(BaseModel):
    total_issues: int
    critical_issues: int
    major_issues: int
    moderate_issues: int
    minor_issues: int


class InspectionResponse(BaseModel):
    room_type: str
    overall_condition: str
    inspection_items: List[InspectionItem]
    summary: InspectionSummary
    recommendations: Optional[List[Any]] = None  # Allow flexible recommendation format
    inspector_notes: str
    processing_time: float
    timestamp: str
    safety_concerns: Optional[List[str]] = None
    maintenance_priority: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    message: str
    details: Optional[Dict[str, Any]] = None


# Configuration loader
class ConfigManager:
    def __init__(self, config_path: str = "room_inspection_config.yaml"):
        self.config_path = Path(config_path)
        self.config = self.load_config()
    
    def load_config(self) -> dict:
        """Load configuration from YAML file"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            raise HTTPException(
                status_code=500, 
                detail=f"Configuration file not found: {self.config_path}"
            )
        except yaml.YAMLError as e:
            raise HTTPException(
                status_code=500, 
                detail=f"Invalid YAML configuration: {str(e)}"
            )
    
    def get_severity_levels(self) -> List[str]:
        """Get available severity levels"""
        return self.config.get('severity_levels', [])
    
    def build_system_prompt(self, room_type: str, inspection_items: List[str], 
                          severity_filter: str, include_recommendations: bool) -> str:
        """Build system prompt from template"""
        template = self.config['prompts']['system_template']
        recommendations_section = ""
        
        if include_recommendations:
            recommendations_section = self.config['prompts']['recommendations_section']
        
        return template.format(
            room_type=room_type,
            inspection_items=', '.join(inspection_items),
            severity_filter=severity_filter,
            include_recommendations=str(include_recommendations).lower(),
            recommendations_section=recommendations_section
        )
    
    def build_user_prompt(self, room_type: str, inspection_items: List[str], 
                         severity_filter: str) -> str:
        """Build user prompt from template"""
        template = self.config['prompts']['user_template']
        inspection_list = '\n'.join(f"- {item}" for item in inspection_items)
        
        return template.format(
            room_type=room_type,
            inspection_list=inspection_list,
            severity_filter=severity_filter
        )


# Initialize FastAPI and configuration
config_manager = ConfigManager()
config = config_manager.config

app = FastAPI(
    title=config['server']['title'],
    description=config['server']['description'],
    version=config['server']['version']
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Utility functions
def resize_image(img: Image.Image, max_side: int) -> Image.Image:
    """Resize image keeping aspect ratio"""
    w, h = img.size
    if max(w, h) <= max_side:
        return img
    ratio = max_side / float(max(w, h))
    new_size = (int(w * ratio), int(h * ratio))
    return img.resize(new_size, Image.LANCZOS)


def image_to_base64(img: Image.Image) -> str:
    """Convert PIL image to base64 string"""
    buf = BytesIO()
    img.save(buf, format=config['image']['format'], quality=config['image']['quality'])
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def parse_json_response(raw_response: str) -> dict:
    """Parse and clean JSON response from model"""
    try:
        parsed = json.loads(raw_response)
        
        # Clean up recommendations if they're objects instead of strings
        if "recommendations" in parsed and isinstance(parsed["recommendations"], list):
            cleaned_recommendations = []
            for rec in parsed["recommendations"]:
                if isinstance(rec, dict):
                    # If recommendation is an object, convert to string
                    if "description" in rec:
                        desc = rec["description"]
                        if "priority" in rec:
                            desc = f"[{rec['priority']} Priority] {desc}"
                        cleaned_recommendations.append(desc)
                    else:
                        # If it's an object but no description, stringify it
                        cleaned_recommendations.append(str(rec))
                else:
                    # If it's already a string, keep it
                    cleaned_recommendations.append(str(rec))
            parsed["recommendations"] = cleaned_recommendations
        
        return parsed
        
    except json.JSONDecodeError:
        # Try to extract and fix JSON
        start = raw_response.find('{')
        end = raw_response.rfind('}') + 1
        
        if start >= 0 and end > start:
            json_part = raw_response[start:end]
            
            # Fix common JSON issues
            json_part = re.sub(r',(\s*[}\]])', r'\1', json_part)
            
            # Try to close incomplete JSON
            if json_part.count('{') > json_part.count('}'):
                json_part += '}'
            
            try:
                parsed = json.loads(json_part)
                
                # Clean up recommendations here too
                if "recommendations" in parsed and isinstance(parsed["recommendations"], list):
                    cleaned_recommendations = []
                    for rec in parsed["recommendations"]:
                        if isinstance(rec, dict):
                            if "description" in rec:
                                desc = rec["description"]
                                if "priority" in rec:
                                    desc = f"[{rec['priority']} Priority] {desc}"
                                cleaned_recommendations.append(desc)
                            else:
                                cleaned_recommendations.append(str(rec))
                        else:
                            cleaned_recommendations.append(str(rec))
                    parsed["recommendations"] = cleaned_recommendations
                
                return parsed
                
            except json.JSONDecodeError:
                pass
        
        # Return error structure if parsing fails
        return {
            "error": "Failed to parse JSON response",
            "raw_response": raw_response[:500] + "..." if len(raw_response) > 500 else raw_response
        }


async def call_llama_server(payload: dict) -> str:
    """Call the LLaMA server with retry logic"""
    llama_config = config['llama_server']
    
    for attempt in range(llama_config['max_retries']):
        try:
            response = requests.post(
                llama_config['url'],
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=llama_config['timeout']
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
            
        except requests.RequestException as e:
            if attempt == llama_config['max_retries'] - 1:
                raise HTTPException(
                    status_code=503,
                    detail=f"LLaMA server error after {llama_config['max_retries']} attempts: {str(e)}"
                )
            time.sleep(1)  # Brief delay before retry


# API Routes
@app.get("/")
async def root():
    """API health check"""
    return {
        "message": "Professional Room Inspection API",
        "version": config['server']['version'],
        "status": "healthy"
    }


@app.get("/severity-levels", response_model=List[str])
async def get_severity_levels():
    """Get available severity levels"""
    return config_manager.get_severity_levels()


@app.post("/inspect", response_model=InspectionResponse)
async def inspect_room(
    image: UploadFile = File(..., description="Room image to inspect"),
    room_type: str = Form(default="General Room"),
    inspection_items: str = Form(..., description="Comma-separated inspection items"),
    severity_filter: str = Form(default="MINOR"),
    include_recommendations: bool = Form(default=True),
    temperature: float = Form(default=0.1),
    max_tokens: int = Form(default=2048)
):
    """
    Inspect a room image with specified parameters
    
    - **image**: Room image file (JPEG, PNG, etc.)
    - **room_type**: Type of room being inspected
    - **inspection_items**: Comma-separated list of items to inspect (e.g., "wall paint,tile alignment,ceiling cracks")
    - **severity_filter**: Minimum severity level to report
    - **include_recommendations**: Include repair recommendations
    - **temperature**: Generation temperature (0.0-1.0)
    - **max_tokens**: Maximum response tokens
    """
    start_time = time.time()
    
    try:
        # Validate image
        print(f"Received file: {image.filename}, content_type: {image.content_type}")
        
        if not image.content_type or not image.content_type.startswith('image/'):
            # Try to detect image type from file extension if content_type is missing
            if image.filename:
                file_ext = image.filename.lower().split('.')[-1]
                if file_ext in ['jpg', 'jpeg', 'png', 'webp', 'bmp', 'tiff']:
                    print(f"Content type missing but valid image extension detected: {file_ext}")
                else:
                    raise HTTPException(status_code=400, detail=f"Invalid file extension: {file_ext}")
            else:
                raise HTTPException(status_code=400, detail="File must be an image with valid content type")
        
        # Read and validate image content
        img_content = await image.read()
        print(f"Image content length: {len(img_content)} bytes")
        
        if len(img_content) == 0:
            raise HTTPException(status_code=400, detail="Image file is empty")
        
        # Try to open with PIL to validate it's actually an image
        try:
            img = Image.open(BytesIO(img_content)).convert('RGB')
            print(f"Image successfully opened: {img.size}")
        except Exception as img_error:
            print(f"PIL error: {img_error}")
            raise HTTPException(status_code=400, detail=f"Invalid image format: {str(img_error)}")
        
        # Process image
        img = resize_image(img, config['image']['max_side'])
        b64_image = image_to_base64(img)
        
        # Process inspection items
        if not inspection_items.strip():
            raise HTTPException(
                status_code=400, 
                detail="No inspection items specified. Provide comma-separated inspection items."
            )
        
        items_list = [item.strip() for item in inspection_items.split(',') if item.strip()]
        
        if not items_list:
            raise HTTPException(
                status_code=400, 
                detail="No valid inspection items found after parsing."
            )
        
        # Build prompts
        system_prompt = config_manager.build_system_prompt(
            room_type, items_list, severity_filter, include_recommendations
        )
        user_prompt = config_manager.build_user_prompt(
            room_type, items_list, severity_filter
        )
        
        # Prepare payload for LLaMA server
        payload = {
            "model": config['llama_server']['model'],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}
                        }
                    ]
                }
            ]
        }
        
        # Call LLaMA server
        raw_response = await call_llama_server(payload)
        
        # Parse response
        parsed_response = parse_json_response(raw_response)
        
        # Handle parsing errors
        if "error" in parsed_response:
            raise HTTPException(status_code=422, detail=parsed_response)
        
        # Add metadata
        parsed_response["processing_time"] = round(time.time() - start_time, 2)
        parsed_response["timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        
        return parsed_response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@app.post("/inspect-batch", response_model=Dict[str, Any])
async def inspect_batch(
    images: List[UploadFile] = File(..., description="Multiple room images to inspect"),
    room_type: str = Form(default="General Room"),
    inspection_items: str = Form(..., description="Comma-separated inspection items"),
    severity_filter: str = Form(default="MINOR"),
    include_recommendations: bool = Form(default=True),
    temperature: float = Form(default=0.1),
    max_tokens: int = Form(default=2048)
):
    """
    Batch inspect multiple room images with aggregated results
    
    - **images**: Multiple room image files (JPEG, PNG, etc.)
    - **room_type**: Type of room being inspected
    - **inspection_items**: Comma-separated list of items to inspect
    - **severity_filter**: Minimum severity level to report
    - **include_recommendations**: Include repair recommendations
    - **temperature**: Generation temperature (0.0-1.0)
    - **max_tokens**: Maximum response tokens per image
    """
    start_time = time.time()
    
    try:
        # Validate we have images
        if not images or len(images) == 0:
            raise HTTPException(status_code=400, detail="No images provided")
        
        if len(images) > 10:  # Reasonable limit
            raise HTTPException(status_code=400, detail="Maximum 10 images allowed per batch")
        
        # Process inspection items
        if not inspection_items.strip():
            raise HTTPException(status_code=400, detail="No inspection items specified")
        
        items_list = [item.strip() for item in inspection_items.split(',') if item.strip()]
        if not items_list:
            raise HTTPException(status_code=400, detail="No valid inspection items found")
        
        # Process each image
        batch_results = []
        failed_images = []
        
        for i, image in enumerate(images):
            try:
                print(f"Processing image {i+1}/{len(images)}: {image.filename}")
                
                # Validate image
                if not image.content_type or not image.content_type.startswith('image/'):
                    if image.filename:
                        file_ext = image.filename.lower().split('.')[-1]
                        if file_ext not in ['jpg', 'jpeg', 'png', 'webp', 'bmp', 'tiff']:
                            failed_images.append({
                                "image_index": i,
                                "filename": image.filename,
                                "error": f"Invalid file extension: {file_ext}"
                            })
                            continue
                    else:
                        failed_images.append({
                            "image_index": i,
                            "filename": image.filename,
                            "error": "Invalid content type"
                        })
                        continue
                
                # Read and process image
                img_content = await image.read()
                if len(img_content) == 0:
                    failed_images.append({
                        "image_index": i,
                        "filename": image.filename,
                        "error": "Empty image file"
                    })
                    continue
                
                # Validate with PIL
                try:
                    img = Image.open(BytesIO(img_content)).convert('RGB')
                    img = resize_image(img, config['image']['max_side'])
                    b64_image = image_to_base64(img)
                except Exception as img_error:
                    failed_images.append({
                        "image_index": i,
                        "filename": image.filename,
                        "error": f"Invalid image format: {str(img_error)}"
                    })
                    continue
                
                # Build prompts for this image
                system_prompt = config_manager.build_system_prompt(
                    room_type, items_list, severity_filter, include_recommendations
                )
                user_prompt = config_manager.build_user_prompt(
                    room_type, items_list, severity_filter
                )
                
                # Prepare payload for LLaMA server
                payload = {
                    "model": config['llama_server']['model'],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}
                                }
                            ]
                        }
                    ]
                }
                
                # Call LLaMA server
                raw_response = await call_llama_server(payload)
                parsed_response = parse_json_response(raw_response)
                
                if "error" in parsed_response:
                    failed_images.append({
                        "image_index": i,
                        "filename": image.filename,
                        "error": f"Processing error: {parsed_response['error']}"
                    })
                    continue
                
                # Add metadata to individual result
                parsed_response["image_index"] = i
                parsed_response["filename"] = image.filename or f"image_{i+1}"
                parsed_response["processing_time"] = round(time.time() - start_time, 2)
                
                batch_results.append(parsed_response)
                
            except Exception as e:
                print(f"Error processing image {i+1}: {e}")
                failed_images.append({
                    "image_index": i,
                    "filename": image.filename,
                    "error": str(e)
                })
                continue
        
        # Calculate aggregate results
        aggregate_results = calculate_batch_aggregates(batch_results)
        
        # Build final response
        final_response = {
            "batch_summary": {
                "total_images_submitted": len(images),
                "successfully_processed": len(batch_results),
                "failed_images": len(failed_images),
                "processing_time": round(time.time() - start_time, 2),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
            },
            "aggregate_analysis": aggregate_results,
            "individual_results": batch_results,
            "failed_images": failed_images,
            "room_type": room_type,
            "inspection_items_requested": items_list
        }
        
        return final_response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Batch processing error: {str(e)}"
        )


def calculate_batch_aggregates(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calculate aggregate statistics from batch inspection results"""
    if not results:
        return {
            "overall_condition": "NO_DATA",
            "total_issues": 0,
            "aggregate_summary": {
                "critical_issues": 0,
                "major_issues": 0,
                "moderate_issues": 0,
                "minor_issues": 0,
                "items_in_good_condition": 0
            },
            "common_issues": [],
            "recommendations": [],
            "risk_assessment": "UNKNOWN"
        }
    
    # Aggregate counters
    total_issues = 0
    critical_issues = 0
    major_issues = 0
    moderate_issues = 0
    minor_issues = 0
    items_in_good_condition = 0
    
    # Collect all issues and recommendations
    all_issues = []
    all_recommendations = []
    conditions = []
    
    # Process each result
    for result in results:
        summary = result.get('summary', {})
        total_issues += summary.get('total_issues', 0)
        critical_issues += summary.get('critical_issues', 0)
        major_issues += summary.get('major_issues', 0)
        moderate_issues += summary.get('moderate_issues', 0)
        minor_issues += summary.get('minor_issues', 0)
        items_in_good_condition += summary.get('items_in_good_condition', 0)
        
        # Collect condition ratings
        conditions.append(result.get('overall_condition', 'GOOD'))
        
        # Collect issues from inspection items
        inspection_items = result.get('inspection_items', [])
        for item in inspection_items:
            if item.get('condition') != 'GOOD' and item.get('issues_found'):
                all_issues.extend(item['issues_found'])
        
        # Collect recommendations
        if result.get('recommendations'):
            all_recommendations.extend(result['recommendations'])
    
    # Determine overall condition (worst case)
    condition_priority = {'GOOD': 0, 'MINOR': 1, 'MODERATE': 2, 'MAJOR': 3, 'CRITICAL': 4}
    overall_condition = max(conditions, key=lambda x: condition_priority.get(x, 0))
    
    # Find most common issues
    issue_counts = {}
    for issue in all_issues:
        issue_counts[issue] = issue_counts.get(issue, 0) + 1
    
    common_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    common_issues = [{"issue": issue, "frequency": count} for issue, count in common_issues]
    
    # Get unique recommendations
    unique_recommendations = list(set(all_recommendations))[:10]  # Limit to top 10
    
    # Assess overall risk
    risk_assessment = "LOW"
    if critical_issues > 0:
        risk_assessment = "CRITICAL"
    elif major_issues > 2:
        risk_assessment = "HIGH"
    elif major_issues > 0 or moderate_issues > 3:
        risk_assessment = "MEDIUM"
    
    return {
        "overall_condition": overall_condition,
        "total_issues": total_issues,
        "aggregate_summary": {
            "critical_issues": critical_issues,
            "major_issues": major_issues,
            "moderate_issues": moderate_issues,
            "minor_issues": minor_issues,
            "items_in_good_condition": items_in_good_condition
        },
        "common_issues": common_issues,
        "recommendations": unique_recommendations,
        "risk_assessment": risk_assessment,
        "images_processed": len(results),
        "condition_distribution": {
            condition: conditions.count(condition) 
            for condition in set(conditions)
        }
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        app,
        host=config['server']['host'],
        port=config['server']['port'],
        log_level="info"
    )