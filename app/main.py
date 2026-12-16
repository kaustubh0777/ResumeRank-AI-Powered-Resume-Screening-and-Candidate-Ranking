"""ResumeRank web server."""
import logging
import os
import secrets
from pathlib import Path
from urllib.parse import unquote

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from groq import APIError, RateLimitError
from pydantic import BaseModel, Field, ValidationError

from app import screener

if not os.getenv("GROQ_API_KEY"):
    raise RuntimeError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 4 * 1024 * 1024  # Vercel rejects requests over 4.5 MB
logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="ResumeRank")


def check_access(x_access_code: str = Header("")) -> None:
    """When ACCESS_CODE is set, only people who know it can spend the API quota."""
    expected = os.getenv("ACCESS_CODE", "")
    if expected and not secrets.compare_digest(unquote(x_access_code).encode(), expected.encode()):
        raise HTTPException(401, "Wrong or missing access code.")


@app.exception_handler(screener.ResumeReadError)
def unreadable_resume(_: Request, error: screener.ResumeReadError):
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(screener.ModelOutputError)
def bad_model_output(_: Request, error: screener.ModelOutputError):
    return JSONResponse({"detail": str(error)}, 502)


@app.exception_handler(APIError)
def groq_failed(_: Request, error: APIError):
    logger.error("Groq request failed: %s", error)
    if isinstance(error, RateLimitError):
        return JSONResponse({"detail": "AI rate limit reached. Wait a minute and retry."}, 429)
    return JSONResponse({"detail": "The AI service is unavailable. Please try again."}, 502)


class JobRequest(BaseModel):
    text: str = Field(min_length=50, max_length=20_000)


@app.get("/api/config")
def config():
    return {"access_code_required": bool(os.getenv("ACCESS_CODE"))}


@app.post("/api/job", dependencies=[Depends(check_access)])
def analyze_job(body: JobRequest) -> screener.JobDescription:
    return screener.parse_job(body.text)


@app.post("/api/evaluate", dependencies=[Depends(check_access)])
def evaluate(
    job: str = Form(max_length=40_000), file: UploadFile = File()
) -> screener.Evaluation:
    try:
        parsed_job = screener.JobDescription.model_validate_json(job)
    except ValidationError:
        raise HTTPException(422, "Invalid job data.")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 4 MB.")
    return screener.evaluate_resume(parsed_job, screener.read_resume(file.filename or "", data))


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
