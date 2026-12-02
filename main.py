
import os
import re
import json
import uuid
import requests

from datetime import date
from urllib.parse import urlparse

from flask import Flask, request, jsonify, send_from_directory
from dotenv import load_dotenv
from pypdf import PdfReader
from docx import Document
from pydantic import BaseModel, Field, ValidationError


# ==================================================
# 1. APPLICATION CONFIGURATION
# ==================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Groq configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Context.dev configuration
CONTEXT_API_KEY = os.getenv("CONTEXT_DEV_API_KEY")
CONTEXT_SEARCH_URL = "https://api.context.dev/v1/web/search"


# ==================================================
# 2. PYDANTIC RESPONSE MODELS
# ==================================================

class Experience(BaseModel):
    company: str = "Not specified"
    role: str = "Not specified"
    start_date: str = "Not specified"
    end_date: str = "Not specified"
    duration_months: int = Field(default=0, ge=0)
    evidence: str = "Not specified"


class CandidateProfile(BaseModel):
    candidate_name: str = "Not specified"
    skills: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    total_experience_months: int = Field(default=0, ge=0)
    experience_level: str = "Fresher"
    projects: list[str] = Field(default_factory=list)
    profile_summary: str = "Candidate profile extracted from resume."


class RecommendedJob(BaseModel):
    job_title: str
    company: str
    location: str
    experience_required: str
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    match_score: int = Field(ge=0, le=100)
    match_explanation: str
    source_url: str


class JobRecommendations(BaseModel):
    recommended_jobs: list[RecommendedJob] = Field(default_factory=list)


# ==================================================
# 3. HELPER FUNCTIONS
# ==================================================

def convert_to_text(value):
    if isinstance(value, str):
        return value

    if isinstance(value, dict):
        parts = []

        for key, item in value.items():
            if item is not None:
                parts.append(
                    f"{key.replace('_', ' ').title()}: {item}"
                )

        return " | ".join(parts)

    if isinstance(value, list):
        return ", ".join(convert_to_text(item) for item in value)

    return str(value) if value is not None else ""


def normalize_text_list(items):
    if not isinstance(items, list):
        return []

    return [
        convert_to_text(item)
        for item in items
        if item is not None
    ]


def calculate_experience_level(months):
    if months < 12:
        return "Fresher"

    if months <= 24:
        return "Junior"

    if months <= 60:
        return "Mid-level"

    return "Senior"


def parse_month(value):
    if not value:
        return None

    value = str(value).strip()

    if value.lower() in ["not specified", "unknown", "n/a"]:
        return None

    if value.lower() in ["present", "current"]:
        today = date.today()
        return today.year * 12 + today.month

    match = re.match(r"^(\d{4})-(\d{1,2})$", value)

    if not match:
        return None

    year = int(match.group(1))
    month = int(match.group(2))

    if not 1 <= month <= 12:
        return None

    return year * 12 + month


def is_allowed_job_url(url):
    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return False

        domain = (parsed.hostname or "").lower()

        return (
            domain == "linkedin.com"
            or domain.endswith(".linkedin.com")
            or domain == "naukri.com"
            or domain.endswith(".naukri.com")
        )

    except Exception:
        return False


# ==================================================
# 4. RESUME TEXT EXTRACTION
# ==================================================

def extract_resume_text(file_path, extension):

    if extension == ".pdf":

        reader = PdfReader(file_path)

        resume_text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    elif extension == ".docx":

        document = Document(file_path)

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
        ]

        table_text = []

        for table in document.tables:

            for row in table.rows:

                table_text.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        resume_text = "\n".join(paragraphs + table_text)

    else:
        raise ValueError(
            "Only PDF and DOCX files are supported."
        )

    if not resume_text.strip():
        raise ValueError(
            "No readable text found. Upload a text-based PDF or DOCX."
        )

    return resume_text[:25000]


# ==================================================
# 5. GROQ AI REQUEST
# ==================================================

def ask_groq(system_prompt, user_prompt):

    if not GROQ_API_KEY:
        raise ValueError(
            "Groq API key is missing in .env."
        )

    response = requests.post(

        GROQ_URL,

        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },

        json={
            "model": GROQ_MODEL,

            "messages": [
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ],

            "temperature": 0.1,

            "max_completion_tokens": 6000
        },

        timeout=120
    )

    if not response.ok:
        print("Groq API error:", response.text[:2000])

    response.raise_for_status()

    result = response.json()

    choices = result.get("choices", [])

    if not choices:
        raise ValueError(
            "Groq returned no AI response."
        )

    message = choices[0].get("message", {})
    content = message.get("content")

    if not content:
        finish_reason = choices[0].get("finish_reason")

        raise ValueError(
            f"Groq returned empty content. Finish reason: {finish_reason}"
        )

    if isinstance(content, list):
        content = "".join(
            item.get("text", "")
            for item in content
            if isinstance(item, dict)
        )

    cleaned = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        content.strip(),
        flags=re.IGNORECASE
    )

    try:
        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(cleaned)
        return data

    except json.JSONDecodeError as error:

        print("Groq returned invalid JSON:")
        print(cleaned[:3000])

        raise ValueError(
            f"Groq returned invalid JSON: {error}"
        )


# ==================================================
# 6. ANALYZE CANDIDATE RESUME
# ==================================================

def analyze_resume(resume_text):

    system_prompt = """
You are an expert recruitment resume analyzer.

Extract candidate information only from the supplied resume.

Requirements:

1. Identify technical and professional skills.
2. Identify education details.
3. Identify work experience.
4. Extract company, role, start date and end date.
5. Calculate duration in months only when supported by dates.
6. Use the current date for Present/current employment.
7. Avoid double-counting overlapping employment periods.
8. Do not treat academic projects or internships as
   full-time employment unless explicitly stated.
9. Never invent missing dates, skills or experience.
10. If information is unavailable, use an empty list,
    zero, or "Not specified" as appropriate.

Education and projects may be returned as either
strings or structured objects.

Return exactly one valid JSON object.
Do not add explanations before or after the JSON.

Use this structure:

{
    "candidate_name": "Not specified",
    "skills": [],
    "education": [],
    "experience": [
        {
            "company": "Company name",
            "role": "Job role",
            "start_date": "YYYY-MM",
            "end_date": "YYYY-MM or Present",
            "duration_months": 0,
            "evidence": "Resume evidence"
        }
    ],
    "total_experience_months": 0,
    "experience_level": "Fresher",
    "projects": [],
    "profile_summary": "Candidate profile summary"
}

Experience levels:
Fresher: less than 1 year
Junior: 1 to 2 years
Mid-level: more than 2 to 5 years
Senior: more than 5 years

Do not infer employment experience from graduation year.
"""

    user_prompt = f"""
Analyze the following candidate resume.

CURRENT DATE: {date.today().isoformat()}

RESUME:

{resume_text}
"""

    data = ask_groq(
        system_prompt,
        user_prompt
    )

    if not isinstance(data, dict):
        raise ValueError("Groq returned an invalid candidate profile.")

    data["education"] = normalize_text_list(
        data.get("education", [])
    )

    data["projects"] = normalize_text_list(
        data.get("projects", [])
    )

    data["skills"] = normalize_text_list(
        data.get("skills", [])
    )

    if not isinstance(data.get("experience"), list):
        data["experience"] = []

    profile = CandidateProfile.model_validate(data)

    # Calculate employment duration from dates.
    # Overlapping employment periods are merged.

    intervals = []

    for item in profile.experience:

        start = parse_month(item.start_date)
        end = parse_month(item.end_date)

        if start is not None and end is not None and end >= start:
            intervals.append((start, end))

    intervals.sort()

    merged = []

    for start, end in intervals:

        if not merged or start > merged[-1][1] + 1:
            merged.append([start, end])

        else:
            merged[-1][1] = max(
                merged[-1][1],
                end
            )

    calculated_months = sum(
        end - start + 1
        for start, end in merged
    )

    if intervals:
        profile.total_experience_months = calculated_months

    profile.experience_level = calculate_experience_level(
        profile.total_experience_months
    )

    return profile.model_dump()


# ==================================================
# 7. SEARCH LIVE JOBS USING CONTEXT.DEV
# ==================================================

def search_live_jobs(candidate_profile, location="India"):

    if not CONTEXT_API_KEY:
        raise ValueError(
            "Context.dev API key is missing in .env."
        )

    skills = candidate_profile["skills"]

    experience_months = candidate_profile[
        "total_experience_months"
    ]

    experience_years = round(
        experience_months / 12,
        1
    )

    skills_text = ", ".join(skills[:10])

    if not skills_text:
        skills_text = "entry level software development"

    query = (
        f"Latest individual job vacancies in {location} "
        f"for candidates with skills in {skills_text}. "
        f"Suitable for candidates with approximately "
        f"{experience_years} years of experience. "
        "Search LinkedIn and Naukri job vacancy pages. "
        "Find individual job listings with job title, "
        "company, location, requirements and application URL. "
        "Exclude general job search pages and articles."
    )

    response = requests.post(

        CONTEXT_SEARCH_URL,

        headers={
            "Authorization": f"Bearer {CONTEXT_API_KEY}",
            "Content-Type": "application/json"
        },

        json={
            "query": query,
            "numResults": 20,
            "country": "IN",
            "freshness": "last_month",

            "markdownOptions": {
                "enabled": True
            }
        },

        timeout=60
    )

    response.raise_for_status()

    data = response.json()

    results = data.get("results", [])

    jobs = []

    for item in results:

        url = item.get("url", "")

        if not is_allowed_job_url(url):
            continue

        markdown_data = item.get("markdown") or {}

        page_content = ""

        if markdown_data.get("code") == "SUCCESS":

            page_content = markdown_data.get(
                "markdown",
                ""
            )

        jobs.append({

            "title": item.get("title", ""),

            "description": item.get("description", ""),

            "url": url,

            "source": (
                "LinkedIn"
                if "linkedin.com" in urlparse(url).hostname
                else "Naukri"
            ),

            "relevance": item.get("relevance", ""),

            "page_content": page_content[:5000]
        })

    print("Filtered jobs:", len(jobs))

    for job in jobs:
        print("Job:", job["title"])
        print("Source:", job["source"])
        print("URL:", job["url"])

    return jobs


# ==================================================
# 8. MATCH RESUME WITH LIVE JOBS
# ==================================================

def recommend_jobs(candidate_profile, live_jobs):

    if not live_jobs:
        return []

    system_prompt = """
You are an AI recruitment job matching assistant.

Compare a verified candidate profile with supplied
live web search results.

Rules:

1. Recommend only jobs supported by supplied search results.
2. Do not invent companies, job titles or URLs.
3. Use the source URL exactly as supplied.
4. Extract company names only when supported by the source.
5. Identify required experience only when stated.
6. Compare candidate skills with job requirements.
7. Calculate a match score from 0 to 100.
8. Explain the reason for each match.
9. Do not claim that a vacancy is still open unless the
   source provides evidence of an active opening.
10. Exclude generic articles, training pages and unrelated pages.
11. If the source does not contain enough vacancy details,
    do not present it as a confirmed job vacancy.
12. Do not infer protected or sensitive personal characteristics.
13. Return only URLs from the supplied search results.
14. Do not invent missing qualifications or job requirements.

Return exactly one valid JSON object.
Do not add explanations before or after the JSON.

Use this structure:

{
    "recommended_jobs": [
        {
            "job_title": "Job title",
            "company": "Company name",
            "location": "Location",
            "experience_required": "Experience requirement",
            "matched_skills": [],
            "missing_skills": [],
            "match_score": 80,
            "match_explanation": "Why this job matches",
            "source_url": "Original source URL"
        }
    ]
}

Return an empty array when no relevant vacancy is found.
"""

    user_prompt = f"""
CANDIDATE PROFILE:

{json.dumps(candidate_profile, indent=2)}

LIVE JOB SEARCH RESULTS:

{json.dumps(live_jobs, indent=2)}

Find the most suitable jobs for this candidate.

Return JSON only.
"""

    data = ask_groq(
        system_prompt,
        user_prompt
    )

    recommendations = JobRecommendations.model_validate(data)

    allowed_urls = {
        item["url"]
        for item in live_jobs
        if item.get("url")
    }

    verified_jobs = []

    for job in recommendations.recommended_jobs:

        if job.source_url not in allowed_urls:
            continue

        if not is_allowed_job_url(job.source_url):
            continue

        verified_jobs.append(
            job.model_dump()
        )

    return verified_jobs


# ==================================================
# 9. FRONTEND ROUTES
# ==================================================

@app.route("/")
def home():

    return send_from_directory(
        BASE_DIR,
        "index.html"
    )


@app.route("/style.css")
def style():

    return send_from_directory(
        BASE_DIR,
        "style.css"
    )


@app.route("/script.js")
def javascript():

    return send_from_directory(
        BASE_DIR,
        "script.js"
    )


# ==================================================
# 10. RESUME UPLOAD AND JOB RECOMMENDATION
# ==================================================

@app.route("/evaluate", methods=["POST"])
def evaluate_resume():

    file_path = None

    try:

        print("\n========== RESUME EVALUATION ==========")

        if "resume" not in request.files:

            return jsonify({
                "error": "Please upload your resume."
            }), 400

        resume_file = request.files["resume"]

        if not resume_file.filename:

            return jsonify({
                "error": "No file selected."
            }), 400

        filename = os.path.basename(
            resume_file.filename
        )

        extension = os.path.splitext(
            filename
        )[1].lower()

        if extension not in [".pdf", ".docx"]:

            return jsonify({
                "error": "Only PDF and DOCX files are supported."
            }), 400

        file_path = os.path.join(
            UPLOAD_FOLDER,
            f"{uuid.uuid4().hex}{extension}"
        )

        resume_file.save(file_path)

        print("Step 1: Extracting resume text...")

        resume_text = extract_resume_text(
            file_path,
            extension
        )

        print("Step 2: Analyzing candidate with Groq...")

        candidate_profile = analyze_resume(
            resume_text
        )

        print("Candidate:", candidate_profile["candidate_name"])

        print(
            "Experience:",
            candidate_profile["experience_level"]
        )

        print("Step 3: Searching LinkedIn and Naukri...")

        live_jobs = search_live_jobs(
            candidate_profile,
            location="India"
        )

        print("Step 4: Matching candidate with jobs using Groq...")

        try:

            recommended_jobs = recommend_jobs(
                candidate_profile,
                live_jobs
            )

        except (ValueError, ValidationError) as error:

            app.logger.exception(
                "Groq job matching failed"
            )

            recommended_jobs = []

            matching_error = str(error)

        else:
            matching_error = None

        print("Resume evaluation completed.")

        return jsonify({

            "success": True,

            "candidate_profile": candidate_profile,

            "total_jobs_found": len(live_jobs),

            "total_recommendations": len(recommended_jobs),

            "live_jobs": live_jobs,

            "recommended_jobs": recommended_jobs,

            "matching_error": matching_error
        })

    except ValidationError:

        app.logger.exception(
            "AI response validation failed"
        )

        return jsonify({
            "error": "AI returned an invalid data structure. Please retry."
        }), 502

    except requests.RequestException:

        app.logger.exception(
            "External API request failed"
        )

        return jsonify({
            "error": "Could not connect to an external API. Check your API keys, access and internet connection."
        }), 502

    except (ValueError, json.JSONDecodeError) as error:

        app.logger.exception(
            "Resume evaluation error"
        )

        return jsonify({
            "error": str(error)
        }), 400

    except Exception:

        app.logger.exception(
            "Resume evaluation failed"
        )

        return jsonify({
            "error": "An unexpected backend error occurred."
        }), 500

    finally:

        if file_path and os.path.exists(file_path):
            os.remove(file_path)


# ==================================================
# 11. FILE SIZE ERROR
# ==================================================

@app.errorhandler(413)
def file_too_large(error):

    return jsonify({
        "error": "Resume must be smaller than 5 MB."
    }), 413


# ==================================================
# 12. START FLASK SERVER
# ==================================================

if __name__ == "__main__":

    print("=" * 50)

    print("DAY 36 - AI CANDIDATE EVALUATION AGENT")

    print("=" * 50)

    print("Resume analysis: Ready")
    print("Live job search: Context.dev")
    print("AI matching: Groq")
    print(f"Groq model: {GROQ_MODEL}")
    print("Target location: India")

    print("Starting Flask server...")

    print("Open http://127.0.0.1:5000")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
