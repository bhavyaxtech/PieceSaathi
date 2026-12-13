from typing import Literal
from datetime import date

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from ..nlu.lang import RegisterLang
from . import service, store
from .earnings import Period

router = APIRouter(prefix="/settlement")


class Start(BaseModel):
    lang: RegisterLang


class LanguageChange(Start):
    revision: int = Field(ge=0)


class Action(BaseModel):
    revision: int = Field(ge=0)
    command: Literal["new", "new_work", "open_contractor", "job", "handover", "assessment", "deduction", "review", "payment", "worker", "contractor", "register", "summary", "slip", "cancel", "select", "edit_quantity", "edit_rate", "edit_contractor_name", "undo", "reminders", "voice_help",
                     "workflow_new", "workflow_open", "workflow_next", "workflow_step", "workflow_pause", "workflow_back", "spell_contractor", "repeat_contractor", "earnings"]
    batch: str | None = None


class JobDetails(BaseModel):
    revision: int = Field(ge=0)
    contractor_name: str | None = Field(default=None, max_length=80)
    payment_due: date | None = None


@router.post("/details")
def details(body: JobDetails, authorization: str | None = Header(None)):
    name = " ".join(body.contractor_name.split()) if body.contractor_name else None
    return service.details(_token(authorization), body.revision, name or None,
                           body.payment_due.isoformat() if body.payment_due else None)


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
def action(body: Action, authorization: str | None = Header(None), x_time_zone: str | None = Header(None)):
    return service.action(_token(authorization), body.revision, body.command, body.batch, x_time_zone)


@router.post("/confirm")
def confirm(body: Confirmation, authorization: str | None = Header(None)):
    return service.confirm(_token(authorization), body.revision, body.proposal_id, body.answer == "yes")


@router.post("/turn")
async def turn(request: Request, authorization: str | None = Header(None), x_time_zone: str | None = Header(None)):
    token = _token(authorization)
    async with request.form(max_files=1, max_fields=4) as form:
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
            return await run_in_threadpool(service.turn, token, int(revision), audio=audio, timezone_name=x_time_zone, guided=form.get("guided") == "1", lifecycle=form.get("lifecycle") == "1")
        if field == "text" and isinstance(value, str) and len(value) <= 300:
            return await run_in_threadpool(service.turn, token, int(revision), text=value, timezone_name=x_time_zone, guided=form.get("guided") == "1", lifecycle=form.get("lifecycle") == "1")
        if field == "sample" and value == "1":
            return await run_in_threadpool(service.turn, token, int(revision), sample=True, timezone_name=x_time_zone, guided=form.get("guided") == "1", lifecycle=form.get("lifecycle") == "1")
        raise HTTPException(422, "Invalid speech input")


@router.get("/earnings")
def earnings(period: Period, response: Response, authorization: str | None = Header(None), x_time_zone: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.earnings_dashboard(_token(authorization), period, x_time_zone)


@router.get("/reminder-dashboard")
def reminder_dashboard(response: Response, authorization: str | None = Header(None), x_time_zone: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.reminder_dashboard(_token(authorization), x_time_zone)


@router.get("/payment-reminder-message")
def payment_reminder_message(batch: str, response: Response, authorization: str | None = Header(None),
                             x_time_zone: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.payment_reminder_message(_token(authorization), batch, x_time_zone)


@router.get("/reminders")
def reminders(response: Response, authorization: str | None = Header(None), x_time_zone: str | None = Header(None)):
    response.headers["Cache-Control"] = "no-store"
    return service.reminders(_token(authorization), x_time_zone)


@router.post("/statement-intent")
async def statement_intent(batch: str, request: Request, confirming: bool = False, revision: int | None = None, authorization: str | None = Header(None)):
    token = _token(authorization)
    async with request.form(max_files=1, max_fields=1) as form:
        audio = form.get("audio")
        if not isinstance(audio, UploadFile):
            raise HTTPException(422, "Provide a voice recording")
        clip = await audio.read(2_000_001)
    if len(clip) > 2_000_000:
        raise HTTPException(413, "The recording is too large")
    result = await run_in_threadpool(service.statement_intent, token, batch, clip, confirming, revision)
    return {"intent": result}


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
def audio(revision: int = 0, batch: str | None = None, statement_confirm: bool = False, authorization: str | None = Header(None)):
    wav = service.audio(_token(authorization), revision, batch, statement_confirm)
    if not wav:
        raise HTTPException(503, "Spoken readback is unavailable")
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
