from secrets import compare_digest

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.graph import run_reading
from app.knowledge import load_knowledge
from app.schemas import HealthResponse, ReadingRequest, ReadingResponse


app = FastAPI(title="Fortune Teller API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4321",
        "http://127.0.0.1:4321",
        "https://fortune.sharkshark-studio.xyz",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    knowledge = load_knowledge()
    return HealthResponse(
        status="ok",
        knowledge_loaded=True,
        knowledge_version=knowledge.content_hash,
        deepseek_configured=bool(settings.deepseek_api_key),
        access_control_enabled=bool(settings.friend_access_password),
        flash_model=settings.deepseek_flash_model,
        pro_model=settings.deepseek_pro_model,
    )


@app.post("/api/readings", response_model=ReadingResponse)
def create_reading(request: ReadingRequest) -> ReadingResponse:
    settings = get_settings()
    if settings.friend_access_password and not compare_digest(
        request.access_password or "",
        settings.friend_access_password,
    ):
        raise HTTPException(status_code=401, detail="访问码不正确")
    return run_reading(request)
