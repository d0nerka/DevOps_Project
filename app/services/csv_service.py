import csv
import io
from collections.abc import Iterable
from typing import Any


def generate_csv_stream(headers: list[str], rows: Iterable[list[Any]]) -> io.StringIO:
    """Generate in-memory CSV text with UTF-8 BOM for spreadsheet compatibility."""
    buffer = io.StringIO()
    # Write UTF-8 BOM
    buffer.write("\ufeff")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    buffer.seek(0)
    return buffer
