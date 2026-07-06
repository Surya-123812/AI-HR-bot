"""
seed_data.py — Populates DB with dummy jobs and seeds the vector store.
WHY: Gives the agent real data to work with immediately on first run.
"""
from backend.db.database import SessionLocal, Job, create_tables

DUMMY_JOBS = [
    {
        "title": "Senior Python Backend Engineer",
        "department": "Engineering",
        "location": "Remote / Hyderabad",
        "job_type": "full-time",
        "experience_years": 4,
        "salary_min": 1800000,
        "salary_max": 2800000,
        "description": (
            "Build and scale our core API platform that powers 2M+ users. "
            "You'll own backend services end-to-end, from design to deployment. "
            "We work in 2-week sprints with full CI/CD autonomy."
        ),
        "requirements": [
            "4+ years Python (FastAPI / Django)",
            "PostgreSQL or SQLite experience",
            "REST API design",
            "Docker & basic DevOps",
            "Git workflow"
        ],
        "nice_to_have": ["Kubernetes", "Redis", "AWS/GCP", "OpenAPI spec writing"],
        "status": "open",
    },
    {
        "title": "Frontend React Developer",
        "department": "Product",
        "location": "Bangalore / Hybrid",
        "job_type": "full-time",
        "experience_years": 2,
        "salary_min": 1200000,
        "salary_max": 1800000,
        "description": (
            "Join our product team to build fast, accessible, delightful UIs. "
            "You'll work directly with designers and own the component library."
        ),
        "requirements": [
            "2+ years React",
            "TypeScript",
            "CSS / Tailwind",
            "REST API integration",
            "Basic testing (Jest / RTL)"
        ],
        "nice_to_have": ["Next.js", "Storybook", "Figma handoff experience"],
        "status": "open",
    },
    {
        "title": "ML Engineer — NLP",
        "department": "AI/ML",
        "location": "Remote",
        "job_type": "full-time",
        "experience_years": 3,
        "salary_min": 2000000,
        "salary_max": 3500000,
        "description": (
            "Work on LLM fine-tuning, RAG pipelines, and production AI systems. "
            "You'll research and ship NLP features used by enterprise customers."
        ),
        "requirements": [
            "3+ years ML engineering",
            "Python (PyTorch / HuggingFace)",
            "LLM experience (fine-tuning, prompting, RAG)",
            "Vector databases (FAISS, Pinecone, Weaviate)",
            "MLOps basics"
        ],
        "nice_to_have": ["LangChain / DSPy", "RLHF", "vLLM / TGI deployment"],
        "status": "open",
    },
    {
        "title": "HR Business Partner",
        "department": "People & Culture",
        "location": "Hyderabad",
        "job_type": "full-time",
        "experience_years": 3,
        "salary_min": 900000,
        "salary_max": 1400000,
        "description": (
            "Partner with business leaders on talent strategy, performance cycles, "
            "and employee experience. Help us scale from 150 to 400 people in 18 months."
        ),
        "requirements": [
            "3+ years HRBP or generalist HR",
            "Experience with performance management",
            "Stakeholder management",
            "Excellent communication"
        ],
        "nice_to_have": ["SHRM / HRCI certification", "Startup experience"],
        "status": "open",
    },
    {
        "title": "DevOps / Platform Engineer",
        "department": "Infrastructure",
        "location": "Remote",
        "job_type": "full-time",
        "experience_years": 3,
        "salary_min": 1600000,
        "salary_max": 2400000,
        "description": (
            "Own our cloud infrastructure on AWS, build internal developer platforms, "
            "and ensure 99.9% uptime. You'll automate everything automatable."
        ),
        "requirements": [
            "3+ years DevOps / SRE",
            "AWS or GCP",
            "Terraform / Pulumi",
            "Kubernetes",
            "CI/CD (GitHub Actions / ArgoCD)"
        ],
        "nice_to_have": ["Observability (Datadog, Grafana)", "Security hardening"],
        "status": "open",
    },
    {
        "title": "Data Analyst",
        "department": "Business Intelligence",
        "location": "Hyderabad / Remote",
        "job_type": "full-time",
        "experience_years": 1,
        "salary_min": 700000,
        "salary_max": 1100000,
        "description": (
            "Turn raw data into insights that drive product and business decisions. "
            "Build dashboards, run queries, and present findings to leadership."
        ),
        "requirements": [
            "1+ year data analysis",
            "SQL (advanced)",
            "Python or R for analysis",
            "Tableau or Power BI",
            "Strong communication"
        ],
        "nice_to_have": ["dbt", "Airflow", "A/B testing knowledge"],
        "status": "open",
    },
    {
        "title": "Product Manager — Growth",
        "department": "Product",
        "location": "Bangalore",
        "job_type": "full-time",
        "experience_years": 3,
        "salary_min": 1800000,
        "salary_max": 2600000,
        "description": (
            "Lead the Growth squad to drive user acquisition, activation, and retention. "
            "You'll run experiments, define roadmaps, and collaborate across engineering, "
            "design, and marketing."
        ),
        "requirements": [
            "3+ years PM experience",
            "Data-driven decision making",
            "Roadmap ownership",
            "Stakeholder management",
            "Growth / PLG experience preferred"
        ],
        "nice_to_have": ["B2B SaaS", "SQL", "Figma basics"],
        "status": "open",
    },
    {
        "title": "QA Engineer (Automation)",
        "department": "Engineering",
        "location": "Remote / Hyderabad",
        "job_type": "full-time",
        "experience_years": 2,
        "salary_min": 900000,
        "salary_max": 1400000,
        "description": (
            "Build and maintain automated test suites that give engineers confidence "
            "to ship fast. You'll own the test pyramid from unit to E2E."
        ),
        "requirements": [
            "2+ years QA automation",
            "Selenium / Playwright or Cypress",
            "Python or JavaScript",
            "CI/CD integration",
            "API testing"
        ],
        "nice_to_have": ["Performance testing", "k6 or Locust", "BDD (Gherkin)"],
        "status": "open",
    },
]


def seed_jobs():
    """Insert dummy jobs if the table is empty."""
    create_tables()
    db = SessionLocal()
    try:
        if db.query(Job).count() == 0:
            for job_data in DUMMY_JOBS:
                db.add(Job(**job_data))
            db.commit()
            print(f"[SUCCESS] Seeded {len(DUMMY_JOBS)} dummy jobs")
        else:
            print("[INFO] Jobs already seeded")
    finally:
        db.close()


if __name__ == "__main__":
    seed_jobs()
