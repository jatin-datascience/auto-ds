"""Profiler: look at the VALUES of each column and guess what it really is.

Scraped files have column names like "xxVWCe" or "UsdlK", so names can't be trusted.
Values can: "0141 237 6797" is a phone, "abc@x.com" is an email, and so on.
Pure Python + regex, no LLM -> 0 tokens.
"""
import re
import pandas as pd

# Icons from web scrapes (private-use Unicode), the "unknown char" symbol, invisible spaces
JUNK_CHARS = re.compile("[-�​-‏﻿]")
EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
EMAIL_INSIDE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
URL = re.compile(r"^(https?://|www\.)\S+$", re.IGNORECASE)
PHONE_SHAPE = re.compile(r"^[+(]?[\d\s().\-/]+$")
DATE_SHAPE = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b",
                        re.IGNORECASE)
CURRENCY = re.compile(r"₹|\$|€|£|\brs\.?|\binr\b|\busd\b", re.IGNORECASE)
NUMBER_IN_TEXT = re.compile(r"^[^\d-]{0,6}[-+]?\d[\d,]*(\.\d+)?\s*(%|k|m|lakh|lac|cr|crore)?\)?[^\d]{0,8}$",
                            re.IGNORECASE)
# Words that appear in Indian/English addresses + Google "plus codes" like "WR65+CP3"
ADDRESS_HINT = re.compile(
    r"\b(road|rd|marg|nagar|colony|street|st|lane|path|vihar|sector|block|phase|near|behind|opp|"
    r"bagh|puri|pura|chowk|bazar|market|district|dist|village|tehsil|enclave|apartment|floor|"
    r"rajasthan|india|pin|pincode)\b|^[A-Z0-9]{4}\+[A-Z0-9]{2,3}\b",
    re.IGNORECASE)
BOOLEAN_WORDS = {"yes", "no", "y", "n", "true", "false", "0", "1", "haan", "nahi", "active", "inactive"}

# A readable default name for every type (used when the original header is gibberish)
TYPE_NAMES = {
    "phone": "Phone", "email": "Email", "url": "Website", "maps_link": "Maps Link",
    "date": "Date", "number": "Number", "currency": "Amount", "percent": "Percent",
    "rating": "Rating", "boolean": "Flag", "category": "Category", "address": "Address",
    "name": "Name", "text": "Text", "junk": "Junk", "empty": "Empty", "constant": "Constant",
}

# The cleaning each type usually needs. Used for auto-clean and to pre-tick the UI.
SUGGESTED_OPS = {
    "phone": ["normalize_phone"],
    "email": ["clean_email"],
    "url": ["clean_url"],
    "maps_link": ["clean_url"],
    "date": ["parse_date"],
    "number": ["to_number"],
    "currency": ["to_number"],
    "percent": ["to_number"],
    "rating": ["to_number"],
    "boolean": ["to_boolean"],
    "name": ["remove_junk_chars", "collapse_spaces"],
    "address": ["remove_junk_chars", "collapse_spaces"],
    "category": ["remove_junk_chars", "collapse_spaces"],
    "text": ["remove_junk_chars", "collapse_spaces"],
}

USELESS_TYPES = {"junk", "empty", "constant"}


def _share(values: pd.Series, test) -> float:
    """Fraction of values for which test(value) is True."""
    return float(values.map(lambda v: bool(test(v))).mean()) if len(values) else 0.0


def _digits(v: str) -> str:
    return re.sub(r"\D", "", v)


def detect_type(series: pd.Series) -> str:
    values = series.dropna().astype(str).str.strip()
    values = values[values != ""]
    if values.empty:
        return "empty"
    # values that are ONLY icons / symbols ("�", "\ue934") carry no information
    is_junk = values.map(lambda v: not re.sub(r"\W", "", JUNK_CHARS.sub("", v)))
    if is_junk.mean() >= 0.8:
        return "junk"
    values = values[~is_junk]                              # decide the type from the REAL values
    sample = values.head(500)                              # 500 values are enough to decide
    if values.nunique() == 1 and len(values) > 1:
        return "constant"
    if _share(sample, EMAIL_INSIDE.search) >= 0.6:       # " RAHUL@Gmail.com ", "mailto:a@b.in"
        return "email"
    if _share(sample, URL.match) >= 0.8:
        return "maps_link" if _share(sample, lambda v: "google.com/maps" in v) >= 0.5 else "url"
    # dates BEFORE phones: "09/02/2023" also has 8 digits
    if _share(sample, DATE_SHAPE.search) >= 0.8:
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed", dayfirst=True)
        if parsed.notna().mean() >= 0.8:
            return "date"
    if _share(sample, lambda v: PHONE_SHAPE.match(v) and 8 <= len(_digits(v)) <= 13
              and "." not in v.strip(".")) >= 0.7:
        return "phone"
    lowered = set(sample.str.lower().unique())             # yes/no/Y/N/haan (but not plain 0/1 numbers)
    if lowered <= BOOLEAN_WORDS and len(lowered) <= 6 and any(not v.isdigit() for v in lowered):
        return "boolean"
    if _share(sample, NUMBER_IN_TEXT.match) >= 0.9:
        if _share(sample, CURRENCY.search) >= 0.5:
            return "currency"
        if _share(sample, lambda v: v.endswith("%")) >= 0.5:
            return "percent"
        numbers = pd.to_numeric(sample.str.replace(r"[^\d.\-]", "", regex=True), errors="coerce")
        if numbers.between(0, 5).all() and sample.str.contains(r"\.").any():
            return "rating"                                # 4.3, 4.8, 5.0 ...
        return "number"

    unique_ratio = values.nunique() / len(values)
    if unique_ratio < 0.1 or (values.nunique() <= 30 and unique_ratio < 0.5 and len(values) >= 10):
        return "category"                                  # few repeating values: "CBSE School"
    if _share(sample, lambda v: (re.search(r"\d", v) and "," in v) or ADDRESS_HINT.search(v)) >= 0.4:
        return "address"                                   # "C-31, Bhagwan Das Rd", "WR65+CP3"
    letters = _share(sample, lambda v: sum(c.isalpha() or c.isspace() for c in v) / len(v) >= 0.7)
    words = sample.str.split().str.len().mean()
    if letters >= 0.8 and words <= 8 and unique_ratio >= 0.5:
        return "name"                                      # "St. Xavier's School"
    return "text"


def header_is_meaningful(name: str) -> bool:
    """'Phone', 'Cust Name', 'PassengerId' -> True.   'xxVWCe', 'UsdlK', 'W4Efsd 3' -> False."""
    if re.search(r"\d", re.sub(r"\(\d+\)$|\s\d+$", "", name)):   # digits inside the word = machine name
        return False
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)    # camelCase -> camel Case
    tokens = [t for t in re.split(r"[\s_\-.]+", spaced) if t]
    if not tokens:
        return False
    for t in tokens:
        if not (re.fullmatch(r"[A-Z]?[a-z]+|[A-Z]{2,5}", t)):     # Word, word, or acronym (ID, URL)
            return False
        if len(t) > 3 and not re.search(r"[aeiouyAEIOUY]", t):   # "hfpxzc": no vowels
            return False
    return True


def tidy_header(name: str) -> str:
    """'cust_name ' -> 'Cust Name' ; 'PassengerId' stays readable."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    words = [w for w in re.split(r"[\s_\-.]+", spaced) if w]
    return " ".join(w if w.isupper() else w.capitalize() for w in words)


def profile_table(df: pd.DataFrame) -> list[dict]:
    """One small dict per column. Small on purpose: this (not the data) is what Gemini sees."""
    profile, used_names, fingerprints = [], {}, {}
    for name in df.columns:
        col = df[name]
        ctype = detect_type(col)

        # duplicate column? (scrapes often repeat the same field twice)
        key = tuple(col.fillna("").head(200))
        duplicate_of = fingerprints.get(key)
        fingerprints.setdefault(key, name)

        suggested = tidy_header(name) if header_is_meaningful(name) else TYPE_NAMES[ctype]
        used_names[suggested] = used_names.get(suggested, 0) + 1
        if used_names[suggested] > 1:                      # "Name", "Name 2", ...
            suggested = f"{suggested} {used_names[suggested]}"

        non_null = col.dropna()
        profile.append({
            "name": name,
            "type": ctype,
            "suggested_name": suggested,
            "filled_pct": round(100 * len(non_null) / max(len(col), 1), 1),
            "unique": int(non_null.nunique()),
            "samples": [JUNK_CHARS.sub("?", str(v))[:60] for v in non_null.drop_duplicates().head(3)],
            "suggested_ops": SUGGESTED_OPS.get(ctype, []),
            "duplicate_of": duplicate_of,
            "useless": ctype in USELESS_TYPES or duplicate_of is not None,
        })
    return profile
