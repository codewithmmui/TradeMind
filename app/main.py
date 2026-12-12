import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.engine import Engine
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from .analytics import calculate_metrics
from .csv_import import MAX_CSV_BYTES, TradeCSVError, parse_trade_csv
from .db import (
    DEMO_TOKEN_HASH,
    create_database_engine,
    demo_trades,
    initialize_database,
    insert_batch,
    journal_id,
    new_journal,
    token_hash,
)
from .models import Source, Trade, TradeInput
from .patterns import detect_patterns

JOURNAL_COOKIE = "trademind_journal"
MAX_MULTIPART_BYTES = MAX_CSV_BYTES + 64 * 1024
TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")


def require_same_origin(request: Request) -> None:
    origin = os.environ.get("RENDER_EXTERNAL_URL") or str(request.base_url)
    if request.headers.get("origin") != origin.rstrip("/"):
        raise HTTPException(403, "Submit journal changes from the TradeMind page.")


def personal_journal(session: Session, request: Request) -> int | None:
    token = request.cookies.get(JOURNAL_COOKIE)
    return journal_id(session, token_hash(token)) if token else None


def visible_journal(session: Session, request: Request) -> tuple[int | None, bool]:
    owner = personal_journal(session, request)
    if owner is None:
        return journal_id(session, DEMO_TOKEN_HASH), True
    return owner, False


def write_to_journal(
    engine: Engine,
    request: Request,
    response: Response,
    live_demo: bool,
    action: Callable[[Session, int], int],
) -> int:
    with Session(engine) as session:
        owner = personal_journal(session, request)
        token = None
        if owner is None:
            owner, token = new_journal(session)
        value = action(session, owner)
        session.commit()
    if token:
        response.set_cookie(
            JOURNAL_COOKIE,
            token,
            httponly=True,
            secure=live_demo or request.url.scheme == "https",
            samesite="lax",
        )
    return value


def create_app(database_path: Path | None = None, *, live_demo: bool | None = None) -> FastAPI:
    path = database_path or Path(os.environ.get("DATABASE_PATH", "trademind.db"))
    engine = create_database_engine(path)
    if live_demo is None:
        live_demo = os.environ.get("LIVE_DEMO", os.environ.get("RENDER", "false")).lower() == "true"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            initialize_database(engine)
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="TradeMind", lifespan=lifespan)

    @app.get("/healthz")
    def health() -> dict:
        return {"status": "ok"}

    def read_trades(request: Request) -> tuple[list[Trade], bool]:
        with Session(engine) as session:
            owner, preview = visible_journal(session, request)
            trades = session.exec(select(Trade).where(Trade.journal_id == owner)).all()
        return list(trades), preview

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, added: int | None = None) -> Response:
        trades, preview = read_trades(request)
        metrics = calculate_metrics(trades)
        flags = detect_patterns(trades)
        symbols = {trade.trade_id: trade.symbol for trade in trades}
        return TEMPLATES.TemplateResponse(
            request=request,
            name="dashboard.html",
            headers={"Cache-Control": "private, no-store"},
            context={
                "metrics": metrics,
                "flags": flags,
                "symbols": symbols,
                "preview": preview,
                "live_demo": live_demo,
                "added": added,
            },
        )

    @app.get("/api/analytics")
    def analytics(request: Request, response: Response) -> dict:
        trades, preview = read_trades(request)
        response.headers["Cache-Control"] = "private, no-store"
        return jsonable_encoder(
            {
                "metrics": calculate_metrics(trades),
                "flags": detect_patterns(trades),
                "preview": preview,
            }
        )

    @app.post("/trades/import")
    async def upload_trades(request: Request) -> Response:
        require_same_origin(request)
        length = request.headers.get("content-length", "")
        if (
            request.headers.get("transfer-encoding")
            or not length.isdecimal()
            or len(length) > 8
            or int(length) > MAX_MULTIPART_BYTES
        ):
            raise HTTPException(413, "Upload a CSV no larger than 5 MiB.")
        if not request.headers.get("content-type", "").lower().startswith("multipart/form-data;"):
            raise HTTPException(415, "Upload the CSV as a multipart file.")
        async with request.form(max_files=1, max_fields=0) as form:
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                raise HTTPException(422, "Select a trade CSV.")
            data = await upload.read(MAX_CSV_BYTES + 1)

        def store_upload() -> Response:
            try:
                trades = parse_trade_csv(data)
            except TradeCSVError as error:
                return TEMPLATES.TemplateResponse(
                    request=request,
                    name="upload_error.html",
                    context={"errors": error.errors},
                    status_code=422,
                )
            response = RedirectResponse("/", status_code=303)
            added = write_to_journal(
                engine,
                request,
                response,
                live_demo,
                lambda session, owner: insert_batch(session, owner, trades, Source.CSV),
            )
            response.headers["location"] = f"/?added={added}"
            return response

        return await run_in_threadpool(store_upload)

    @app.post("/trades/demo")
    def load_demo(request: Request) -> Response:
        require_same_origin(request)
        trades = demo_trades()
        response = RedirectResponse("/", status_code=303)
        added = write_to_journal(
            engine,
            request,
            response,
            live_demo,
            lambda session, owner: insert_batch(session, owner, trades, Source.DEMO),
        )
        response.headers["location"] = f"/?added={added}"
        return response

    @app.post("/api/trades", status_code=201)
    def add_trade(request: Request, response: Response, trade: TradeInput) -> dict:
        require_same_origin(request)

        def insert_trade(session: Session, owner: int) -> int:
            record = Trade(journal_id=owner, **trade.storage_values())
            session.add(record)
            session.flush()
            return record.trade_id

        trade_id = write_to_journal(engine, request, response, live_demo, insert_trade)
        return {"id": trade_id}

    return app


app = create_app()
