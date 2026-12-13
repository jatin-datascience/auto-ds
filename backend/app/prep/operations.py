"""Operations library: every data correction is a small, pure pandas function.

Each column operation takes a Series and returns a new Series. They are listed in
OPERATIONS (a "registry") with a label, group and parameters, so:
  - the UI can show them in a dropdown,
  - Gemini can only CHOOSE from them (it never writes code),
  - the Column Fixer can run them by name.
"""
import math
import re
from urllib.parse import urlparse
import pandas as pd

from app.prep.profiler import JUNK_CHARS, EMAIL

NA = pd.NA


def _text(s: pd.Series) -> pd.Series:
    """Work on text; missing values stay missing."""
    return s.astype("string")


def _each(s: pd.Series, fn) -> pd.Series:
    """Apply fn to every non-missing value (fn may return NA for 'invalid')."""
    return _text(s).map(lambda v: NA if pd.isna(v) else fn(v)).astype("string")


# ================================================================ text
def trim_whitespace(s):
    return _text(s).str.strip()


def collapse_spaces(s):
    #   /   are "non-breaking" spaces that come from web pages
    return _text(s).str.replace(r"[\s  ]+", " ", regex=True).str.strip()


def remove_junk_chars(s):
    out = _text(s).str.replace(JUNK_CHARS, "", regex=True).str.strip()
    return out.mask(out == "")                             # nothing left -> missing


def to_lower(s):
    return _text(s).str.lower()


def to_upper(s):
    return _text(s).str.upper()


def to_title(s):
    return _text(s).str.title()


def remove_special_chars(s):
    # keep letters (any language), digits, spaces and . , - & ' /
    return _text(s).str.replace(r"[^\w\s.,&'/-]", "", regex=True).str.replace("_", " ").str.strip()


def remove_digits(s):
    return _text(s).str.replace(r"\d", "", regex=True).str.strip()


def keep_digits(s):
    out = _text(s).str.replace(r"\D", "", regex=True)
    return out.mask(out == "")


def replace_text(s, find="", replace="", use_regex=False):
    if not find:
        return _text(s)
    return _text(s).str.replace(find, replace, regex=bool(use_regex))


def regex_extract(s, pattern=""):
    """Keep only the first part of each value that matches `pattern`."""
    if not pattern:
        return _text(s)
    compiled = re.compile(pattern)
    return _each(s, lambda v: (m.group(0) if (m := compiled.search(v)) else NA))


def split_take_part(s, delimiter="_", part=0):
    """'Air HR Solutions Gurgaon_Consultant' + '_' + part 0 -> 'Air HR Solutions Gurgaon'."""
    def take(v):
        pieces = v.split(delimiter) if delimiter else [v]
        return pieces[part].strip() if -len(pieces) <= part < len(pieces) else NA
    return _each(s, take)


def truncate(s, length=50):
    return _text(s).str.slice(0, int(length))


def add_prefix(s, text=""):
    return text + _text(s)


def add_suffix(s, text=""):
    return _text(s) + text


def strip_chars(s, chars=""):
    return _text(s).str.strip(chars or None)


# ================================================================ contact
def normalize_phone(s, country_code="91", national_digits=10, output="e164"):
    """'0141 237 6797', '094140 55009', '917055505595' -> '+911412376797', '+919414055009', ...
    Numbers that can't be valid become empty (and are counted as 'emptied')."""
    cc, n = str(country_code).lstrip("+"), int(national_digits)

    def fix(v):
        raw = v.strip()
        digits = re.sub(r"\D", "", raw)
        international = raw.startswith("+") or raw.startswith("00")
        if raw.startswith("00"):
            digits = digits[2:]
        if digits.startswith(cc) and len(digits) == len(cc) + n:
            national = digits[len(cc):]                    # 91 7055505595
        elif not international and len(digits.lstrip("0")) == n:
            national = digits.lstrip("0")                  # 0141 237 6797 (leading 0 = trunk code)
        elif international and 8 <= len(digits) <= 15:
            return "+" + digits                            # a foreign number: keep as is
        else:
            return NA                                      # too short / too long: invalid
        if output == "national":
            return national
        if output == "digits":
            return cc + national
        return f"+{cc}{national}"
    return _each(s, fix)


def clean_email(s):
    def fix(v):
        e = v.strip().lower().replace("mailto:", "").replace(" ", "")
        return e if EMAIL.match(e) else NA
    return _each(s, fix)


def extract_email(s):
    finder = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
    return _each(s, lambda v: (m.group(0).lower() if (m := finder.search(v)) else NA))


def clean_url(s):
    def fix(v):
        u = v.strip()
        if u.lower().startswith("www."):
            u = "https://" + u
        if not re.match(r"^https?://", u, re.IGNORECASE):
            u = "https://" + u if re.match(r"^[\w-]+(\.[\w-]+)+(/|$)", u) else ""
        return u or NA
    return _each(s, fix)


def extract_domain(s):
    def fix(v):
        u = v if "://" in v else "https://" + v
        host = urlparse(u).netloc.lower()
        return host.removeprefix("www.") or NA
    return _each(s, fix)


# ================================================================ numbers
_MULTIPLIERS = {"k": 1e3, "m": 1e6, "lakh": 1e5, "lac": 1e5, "cr": 1e7, "crore": 1e7}


def _number(v: str):
    """'₹1,200' -> 1200.0 ; '(39)' -> 39.0 ; '4.3 stars' -> 4.3 ; '2.5 lakh' -> 250000.0"""
    t = v.lower().replace(",", "")
    t = re.sub(r"₹|\brs\.?|\binr\b|\busd\b|\$|€|£", " ", t)   # "Rs.1200" -> " 1200" (not ".1200"!)
    m = re.search(r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)", t)
    if not m:
        return None
    number = float(m.group(0))
    unit = re.search(r"\d\s*(k|m|lakh|lac|crore|cr)\b", t)
    number = number * _MULTIPLIERS[unit.group(1)] if unit else number
    return number if math.isfinite(number) else None       # 400-digit junk -> inf -> treat as invalid


def to_number(s):
    if pd.api.types.is_numeric_dtype(s):
        return s.astype("Float64")
    return _text(s).map(lambda v: NA if pd.isna(v) else _number(v)).astype("Float64")


def round_number(s, decimals=2):
    return to_number(s).round(int(decimals))


def to_integer(s):
    return to_number(s).round(0).astype("Int64")


def clip_range(s, minimum=None, maximum=None):
    return to_number(s).clip(lower=minimum, upper=maximum)


def fill_missing(s, strategy="value", value=""):
    """strategy: value | mean | median | mode | previous | next"""
    if strategy in ("mean", "median"):
        nums = to_number(s)
        return nums.fillna(getattr(nums, strategy)())
    if strategy == "mode":
        mode = s.mode()
        return s.fillna(mode.iloc[0]) if not mode.empty else s
    if strategy == "previous":
        return s.ffill()
    if strategy == "next":
        return s.bfill()
    return _text(s).fillna(str(value))


# ================================================================ dates
def _to_dates(s, day_first=True):
    """ISO dates ('2024-03-12', Excel's '2024-03-12 00:00:00') are read as ISO FIRST.
    Only the rest ('12/03/2024') use day_first - otherwise 2024-03-12 would become 3 December."""
    text = _text(s)
    iso = pd.to_datetime(text, errors="coerce", format="ISO8601")
    rest = pd.to_datetime(text.where(iso.isna()), errors="coerce", format="mixed", dayfirst=bool(day_first))
    return iso.fillna(rest)


def parse_date(s, day_first=True, output_format="%Y-%m-%d"):
    """'12/03/2024', '2024-03-12', '12 Mar 2024' -> '2024-03-12'. Unreadable -> empty."""
    return _to_dates(s, day_first).dt.strftime(output_format).astype("string")


def extract_year(s):
    return _to_dates(s).dt.year.astype("Int64")


def extract_month(s):
    return _to_dates(s).dt.month_name().astype("string")


# ================================================================ categories
_TRUE = {"yes", "y", "true", "1", "haan", "ha", "active", "on"}
_FALSE = {"no", "n", "false", "0", "nahi", "na", "inactive", "off"}


def to_boolean(s):
    def fix(v):
        t = v.strip().lower()
        return "Yes" if t in _TRUE else "No" if t in _FALSE else NA
    return _each(s, fix)


def map_values(s, mapping=""):
    """mapping 'M=Male, F=Female' (or a dict) -> replaces exact values (case-insensitive)."""
    if isinstance(mapping, str):
        pairs = [p.split("=", 1) for p in mapping.split(",") if "=" in p]
        mapping = {k.strip().lower(): v.strip() for k, v in pairs}
    else:
        mapping = {str(k).lower(): str(v) for k, v in mapping.items()}
    return _each(s, lambda v: mapping.get(v.strip().lower(), v))


# ================================================================ registry
def P(kind, default=None, choices=None, help=""):
    """Describe one parameter: kind is str | int | float | bool | choice."""
    return {"type": kind, "default": default, "choices": choices, "help": help}


def op(fn, label, group, description, params=None):
    return {"fn": fn, "label": label, "group": group, "description": description, "params": params or {}}


OPERATIONS = {
    # text
    "trim_whitespace": op(trim_whitespace, "Trim spaces", "Text", "Remove spaces at start/end"),
    "collapse_spaces": op(collapse_spaces, "Fix spaces", "Text", "Turn repeated/odd spaces into one space"),
    "remove_junk_chars": op(remove_junk_chars, "Remove icons/junk", "Text", "Delete icons, '�' and invisible characters"),
    "to_lower": op(to_lower, "lowercase", "Text", "Make text lowercase"),
    "to_upper": op(to_upper, "UPPERCASE", "Text", "Make text uppercase"),
    "to_title": op(to_title, "Title Case", "Text", "Capitalise Each Word"),
    "remove_special_chars": op(remove_special_chars, "Remove special chars", "Text", "Keep letters, digits and basic punctuation"),
    "remove_digits": op(remove_digits, "Remove digits", "Text", "Delete all numbers from the text"),
    "keep_digits": op(keep_digits, "Keep only digits", "Text", "Delete everything except numbers"),
    "replace_text": op(replace_text, "Find & replace", "Text", "Replace some text with other text",
                       {"find": P("str", ""), "replace": P("str", ""), "use_regex": P("bool", False)}),
    "regex_extract": op(regex_extract, "Extract pattern", "Text", "Keep the part matching a regex",
                        {"pattern": P("str", "", help="e.g. \\d{6} for a PIN code")}),
    "split_take_part": op(split_take_part, "Split & keep part", "Text", "Split by a character and keep one piece",
                          {"delimiter": P("str", "_"), "part": P("int", 0, help="0 = first, -1 = last")}),
    "truncate": op(truncate, "Shorten", "Text", "Cut text to a maximum length", {"length": P("int", 50)}),
    "add_prefix": op(add_prefix, "Add prefix", "Text", "Add text at the start", {"text": P("str", "")}),
    "add_suffix": op(add_suffix, "Add suffix", "Text", "Add text at the end", {"text": P("str", "")}),
    "strip_chars": op(strip_chars, "Strip characters", "Text", "Remove given characters from both ends",
                      {"chars": P("str", "")}),
    # contact
    "normalize_phone": op(normalize_phone, "Normalize phone", "Contact",
                          "One phone format (+91XXXXXXXXXX); invalid numbers become empty",
                          {"country_code": P("str", "91"), "national_digits": P("int", 10),
                           "output": P("choice", "e164", ["e164", "national", "digits"])}),
    "clean_email": op(clean_email, "Clean email", "Contact", "Lowercase, remove spaces; invalid emails become empty"),
    "extract_email": op(extract_email, "Extract email", "Contact", "Find an email address inside text"),
    "clean_url": op(clean_url, "Clean URL", "Contact", "Add https://, trim; invalid links become empty"),
    "extract_domain": op(extract_domain, "Extract domain", "Contact", "https://www.abc.com/x -> abc.com"),
    # numbers
    "to_number": op(to_number, "Convert to number", "Number", "'₹1,200', '(39)', '2.5 lakh' -> plain numbers"),
    "round_number": op(round_number, "Round", "Number", "Round to N decimals", {"decimals": P("int", 2)}),
    "to_integer": op(to_integer, "To whole number", "Number", "Round to an integer"),
    "clip_range": op(clip_range, "Limit range", "Number", "Cap values below min / above max",
                     {"minimum": P("float", None), "maximum": P("float", None)}),
    "fill_missing": op(fill_missing, "Fill missing", "Number", "Fill empty cells",
                       {"strategy": P("choice", "value", ["value", "mean", "median", "mode", "previous", "next"]),
                        "value": P("str", "")}),
    # dates
    "parse_date": op(parse_date, "Standardize date", "Date", "Any date format -> one format",
                     {"day_first": P("bool", True, help="12/03 = 12 March"),
                      "output_format": P("str", "%Y-%m-%d")}),
    "extract_year": op(extract_year, "Year only", "Date", "2024-03-12 -> 2024"),
    "extract_month": op(extract_month, "Month name", "Date", "2024-03-12 -> March"),
    # categories
    "to_boolean": op(to_boolean, "Yes / No", "Category", "yes/y/true/1/haan -> Yes, no/n/false/0/nahi -> No"),
    "map_values": op(map_values, "Map values", "Category", "Replace values, e.g. M=Male, F=Female",
                     {"mapping": P("str", "", help="M=Male, F=Female")}),
}

# Row filters: keep only the rows that match
FILTER_OPERATORS = {
    "equals": "is exactly", "not_equals": "is not", "contains": "contains", "not_contains": "does not contain",
    "starts_with": "starts with", "ends_with": "ends with", "greater_than": ">", "less_than": "<",
    "at_least": ">=", "at_most": "<=", "is_empty": "is empty", "not_empty": "is not empty",
    "in_list": "is one of (comma separated)", "matches_regex": "matches regex",
}


def clean_params(name: str, params: dict | None) -> dict:
    """Keep only known parameters and convert them to the right type (guards against bad LLM/UI input)."""
    spec = OPERATIONS[name]["params"]
    params = params if isinstance(params, dict) else {}    # LLM might send a list or a string
    out = {}
    for key, rule in spec.items():
        value = params.get(key, rule["default"])
        if value is None or value == "":
            if rule["type"] in ("int", "float", "bool", "choice"):
                value = rule["default"]
            out[key] = value
            continue
        try:
            if rule["type"] == "int":
                value = int(float(value))
            elif rule["type"] == "float":
                value = float(value)
                if not math.isfinite(value):
                    value = rule["default"]
            elif rule["type"] == "bool":
                value = value if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes")
            elif rule["type"] == "choice":
                value = value if value in rule["choices"] else rule["default"]
            elif key == "mapping" and isinstance(value, dict):
                pass                                       # a dict from the LLM is fine
            else:
                value = str(value)
        except (TypeError, ValueError):
            value = rule["default"]
        out[key] = value
    return out


def apply_operation(series: pd.Series, name: str, params: dict | None = None) -> tuple[pd.Series, dict]:
    """Run one operation and measure what it did (for the change log)."""
    params = clean_params(name, params)
    new = OPERATIONS[name]["fn"](series, **params)

    before = series.astype("string")
    after = new.astype("string")
    differs = (before.fillna("<NA>") != after.fillna("<NA>"))
    emptied = series.notna() & new.isna()                  # had a value, now empty = invalid
    examples = [[str(b), "" if pd.isna(a) else str(a)]
                for b, a in zip(series[differs & series.notna()].head(3), new[differs & series.notna()].head(3))]
    stats = {"op": name, "params": params, "changed": int(differs.sum()),
             "emptied": int(emptied.sum()), "examples": examples}
    return new, stats


def apply_row_filter(df: pd.DataFrame, column: str, operator: str, value: str = "") -> pd.DataFrame:
    """Return only the rows where `column operator value` is true (text compare is case-insensitive)."""
    col = df[column]
    text = col.astype("string").str.lower()
    v = str(value).strip().lower()
    if operator in ("greater_than", "less_than", "at_least", "at_most"):
        nums, target = to_number(col), _number(v)
        if target is None:
            raise ValueError(f"Filter on '{column}' needs a number, got '{value}'")
        mask = {"greater_than": nums > target, "less_than": nums < target,
                "at_least": nums >= target, "at_most": nums <= target}[operator]
    elif operator == "equals":
        mask = text == v
    elif operator == "not_equals":
        mask = (text != v).fillna(True)                    # an empty cell is "not equal" too
    elif operator == "contains":
        mask = text.str.contains(v, regex=False)
    elif operator == "not_contains":
        mask = (~text.str.contains(v, regex=False)).fillna(True)
    elif operator == "starts_with":
        mask = text.str.startswith(v)
    elif operator == "ends_with":
        mask = text.str.endswith(v)
    elif operator == "is_empty":
        mask = col.isna()
    elif operator == "not_empty":
        mask = col.notna()
    elif operator == "in_list":
        mask = text.isin([x.strip() for x in v.split(",")])
    elif operator == "matches_regex":
        mask = col.astype("string").str.contains(str(value), regex=True, case=False)
    else:
        raise ValueError(f"Unknown filter operator '{operator}'")
    return df[mask.fillna(False).astype(bool)]


def catalogue() -> dict:
    """Everything the UI needs for its dropdowns (no functions, JSON-safe)."""
    return {
        "operations": [
            {"name": n, "label": o["label"], "group": o["group"], "description": o["description"],
             "params": o["params"]}
            for n, o in OPERATIONS.items()
        ],
        "filter_operators": [{"name": k, "label": v} for k, v in FILTER_OPERATORS.items()],
    }
