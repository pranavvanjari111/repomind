from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.core import auth
from app.core.config import get_settings
from app.utils.security import ProjectError

router = APIRouter(prefix="/session", tags=["session"])


class Password(BaseModel):
    password: str = Field(max_length=500)


@router.get("")
def session(request: Request):
    return {"required": auth.required(), "signed_in": not auth.required() or auth.valid_session(request.cookies.get(auth.COOKIE))}


@router.post("", status_code=204)
def sign_in(body: Password, request: Request, response: Response):
    if auth.required():
        if problem := auth.check_password(body.password, request.client.host if request.client else ""):
            raise ProjectError(problem, 429 if problem.startswith("Too many") else 401)
        response.set_cookie(auth.COOKIE, auth.new_session(), max_age=get_settings().session_days * 86400, httponly=True, samesite="strict",
                            secure=get_settings().environment == "production", path="/api")


@router.delete("", status_code=204)
def sign_out(response: Response):
    response.delete_cookie(auth.COOKIE, path="/api")
