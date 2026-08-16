"""
FastAPI version of Legal RAG Pipeline.
Drop-in replacement for Flask version with better async support and async/await patterns.
"""

import os
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict

from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
import redis
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import RAG components
from app.RAG.rag_service import retrieve
from app.RAG.llm_service import llm_analysis, llm_chat
from app.RAG.services import extract_text_from_upload, perform_legal_analysis
from app.metrics import measure_latency, get_recorder, start_metrics_server

# JWT setup
from fastapi_jwt_extended import JWTManager, create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from fastapi_jwt_extended.exceptions import JWTExtended

# Initialize FastAPI app
app = FastAPI(
    title="Legal RAG Pipeline",
    description="RAG-powered legal document analysis system",
    version="2.0"
)

# Configure CORS
FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:3000')
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure JWT
app.config = {
    "JWT_SECRET_KEY": os.getenv('JWT_SECRET_KEY', 'your-secret-key-change-this'),
    "JWT_ACCESS_TOKEN_EXPIRES": timedelta(hours=1),
}
jwt = JWTManager(app)

# Redis setup for caching
try:
    redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    r = redis.from_url(redis_url)
    r.ping()
    print("✓ Redis connected")
except Exception as e:
    print(f"⚠️ Redis not available: {e}")
    r = None

# Rate limiting
MAX_CALLS_PER_MIN = 2
INTERVAL = 60 / MAX_CALLS_PER_MIN
last_call_time = 0


def wait_for_slot():
    """Rate limiter for LLM calls."""
    global last_call_time
    now = time.time()
    elapsed = now - last_call_time
    if elapsed < INTERVAL:
        wait_time = INTERVAL - elapsed
        print(f"[RateLimiter] Sleeping {wait_time:.2f}s...")
        time.sleep(wait_time)
    last_call_time = time.time()


# ===== PYDANTIC MODELS =====

class RAGRequest(BaseModel):
    text: str


class ChatRequest(BaseModel):
    history: List[Dict[str, str]]


class AnalysisResponse(BaseModel):
    summary: str
    red_flags: List[Dict]


class ChatResponse(BaseModel):
    role: str
    content: str


class HealthResponse(BaseModel):
    status: str
    message: str


# ===== REDIS HELPERS =====

def get_user_cache(user_id: str) -> Dict:
    """Get user cache from Redis."""
    if not r:
        return {"chat_history": [], "analysis_result": None, "document_text": None, "timestamp": None}

    try:
        data = r.get(f"lex:user:{user_id}")
        if data:
            return json.loads(data)
    except Exception as e:
        print(f"⚠️ Redis get error: {e}")

    return {"chat_history": [], "analysis_result": None, "document_text": None, "timestamp": None}


def update_user_cache(user_id: str, cache_data: Dict):
    """Update user cache in Redis."""
    if not r:
        return

    try:
        cache_data["timestamp"] = datetime.now().timestamp()
        r.set(f"lex:user:{user_id}", json.dumps(cache_data))
        r.expire(f"lex:user:{user_id}", 86400)  # 24-hour expiry
    except Exception as e:
        print(f"⚠️ Redis set error: {e}")


# ===== ENDPOINTS =====

@app.get("/", response_model=HealthResponse)
async def root():
    """Health check."""
    return {"status": "ok", "message": "Legal RAG Pipeline running"}


@app.get("/health", response_model=HealthResponse)
async def health():
    """Detailed health check."""
    return {
        "status": "ok",
        "message": "Legal RAG Pipeline healthy"
    }


@app.post("/analyze", response_model=AnalysisResponse)
@jwt_required()
async def analyze_document(
    request: RAGRequest = None,
    file: UploadFile = File(None),
    current_user: str = Depends(get_jwt_identity)
):
    """
    Analyze a legal document.
    Accepts either a text input or a PDF file.
    """
    e2e_start = time.time()

    try:
        # Parse input
        document_text = None

        if file:
            if file.content_type != 'application/pdf':
                raise HTTPException(status_code=400, detail="File must be PDF")
            file_content = await file.read()
            document_text = extract_text_from_upload(file)
        elif request and request.text:
            document_text = request.text
        else:
            raise HTTPException(status_code=400, detail="No document provided")

        # Check cache
        user_cache = get_user_cache(current_user)
        if user_cache.get("document_text") == document_text and user_cache.get("analysis_result"):
            print("[Analyze] Returning cached result")
            return user_cache["analysis_result"]

        # Rate limit
        wait_for_slot()

        # Analyze with metrics
        with measure_latency("analysis_fastapi"):
            analysis_result = perform_legal_analysis(document_text, current_user)

        if isinstance(analysis_result, str):
            try:
                analysis_result = json.loads(analysis_result)
            except json.JSONDecodeError:
                analysis_result = {"summary": "Error", "red_flags": []}

        # Cache result
        user_cache["document_text"] = document_text
        user_cache["analysis_result"] = analysis_result
        update_user_cache(current_user, user_cache)

        # Log metrics
        e2e_duration = time.time() - e2e_start
        print(f"[Analyze] Completed in {e2e_duration*1000:.1f}ms")

        return analysis_result

    except HTTPException:
        raise
    except Exception as e:
        print(f"[Analyze] Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat", response_model=ChatResponse)
@jwt_required()
async def chat(
    request: ChatRequest,
    current_user: str = Depends(get_jwt_identity)
):
    """Chat about the analyzed document."""
    e2e_start = time.time()

    try:
        user_cache = get_user_cache(current_user)
        doc_context = None

        if user_cache.get("analysis_result"):
            doc_context = json.dumps(user_cache["analysis_result"])

        # Rate limit
        wait_for_slot()

        # Generate response with metrics
        with measure_latency("chat_fastapi"):
            response_text = llm_chat(request.history, doc_context)

        # Update cache
        request.history.append({"role": "model", "content": response_text})
        user_cache["chat_history"] = request.history
        update_user_cache(current_user, user_cache)

        e2e_duration = time.time() - e2e_start
        print(f"[Chat] Completed in {e2e_duration*1000:.1f}ms")

        return {"role": "model", "content": response_text}

    except Exception as e:
        print(f"[Chat] Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/analyze/last")
@jwt_required()
async def get_last_analysis(current_user: str = Depends(get_jwt_identity)):
    """Get last analyzed document."""
    user_cache = get_user_cache(current_user)

    if not user_cache.get("analysis_result"):
        raise HTTPException(status_code=404, detail="No cached analysis")

    return {
        "document_text": user_cache.get("document_text"),
        "analysis_result": user_cache.get("analysis_result"),
        "timestamp": user_cache.get("timestamp")
    }


@app.get("/chat/history")
@jwt_required()
async def get_chat_history(current_user: str = Depends(get_jwt_identity)):
    """Get chat history."""
    user_cache = get_user_cache(current_user)
    return {
        "chat_history": user_cache.get("chat_history", []),
        "analysis_result": user_cache.get("analysis_result"),
    }


@app.get("/metrics")
async def get_metrics():
    """Export latency metrics."""
    recorder = get_recorder()
    return recorder.export_json()


@app.get("/metrics/summary")
async def get_metrics_summary():
    """Get metrics summary."""
    recorder = get_recorder()
    return recorder.get_all_stats()


# ===== STARTUP/SHUTDOWN =====

@app.on_event("startup")
async def startup():
    """Initialize on startup."""
    print("🚀 Legal RAG Pipeline (FastAPI) starting...")
    # Uncomment to enable Prometheus metrics
    # start_metrics_server(port=8001)


@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    recorder = get_recorder()
    recorder.print_summary()
    print("👋 Legal RAG Pipeline shutting down")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "fastapi_main:app",
        host="0.0.0.0",
        port=int(os.getenv('PORT', 8000)),
        reload=os.getenv('ENV') == 'development',
    )
