"""ResumeRank web server."""
import logging
import os
import re
import secrets
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from groq import APIError, AuthenticationError, PermissionDeniedError, RateLimitError
from pydantic import BaseModel, Field, ValidationError

from app import screener

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 4 * 1024 * 1024  # Vercel rejects requests over 4.5 MB
logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="ResumeRank")


def get_api_key(x_groq_key: str = Header(""), x_access_code: str = Header("")) -> str:
    """Use the visitor's own Groq key if they sent one, otherwise the server's.

    When ACCESS_CODE is set, only people who know it can use the server's key.
    """
    if x_groq_key:
        if not re.fullmatch(r"gsk_[A-Za-z0-9]{20,200}", x_groq_key):
            raise HTTPException(400, "That does not look like a Groq API key.")
        return x_groq_key
    expected = os.getenv("ACCESS_CODE", "")
    if expected and not secrets.compare_digest(unquote(x_access_code).encode(), expected.encode()):
        raise HTTPException(401, "Wrong or missing access code.")
    server_key = os.getenv("GROQ_API_KEY", "")
    if not server_key:
        raise HTTPException(400, "Add your Groq API key to use this app.")
    return server_key


ApiKey = Annotated[str, Depends(get_api_key)]


@app.exception_handler(screener.ResumeReadError)
def unreadable_resume(_: Request, error: screener.ResumeReadError):
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(screener.ModelOutputError)
def bad_model_output(_: Request, error: screener.ModelOutputError):
    return JSONResponse({"detail": str(error)}, 502)


@app.exception_handler(APIError)
def groq_failed(request: Request, error: APIError):
    own_key = bool(request.headers.get("x-groq-key"))
    if own_key and isinstance(error, (AuthenticationError, PermissionDeniedError)):
        return JSONResponse({"detail": "Groq rejected your API key. Check it and try again."}, 400)
    logger.error("Groq request failed: %s", error)
    if isinstance(error, RateLimitError):
        hint = "Wait a minute and retry" if own_key else "Try later, or add your own API key"
        return JSONResponse({"detail": f"AI rate limit reached. {hint}."}, 429)
    return JSONResponse({"detail": "The AI service is unavailable. Please try again."}, 502)


class JobRequest(BaseModel):
    text: str = Field(min_length=50, max_length=20_000)


@app.get("/api/config")
def config():
    return {
        "access_code_required": bool(os.getenv("ACCESS_CODE")),
        "api_key_required": not os.getenv("GROQ_API_KEY"),
    }


@app.post("/api/job")
def analyze_job(body: JobRequest, api_key: ApiKey) -> screener.JobDescription:
    return screener.parse_job(body.text, api_key)


@app.post("/api/evaluate")
def evaluate(
    api_key: ApiKey, job: str = Form(max_length=40_000), file: UploadFile = File()
) -> screener.Evaluation:
    try:
        parsed_job = screener.JobDescription.model_validate_json(job)
    except ValidationError:
        raise HTTPException(422, "Invalid job data.")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 4 MB.")
    resume_text = screener.read_resume(file.filename or "", data)
    return screener.evaluate_resume(parsed_job, resume_text, api_key)


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
