import logging
import os
from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ValidationError
from sqlalchemy.engine import Engine
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint

from .analytics import calculate_metrics
from .coach import WeeklyReport, week_start_for, weekly_activity
from .csv_import import MAX_CSV_BYTES, TradeCSVError, parse_trade_csv
from .db import (
    DEMO_JOURNAL_KEY,
    create_database_engine,
    demo_trades,
    initialize_database,
    insert_batch,
    journal_id,
    new_journal,
    token_hash,
)
from .models import IST, Source, Trade, TradeInput
from .openai_coach import DEFAULT_MODEL, generate_report
from .patterns import Pattern, detect_patterns
from .security import set_security_headers, validate_write

JOURNAL_COOKIE = "trademind_journal"
CSV_MEDIA_TYPES = {"text/csv", "application/csv", "text/x-csv", "application/vnd.ms-excel"}
GENERIC_FILE_MEDIA_TYPES = {"", "application/octet-stream", "text/plain"}
DEVELOPER_DOC_PATHS = {"/docs", "/redoc", "/docs/oauth2-redirect"}
LOGGER = logging.getLogger(__name__)
APP_PATH = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=APP_PATH / "templates")
FLAG_PAGE_SIZE = 30


class CoachRequest(BaseModel):
    week: date | None = None


def format_inr(paise: int | float | None) -> str:
    if paise is None:
        return "—"
    sign = "−" if paise < 0 else ""
    return f"{sign}₹{abs(paise) / 100:,.2f}"


def format_ist(value: datetime) -> str:
    return value.astimezone(IST).strftime("%d %b %Y, %H:%M")


TEMPLATES.env.filters.update(inr=format_inr, ist=format_ist)


def personal_journal(session: Session, request: Request) -> int | None:
    token = request.cookies.get(JOURNAL_COOKIE)
    return journal_id(session, token_hash(token)) if token else None


def visible_journal(session: Session, request: Request) -> tuple[int | None, bool]:
    owner = personal_journal(session, request)
    if owner is None:
        return journal_id(session, DEMO_JOURNAL_KEY), True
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

    app = FastAPI(
        title="TradeMind",
        lifespan=lifespan,
        docs_url=None if live_demo else "/docs",
        redoc_url=None if live_demo else "/redoc",
    )
    app.mount("/static", StaticFiles(directory=APP_PATH / "static"), name="static")

    def render(request: Request, name: str, status_code: int = 200, **context: object) -> Response:
        return TEMPLATES.TemplateResponse(
            request=request,
            name=name,
            status_code=status_code,
            headers={"Cache-Control": "private, no-store"},
            context={"live_demo": live_demo, **context},
        )

    def error_response(request: Request, status: int, title: str, detail: str) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse(
                {"detail": detail},
                status_code=status,
                headers={"Cache-Control": "private, no-store"},
            )
        return render(request, "error.html", status_code=status, title=title, detail=detail)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> Response:
        return error_response(
            request, 422, "Check your input", "Check the submitted fields and try again."
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> Response:
        detail = (
            error.detail
            if isinstance(error, HTTPException)
            else "This request could not be completed."
        )
        response = error_response(request, error.status_code, "Request unavailable", detail)
        response.headers.update(error.headers or {})
        return response

    @app.middleware("http")
    async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            rejected = validate_write(request)
            if rejected is None:
                response = await call_next(request)
            else:
                status, detail = rejected
                response = error_response(request, status, "Request unavailable", detail)
        except Exception as error:
            LOGGER.error("TradeMind request failed (%s)", type(error).__name__)
            response = error_response(
                request, 500, "Something went wrong", "Please try again in a moment."
            )
        set_security_headers(
            response,
            https=request.url.scheme == "https",
            enforce_csp=bool(live_demo) or request.url.path not in DEVELOPER_DOC_PATHS,
        )
        return response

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
        counts = Counter(flag.pattern for flag in detect_patterns(trades))
        pattern_counts = {pattern.label: counts[pattern] for pattern in Pattern}
        chart_data = {
            "equity": [point.equity_paise for point in metrics.equity_curve],
            "close_dates": [
                point.closed_at.isoformat() if point.closed_at is not None else None
                for point in metrics.equity_curve
            ],
            "weekday": metrics.pnl_by_weekday,
            "symbol": metrics.pnl_by_symbol,
            "patterns": pattern_counts,
        }
        return render(
            request,
            "dashboard.html",
            metrics=metrics,
            pattern_counts=pattern_counts,
            chart_data=chart_data,
            preview=preview,
            added=added,
        )

    @app.get("/flags", response_class=HTMLResponse)
    def flagged_trades(
        request: Request,
        pattern: str = "",
        page: Annotated[int, Query(ge=1)] = 1,
    ) -> Response:
        try:
            selected = Pattern(pattern) if pattern else None
        except ValueError as error:
            raise HTTPException(422, "Choose a known pattern.") from error
        trades, preview = read_trades(request)
        flags = [
            flag
            for flag in reversed(detect_patterns(trades))
            if selected is None or flag.pattern == selected
        ]
        last_page = max(1, (len(flags) + FLAG_PAGE_SIZE - 1) // FLAG_PAGE_SIZE)
        page = min(page, last_page)
        offset = (page - 1) * FLAG_PAGE_SIZE
        return render(
            request,
            "flags.html",
            flags=flags[offset : offset + FLAG_PAGE_SIZE],
            symbols={trade.trade_id: trade.symbol for trade in trades},
            patterns=Pattern,
            selected=selected,
            total=len(flags),
            page=page,
            last_page=last_page,
            preview=preview,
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

    @app.get("/trades/import", response_class=HTMLResponse)
    def upload_page(request: Request) -> Response:
        return render(request, "upload.html")

    @app.post("/trades/import")
    async def upload_trades(request: Request) -> Response:
        if not request.headers.get("content-type", "").lower().startswith("multipart/form-data;"):
            raise HTTPException(415, "Upload the CSV as a multipart file.")
        async with request.form(max_files=1, max_fields=0) as form:
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                raise HTTPException(422, "Select a trade CSV.")
            media_type = (upload.content_type or "").partition(";")[0].strip().lower()
            has_csv_name = (upload.filename or "").lower().endswith(".csv")
            if media_type not in CSV_MEDIA_TYPES and not (
                media_type in GENERIC_FILE_MEDIA_TYPES and has_csv_name
            ):
                raise HTTPException(415, "Choose a CSV file.")
            data = await upload.read(MAX_CSV_BYTES + 1)
            if len(data) > MAX_CSV_BYTES:
                raise HTTPException(413, "Upload a CSV no larger than 5 MiB.")

        def store_upload() -> Response:
            try:
                trades = parse_trade_csv(data)
            except TradeCSVError as error:
                return render(request, "upload.html", status_code=422, errors=error.errors)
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

    def store_trade(request: Request, response: Response, trade: TradeInput) -> int:
        def insert_trade(session: Session, owner: int) -> int:
            record = Trade(journal_id=owner, **trade.storage_values())
            session.add(record)
            session.flush()
            return record.trade_id

        return write_to_journal(engine, request, response, live_demo, insert_trade)

    @app.get("/trades/new", response_class=HTMLResponse)
    def add_trade_page(request: Request) -> Response:
        return render(request, "trade_form.html", values={})

    @app.post("/trades/new", response_class=HTMLResponse)
    async def create_trade_from_form(request: Request) -> Response:
        async with request.form(max_fields=10, max_files=0) as form:
            values = {field: value for field, value in form.items() if isinstance(value, str)}
        try:
            trade = TradeInput.model_validate(
                {field: value for field, value in values.items() if value.strip()}
            )
        except ValidationError as error:
            errors = []
            for detail in error.errors(include_input=False, include_url=False):
                field = " ".join(str(name).replace("_", " ") for name in detail["loc"]) or "trade"
                errors.append(f"{field.capitalize()} · {detail['msg']}")
            return render(request, "trade_form.html", status_code=422, values=values, errors=errors)
        response = RedirectResponse("/?added=1", status_code=303)
        await run_in_threadpool(store_trade, request, response, trade)
        return response

    @app.post("/api/trades", status_code=201)
    def add_trade(request: Request, response: Response, trade: TradeInput) -> dict:
        return {"id": store_trade(request, response, trade)}

    @app.get("/coach", response_class=HTMLResponse)
    def coach_page(request: Request, week: date | None = None) -> Response:
        trades, preview = read_trades(request)
        return render(
            request,
            "coach.html",
            week=week_start_for(trades, week),
            preview=preview,
            configured=bool(os.environ.get("OPENAI_API_KEY")),
        )

    async def report_for(request: Request, week: date | None) -> tuple[WeeklyReport, bool]:
        trades, preview = await run_in_threadpool(read_trades, request)
        activity = await run_in_threadpool(weekly_activity, trades, week)
        report = await generate_report(
            activity,
            api_key=os.environ.get("OPENAI_API_KEY"),
            model=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL,
        )
        return report, preview

    @app.post("/coach", response_class=HTMLResponse)
    async def build_coach_page(
        request: Request, week: Annotated[date | None, Form()] = None
    ) -> Response:
        report, preview = await report_for(request, week)
        return render(
            request,
            "coach.html",
            week=report.week_start,
            report=report,
            preview=preview,
            configured=bool(os.environ.get("OPENAI_API_KEY")),
        )

    @app.post("/api/coach")
    async def coach_api(
        request: Request, response: Response, selection: CoachRequest
    ) -> WeeklyReport:
        report, _ = await report_for(request, selection.week)
        response.headers["Cache-Control"] = "private, no-store"
        return report

    return app


app = create_app()
