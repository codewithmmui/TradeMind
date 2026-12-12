from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self, TypedDict
from unicodedata import category, normalize
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator, model_validator
from pydantic import Field as InputField
from sqlalchemy import Column, DateTime, UniqueConstraint
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel

IST = ZoneInfo("Asia/Kolkata")


class UTCDateTime(TypeDecorator[datetime]):
    """Store UTC wall-clock values in SQLite and restore the UTC timezone on read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


class Side(StrEnum):
    LONG = "long"
    SHORT = "short"


class Source(StrEnum):
    MANUAL = "manual"
    CSV = "csv"
    DEMO = "demo"


class Journal(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    token_hash: str = Field(unique=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=UTCDateTime)


class Trade(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("journal_id", "source_key"),)

    id: int | None = Field(default=None, primary_key=True)
    journal_id: int = Field(foreign_key="journal.id", index=True)
    symbol: str
    side: Side
    quantity: int
    opened_at: datetime = Field(sa_column=Column(UTCDateTime, nullable=False))
    closed_at: datetime = Field(sa_column=Column(UTCDateTime, nullable=False))
    entry_price_paise: int
    exit_price_paise: int
    fees_paise: int = 0
    target_price_paise: int | None = None
    setup: str | None = None
    source: Source = Source.MANUAL
    source_key: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=UTCDateTime)

    @property
    def trade_id(self) -> int:
        if self.id is None:
            raise ValueError("Persist trades or assign stable trade IDs before analysis")
        return self.id

    @property
    def entry_notional_paise(self) -> int:
        return self.entry_price_paise * self.quantity

    @property
    def directional_move_paise(self) -> int:
        direction = 1 if self.side == Side.LONG else -1
        return direction * (self.exit_price_paise - self.entry_price_paise)

    @property
    def pnl_paise(self) -> int:
        return self.directional_move_paise * self.quantity - self.fees_paise

    @property
    def holding_seconds(self) -> float:
        return (self.closed_at - self.opened_at).total_seconds()


Price = Annotated[Decimal, InputField(gt=0, le=1_000_000, decimal_places=2)]


class TradeValues(TypedDict):
    symbol: str
    side: Side
    quantity: int
    opened_at: datetime
    closed_at: datetime
    entry_price_paise: int
    exit_price_paise: int
    fees_paise: int
    target_price_paise: int | None
    setup: str | None


class TradeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    symbol: Annotated[str, InputField(pattern=r"^[A-Z0-9][A-Z0-9&._-]{0,31}$")]
    side: Side = Side.LONG
    quantity: Annotated[int, InputField(gt=0, le=1_000_000)]
    opened_at: datetime
    closed_at: datetime
    entry_price: Price
    exit_price: Price
    fees: Annotated[Decimal, InputField(ge=0, le=1_000_000, decimal_places=2)] = Decimal(0)
    setup: Annotated[str, InputField(min_length=1, max_length=100)] | None = None
    target_price: Price | None = None

    @field_validator("symbol", "side", mode="before")
    @classmethod
    def normalize_case(cls, value: object, info: ValidationInfo) -> object:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if info.field_name == "side":
            return cleaned.lower()
        if not cleaned.isascii():
            raise ValueError("Use an ASCII NSE ticker symbol")
        return cleaned.upper()

    @field_validator("setup")
    @classmethod
    def validate_setup_label(cls, value: str | None) -> str | None:
        if value:
            prefix = normalize("NFKC", value).lstrip()[:1]
            if prefix in {"=", "+", "-", "@"} or any(category(char) == "Cc" for char in value):
                raise ValueError(
                    "Use a plain-text setup label without a formula prefix or control characters"
                )
        return value

    @field_validator("opened_at", "closed_at", mode="before")
    @classmethod
    def parse_timestamp(cls, value: object) -> datetime:
        if isinstance(value, str) and len(value.strip()) > 10:
            return datetime.fromisoformat(value.strip())
        if isinstance(value, datetime):
            return value
        raise ValueError("Use an ISO 8601 date and time")

    @field_validator("opened_at", "closed_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=IST)
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_order_and_target(self) -> Self:
        if self.closed_at <= self.opened_at:
            raise ValueError("Close time must be after open time")
        if self.target_price is None:
            return self
        if self.side == Side.LONG and self.target_price <= self.entry_price:
            raise ValueError("A long target must be above the entry price")
        if self.side == Side.SHORT and self.target_price >= self.entry_price:
            raise ValueError("A short target must be below the entry price")
        return self

    def storage_values(self) -> TradeValues:
        return {
            "symbol": self.symbol,
            "side": self.side,
            "quantity": self.quantity,
            "opened_at": self.opened_at,
            "closed_at": self.closed_at,
            "entry_price_paise": int(self.entry_price * 100),
            "exit_price_paise": int(self.exit_price * 100),
            "fees_paise": int(self.fees * 100),
            "target_price_paise": (
                None if self.target_price is None else int(self.target_price * 100)
            ),
            "setup": self.setup,
        }
