import os
from re import L
import time
from pathlib import Path
from urllib import response
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field

load_dotenv()

my_api_key=os.getenv("GROQ_API_KEY")

if not my_api_key:
    raise ValueError("API Key not found")

client=Groq(api_key=my_api_key)
model="openai/gpt-oss-120b"

with open("jobdesc.txt","r",encoding="utf-8") as file:
    jobdesc=file.read()


class JobDescription(BaseModel):
    role:str
    required_skills:list[str]
    preferred_skills: list[str]
    minimum_experience: float | None
    education_requirements: list[str]
    responsibilities: list[str]

jobdesc_schema=JobDescription.model_json_schema()

system_prompt=f"""
You are an expert HR assistant.

Your job is to analyze job descriptions and extract
structured information from them.

Return ONLY valid JSON matching this schema:

{jobdesc_schema}
IMPORTANT:
Do NOT return the schema itself.
Do NOT return fields like "properties", "title" or "type".
Fill the schema with actual information extracted from the job description.

If minimum experience is not mentioned, return null.
If information for a list is missing, return an empty list.
Do not invent information.
"""

user_prompt=user_prompt = f"""
Analyze the following job description:

{jobdesc}
"""

message_system={
    "role":"system",
    "content":system_prompt
}

message_user={
    "role":"user",
    "content":user_prompt
}

response_format={

    "type":"json_object"
}

messages=[message_system,message_user]
response=client.chat.completions.create(model=model,messages=messages, response_format=response_format)

answer=response.choices[0].message.content
raw_json=answer


import json

job_data=json.loads(raw_json)
job=JobDescription(**job_data)

print(job.minimum_experience)
print(job.education_requirements)

#parsing logic

class MatchDetail(BaseModel):
    score:float
    details:dict

class Experience(BaseModel):
    company: str | None = None
    role: str | None = None
    duration: str | None = None
    description: str | None = None
    skills_used: list[str] = []

class Resume(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None

    total_experience_years: float | None = None

    skills: list[str] = []
    experiences: list[Experience] = []
    education: list[str] = []
    projects: list[str] = []
    certifications: list[str] = []

resume_schema=Resume.model_json_schema()

def final_score(job,resume):
    match_Schema=MatchDetail.model_json_schema()
    prompt=f"""
    You are an HR recruiter.

    Compare the candidate's resume with the job description.

    JOB DESCRIPTION:
    {job.model_dump_json(indent=2)}

    CANDIDATE RESUME:
    {resume.model_dump_json(indent=2)}
    Return JSON matching this schema:

    {match_Schema}

    Give me:

    1. Candidate name
    2. Matching skills
    3. Missing important skills
    4. Whether experience requirement is met
    5. Overall match percentage from 0 to 100
    6. A short final verdict

    Keep the response concise and easy to read.
    """

    message={
        "role":"user",
        "content":prompt
    }

    messages=[message]
    response_format={
        "type":"json_object"
    }

    response=client.chat.completions.create(model=model,messages=messages,response_format=response_format)
    data=json.loads(response.choices[0].message.content)

    return MatchDetail(**data)

def parse_resume(resume_text):
    system_prompt=f"""
    You are an expert resume parser.

    Extract information from the resume based on its meaning,
    not only based on exact section headings.

    Different resumes may use different headings.

    For example:
    - Experience
    - Professional Experience
    - Work History
    - Employment
    - Internships

    These may all contain relevant experience.

    Skills may also appear in the skills section, work experience,
    internships or projects.

    Return ONLY valid JSON matching this schema:

    {resume_schema}

    Important rules:

    1. Do not invent information.
    2. If a value is not available, return null.
    3. If a list has no information, return an empty list.
    4. Include internships inside experiences.
    5. Extract skills mentioned across the entire resume.
    """

    user_prompt=f"""
    Parse the following resume:

    {resume_text}
    """


    message_system={
        "role" : "system",
        "content" : system_prompt
    }
    message_user={
        "role" : "user",
        "content" : user_prompt
    }
    messages=[message_system, message_user]
    response_format={
        "type": "json_object"
    }

    response=client.chat.completions.create(model=model, messages=messages, response_format=response_format)
    raw_output=response.choices[0].message.content
    data=json.loads(raw_output)
    resume=Resume(**data)

    return resume

from pypdf import PdfReader
from docx import Document

def read_pdf(file_path):
    text=""
    reader=PdfReader(file_path)
    for page in reader.pages:
        page_text=page.extract_text()
        if page_text:
            text+=page_text + "\n"

    return text

def read_docx(file_path):
    text=""
    document=Document(file_path)
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            text+=paragraph.text + "\n"

    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    text+=cell.text + "\n"
    return text

def read_resume(file_path):
    if file_path.suffix.lower()==".pdf":
        return read_pdf(file_path)
    elif file_path.suffix.lower()==".docx":
        return read_docx(file_path)
    else:
        return None


#main execution

resume_folder=Path("resume")
all_results=[]
for file_path in resume_folder.iterdir():
    if file_path.suffix.lower() not in [".docx",".pdf"]:
        continue
    print("processing")
    resume_text=read_resume(file_path)
    parsed_resume=parse_resume(resume_text)
    time.sleep(5)
    result=final_score(job,parsed_resume)
    time.sleep(5)
    print("Score", result.score)
    all_results.append({
        "name":parsed_resume.name,
        "score":result.score,
        "details":result.details
    })

    all_results.sort(
        key=lambda candidate: candidate["score"],
    reverse=True
    )
    top_2=all_results[:2]
    worst_2=all_results[-2:]

    print("TOP 2 CANDIDATES")
for candidate in top_2:

    print(
        candidate["name"],
        "-",
        candidate["score"],
        "%"
    )

    print(candidate["details"])

print("LOWEST 2 CANDIDATES")
for candidate in worst_2:

    print(
        candidate["name"],
        "-",
        candidate["score"],
        "%"
    )
    print(candidate["details"])
