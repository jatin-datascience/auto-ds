"""Understanding the user's request, as cheaply as possible.

Three ways to get a PLAN (cheapest first):
  1. manual  - the user ticked columns/operations in the UI          -> 0 tokens
  2. rules   - keyword matching understands simple requests          -> 0 tokens
               ("mujhe sirf naam aur phone numbers chahiye")
  3. llm     - Gemini, only for requests rules can't handle safely   -> ~1-2k tokens, then cached
               ("sirf Jaipur ke schools jinki rating 4 se upar ho")

Whatever produced the plan, validate_plan() checks it against the real columns and the
operations registry before anything runs. The LLM can never invent a column or an operation.

PLAN FORMAT
{
  "columns": [{"source": "UsdlK", "rename_to": "Phone"}],           # output columns, in order
  "column_operations": [{"column": "UsdlK", "op": "normalize_phone", "params": {}}],
  "row_filters": [{"column": "MW4etd", "operator": "at_least", "value": "4"}],
  "required_columns": ["UsdlK"],        # drop rows where these are empty (after cleaning)
  "remove_duplicates": true,
  "drop_empty_rows": true,
  "sort_by": {"column": "xxVWCe", "descending": false} | null,
  "explanation": "..."
}
"""
import re
from app.prep.operations import OPERATIONS, FILTER_OPERATORS, clean_params
from app.prep.profiler import SUGGESTED_OPS

# ---------------------------------------------------------------- rules (the "filter" before Gemini)
# concept -> words people use (English + Hinglish) and the column types that match it
CONCEPTS = {
    "phone": {"words": {"phone", "phones", "mobile", "mobiles", "number", "numbers", "contact", "contacts",
                        "cell", "whatsapp", "mob", "phn", "num", "nos", "fone", "nmbr", "numbr"},
              "types": ["phone"], "required": True},
    "email": {"words": {"email", "emails", "mail", "mails", "e-mail", "gmail", "emailid"},
              "types": ["email"], "required": True},
    "name": {"words": {"name", "names", "naam", "title", "business", "company", "companies",
                       "school", "schools", "shop", "shops", "firm", "person", "customer"},
             "types": ["name"], "required": False},
    "website": {"words": {"website", "websites", "site", "sites", "url", "urls", "web", "domain"},
                "types": ["url"], "required": True},
    "maps": {"words": {"map", "maps", "location", "locations", "directions"},
             "types": ["maps_link"], "required": False},
    "address": {"words": {"address", "addresses", "pata", "area", "locality"},
                "types": ["address"], "required": False},
    "date": {"words": {"date", "dates", "tarikh", "dob", "birthday", "joined", "joining"},
             "types": ["date"], "required": False},
    "rating": {"words": {"rating", "ratings", "rated", "stars", "star", "reviews"}, "types": ["rating"], "required": False},
    "amount": {"words": {"amount", "amounts", "price", "prices", "cost", "salary", "fees", "fee",
                         "paisa", "rupees", "payment", "paid", "revenue"},
               "types": ["currency", "number"], "required": False},
    "category": {"words": {"category", "categories", "type", "types", "kind"},
                 "types": ["category"], "required": False},
}

# Words that mean "conditions / logic" -> rules are not safe, ask Gemini
COMPLEX_WORDS = {
    "where", "jinke", "jinka", "jinki", "jiska", "jiski", "jahan", "jaha", "wale", "waale", "vale",
    "greater", "less", "more", "above", "below", "upar", "neeche", "niche", "between", "except",
    "exclude", "excluding", "without", "bina", "contains", "starting", "ending",
    "only those", "filter", "if", "agar", "minimum", "maximum", "min", "max",
    "before", "after", "pehle", "baad", "split", "merge", "combine", "calculate", "sum", "average",
}

# "based on rating", "sort by amount", "rating ke hisaab se", "rating wise", "top rated" -> SORT
SORT_BEFORE = r"(?:based\s+on|according\s+to|sort(?:ed)?\s+by|order(?:ed)?\s+by|rank(?:ed)?\s+by|by)\s+(?:the\s+|their\s+|its\s+)?"
SORT_AFTER = r"\s+(?:ke\s+|k\s+)?(?:hisab|hisaab|hisab\s+se|hisaab\s+se|anusar|wise|order)\b"
ASCENDING = re.compile(r"\b(lowest|ascending|asc|kam\s+se\s+zyada|smallest|oldest|cheapest|low\s+to\s+high)\b")
SORTABLE_TYPES = {"rating", "number", "currency", "percent", "date"}

RENAME = re.compile(r"rename\s+(.+?)\s+(?:to|as|->|=>)\s+([\w ]+)", re.IGNORECASE)


def _tokens(message: str) -> list[str]:
    return re.findall(r"[a-z@\-]+|\d+", message.lower())


def _best_column(profile: list[dict], concept: str, taken: set) -> dict | None:
    """Pick the single best column for a concept: right type, not junk/duplicate, most filled."""
    spec = CONCEPTS[concept]
    candidates = [c for c in profile if not c["useless"] and c["name"] not in taken
                  and (c["type"] in spec["types"]
                       or any(w in c["name"].lower() for w in spec["words"] if len(w) > 3))]
    if not candidates:
        return None
    # header containing the word wins, then the type, then how full the column is
    return max(candidates, key=lambda c: (any(w in c["name"].lower() for w in spec["words"] if len(w) > 3),
                                          c["type"] in spec["types"], c["filled_pct"], c["unique"]))


def plan_from_rules(message: str, profile: list[dict], allow_complex: bool = False) -> tuple[dict | None, str]:
    """Try to understand the request with keywords only. Returns (plan or None, reason)."""
    text = message.lower()
    words = _tokens(message)

    hard = sorted({w for w in COMPLEX_WORDS if (" " in w and w in text) or w in words})
    if (hard or any(w.isdigit() for w in words)) and not allow_complex:
        found = hard or ["a number"]
        return None, f"request has conditions ({', '.join(found)})"

    picked, taken, notes = [], set(), []

    # 1) columns mentioned by their real header ("Name aur Age chahiye")
    for col in profile:
        header = col["name"].lower()
        if not col["useless"] and len(header) > 2 and re.search(rf"\b{re.escape(header)}\b", text):
            picked.append((text.find(header), col, None, [header]))
            taken.add(col["name"])

    # 2) concepts ("numbers" -> the phone column, "naam" -> the name column)
    for concept, spec in CONCEPTS.items():
        hits = [w for w in words if w in spec["words"]]
        if not hits:
            continue
        if any(h in t.lower() for h in hits for t in taken):  # "Name" already matched by header
            continue
        col = _best_column(profile, concept, taken)
        if col:
            picked.append((text.find(hits[0]), col, concept, hits))
            taken.add(col["name"])
            notes.append(f"'{hits[0]}' -> {col['name']} ({col['type']})")

    if not picked:
        return None, "no column could be matched from the words used"

    picked.sort(key=lambda p: p[0])                        # keep the order the user wrote them in
    plan = {
        "columns": [{"source": c["name"], "rename_to": c["suggested_name"]} for _, c, _, _ in picked],
        "column_operations": [],
        "row_filters": [],
        # asked for phones/emails/websites? a row without one is useless -> drop it
        "required_columns": [c["name"] for _, c, concept, _ in picked if concept and CONCEPTS[concept]["required"]],
        "remove_duplicates": True,
        "drop_empty_rows": True,
        "sort_by": None,
        "explanation": "Matched by keywords: " + ("; ".join(notes) or "column names in your message"),
    }
    # sorting: "based on rating" / "rating ke hisaab se" / "top rated" -> best first
    for _, col, concept, hits in picked:
        if col["type"] not in SORTABLE_TYPES:
            continue
        said = "|".join(re.escape(h) for h in hits)
        if (re.search(SORT_BEFORE + rf"(?:{said})\b", text) or re.search(rf"\b(?:{said})" + SORT_AFTER, text)
                or (concept == "rating" and re.search(r"\b(top|best|highest|high)[\s-]+rated\b", text))):
            descending = not ASCENDING.search(text)         # default: highest / newest first
            plan["sort_by"] = {"column": col["name"], "descending": descending}
            order = "highest first" if descending else "lowest first"
            notes.append(f"sorted by {col['suggested_name']} ({order}, empty at the end)")
            plan["explanation"] = "Matched by keywords: " + "; ".join(notes)
            break
    for m in RENAME.finditer(message):                     # "rename UsdlK to Mobile"
        for c in plan["columns"]:
            if c["source"].lower() == m.group(1).strip().lower() or c["rename_to"].lower() == m.group(1).strip().lower():
                c["rename_to"] = m.group(2).strip().title()
    return plan, "; ".join(notes) or "column names matched"


def plan_from_selections(sel: dict) -> dict:
    """Manual mode: the UI already says exactly what to do."""
    return {
        "columns": [{"source": c["name"], "rename_to": c.get("rename_to") or c["name"]} for c in sel["columns"]],
        "column_operations": [{"column": c["name"], "op": o["op"], "params": o.get("params", {})}
                              for c in sel["columns"] for o in c.get("operations", [])],
        "row_filters": sel.get("row_filters", []),
        "required_columns": [],
        "remove_duplicates": sel.get("remove_duplicates", True),
        "drop_empty_rows": sel.get("drop_empty_rows", True),
        "sort_by": ({"column": sel["sort_by"], "descending": sel.get("sort_descending", False)}
                    if sel.get("sort_by") else None),
        "explanation": "Your manual selection",
    }


# ---------------------------------------------------------------- Gemini prompt (small on purpose)
SYSTEM_PROMPT = """You turn a data-cleaning request into a JSON plan.
Use ONLY the column names and operation names listed. Never invent new ones.
Pick the columns the user wants (by meaning, not just by name), give each a short clear
English rename_to, add operations only when useful, and add row_filters for conditions.
Reply with JSON only, exactly this shape:
{"columns":[{"source":"<column>","rename_to":"<new name>"}],
 "column_operations":[{"column":"<column>","op":"<operation>","params":{}}],
 "row_filters":[{"column":"<column>","operator":"<operator>","value":"<text or number>"}],
 "required_columns":["<column that must not be empty>"],
 "remove_duplicates":true,"drop_empty_rows":true,
 "sort_by":null or {"column":"<column>","descending":false},
 "explanation":"<max 15 words>"}
Be brief: no text outside the JSON."""


def build_llm_prompt(message: str, profile: list[dict]) -> str:
    """Only column names, types and 2 short samples go to Gemini - never the data itself.
    So a 10-row file and a 1-million-row file cost the same tokens."""
    cols = [f"- {c['name']} | {c['type']} | e.g. {', '.join(s[:30] for s in c['samples'][:2])}"
            for c in profile if not c["useless"]][:60]
    # operations as one short line per group: names explain themselves (normalize_phone, to_number...)
    groups = {}
    for n, o in OPERATIONS.items():
        groups.setdefault(o["group"], []).append(f"{n}({','.join(o['params'])})" if o["params"] else n)
    ops = [f"- {g}: {', '.join(names)}" for g, names in groups.items()]
    return (f"Request: {message.strip()[:500]}\n\n"
            f"Columns (name | detected type | samples):\n" + "\n".join(cols) +
            "\n\nOperations:\n" + "\n".join(ops) +
            "\n\nRow filter operators: " + ", ".join(FILTER_OPERATORS))


# ---------------------------------------------------------------- the safety net
MAX_REGEX = 200                                            # long patterns can freeze the server (ReDoS)


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _regex_ok(pattern) -> bool:
    if not isinstance(pattern, str) or len(pattern) > MAX_REGEX:
        return False
    try:
        re.compile(pattern)
        return True
    except re.error:
        return False


def _unique_name(name: str, used: set) -> str:
    candidate, n = name, 1
    while candidate.lower() in used:                       # "X", "X", "X 2" -> "X", "X 2", "X 3"
        n += 1
        candidate = f"{name} {n}"
    used.add(candidate.lower())
    return candidate


def validate_plan(plan: dict, profile: list[dict], auto_clean: bool) -> tuple[dict, list[str]]:
    """Remove anything that doesn't exist, fix types, add the usual cleaning. Returns (plan, warnings).
    The plan may come from Gemini, so EVERY field is checked: type, existence, safety."""
    plan = plan if isinstance(plan, dict) else {}
    by_name = {c["name"]: c for c in profile}
    warnings = []

    def known(col, what):
        if isinstance(col, str) and col in by_name:
            return True
        warnings.append(f"ignored {what}: column '{col}' does not exist")
        return False

    columns, seen, used_names = [], set(), set()
    for c in _list(plan.get("columns")):
        src = c.get("source") if isinstance(c, dict) else c
        if not known(src, "output column") or src in seen:
            continue
        seen.add(src)
        wanted = c.get("rename_to") if isinstance(c, dict) else None
        name = wanted if isinstance(wanted, str) and wanted.strip() else by_name[src]["suggested_name"]
        name = re.sub(r"\s+", " ", name).strip()[:60]
        columns.append({"source": src, "rename_to": _unique_name(name, used_names)})
    if not columns:                                        # nothing usable -> keep every useful column
        warnings.append("no valid output columns -> keeping all useful columns")
        for c in profile:
            if not c["useless"]:
                seen.add(c["name"])
                columns.append({"source": c["name"], "rename_to": _unique_name(c["suggested_name"], used_names)})

    ops = []
    if auto_clean:                                         # usual cleaning for each output column's type
        for c in columns:
            for name in SUGGESTED_OPS.get(by_name[c["source"]]["type"], []):
                ops.append({"column": c["source"], "op": name, "params": clean_params(name, {})})
    for o in _list(plan.get("column_operations")):
        if not isinstance(o, dict) or not known(o.get("column"), "operation"):
            continue
        if not isinstance(o.get("op"), str) or o["op"] not in OPERATIONS:
            warnings.append(f"ignored unknown operation '{o.get('op')}'")
            continue
        params = clean_params(o["op"], o.get("params"))
        if (o["op"] == "regex_extract" or (o["op"] == "replace_text" and params.get("use_regex"))) \
                and not _regex_ok(params.get("pattern") or params.get("find")):
            warnings.append(f"ignored {o['op']} on '{o['column']}': invalid or too long regex")
            continue
        step = {"column": o["column"], "op": o["op"], "params": params}
        if step not in ops:
            ops.append(step)

    filters = []
    for f in _list(plan.get("row_filters")):
        if not isinstance(f, dict) or not known(f.get("column"), "filter"):
            continue
        if f.get("operator") not in FILTER_OPERATORS:
            warnings.append(f"ignored unknown filter operator '{f.get('operator')}'")
            continue
        value = "" if f.get("value") is None else str(f.get("value"))
        if f["operator"] == "matches_regex" and not _regex_ok(value):
            warnings.append(f"ignored regex filter on '{f['column']}': invalid or too long regex")
            continue
        filters.append({"column": f["column"], "operator": f["operator"], "value": value})

    required = [c for c in _list(plan.get("required_columns")) if isinstance(c, str) and c in seen]
    sort_by = plan.get("sort_by")
    if not (isinstance(sort_by, dict) and isinstance(sort_by.get("column"), str) and sort_by["column"] in by_name):
        sort_by = None

    clean = {
        "columns": columns,
        "column_operations": ops,
        "row_filters": filters,
        "required_columns": required,
        "remove_duplicates": bool(plan.get("remove_duplicates", True)),
        "drop_empty_rows": bool(plan.get("drop_empty_rows", True)),
        "sort_by": sort_by and {"column": sort_by["column"], "descending": bool(sort_by.get("descending"))},
        "explanation": str(plan.get("explanation") or "")[:300],
    }
    return clean, warnings
