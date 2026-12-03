# Personal Concert Tracker API

A RESTful API built with Flask and SQLAlchemy for logging, managing, and tracking personal live music experiences. Designed as a single-user backend service with JWT authentication, modular configuration, and strict resource isolation.

## Running Locally with Docker Compose

1. Clone the repository:
   bash
   git clone https://github.com/riverf04/concert.git
   cd concert

2. Create a .env file in the project root:
cat <<'EOF' > .env
SECRET_KEY=dev-secret-key-local
JWT_SECRET=dev-jwt-secret-local
JWT_EXPIRES_SECONDS=3600
DATABASE_URL=postgresql+psycopg://concert_user:concert_pass@db:5432/concert_db
EOF

3. Build the image and start the containers:
docker build -t concert-app .
docker compose up -d

4. Apply database migrations:
docker compose exec web flask db upgrade

5. Verify the app is running:
curl -i http://127.0.0.1:5001/api/health

A 200 OK response with {"status": "ok"} confirms the service is healthy.

