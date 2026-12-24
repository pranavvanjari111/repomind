from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import analysis, chat, projects, session, suggestions, upload
from app.core import auth
from app.core.access import AccessMiddleware
from app.core.config import get_settings
from app.core.database import connect, init_db
from app.core.frontend import add_frontend
from app.core.limits import BodyLimitMiddleware
from app.core.logging import setup_logging
from app.services import analysis_service
from app.utils.security import ProjectError

setup_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if auth.required():
        auth.new_session()                     # creates the signing key before the first request
    analysis_service.recover_interrupted()
    yield


settings = get_settings()
deployed = settings.environment == "production"
app = FastAPI(title=settings.app_name, version="1.1.0", lifespan=lifespan,
              **({"docs_url": None, "redoc_url": None, "openapi_url": None} if deployed else {}))

app.add_middleware(AccessMiddleware)
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_list)


@app.exception_handler(ProjectError)
def project_error(_: Request, exc: ProjectError):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


for module in (session, upload, projects, analysis, suggestions, chat):
    app.include_router(module.router, prefix="/api")


@app.get("/api/live", tags=["system"])
def live():
    """For the hosting platform's health check: the server answers and the database can be read."""
    with connect() as c:
        c.execute("SELECT 1 FROM projects LIMIT 1").fetchone()
    return {"status": "ok"}


@app.get("/api/health", tags=["system"])
def health(request: Request):
    """Whether the model can be used, and the upload limits. `status` is about this server only: it stays "ok" without a model.

    Reachable without signing in, but then without the model's name and the reason, which can contain internal addresses.
    """
    s, problem = get_settings(), analysis_service.model_problem()
    limits = {"upload_mb": s.max_upload_size_mb, "extracted_mb": s.max_extracted_size_mb, "file_mb": s.max_file_size_mb, "files": s.max_archive_files}
    if auth.required() and not auth.valid_session(request.cookies.get(auth.COOKIE)):
        return {"status": "ok", "model": None, "model_ready": problem is None, "model_problem": problem and "The AI model is not available right now.", "limits": limits}
    return {"status": "ok", "model": s.llm_model, "model_ready": problem is None, "model_problem": problem, "limits": limits}


add_frontend(app)          # last, because it answers every path that no API route has claimed
