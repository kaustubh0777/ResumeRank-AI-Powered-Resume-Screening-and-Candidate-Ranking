import io
import json
import os

os.environ["GROQ_API_KEY"] = "test"
os.environ["ACCESS_CODE"] = ""

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import screener
from app.main import app

client = TestClient(app)
used_keys = []
JOB = json.dumps({"role": "AI Engineer", "required_skills": ["Python"]})


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    def fake(system, user, schema, api_key):
        used_keys.append(api_key)
        if schema is screener.JobDescription:
            return schema(role="AI Engineer")
        assert "Knows Python" in user
        return schema(name="Asha", score=80, verdict="Good fit.")

    monkeypatch.setattr(screener, "ask_json", fake)


def docx_bytes(text):
    buffer = io.BytesIO()
    document = Document()
    document.add_paragraph(text)
    document.save(buffer)
    return buffer.getvalue()


def evaluate(name, data, job=JOB):
    return client.post("/api/evaluate", data={"job": job}, files={"file": (name, data)})


def test_home_page():
    assert "ResumeRank" in client.get("/").text


def test_job():
    assert client.post("/api/job", json={"text": "x" * 60}).json()["role"] == "AI Engineer"
    assert client.post("/api/job", json={"text": "short"}).status_code == 422


def test_evaluate_docx():
    response = evaluate("cv.docx", docx_bytes("Knows Python"))
    assert response.status_code == 200
    assert response.json()["score"] == 80


@pytest.mark.parametrize(
    "name, data, status",
    [
        ("cv.txt", b"hello", 422),
        ("cv.pdf", b"not a pdf", 422),
        ("cv.docx", b"not a docx", 422),
        ("empty.docx", docx_bytes(""), 422),
        ("big.pdf", b"x" * (4 * 1024 * 1024 + 1), 413),
    ],
)
def test_bad_files(name, data, status):
    response = evaluate(name, data)
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)


def test_bad_job_json():
    assert evaluate("cv.docx", docx_bytes("Knows Python"), job="{}").status_code == 422


def test_access_code(monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "pässword")
    body = {"text": "x" * 60}
    assert client.post("/api/job", json=body).status_code == 401
    headers = {"X-Access-Code": "p%C3%A4ssword"}
    assert client.post("/api/job", json=body, headers=headers).status_code == 200


def test_visitor_key(monkeypatch):
    body = {"text": "x" * 60}
    own_key = "gsk_" + "a" * 40
    client.post("/api/job", json=body)
    assert used_keys[-1] == "test"

    # A visitor's own key needs no access code and works without a server key.
    monkeypatch.setenv("ACCESS_CODE", "secret")
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert client.get("/api/config").json()["api_key_required"] is True
    assert client.post("/api/job", json=body, headers={"X-Groq-Key": own_key}).status_code == 200
    assert used_keys[-1] == own_key

    assert client.post("/api/job", json=body, headers={"X-Groq-Key": "bad"}).status_code == 400
    monkeypatch.setenv("ACCESS_CODE", "")
    assert client.post("/api/job", json=body).status_code == 400
