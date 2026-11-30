import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from langsmith import traceable
from dotenv import load_dotenv

from app.config import get_settings
from app.models import (
    ChatRequest, ChatResponse,
    HealthResponse, MetricsResponse, ErrorResponse
)
from app.security import SecurityPipeline
from app.cache import ResponseCache
from app.monitoring import get_logger, MetricsCollector, RequestTimer
from app.agent import ProductionAgent

load_dotenv()
logger = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global security, cache, metrics, agent
    settings = get_settings()
    logger.info("Starting prodution API...", extra={
        "extra_data": {
            "environment": settings.app_env,
            "primary_model": settings.primary_model,
            "tracing_enabled": settings.langsmith_tracing
        }
    })
    security = SecurityPipeline()
    cache = ResponseCache()
    metrics = MetricsCollector()
    agent = ProductionAgent()
    logger.info("All components initialized successfully.")

    yield  # App is running

    # Shutdown
    logger.info("Shutting down production API...")

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Production API 1",
    description="A production-ready API for handling chat requests with rate limiting, caching, and monitoring",
    version="1.0.0",
    lifespan=lifespan
)
app.state.limiter = limiter


@app.post("/chat", response_model=ChatResponse)
@limiter.limit(get_settings().rate_limit)
@traceable(name="chat_endpoint")
async def chat(request: Request, body: ChatRequest):
    with RequestTimer() as timer:
        security_notes = []
        cache_hit = False
        is_allowed, cleaned_message, notes = security.check_input(body.message)
        security_notes.extend(notes)

        if not is_allowed:
            logger.warning("Request blocked by security.", extra={
                "extra_data": {
                    "reason": notes,
                    "thread_id": body.thread_id
                }
            })
            metrics.record_request(
                latency_ms=0,
                input_tokens=int(len(body.message.split()) * 1.3),
                output_tokens=0,
                error=True,
            )
            raise HTTPException(
                status_code=400,
                detail="Input blocked by security checks.",
            )

        try:
            cached_response = cache.lookup(cleaned_message)
        except Exception as e:
            logger.warning("Semantic cache lookup failed.", extra={
                "extra_data": {
                    "thread_id": body.thread_id,
                    "error": str(e)
                }
            })
            cached_response = None

        if cached_response is not None:
            validated_response = cached_response
            model_used = "cache"
            cache_hit = True
        else:
            try:
                result = agent.invoke(cleaned_message)
                if result.get("error"):
                    raise RuntimeError(result["error"])
            except Exception as e:
                logger.error("Error during agent invocation.", extra={
                    "extra_data": {
                        "thread_id": body.thread_id,
                        "error": str(e)
                    }
                })
                metrics.record_request(
                    latency_ms=timer.elapsed_ms,
                    input_tokens=int(len(cleaned_message.split()) * 1.3),
                    output_tokens=0,
                    error=True,
                    cache_hit=False,
                )
                raise HTTPException(
                    status_code=500,
                    detail="Internal server error during processing.",
                )

            response_text = result["response"]
            model_used = result["model_used"]
            validated_response, output_warnings = security.output_validator.validate(
                response_text)
            security_notes.extend(output_warnings)

            try:
                cache.store(cleaned_message, validated_response)
            except Exception as e:
                logger.warning("Semantic cache write failed.", extra={
                    "extra_data": {
                        "thread_id": body.thread_id,
                        "error": str(e)
                    }
                })

    input_tokens = int(len(cleaned_message.split()) * 1.3)
    output_tokens = int(len(validated_response.split()) * 1.3)
    metrics.record_request(
        latency_ms=timer.elapsed_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_hit=cache_hit,
        error=False
    )
    if security_notes:
        logger.info("Request completed.", extra={
            "extra_data": {
                "thread_id": body.thread_id,
                "model_used": model_used,
                "latency_ms": timer.elapsed_ms,
            }
        })

    return ChatResponse(
        response=validated_response,
        model_used=model_used,
        thread_id=body.thread_id,
        processing_time_ms=timer.elapsed_ms,
        cached=cache_hit
    )


@app.get("/metrics", response_model=MetricsResponse)
async def get_metrics():
    summary = metrics.get_summary()
    return MetricsResponse(**summary)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    settings = get_settings()
    checks = {
        "agent": agent is not None,
        "cache": cache is not None,
        "security": security is not None,
    }

    all_healthy = all(checks.values())

    return HealthResponse(
        status="healthy" if all_healthy else "unhealthy",
        checks=checks,
        environment=settings.app_env
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
