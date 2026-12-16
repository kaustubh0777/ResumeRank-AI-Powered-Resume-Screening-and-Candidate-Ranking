# ResumeRank

**Live demo:** https://resumerank-ai-three.vercel.app

Rank resumes against a job description with an LLM. Paste a job description, upload PDF or DOCX resumes, and get a ranked list with scores, matching skills, missing skills and a short verdict for each candidate.

**Stack:** FastAPI, Groq (`openai/gpt-oss-120b`), Pydantic, plain HTML/CSS/JavaScript

## How it works

1. `POST /api/job` turns the job description into structured data.
2. `POST /api/evaluate` extracts the text of one resume and scores it against that job.
3. The browser sends resumes one at a time, sorts the results and can export them as CSV.

The app has no database and does not store resumes. Their text is sent to Groq for analysis.

### API keys

Visitors can click **Add API key** to use their own Groq key. It is kept in the browser tab until the tab closes and sent through the server to Groq with each request. The server does not save it.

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

## Deploy on Vercel

1. Import this repository at [vercel.com/new](https://vercel.com/new).
2. Add the `GROQ_API_KEY` environment variable and deploy.

Every push to `main` then updates the live site. Without an `ACCESS_CODE`, anyone with the link can use the app and your Groq quota.

## Settings

| Variable | Required | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | No | Key used for visitors who do not add their own. If it is empty, every visitor must add one |
| `ACCESS_CODE` | No | Code visitors must enter to use the server's key |
| `GROQ_MODEL` | No | Groq model to use instead of the default |

## Limits

- No limit on the number of resumes. They run one at a time, and large batches pause when Groq's rate limit is reached
- 4 MB per file, and the first 15 pages of a PDF
- Scanned PDFs without selectable text are not supported
- AI scores can be wrong or biased. Use them to help a human review, not to replace it.
