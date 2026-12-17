import re
from datetime import datetime, timezone


PROFILE = {
    "experience_years": 5,
    "target_roles": [
        "devops engineer",
        "aws devops engineer",
        "cloud engineer",
        "site reliability engineer",
        "sre",
        "platform engineer",
        "devsecops engineer",
    ],
    "skills": {
        "aws": [
            "aws", "ec2", "vpc", "ecs", "fargate",
            "ecr", "alb", "iam", "s3", "rds",
            "route53", "cloudwatch", "cloudtrail",
        ],
        "infrastructure": [
            "terraform", "cloudformation",
            "infrastructure as code",
        ],
        "containers": [
            "docker", "kubernetes", "eks",
            "helm", "container",
        ],
        "cicd": [
            "gitlab ci", "github actions",
            "jenkins", "ci/cd", "pipeline",
            "maven",
        ],
        "security": [
            "trivy", "devsecops", "secrets manager",
            "kms", "sonarqube",
        ],
        "monitoring": [
            "prometheus", "grafana",
            "monitoring", "observability",
        ],
        "scripting": [
            "python", "bash", "shell scripting",
        ],
        "database": [
            "postgresql", "mysql", "aurora",
        ],
        "operating_systems": [
            "linux", "windows",
        ],
    },
}


def calculate_skill_match(job):
    description = (job.get("description") or "").lower()
    title = (job.get("title") or "").lower()

    text = f"{title} {description}"

    matched = []
    missing = []

    categories = PROFILE["skills"]

    for category, skills in categories.items():
        for skill in skills:
            pattern = (
                r"(?<![a-z0-9])"
                + re.escape(skill.lower())
                + r"(?![a-z0-9])"
            )

            if re.search(pattern, text):
                matched.append(skill)
            else:
                missing.append(skill)

    total_skills = len(matched) + len(missing)

    score = (
        len(matched) / total_skills * 100
        if total_skills else 0
    )

    return {
        "skill_score": round(score, 2),
        "matched_skills": matched,
        "missing_skills": missing,
    }


def calculate_role_match(job):
    title = (job.get("title") or "").lower()

    matched_roles = [
        role for role in PROFILE["target_roles"]
        if role in title
    ]

    return {
        "role_match": bool(matched_roles),
        "matched_roles": matched_roles,
    }


def check_experience_match(job):
    text = (
        (job.get("title") or "")
        + " "
        + (job.get("description") or "")
    ).lower()

    patterns = [
        r"(\d+)\s*\+?\s*years?\s+(?:of\s+)?experience",
        r"minimum\s+of\s+(\d+)\s+years?",
        r"at\s+least\s+(\d+)\s+years?",
    ]

    required_years = None

    for pattern in patterns:
        match = re.search(pattern, text)

        if match:
            required_years = int(match.group(1))
            break

    if required_years is None:
        return {
            "experience_match": None,
            "required_years": None,
        }

    return {
        "experience_match": (
            required_years <= PROFILE["experience_years"]
        ),
        "required_years": required_years,
    }


def calculate_freshness_score(job):
    published_at = job.get("published_at")

    if not published_at:
        return 0

    try:
        if isinstance(published_at, str):
            published_at = datetime.fromisoformat(
                published_at.replace("Z", "+00:00")
            )

        if published_at.tzinfo is None:
            published_at = published_at.replace(
                tzinfo=timezone.utc
            )

        age_hours = (
            datetime.now(timezone.utc) - published_at
        ).total_seconds() / 3600

        if age_hours < 0:
            return 0

        if age_hours <= 24:
            return 100

        if age_hours <= 72:
            return 75

        if age_hours <= 168:
            return 50

        return 20

    except (ValueError, TypeError):
        return 0


def calculate_job_match(job):
    skill_result = calculate_skill_match(job)
    role_result = calculate_role_match(job)
    experience_result = check_experience_match(job)

    freshness_score = calculate_freshness_score(job)

    # Weighted score
    skill_score = skill_result["skill_score"]

    role_score = 100 if role_result["role_match"] else 0

    experience_score = (
        100 if experience_result["experience_match"] is True
        else 50 if experience_result["experience_match"] is None
        else 0
    )

    india_eligible = job.get("is_india_eligible")

    location_score = (
        100 if india_eligible is True
        else 0 if india_eligible is False
        else 50
    )

    final_score = (
        skill_score * 0.40
        + role_score * 0.20
        + experience_score * 0.15
        + location_score * 0.15
        + freshness_score * 0.10
    )

    return {
        "match_score": round(final_score, 2),
        "skill_score": skill_score,
        "role_match": role_result["role_match"],
        "matched_roles": role_result["matched_roles"],
        "matched_skills": skill_result["matched_skills"],
        "missing_skills": skill_result["missing_skills"],
        "experience_match": experience_result["experience_match"],
        "required_years": experience_result["required_years"],
        "freshness_score": freshness_score,
        "india_eligible": india_eligible,
    }
