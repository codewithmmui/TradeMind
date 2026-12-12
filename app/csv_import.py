import csv
import hashlib
import io
import json

from pydantic import ValidationError

from .models import TradeInput

MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 10_000
REQUIRED_HEADERS = {"symbol", "quantity", "opened_at", "closed_at", "entry_price", "exit_price"}
OPTIONAL_HEADERS = {"side", "fees", "setup", "target_price"}


class TradeCSVError(ValueError):
    def __init__(self, *errors: str):
        self.errors = errors
        super().__init__("; ".join(errors))


def parse_trade_csv(data: bytes) -> list[TradeInput]:
    if len(data) > MAX_CSV_BYTES:
        raise TradeCSVError("CSV exceeds the 5 MiB limit.")
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise TradeCSVError("CSV must be UTF-8.") from error

    if "\x00" in decoded:
        raise TradeCSVError("CSV contains null bytes.")

    reader = csv.DictReader(io.StringIO(decoded, newline=""), strict=True)
    trades: list[TradeInput] = []
    errors: list[str] = []
    try:
        headers = [field.strip() for field in reader.fieldnames or []]
        if len(set(headers)) != len(headers):
            raise TradeCSVError("CSV contains duplicate column names.")
        missing = REQUIRED_HEADERS - set(headers)
        unknown = set(headers) - REQUIRED_HEADERS - OPTIONAL_HEADERS
        if missing or unknown:
            problems = []
            if missing:
                problems.append("Missing columns: " + ", ".join(sorted(missing)))
            if unknown:
                problems.append("Unrecognized columns: " + ", ".join(sorted(unknown)))
            raise TradeCSVError(*problems)
        reader.fieldnames = headers
        for index, row in enumerate(reader, start=1):
            if index > MAX_CSV_ROWS:
                raise TradeCSVError(f"CSV exceeds the {MAX_CSV_ROWS:,}-row limit.")
            if None in row or any(value is None for value in row.values()):
                errors.append(f"Row {reader.line_num}: wrong number of columns.")
            else:
                values = {
                    key: value.strip()
                    for key, value in row.items()
                    if key in REQUIRED_HEADERS or value.strip()
                }
                try:
                    trades.append(TradeInput.model_validate(values))
                except ValidationError as error:
                    for detail in error.errors(include_input=False):
                        field = ".".join(map(str, detail["loc"])) or "trade"
                        errors.append(f"Row {reader.line_num}, {field}: {detail['msg']}")
            if len(errors) >= 20:
                break
    except csv.Error as error:
        raise TradeCSVError(f"Row {reader.line_num}: malformed CSV.") from error

    if errors:
        raise TradeCSVError(*errors[:20])
    if not trades:
        raise TradeCSVError("CSV contains no trade rows.")
    return trades


def batch_digest(trades: list[TradeInput]) -> str:
    digest = hashlib.sha256()
    for trade in trades:
        record = trade.storage_values()
        digest.update(json.dumps(record, sort_keys=True, default=str).encode())
        digest.update(b"\n")
    return digest.hexdigest()
