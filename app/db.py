import hashlib
import secrets
from pathlib import Path
from sqlite3 import Connection
from typing import cast

from sqlalchemy import Table, event, inspect
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import ConnectionPoolEntry
from sqlmodel import Session, SQLModel, create_engine, select

from .csv_import import batch_digest, parse_trade_csv
from .models import Journal, Source, Trade, TradeInput

DEMO_JOURNAL_KEY = "shared-synthetic-demo"
DEMO_CSV = Path(__file__).resolve().parent.parent / "sample_data" / "trades.csv"


def create_database_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: Connection, _: ConnectionPoolEntry) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def journal_id(session: Session, key: str) -> int | None:
    return session.exec(select(Journal.id).where(Journal.token_hash == key)).first()


def new_journal(session: Session) -> tuple[int, str]:
    token = secrets.token_urlsafe(32)
    journal = Journal(token_hash=token_hash(token))
    session.add(journal)
    session.flush()
    if journal.id is None:
        raise RuntimeError("Could not create a journal.")
    return journal.id, token


def insert_batch(session: Session, owner: int, trades: list[TradeInput], source: Source) -> int:
    digest = batch_digest(trades) if source == Source.CSV else "sample-v1"
    table = cast(Table, inspect(Trade).local_table)
    statement = insert(table).on_conflict_do_nothing(index_elements=["journal_id", "source_key"])
    values = [
        {
            **trade.storage_values(),
            "journal_id": owner,
            "source": source,
            "source_key": f"{digest}:{index}",
        }
        for index, trade in enumerate(trades)
    ]
    result = session.connection().execute(statement, values)
    return result.rowcount


def demo_trades() -> list[TradeInput]:
    return parse_trade_csv(DEMO_CSV.read_bytes())


def initialize_database(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        if session.exec(select(Trade.id).limit(1)).first() is not None:
            return
        statement = insert(Journal).values(token_hash=DEMO_JOURNAL_KEY)
        session.execute(statement.on_conflict_do_nothing(index_elements=["token_hash"]))
        owner = journal_id(session, DEMO_JOURNAL_KEY)
        if owner is None:
            raise RuntimeError("Could not create the synthetic journal.")
        insert_batch(session, owner, demo_trades(), Source.DEMO)
        session.commit()
