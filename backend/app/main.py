import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.concurrency import run_in_threadpool

from . import config
from .api import router
from .nlu.lang import RegisterLang
from .settlement.api import router as settlement_router
from .voice import stt, tts
from .voice.samples import sample_wav_path

_FRONTEND_MISSING = (
    "<!doctype html><html lang='en'><meta charset='utf-8'><title>PieceSaathi</title>"
    "<main><h1>PieceSaathi</h1><p>The frontend isn't built.</p></main></html>"
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger = logging.getLogger("uvicorn.error")
    languages: tuple[RegisterLang, ...] = ("hi", "te", "en")
    for lang in languages:
        stt_ready = await run_in_threadpool(stt.is_available, lang)
        engine = await run_in_threadpool(tts.active_engine, lang)
        logger.info("Voice (%s): STT %s, TTS %s", lang, "ready" if stt_ready else "unavailable", engine or "unavailable")
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="PieceSaathi", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(router, prefix="/api")
    app.include_router(settlement_router, prefix="/api")

    @app.get("/assets/samples/{sample_id}.wav")
    def sample_audio(sample_id: str) -> FileResponse:
        return FileResponse(sample_wav_path(sample_id), media_type="audio/wav")

    @app.get("/assets/samples/te/{sample_id}.wav")
    def telugu_sample_audio(sample_id: str) -> FileResponse:
        return FileResponse(sample_wav_path(sample_id, lang="te"), media_type="audio/wav")

    @app.get("/{path:path}", response_class=HTMLResponse)
    def frontend(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        static_dir = config.STATIC_DIR.resolve()
        index = static_dir / "index.html"
        asset = (static_dir / path).resolve()
        if asset != index and asset.is_relative_to(static_dir) and asset.is_file():
            return FileResponse(asset)
        headers = {"Cache-Control": "no-store"}
        if index.is_file():
            return FileResponse(index, media_type="text/html", headers=headers)
        return HTMLResponse(_FRONTEND_MISSING, headers=headers)

    return app


app = create_app()
