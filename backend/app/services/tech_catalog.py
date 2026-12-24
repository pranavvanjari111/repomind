"""Known technologies. Detection needs evidence: a declared dependency, an import or a specific file."""

GROUPS = ["Programming languages", "Frontend", "Backend", "Database", "Frameworks", "Libraries", "Development tools"]

F, B, D, W, L, T = GROUPS[1:]

# dependency name -> (display name, group, counts as a framework)
DEPENDENCIES: dict[str, tuple[str, str, bool]] = {
    "react": ("React", F, True), "vue": ("Vue", F, True), "svelte": ("Svelte", F, True), "@angular/core": ("Angular", F, True),
    "next": ("Next.js", F, True), "nuxt": ("Nuxt", F, True), "react-router-dom": ("React Router", F, False), "react-router": ("React Router", F, False),
    "redux": ("Redux", F, False), "@reduxjs/toolkit": ("Redux Toolkit", F, False), "zustand": ("Zustand", F, False),
    "tailwindcss": ("Tailwind CSS", F, False), "bootstrap": ("Bootstrap", F, False), "@mui/material": ("Material UI", F, False),
    "jquery": ("jQuery", F, False), "react-native": ("React Native", F, True),
    "express": ("Express", B, True), "@nestjs/core": ("NestJS", B, True), "fastify": ("Fastify", B, True), "koa": ("Koa", B, True),
    "fastapi": ("FastAPI", B, True), "django": ("Django", B, True), "flask": ("Flask", B, True), "starlette": ("Starlette", B, True),
    "djangorestframework": ("Django REST Framework", B, True), "tornado": ("Tornado", B, True), "uvicorn": ("Uvicorn", B, False),
    "gunicorn": ("Gunicorn", B, False), "socket.io": ("Socket.IO", B, False), "celery": ("Celery", B, False),
    "spring-boot-starter-web": ("Spring Boot", B, True), "spring-boot-starter": ("Spring Boot", B, True), "org.springframework.boot": ("Spring Boot", B, True),
    "mongoose": ("MongoDB (Mongoose)", D, False), "mongodb": ("MongoDB", D, False), "pymongo": ("MongoDB (PyMongo)", D, False),
    "motor": ("MongoDB (Motor)", D, False), "pg": ("PostgreSQL", D, False), "psycopg2": ("PostgreSQL", D, False),
    "psycopg2-binary": ("PostgreSQL", D, False), "psycopg": ("PostgreSQL", D, False), "asyncpg": ("PostgreSQL", D, False), "postgresql": ("PostgreSQL", D, False),
    "mysql": ("MySQL", D, False), "mysql2": ("MySQL", D, False), "pymysql": ("MySQL", D, False), "mysql-connector-j": ("MySQL", D, False),
    "sqlite3": ("SQLite", D, False), "better-sqlite3": ("SQLite", D, False), "redis": ("Redis", D, False), "ioredis": ("Redis", D, False),
    "sqlalchemy": ("SQLAlchemy", D, False), "sqlmodel": ("SQLModel", D, False), "prisma": ("Prisma", D, False), "@prisma/client": ("Prisma", D, False),
    "sequelize": ("Sequelize", D, False), "typeorm": ("TypeORM", D, False), "spring-boot-starter-data-jpa": ("Spring Data JPA", D, False),
    "langgraph": ("LangGraph", W, True), "langchain": ("LangChain", W, True), "torch": ("PyTorch", W, True),
    "tensorflow": ("TensorFlow", W, True), "electron": ("Electron", W, True), "streamlit": ("Streamlit", W, True), "scrapy": ("Scrapy", W, True),
    "vite": ("Vite", T, False), "webpack": ("webpack", T, False), "typescript": ("TypeScript compiler", T, False), "eslint": ("ESLint", T, False),
    "prettier": ("Prettier", T, False), "nodemon": ("nodemon", T, False), "jest": ("Jest", T, False), "vitest": ("Vitest", T, False),
    "mocha": ("Mocha", T, False), "cypress": ("Cypress", T, False), "@playwright/test": ("Playwright", T, False), "pytest": ("pytest", T, False),
    "black": ("Black", T, False), "ruff": ("Ruff", T, False), "mypy": ("mypy", T, False), "flake8": ("Flake8", T, False), "junit": ("JUnit", T, False),
    "react-scripts": ("Create React App", T, False), "concurrently": ("concurrently", T, False),
}

# Standard-library modules that reveal a database without any declared dependency.
IMPORTS = {"sqlite3": ("SQLite", D, False), "tkinter": ("Tkinter", F, True), "node:sqlite": ("SQLite", D, False)}

FILES = {"Dockerfile": ("Docker", T), "docker-compose.yml": ("Docker Compose", T), "docker-compose.yaml": ("Docker Compose", T),
         "compose.yaml": ("Docker Compose", T), "Makefile": ("Make", T), "pom.xml": ("Maven", T), "build.gradle": ("Gradle", T),
         "nginx.conf": ("nginx", T), "manage.py": ("Django management script", T)}

LANGUAGES = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
             ".mjs": "JavaScript", ".cjs": "JavaScript", ".java": "Java", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP",
             ".cs": "C#", ".c": "C", ".h": "C", ".cpp": "C++", ".kt": "Kotlin", ".swift": "Swift", ".html": "HTML",
             ".css": "CSS", ".scss": "SCSS", ".sql": "SQL", ".sh": "Shell", ".vue": "Vue", ".svelte": "Svelte"}

# What a folder name conventionally means. Shown as a convention, not as a verified fact.
FOLDER_ROLES = {
    "controllers": "Request handlers", "routes": "API route definitions", "routers": "API route definitions", "api": "API layer",
    "services": "Business logic or API clients", "models": "Data models", "schemas": "Data schemas and validation", "middleware": "Request middleware",
    "middlewares": "Request middleware", "components": "UI components", "pages": "UI pages", "views": "Views", "hooks": "React hooks",
    "utils": "Shared helpers", "helpers": "Shared helpers", "lib": "Shared library code", "config": "Configuration", "core": "Core application code",
    "db": "Database access", "database": "Database access", "migrations": "Database migrations", "tests": "Tests", "test": "Tests",
    "__tests__": "Tests", "docs": "Documentation", "public": "Static files", "static": "Static files", "assets": "Static files",
    "styles": "Stylesheets", "frontend": "Frontend application", "client": "Frontend application", "web": "Web application",
    "backend": "Backend application", "server": "Backend application", "agents": "AI agents", "store": "State management", "context": "Shared React context",
    "scripts": "Scripts", "types": "Type definitions", "templates": "Templates", "repositories": "Data access", "entity": "Data entities",
}
