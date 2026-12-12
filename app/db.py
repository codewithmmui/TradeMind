import hashlib
import secrets
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import URL, Engine
from sqlmodel import Session, SQLModel, create_engine, select

from .csv_import import batch_digest, parse_trade_csv
from .models import Journal, Source, Trade, TradeInput

DEMO_TOKEN_HASH = "shared-synthetic-demo"
DEMO_CSV = Path(__file__).resolve().parent.parent / "sample_data" / "trades.csv"


def create_database_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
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
    assert journal.id is not None
    return journal.id, token


def insert_batch(session: Session, owner: int, trades: list[TradeInput], source: Source) -> int:
    digest = batch_digest(trades) if source == Source.CSV else "sample-v1"
    statement = insert(Trade.__table__).on_conflict_do_nothing(
        index_elements=["journal_id", "source_key"]
    )
    values = [
        {
            **trade.storage_values(),
            "journal_id": owner,
            "source": source,
            "source_key": f"{digest}:{index}",
        }
        for index, trade in enumerate(trades)
    ]
    result = session.execute(statement, values)
    return result.rowcount


def demo_trades() -> list[TradeInput]:
    return parse_trade_csv(DEMO_CSV.read_bytes())


def initialize_database(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        if session.exec(select(Trade.id).limit(1)).first() is not None:
            return
        statement = insert(Journal).values(token_hash=DEMO_TOKEN_HASH)
        session.execute(statement.on_conflict_do_nothing(index_elements=["token_hash"]))
        owner = journal_id(session, DEMO_TOKEN_HASH)
        assert owner is not None
        insert_batch(session, owner, demo_trades(), Source.DEMO)
        session.commit()
