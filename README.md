# ResumeRank

Rank resumes against a job description with an LLM. Paste a job description, upload PDF or DOCX resumes, and get a ranked list with scores, matching skills, missing skills and a short verdict for each candidate.

**Stack:** FastAPI, Groq (`openai/gpt-oss-120b`), Pydantic, plain HTML/CSS/JavaScript

## How it works

1. `POST /api/job` turns the job description into structured data.
2. `POST /api/evaluate` extracts the text of one resume and scores it against that job.
3. The browser sends resumes one at a time, sorts the results and can export them as CSV.

The app has no database and does not store resumes. Their text is sent to Groq for analysis.

## Run locally

Requires Python 3.12 and a [Groq API key](https://console.groq.com/keys).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # then add your GROQ_API_KEY
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Run the tests with `python -m pytest`.

## Deploy on Render

1. Push this repository to GitHub.
2. In Render, choose **New > Blueprint** and select the repository. Render reads `render.yaml`.
3. Enter `GROQ_API_KEY`, and an `ACCESS_CODE` of your choice.

Set `ACCESS_CODE` on any public deployment. Without it, anyone with the link can use up your Groq quota.

## Settings

| Variable | Required | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | Yes | Groq API key |
| `ACCESS_CODE` | No | Code visitors must enter |
| `GROQ_MODEL` | No | Groq model to use instead of the default |

## Limits

- 5 MB per file, and the first 15 pages of a PDF
- Scanned PDFs without selectable text are not supported
- AI scores can be wrong or biased. Use them to help a human review, not to replace it.
