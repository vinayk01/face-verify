
import subprocess
import json
import re
import requests
from datetime import datetime

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.2:1b"

FRONTEND_CONTAINER = "face-verification-frontend-1"
BACKEND_CONTAINER = "face-verification-backend-1"
DB_CONTAINER = "face-verification-db-1"

FRONTEND_URL = "http://localhost:3000"
CPU_WARNING = 80.0
MEMORY_WARNING = 85.0


def run_command(command, timeout=15):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as error:
        return 1, "", str(error)


def collect_container_data(container):
    code, output, error = run_command([
        "docker", "inspect", "--format", "{{json .}}", container
    ])

    if code != 0 or not output:
        return {
            "container": container,
            "running": False,
            "status": "unknown",
            "restart_count": None,
            "cpu_percent": None,
            "memory_percent": None,
            "error": error or "Docker inspect failed"
        }

    try:
        details = json.loads(output)
    except json.JSONDecodeError:
        details = {}

    state = details.get("State", {})
    running = state.get("Running", False)

    code, output, error = run_command([
        "docker", "stats", "--no-stream",
        "--format", "{{json .}}", container
    ])

    stats = {}
    if code == 0 and output:
        try:
            stats = json.loads(output)
        except json.JSONDecodeError:
            pass

    def parse_percent(value):
        match = re.search(r"([\d.]+)%", str(value))
        return float(match.group(1)) if match else None

    return {
        "container": container,
        "running": running,
        "status": state.get("Status", "unknown"),
        "restart_count": details.get("RestartCount", 0),
        "cpu_percent": parse_percent(stats.get("CPUPerc")),
        "memory_percent": parse_percent(stats.get("MemPerc")),
        "error": None
    }


def check_frontend():
    try:
        response = requests.get(FRONTEND_URL, timeout=5)
        return {
            "component": "Frontend",
            "check": "HTTP",
            "healthy": 200 <= response.status_code < 300,
            "http_status": response.status_code,
            "detail": f"HTTP {response.status_code}"
        }
    except requests.RequestException as error:
        return {
            "component": "Frontend",
            "check": "HTTP",
            "healthy": False,
            "http_status": None,
            "detail": str(error)
        }


def check_backend():
    command = [
        "docker", "exec", BACKEND_CONTAINER,
        "python", "-c",
        "import urllib.request; "
        "r=urllib.request.urlopen("
        "'http://127.0.0.1:8000/openapi.json', timeout=5); "
        "print(r.status)"
    ]

    code, output, error = run_command(command, timeout=10)

    healthy = code == 0 and output.strip() == "200"

    return {
        "component": "Backend",
        "check": "FastAPI OpenAPI endpoint",
        "healthy": healthy,
        "http_status": output if healthy else None,
        "detail": "API responding" if healthy else (error or output or "Backend check failed")
    }


def check_database():
    code, output, error = run_command([
        "docker", "exec", DB_CONTAINER,
        "pg_isready", "-U", "face", "-d", "face"
    ])

    return {
        "component": "PostgreSQL",
        "check": "pg_isready",
        "healthy": code == 0,
        "detail": output if code == 0 else (error or output or "Database check failed")
    }


def classify_component(container_data, readiness):
    if not container_data.get("running"):
        return "CRITICAL"

    if not readiness["healthy"]:
        return "CRITICAL"

    cpu = container_data.get("cpu_percent")
    memory = container_data.get("memory_percent")

    if cpu is not None and cpu > CPU_WARNING:
        return "WARNING"

    if memory is not None and memory > MEMORY_WARNING:
        return "WARNING"

    return "HEALTHY"


def analyze_with_ai(report):
    prompt = f"""
You are a senior DevOps incident analyst.

Explain the verified monitoring results below.

Rules:
- Python has already determined each component's health status.
- Never change or override the Python health status.
- Do not invent errors, metrics, or root causes.
- Distinguish confirmed failures from possible causes.
- Give safe diagnostic suggestions only.
- Never recommend destructive commands.
- Do not execute remediation.
- If all components are healthy, say so clearly.

Monitoring results:
{json.dumps(report, indent=2)}

Provide:
1. Brief incident summary.
2. Component-wise findings.
3. Safe next diagnostic steps, if needed.
"""

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0}
        },
        timeout=180
    )

    response.raise_for_status()
    return response.json()["response"]


def main():
    print("\n===== AI DEVOPS MONITOR V3 =====")
    print("Time:", datetime.now().astimezone())

    containers = {
        "Frontend": FRONTEND_CONTAINER,
        "Backend": BACKEND_CONTAINER,
        "PostgreSQL": DB_CONTAINER
    }

    readiness_checks = {
        "Frontend": check_frontend,
        "Backend": check_backend,
        "PostgreSQL": check_database
    }

    report = []

    for component, container in containers.items():
        print(f"\nChecking {component}...")

        container_data = collect_container_data(container)
        readiness = readiness_checks[component]()

        severity = classify_component(container_data, readiness)

        item = {
            "component": component,
            "container": container_data,
            "readiness": readiness,
            "health_status": severity
        }

        report.append(item)

        print("Container status:", container_data["status"])
        print("Running:", container_data["running"])
        print("Restart count:", container_data["restart_count"])
        print("CPU:", container_data["cpu_percent"])
        print("Memory:", container_data["memory_percent"])
        print("Readiness:", readiness["detail"])
        print("Health:", severity)

    statuses = [item["health_status"] for item in report]

    if "CRITICAL" in statuses:
        overall = "CRITICAL"
    elif "WARNING" in statuses:
        overall = "WARNING"
    else:
        overall = "HEALTHY"

    print("\n===== PYTHON VERIFIED HEALTH SUMMARY =====")
    print("Overall status:", overall)

    for item in report:
        print(f'{item["component"]}: {item["health_status"]}')

    print("\n===== OLLAMA AI INCIDENT EXPLANATION =====")

    try:
        print(analyze_with_ai({
            "overall_status": overall,
            "components": report
        }))
    except requests.RequestException as error:
        print("Ollama API error:", error)

    print("\n===== MONITORING COMPLETED =====")


if __name__ == "__main__":
    main()

