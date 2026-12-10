"""KQL query assembly. Pure functions, no Qt."""

import ipaddress
import re

from schemas import TABLE_SCHEMAS

NUMERIC_TYPES = ("int", "long", "real")

_STRING_OPS = [
    "==", "!=", "=~", "!~",
    "has", "!has", "has_any", "has_all",
    "contains", "!contains",
    "startswith", "!startswith", "endswith", "!endswith",
    "in", "!in", "in~", "!in~",
    "matches regex", "ipv4_is_in_range",
    "isempty", "isnotempty",
]
_NUMERIC_OPS = ["==", "!=", "in", "!in", ">", "<", ">=", "<=", "between"]

OPERATORS_BY_TYPE = {
    "string":   _STRING_OPS,
    "datetime": ["ago()", ">", "<", ">=", "<=", "between"],
    "int":      _NUMERIC_OPS,
    "long":     _NUMERIC_OPS,
    "real":     _NUMERIC_OPS,
    "bool":     ["==", "!="],
    "dynamic":  ["has", "!has", "contains", "array_length() >",
                 "isempty", "isnotempty"],
}

# Operators that take no value at all.
VALUELESS_OPERATORS = ("isempty", "isnotempty")
# Operators that take a comma-separated list.
LIST_OPERATORS = ("in", "!in", "in~", "!in~", "has_any", "has_all")

TIME_COLUMN_CANDIDATES = ("Timestamp", "TimeGenerated", "timestamp")

# The UI offers weeks, but KQL has no week timespan literal (ago(1w) is an
# error), so weeks are converted to days when the query is written.
_TIMESPAN_PATTERN = re.compile(r"^(\d+)(ms|[smhdw])$")
_DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}"
    r"([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?"
    r"(Z|[+-]\d{2}:\d{2})?$"
)
_INT_PATTERN = re.compile(r"^-?\d+$")
_REAL_PATTERN = re.compile(r"^-?\d+(\.\d+)?$")


class FilterError(ValueError):
    """A filter value that cannot be turned into valid KQL."""


def get_operators_for_type(dtype):
    return OPERATORS_BY_TYPE.get(dtype, OPERATORS_BY_TYPE["string"])


def get_time_column(table):
    """Return the table's time column, or None when it has none.

    Snapshot tables (Azure Resource Graph, the DeviceTvm* inventory tables)
    have no time column, so no time filter can be applied to them.
    """
    cols = TABLE_SCHEMAS.get(table, {}).get("columns", {})
    for candidate in TIME_COLUMN_CANDIDATES:
        if candidate in cols:
            return candidate
    return None


def normalize_timespan(value):
    """Return a valid KQL timespan literal ("7d", "90m"), or None."""
    m = _TIMESPAN_PATTERN.match(value.strip())
    if not m:
        return None
    amount, unit = int(m.group(1)), m.group(2)
    if unit == "w":
        amount, unit = amount * 7, "d"
    return f"{amount}{unit}"


def _escape_kql_string(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _quote(value):
    return f'"{_escape_kql_string(value)}"'


def _quote_verbatim(value):
    # In a verbatim string backslashes are literal; only the quote is doubled.
    return '@"' + value.replace('"', '""') + '"'


def _split_list(value):
    items = [p.strip() for p in value.split(",")]
    items = [p for p in items if p]
    if not items:
        raise FilterError("Enter one or more values separated by commas")
    return items


def _format_number(dtype, value):
    v = value.strip()
    pattern = _REAL_PATTERN if dtype == "real" else _INT_PATTERN
    if not pattern.match(v):
        kind = "a number" if dtype == "real" else "a whole number"
        raise FilterError(f'"{v}" is not {kind}')
    return v


def _format_datetime(value):
    v = value.strip()
    span = normalize_timespan(v)
    if span:
        return f"ago({span})"
    if _DATETIME_PATTERN.match(v):
        return f"datetime({v})"
    raise FilterError(
        f'"{v}" is not a time. Use a span like 7d or 12h, '
        "or a date like 2026-01-15 or 2026-01-15T08:30"
    )


def _split_range(value):
    parts = [p.strip() for p in value.split("..")]
    if len(parts) != 2 or not all(parts):
        raise FilterError("Enter a range as low..high")
    return parts


def build_filter_expression(col, operator, value, dtype):
    """Return the expression that follows `| where` for one filter.

    Returns None when the filter is incomplete (no value yet).
    Raises FilterError when the value is not valid for the column type.
    """
    if operator in VALUELESS_OPERATORS:
        return f"{operator}({col})"

    if not value or not value.strip():
        return None

    if dtype == "bool":
        v = value.strip().lower()
        if v not in ("true", "false"):
            raise FilterError("Use true or false")
        return f"{col} {operator} {v}"

    if dtype in NUMERIC_TYPES:
        if operator in ("in", "!in"):
            items = [_format_number(dtype, p) for p in _split_list(value)]
            return f"{col} {operator} ({', '.join(items)})"
        if operator == "between":
            low, high = (_format_number(dtype, p) for p in _split_range(value))
            return f"{col} between ({low} .. {high})"
        return f"{col} {operator} {_format_number(dtype, value)}"

    if dtype == "datetime":
        if operator == "ago()":
            span = normalize_timespan(value)
            if not span:
                raise FilterError("Use a span like 30m, 12h, 7d or 2w")
            return f"{col} > ago({span})"
        if operator == "between":
            low, high = (_format_datetime(p) for p in _split_range(value))
            return f"{col} between ({low} .. {high})"
        return f"{col} {operator} {_format_datetime(value)}"

    if dtype == "dynamic":
        if operator == "array_length() >":
            return f"array_length({col}) > {_format_number('int', value)}"
        if operator in LIST_OPERATORS:
            items = [_quote(p) for p in _split_list(value)]
            return f"{col} {operator} ({', '.join(items)})"
        return f"{col} {operator} {_quote(value)}"

    # string, and any unknown type
    if operator in LIST_OPERATORS:
        items = [_quote(p) for p in _split_list(value)]
        return f"{col} {operator} ({', '.join(items)})"
    if operator == "matches regex":
        return f"{col} matches regex {_quote_verbatim(value)}"
    if operator == "ipv4_is_in_range":
        v = value.strip()
        try:
            net = ipaddress.ip_network(v, strict=False)
        except ValueError:
            net = None
        if net is None or net.version != 4:
            raise FilterError(
                f'"{v}" is not an IPv4 range. Use CIDR like 10.0.0.0/8'
            )
        return f'ipv4_is_in_range({col}, "{v}")'
    return f"{col} {operator} {_quote(value)}"


def validate_filter(col, operator, value, dtype):
    """Return an error message for a bad filter value, or None if it is fine."""
    try:
        build_filter_expression(col, operator, value, dtype)
    except FilterError as e:
        return str(e)
    return None


def build_query(table, filters=None, time_range=None, project_cols=None,
                sort_col=None, sort_dir="desc", limit=None):
    lines = [table]

    if time_range:
        span = normalize_timespan(time_range)
        ts_col = get_time_column(table)
        if span and ts_col:
            lines.append(f"| where {ts_col} > ago({span})")

    for f in filters or []:
        col = f.get("column", "")
        op = f.get("operator", "")
        if not col or not op:
            continue
        try:
            expr = build_filter_expression(
                col, op, f.get("value", ""), f.get("dtype", "string"))
        except FilterError:
            continue  # invalid filters are left out; the UI flags them
        if expr:
            lines.append(f"| where {expr}")

    # Sort and take come before project so that sorting by a column that is
    # not in the projected output still works.
    if sort_col:
        lines.append(f"| sort by {sort_col} {sort_dir}")

    if limit and limit > 0:
        lines.append(f"| take {limit}")

    if project_cols:
        lines.append(f"| project {', '.join(project_cols)}")

    return "\n".join(lines)
