"""Loader: read almost any tabular file into a DataFrame with a clean header.

Everything is read as TEXT on purpose: phone numbers like "094140 55009" or
"+91..." would lose their leading 0 / + if pandas turned them into numbers.
The Column Fixer converts to numbers/dates later, only where it makes sense.
"""
import csv
import json
import re
from pathlib import Path
import pandas as pd

TEXT_FORMATS = {".csv", ".tsv", ".txt"}
EXCEL_FORMATS = {".xlsx", ".xlsm", ".xls"}
SUPPORTED_FORMATS = TEXT_FORMATS | EXCEL_FORMATS | {".json"}

# Different ways people write "no value" -> all become a real missing value (NaN)
MISSING_TOKENS = {"", "-", "--", "na", "n/a", "null", "none", "nil", "nan", "?", "#n/a", "not available"}

NUMBER_LIKE = re.compile(r"^[-+]?[\d,]*\.?\d+%?$")


def _as_text(v):
    """JSON value -> text. 9414055009.0 (a float, because of missing values) -> '9414055009'."""
    if v is None or (isinstance(v, float) and v != v):     # v != v is True only for NaN
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def list_sheets(path: str | Path) -> list[str]:
    """Excel files can hold many sheets; other formats have none."""
    path = Path(path)
    if path.suffix.lower() in EXCEL_FORMATS:
        return pd.ExcelFile(path).sheet_names
    return []


def _read_raw(path: Path, sheet: str | None) -> pd.DataFrame:
    """Read the file WITHOUT trusting any row as the header yet (header=None)."""
    ext = path.suffix.lower()

    if ext in EXCEL_FORMATS:
        return pd.read_excel(path, sheet_name=sheet or 0, header=None, dtype=str)

    if ext == ".json":
        text = path.read_text(encoding="utf-8-sig")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:                       # maybe "JSON lines": one object per line
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        if isinstance(data, dict):                         # {"data": [...]} -> take the first list inside
            lists = [v for v in data.values() if isinstance(v, list)]
            data = lists[0] if lists else [data]
        df = pd.json_normalize(data).astype(object)        # nested {"a": {"b": 1}} -> column "a.b"
        df = df.map(_as_text)
        # put the header in as row 0 so JSON goes through the same steps as CSV/Excel
        header = pd.DataFrame([df.columns.tolist()], columns=df.columns)
        return pd.concat([header, df], ignore_index=True)

    # CSV / TSV / TXT
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):    # utf-8-sig also removes the Excel BOM
        try:
            all_lines = path.read_text(encoding=encoding).splitlines()
            lines = all_lines[:200]                        # enough to guess the delimiter
            break
        except UnicodeDecodeError:
            continue                                       # wrong encoding -> try the next one
    else:
        raise ValueError("Could not decode the file (tried utf-8, cp1252, latin-1)")

    sep = _guess_delimiter(lines)
    # names=range(width): give room for the WIDEST row, so a short junk line at the top
    # ("Report generated on ...") doesn't make pandas think the file has only 1 column
    width = max((len(row) for row in csv.reader(all_lines, delimiter=sep)), default=1)  # widest row anywhere
    return pd.read_csv(path, sep=sep, header=None, names=range(width), dtype=str, encoding=encoding,
                       skip_blank_lines=True, engine="python", on_bad_lines="skip")


def _guess_delimiter(lines: list[str]) -> str:
    """Pick the delimiter that splits MOST lines into the SAME number of fields.
    (pandas' own sniffing looks at the first line only, which is often a junk title line.)"""
    best, best_score = ",", -1
    for sep in [",", ";", "\t", "|"]:
        counts = [len(row) for row in csv.reader(lines, delimiter=sep) if row]
        counts = [c for c in counts if c > 1]
        if not counts:
            continue
        most_common = max(set(counts), key=counts.count)
        score = counts.count(most_common) * most_common    # many lines x many fields
        if score > best_score:
            best, best_score = sep, score
    return best


def _find_header_row(raw: pd.DataFrame, look_at: int = 15) -> int:
    """Exports often start with junk lines ("Report generated on ..."). The header is the
    first row that is (almost) full, all text (not numbers) and has no repeated values."""
    width = int(raw.notna().sum(axis=1).max())
    for i in range(min(look_at, len(raw))):
        values = [str(v).strip() for v in raw.iloc[i].dropna()]
        if len(values) < max(1, 0.6 * width):             # too empty to be a header
            continue
        texty = sum(not NUMBER_LIKE.match(v) for v in values) / len(values)
        if texty >= 0.7 and len(set(values)) >= 0.5 * len(values):   # "Name, Name, City" is still a header
            return i
    return 0


def _clean_header(values: list) -> list[str]:
    """Strip spaces, name empty headers, and make every name unique."""
    names, used = [], set()
    for i, v in enumerate(values):
        base = "" if pd.isna(v) else re.sub(r"\s+", " ", str(v)).strip()
        base = base or f"Column {i + 1}"
        name, n = base, 1
        while name in used:                                # "Name", "Name" -> "Name", "Name (2)"
            n += 1
            name = f"{base} ({n})"
        used.add(name)
        names.append(name)
    return names


def load_table(path: str | Path, sheet: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Returns (DataFrame, info) where info explains what the loader did."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported file type '{ext}'. Use one of: {sorted(SUPPORTED_FORMATS)}")

    raw = _read_raw(path, sheet)
    raw = raw.dropna(how="all").dropna(axis=1, how="all")  # fully empty rows / columns
    if raw.empty:
        raise ValueError("The file has no data")

    header_row = _find_header_row(raw)
    df = raw.iloc[header_row + 1:].copy()
    df.columns = _clean_header(raw.iloc[header_row].tolist())
    df = df.reset_index(drop=True)
    if df.empty:
        raise ValueError("The file has a header but no data rows")

    # Basic tidy-up that is always safe: trim spaces, unify "missing" spellings
    df = df.apply(lambda col: col.str.strip())
    is_missing_word = df.apply(lambda col: col.str.lower().isin(MISSING_TOKENS))
    missing_words = int(is_missing_word.sum().sum())
    df = df.mask(is_missing_word)
    df = df.dropna(how="all").reset_index(drop=True)

    info = {
        "format": ext.lstrip("."),
        "sheet": sheet,
        "header_row": header_row,                          # 0 = first row
        "missing_words": missing_words,
    }
    return df, info
