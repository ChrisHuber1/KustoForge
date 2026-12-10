"""Tests for engine.py. Run from the repo root with:  python -m pytest"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import (  # noqa: E402
    OPERATORS_BY_TYPE, build_filter_expression, build_query,
    get_operators_for_type, get_time_column, normalize_timespan,
    validate_filter,
)
from schemas import TABLE_CATEGORIES, TABLE_SCHEMAS  # noqa: E402


def F(column, operator, value, dtype="string"):
    return {"column": column, "operator": operator, "value": value, "dtype": dtype}


# ── whole-query shape ────────────────────────────────────────────────

def test_readme_example():
    q = build_query(
        "AADSignInEventsBeta",
        time_range="7d",
        filters=[F("ErrorCode", "!=", "0", "int"),
                 F("ErrorCode", "!in", "700082, 50140", "int")],
        project_cols=["Timestamp", "AccountUpn", "ErrorCode"],
        sort_col="Timestamp",
        limit=100,
    )
    assert q.splitlines() == [
        "AADSignInEventsBeta",
        "| where Timestamp > ago(7d)",
        "| where ErrorCode != 0",
        "| where ErrorCode !in (700082, 50140)",
        "| sort by Timestamp desc",
        "| take 100",
        "| project Timestamp, AccountUpn, ErrorCode",
    ]


def test_sort_column_not_in_project_still_valid():
    """v1.1 emitted project before sort, so sorting by a dropped column failed."""
    q = build_query("DeviceProcessEvents", project_cols=["FileName"],
                    sort_col="Timestamp")
    lines = q.splitlines()
    assert lines.index("| sort by Timestamp desc") < lines.index("| project FileName")


def test_table_only():
    assert build_query("Heartbeat") == "Heartbeat"


# ── time column ──────────────────────────────────────────────────────

@pytest.mark.parametrize("table,expected", [
    ("DeviceProcessEvents", "Timestamp"),
    ("SigninLogs", "TimeGenerated"),
    ("requests", "timestamp"),
    ("Resources", None),
    ("SecurityResources", None),
    ("DeviceTvmSoftwareVulnerabilities", None),
    ("DeviceTvmSoftwareInventory", None),
])
def test_time_column(table, expected):
    assert get_time_column(table) == expected


@pytest.mark.parametrize("table", ["Resources", "DeviceTvmSoftwareInventory"])
def test_snapshot_tables_get_no_time_filter(table):
    """v1.1 added `where Timestamp > ago()` to tables with no Timestamp."""
    q = build_query(table, time_range="1d", limit=100)
    assert q == f"{table}\n| take 100"


@pytest.mark.parametrize("given,expected", [
    ("7d", "7d"), ("12h", "12h"), ("30m", "30m"), ("45s", "45s"),
    ("1w", "7d"), ("2w", "14d"),          # KQL has no week literal
    ("", None), ("7", None), ("d", None), ("7 days", None), ("1y", None),
])
def test_normalize_timespan(given, expected):
    assert normalize_timespan(given) == expected


def test_week_time_range_becomes_days():
    assert "| where Timestamp > ago(14d)" in build_query(
        "DeviceEvents", time_range="2w")


# ── strings ──────────────────────────────────────────────────────────

def test_string_escapes_backslash_and_quote():
    expr = build_filter_expression("FolderPath", "==", r'C:\Temp\"x"', "string")
    assert expr == r'FolderPath == "C:\\Temp\\\"x\""'


def test_regex_is_verbatim_and_not_double_escaped():
    """v1.1 doubled backslashes inside @"...", changing what the regex matched."""
    expr = build_filter_expression(
        "ProcessCommandLine", "matches regex", r'\d{3}\s+"enc"', "string")
    assert expr == r'ProcessCommandLine matches regex @"\d{3}\s+""enc"""'


@pytest.mark.parametrize("op", ["in", "!in", "in~", "!in~", "has_any", "has_all"])
def test_string_list_operators(op):
    expr = build_filter_expression("FileName", op, "a.exe, b.exe,,", "string")
    assert expr == f'FileName {op} ("a.exe", "b.exe")'


@pytest.mark.parametrize("op", ["=~", "!~", "has", "!has", "!startswith", "!endswith"])
def test_simple_string_operators(op):
    assert build_filter_expression("FileName", op, "cmd.exe", "string") == \
        f'FileName {op} "cmd.exe"'


@pytest.mark.parametrize("op", ["isempty", "isnotempty"])
def test_valueless_operators_need_no_value(op):
    assert build_filter_expression("AccountUpn", op, "", "string") == f"{op}(AccountUpn)"
    assert f"| where {op}(AccountUpn)" in build_query(
        "DeviceEvents", filters=[F("AccountUpn", op, "")])


def test_ipv4_range():
    assert build_filter_expression("RemoteIP", "ipv4_is_in_range", "10.0.0.0/8", "string") == \
        'ipv4_is_in_range(RemoteIP, "10.0.0.0/8")'
    assert validate_filter("RemoteIP", "ipv4_is_in_range", "not-an-ip", "string")
    assert validate_filter("RemoteIP", "ipv4_is_in_range", "fe80::/10", "string")


# ── numbers ──────────────────────────────────────────────────────────

def test_int_operators():
    assert build_filter_expression("RemotePort", "==", " 443 ", "int") == "RemotePort == 443"
    assert build_filter_expression("RemotePort", "between", "1..1024", "int") == \
        "RemotePort between (1 .. 1024)"
    assert build_filter_expression("RemotePort", "in", "80, 443", "long") == \
        "RemotePort in (80, 443)"


@pytest.mark.parametrize("op,value", [
    ("==", "abc"), ("==", "443; drop"), ("==", "4.5"),
    ("in", "1, x"), ("in", ", ,"), ("between", "10"), ("between", "a..b"),
])
def test_bad_int_is_rejected_and_left_out(op, value):
    """v1.1 wrote non-numeric text straight into the query."""
    assert validate_filter("RemotePort", op, value, "int")
    q = build_query("DeviceNetworkEvents", filters=[F("RemotePort", op, value, "int")])
    assert q == "DeviceNetworkEvents"


def test_real_accepts_decimals():
    assert build_filter_expression("CounterValue", ">", "92.5", "real") == "CounterValue > 92.5"
    assert validate_filter("CounterValue", ">", "high", "real")


# ── datetime ─────────────────────────────────────────────────────────

def test_datetime_span_uses_ago():
    """v1.1 turned `> 7d` into datetime(7d), which is not valid KQL."""
    assert build_filter_expression("Timestamp", ">", "7d", "datetime") == "Timestamp > ago(7d)"
    assert build_filter_expression("Timestamp", "ago()", "1w", "datetime") == "Timestamp > ago(7d)"


def test_datetime_literal():
    assert build_filter_expression("Timestamp", ">=", "2026-01-15", "datetime") == \
        "Timestamp >= datetime(2026-01-15)"
    assert build_filter_expression("Timestamp", "<", "2026-01-15T08:30:00Z", "datetime") == \
        "Timestamp < datetime(2026-01-15T08:30:00Z)"


def test_datetime_between_mixed():
    assert build_filter_expression("Timestamp", "between", "7d..1d", "datetime") == \
        "Timestamp between (ago(7d) .. ago(1d))"
    assert build_filter_expression(
        "Timestamp", "between", "2026-01-01..2026-01-31", "datetime") == \
        "Timestamp between (datetime(2026-01-01) .. datetime(2026-01-31))"


@pytest.mark.parametrize("op,value", [
    (">", "yesterday"), (">", "2026-01-15) | take 1 //"), ("ago()", "2026-01-15"),
    ("between", "7d"),
])
def test_bad_datetime_is_rejected(op, value):
    assert validate_filter("Timestamp", op, value, "datetime")
    assert build_query("DeviceEvents", filters=[F("Timestamp", op, value, "datetime")]) == \
        "DeviceEvents"


# ── bool / dynamic / incomplete ──────────────────────────────────────

def test_bool():
    assert build_filter_expression("IsInteractive", "==", "True", "bool") == "IsInteractive == true"
    assert validate_filter("IsInteractive", "==", "maybe", "bool")


def test_dynamic():
    assert build_filter_expression("AdditionalFields", "has", "x", "dynamic") == \
        'AdditionalFields has "x"'
    assert build_filter_expression("LoggedOnUsers", "array_length() >", "0", "dynamic") == \
        "array_length(LoggedOnUsers) > 0"
    assert validate_filter("LoggedOnUsers", "array_length() >", "none", "dynamic")


def test_empty_value_is_incomplete_not_an_error():
    assert build_filter_expression("FileName", "==", "  ", "string") is None
    assert validate_filter("FileName", "==", "", "string") is None
    assert build_query("DeviceEvents", filters=[F("FileName", "==", "")]) == "DeviceEvents"


# ── schema sanity ────────────────────────────────────────────────────

def test_every_category_table_has_a_schema():
    for tables in TABLE_CATEGORIES.values():
        for t in tables:
            assert t in TABLE_SCHEMAS


def test_every_column_type_has_operators():
    for table, schema in TABLE_SCHEMAS.items():
        for col, info in schema["columns"].items():
            assert info["type"] in OPERATORS_BY_TYPE, f"{table}.{col}"


def test_v11_saved_operators_still_exist():
    """Queries saved by v1.1 must still load with the same operator."""
    v11 = {
        "string": ["==", "!=", "in", "!in", "contains", "!contains", "has", "!has",
                   "startswith", "endswith", "matches regex"],
        "datetime": ["ago()", ">", "<", ">=", "<=", "between"],
        "int": ["==", "!=", "in", "!in", ">", "<", ">=", "<=", "between"],
        "bool": ["==", "!="],
        "dynamic": ["contains", "has", "!has", "array_length() >"],
    }
    for dtype, ops in v11.items():
        assert set(ops) <= set(get_operators_for_type(dtype))


def test_conditional_access_status_types_differ_by_table():
    """Integer enum in Advanced Hunting, string in Sentinel SigninLogs."""
    assert TABLE_SCHEMAS["AADSignInEventsBeta"]["columns"]["ConditionalAccessStatus"]["type"] == "int"
    assert TABLE_SCHEMAS["SigninLogs"]["columns"]["ConditionalAccessStatus"]["type"] == "string"
