# Face login - everything in Docker (React + FastAPI + PostgreSQL)

Flow: /  (email + password)  ->  /scan (enroll once, then face scan)  ->  /dashboard (only after a face match)

## Run
1. cp .env.example .env        (Windows: copy .env.example .env) and fill JWT_SECRET and TEMPLATE_KEY
2. docker compose up --build
3. Open http://localhost:3000

First start: the backend downloads the face model (~300 MB) into a Docker volume. Wait for the log line
"Application startup complete" before using the app.

## Useful commands
docker compose logs -f backend     # watch backend logs
docker compose down                # stop (data kept)
docker compose down -v             # stop and DELETE database + model cache
