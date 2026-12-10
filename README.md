# KustoForge

A desktop KQL (Kusto Query Language) query builder for Microsoft security and Azure services. Build syntactically correct KQL queries through a form-based GUI instead of writing them from scratch.

Built for SOC analysts, security engineers, cloud admins, and anyone working with Microsoft's KQL-powered services.

![KustoForge Demo](screenshots/demo.png)

## Features

- **Form-based query building** - Select a table, add filters, pick output columns, and get valid KQL
- **52 tables across 9 service categories** - Full coverage of the Microsoft KQL ecosystem
- **Smart operator selection** - Operators change based on column data type (string, int, datetime, bool, dynamic)
- **Live query preview** - See the KQL update in real-time as you fill out the form, with syntax highlighting
- **Raw KQL mode** - Toggle "Edit / paste raw KQL" to write or paste full free-form queries (`mv-expand`, `summarize`, `join`, `let`) that the form can't express, then save them to the library
- **Query library** - Save, load, and manage named queries in a local JSON file (both form-built and raw)
- **Copy to clipboard** - One click to copy the generated query
- **Dark theme** - Professional dark UI with Microsoft blue accents
- **Keyboard shortcuts** - Ctrl+Shift+C (copy), Ctrl+S (save), Ctrl+N (clear)

## Table Coverage

| Category | Tables | Examples |
|---|---|---|
| **MDE (Defender for Endpoint)** | 9 | DeviceProcessEvents, DeviceNetworkEvents, DeviceFileEvents, AlertInfo |
| **Identity (Entra ID)** | 4 | SigninLogs, AADSignInEventsBeta, IdentityLogonEvents |
| **Email (Defender for Office 365)** | 3 | EmailEvents, EmailAttachmentInfo, EmailUrlInfo |
| **Vulnerability Management** | 2 | DeviceTvmSoftwareVulnerabilities, DeviceTvmSoftwareInventory |
| **Microsoft Sentinel** | 11 | SecurityEvent, Syslog, CommonSecurityLog, SecurityAlert, SecurityIncident |
| **Azure Monitor / Log Analytics** | 9 | Heartbeat, Perf, Event, ContainerLog, KubeEvents, VMConnection |
| **Application Insights** | 8 | requests, exceptions, traces, dependencies, pageViews |
| **Azure Resource Graph** | 5 | Resources, ResourceContainers, SecurityResources, PolicyResources |
| **Defender for Cloud Apps** | 1 | CloudAppEvents |

## Supported KQL Operators

| Data Type | Operators |
|---|---|
| **string** | `==`, `!=`, `=~`, `!~`, `has`, `!has`, `has_any`, `has_all`, `contains`, `!contains`, `startswith`, `!startswith`, `endswith`, `!endswith`, `in`, `!in`, `in~`, `!in~`, `matches regex`, `ipv4_is_in_range`, `isempty`, `isnotempty` |
| **int / long / real** | `==`, `!=`, `in`, `!in`, `>`, `<`, `>=`, `<=`, `between` |
| **datetime** | `ago()`, `>`, `<`, `>=`, `<=`, `between` (values can be a span like `7d` or a date like `2026-01-15`) |
| **bool** | `==`, `!=` |
| **dynamic** | `has`, `!has`, `contains`, `array_length() >`, `isempty`, `isnotempty` |

Tip: prefer `has` over `contains` where you can. `has` matches whole terms using the index and is much faster on large tables.

Values are checked against the column type as you type. A value that would produce invalid KQL (text in a number column, a malformed date) is outlined in red, explained in a tooltip, and left out of the query until fixed.

## Installation

### Prerequisites

- Python 3.10 or higher
- pip (Python package manager)

### Option 1: Windows launcher (Recommended on Windows)

```bat
git clone https://github.com/ChrisHuber1/KustoForge.git
cd KustoForge
run.bat
```

`run.bat` creates a private `.venv` folder inside the repo on first run, installs PySide6 into it, and starts the app. After that, double-click `run.bat` to launch. Nothing is installed system-wide, and the environment stays put until you delete the folder.

### Option 2: Clone and Run (any OS)

```bash
git clone https://github.com/ChrisHuber1/KustoForge.git
cd KustoForge
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Option 3: Direct Download

1. Download the latest release from the [Releases](https://github.com/ChrisHuber1/KustoForge/releases) page
2. Extract the zip
3. Run `pip install -r requirements.txt`
4. Run `python main.py`

## Usage

1. **Select a category and table** from the dropdowns at the top
2. **Set a time range** (enabled by default, uses KQL `ago()` syntax)
3. **Add filters** using the "+ Add Filter" button - pick a column, operator, and value
4. **Check output columns** you want in the results (leave all unchecked for all columns)
5. **Set sort and limit** options
6. **Copy the query** to clipboard and paste into your KQL environment:
   - **Defender Advanced Hunting**: security.microsoft.com > Hunting > Advanced Hunting
   - **Sentinel**: portal.azure.com > Microsoft Sentinel > Logs
   - **Log Analytics**: portal.azure.com > Log Analytics workspace > Logs
   - **Azure Resource Graph**: portal.azure.com > Resource Graph Explorer
   - **Application Insights**: portal.azure.com > Application Insights > Logs

### Saving Queries

1. Build your query using the form
2. Enter a name in the "Name" field under Query Library
3. Click "Save" - the full form state is saved, not just the query text
4. Load any saved query to restore the complete form and continue editing

### Raw KQL Queries

For queries the form can't build (`mv-expand`, `summarize`, `join`, `let`, multi-statement):

1. Tick **Edit / paste raw KQL** above the preview - the preview becomes editable and the form is ignored
2. Paste or write your full query (optionally start from a form-built skeleton, then hand-edit)
3. Save it like any other query - raw entries are stored as text and shown in orange in the library
4. Loading a raw entry drops straight back into the editor; loading a form-built entry restores the form. Note: raw queries are one-way and cannot be reverse-parsed into the form.

### Example: Find Failed Sign-ins

| Field | Value |
|---|---|
| Category | Identity (Entra ID) |
| Table | AADSignInEventsBeta |
| Time Range | 7d |
| Filter | ErrorCode != 0 |
| Filter | ErrorCode !in 700082, 50140 |
| Project | Timestamp, AccountUpn, ErrorCode, Country, City, IPAddress, ConditionalAccessStatus |
| Sort | Timestamp desc |
| Limit | 100 |

Generates:
```kql
AADSignInEventsBeta
| where Timestamp > ago(7d)
| where ErrorCode != 0
| where ErrorCode !in (700082, 50140)
| sort by Timestamp desc
| take 100
| project Timestamp, AccountUpn, ErrorCode, Country, City, IPAddress, ConditionalAccessStatus
```

Notes on the output:

- `sort` and `take` come before `project`, so you can sort by a column you are not displaying.
- KQL has no week unit, so a time range of `2w` is written as `ago(14d)`.
- Snapshot tables with no time column (Azure Resource Graph, `DeviceTvm*`) get no time filter.

## Project Structure

```
KustoForge/
    main.py           # App entry point, dark theme, main window
    schemas.py         # 52 table definitions with columns and types
    engine.py          # KQL query assembly and value validation (pure functions, no Qt)
    ui_builder.py      # All GUI widgets, filter rows, query library
    tests/             # pytest suite for the engine (python -m pytest)
    run.bat            # Windows launcher (creates .venv on first run)
    requirements.txt   # Python dependencies
    requirements-dev.txt # Adds pytest
    pyproject.toml     # Package metadata
    query_library.json # Created at runtime (not tracked in git)
```

## Contributing

Contributions welcome. Common ways to help:

- **Add tables** - Add new table schemas to `schemas.py` following the existing pattern
- **Add operators** - Extend `OPERATORS_BY_TYPE` in `engine.py`
- **Report issues** - Open an issue if a table schema is wrong or missing columns
- **Request features** - Summarize, extend, join support, etc.

Each table in `schemas.py` follows this pattern:

```python
"TableName": {
    "description": "What this table contains",
    "columns": OrderedDict({
        "ColumnName": {"type": "string", "desc": "Column description"},
        # types: string, int, datetime, bool, dynamic
    }),
},
```

## Running the Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

On Windows with the `run.bat` environment:

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

The engine has no Qt dependency, so the tests also run with only `pytest` installed.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Author

**Chris Huber** - Cybersecurity professional and instructor

- GitHub: [@ChrisHuber1](https://github.com/ChrisHuber1)
