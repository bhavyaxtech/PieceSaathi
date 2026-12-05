from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from ..nlu.lang import Lang
from . import service, store

router = APIRouter(prefix="/settlement")


class Start(BaseModel):
    lang: Lang


class LanguageChange(Start):
    revision: int = Field(ge=0)


class Action(BaseModel):
    revision: int = Field(ge=0)
    command: Literal["new", "job", "handover", "assessment", "deduction", "review", "payment", "worker", "contractor", "register", "summary", "slip", "cancel", "select", "edit_quantity", "edit_rate"]
    batch: str | None = None


class Confirmation(BaseModel):
    revision: int = Field(ge=0)
    proposal_id: str
    answer: Literal["yes", "no"]


def _token(header):
    prefix, _, token = (header or "").partition(" ")
    if prefix.lower() != "bearer" or not 40 <= len(token) <= 50:
        raise HTTPException(401, "A settlement session is required")
    return token


@router.post("/sessions", status_code=201)
def create(body: Start, response: Response):
    response.headers["Cache-Control"] = "no-store"
    token = store.create(body.lang)
    return {"token": token, "state": service.state(token)}


@router.get("/state")
def state(response: Response, authorization: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.state(_token(authorization))


@router.post("/language")
def switch_language(body: LanguageChange, authorization: str | None = Header(None)):
    return service.switch_language(_token(authorization), body.revision, body.lang)


@router.post("/action")
def action(body: Action, authorization: str | None = Header(None)):
    return service.action(_token(authorization), body.revision, body.command, body.batch)


@router.post("/confirm")
def confirm(body: Confirmation, authorization: str | None = Header(None)):
    return service.confirm(_token(authorization), body.revision, body.proposal_id, body.answer == "yes")


@router.post("/turn")
async def turn(request: Request, authorization: str | None = Header(None)):
    token = _token(authorization)
    async with request.form(max_files=1, max_fields=3) as form:
        revision = form.get("revision")
        if not isinstance(revision, str) or not revision.isascii() or not revision.isdecimal() or len(revision) > 15:
            raise HTTPException(422, "A valid revision is required")
        fields = [key for key in ("audio", "text", "sample") if key in form]
        if len(fields) != 1 or len(form.getlist(fields[0])) != 1:
            raise HTTPException(422, "Provide one speech input")
        field = fields[0]
        value = form[field]
        if field == "audio" and isinstance(value, UploadFile):
            audio = await value.read(2_000_001)
            if len(audio) > 2_000_000:
                raise HTTPException(413, "The recording is too large")
            return await run_in_threadpool(service.turn, token, int(revision), audio=audio)
        if field == "text" and isinstance(value, str) and len(value) <= 300:
            return await run_in_threadpool(service.turn, token, int(revision), text=value)
        if field == "sample" and value == "1":
            return await run_in_threadpool(service.turn, token, int(revision), sample=True)
        raise HTTPException(422, "Invalid speech input")


@router.get("/slip")
def slip(response: Response, batch: str | None = None, authorization: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.slip(_token(authorization), batch)


@router.get("/example-audio")
def example_audio(revision: int, authorization: str | None = Header(None)):
    wav = service.example_audio(_token(authorization), revision)
    if not wav:
        raise HTTPException(503, "Spoken example is unavailable")
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.get("/audio")
def audio(revision: int = 0, batch: str | None = None, authorization: str | None = Header(None)):
    wav = service.audio(_token(authorization), revision, batch)
    if not wav:
        raise HTTPException(503, "Spoken readback is unavailable")
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
