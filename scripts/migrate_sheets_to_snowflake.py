"""
One-time migration script: Google Sheets -> Snowflake.

Reads all 5 tabs (Users, Vehicles, Fuel_Expenses, Service_Expenses, Misc_Expenses)
including soft-deleted rows, cleans legacy formula prefixes and empty strings,
and idempotently upserts (MERGE) them into Snowflake.

Prerequisites:
    - Run sql/snowflake_ddl.sql in Snowsight first.
    - .streamlit/secrets.toml must temporarily contain BOTH [gcp_service_account]
      and [snowflake] sections while running this migration.
    - Temporarily install gspread/google-auth if already removed:
        pip install gspread google-auth

Usage:
    python scripts/migrate_sheets_to_snowflake.py
    python scripts/migrate_sheets_to_snowflake.py --dry-run
    python scripts/migrate_sheets_to_snowflake.py --csv-dir ./exported_csvs
"""

import argparse
import sys
from pathlib import Path
import pandas as pd

# Allow importing from project root
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # Python < 3.11 fallback

import snowflake.connector

from utils.constants import (
    TAB_COLUMNS,
    TABLE_PK,
    TAB_USERS, TAB_VEHICLES, TAB_FUEL, TAB_SERVICE, TAB_MISC,
    DATE_COLUMNS, TIMESTAMP_COLUMNS, BOOL_COLUMNS, INT_COLUMNS, FLOAT_COLUMNS,
)
from utils.db import build_snowflake_connect_kwargs, coerce_value_for_db
from utils.helpers import strip_formula_prefix

LEGACY_SHEET_ID = "1wR0BmHktXMGs1q9_39k7gg86BCdfuPbxuLMSwC6H85A"
MIGRATION_ORDER = [TAB_USERS, TAB_VEHICLES, TAB_FUEL, TAB_SERVICE, TAB_MISC]
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def load_secrets() -> dict:
    secrets_path = ROOT_DIR / ".streamlit" / "secrets.toml"
    if not secrets_path.exists():
        raise FileNotFoundError(f"Secrets file not found at {secrets_path}")
    with open(secrets_path, "rb") as f:
        return tomllib.load(f)


def connect_gsheets(gcp_cfg: dict):
    import gspread
    from google.oauth2.service_account import Credentials

    creds_dict = dict(gcp_cfg)
    if "private_key" in creds_dict and "\\n" in creds_dict["private_key"]:
        creds_dict["private_key"] = creds_dict["private_key"].replace("\\n", "\n")
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    client = gspread.authorize(creds)
    return client.open_by_key(LEGACY_SHEET_ID)


def load_from_gsheets(gcp_cfg: dict) -> dict[str, list[dict]]:
    print("Connecting to Google Sheets...")
    spreadsheet = connect_gsheets(gcp_cfg)
    existing_tabs = {ws.title for ws in spreadsheet.worksheets()}
    raw_by_tab: dict[str, list[dict]] = {}
    for tab_name in MIGRATION_ORDER:
        if tab_name not in existing_tabs:
            print(f"  [SKIP] Tab '{tab_name}' not found in spreadsheet.")
            raw_by_tab[tab_name] = []
        else:
            raw_by_tab[tab_name] = spreadsheet.worksheet(tab_name).get_all_records()
    return raw_by_tab


def load_from_csv_dir(csv_dir: Path) -> dict[str, list[dict]]:
    if not csv_dir.is_dir():
        raise FileNotFoundError(f"CSV directory not found: {csv_dir}")
    print(f"Reading exported CSVs from {csv_dir} ...")
    raw_by_tab: dict[str, list[dict]] = {}
    for tab_name in MIGRATION_ORDER:
        matches = [
            p for p in csv_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".csv" and tab_name.lower() in p.stem.lower()
        ]
        if not matches:
            print(f"  [SKIP] No CSV matching '{tab_name}' found in {csv_dir}.")
            raw_by_tab[tab_name] = []
            continue
        df = pd.read_csv(matches[0], dtype=str, keep_default_na=False)
        raw_by_tab[tab_name] = df.to_dict(orient="records")
    return raw_by_tab


def clean_row(tab_name: str, raw_row: dict) -> dict:
    """Clean a single Google Sheet row and coerce values for Snowflake."""
    cols = TAB_COLUMNS[tab_name]
    typed_cols = DATE_COLUMNS | TIMESTAMP_COLUMNS | BOOL_COLUMNS | INT_COLUMNS | FLOAT_COLUMNS
    cleaned = {}
    for col in cols:
        val = raw_row.get(col, "")
        if col not in typed_cols:
            val = strip_formula_prefix(val)
        cleaned[col] = coerce_value_for_db(col, val)
    return cleaned


def _sql_cast_expr(col: str) -> str:
    """Return a typed SQL parameter placeholder so NULL values never lose column type in MERGE."""
    if col in DATE_COLUMNS:
        return f"CAST(%s AS DATE) AS {col.upper()}"
    if col in TIMESTAMP_COLUMNS:
        return f"CAST(%s AS TIMESTAMP_NTZ) AS {col.upper()}"
    if col in BOOL_COLUMNS:
        return f"CAST(%s AS BOOLEAN) AS {col.upper()}"
    if col in INT_COLUMNS:
        return f"CAST(%s AS NUMBER(4, 0)) AS {col.upper()}"
    if col in FLOAT_COLUMNS:
        return f"CAST(%s AS FLOAT) AS {col.upper()}"
    return f"CAST(%s AS VARCHAR) AS {col.upper()}"


def upsert_rows(cur, tab_name: str, rows: list[dict]):
    """Idempotent MERGE upsert into Snowflake so the migration can be safely re-run."""
    if not rows:
        return
    cols = TAB_COLUMNS[tab_name]
    pk = TABLE_PK[tab_name]
    table_sql = tab_name.upper()

    non_pk_cols = [c for c in cols if c != pk]
    source_cols = ", ".join(_sql_cast_expr(c) for c in cols)
    update_set = ", ".join(f"T.{c.upper()} = S.{c.upper()}" for c in non_pk_cols)
    insert_cols = ", ".join(c.upper() for c in cols)
    insert_vals = ", ".join(f"S.{c.upper()}" for c in cols)

    merge_sql = f"""
        MERGE INTO {table_sql} AS T
        USING (SELECT {source_cols}) AS S
        ON T.{pk.upper()} = S.{pk.upper()}
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT ({insert_cols}) VALUES ({insert_vals})
    """

    for r in rows:
        params = tuple(r[c] for c in cols)
        cur.execute(merge_sql, params)


def verify_parity(cur, expected_counts: dict[str, tuple[int, int]]):
    print("\n--- Parity Verification ---")
    all_ok = True
    for tab_name in MIGRATION_ORDER:
        table_sql = tab_name.upper()
        cur.execute(f"SELECT COUNT(*), COALESCE(SUM(IFF(IS_DELETED, 1, 0)), 0) FROM {table_sql}")
        sf_total, sf_deleted = cur.fetchone()
        gs_total, gs_deleted = expected_counts[tab_name]
        status = "OK" if sf_total >= gs_total else "MISMATCH"
        if status != "OK":
            all_ok = False
        print(
            f"  {table_sql:<18} | Sheets: {gs_total} total ({gs_deleted} deleted) "
            f"| Snowflake: {sf_total} total ({sf_deleted} deleted) [{status}]"
        )
    if not all_ok:
        raise RuntimeError("Row count verification failed for one or more tables!")


def main():
    parser = argparse.ArgumentParser(description="Migrate AutoExpense OS data from Google Sheets to Snowflake.")
    parser.add_argument("--dry-run", action="store_true", help="Read and validate source data without writing to Snowflake.")
    parser.add_argument(
        "--csv-dir",
        type=Path,
        default=None,
        help="Optional directory of exported tab CSVs (Users.csv, Vehicles.csv, Fuel_Expenses.csv, Service_Expenses.csv, Misc_Expenses.csv) to bypass gspread/google-auth.",
    )
    args = parser.parse_args()

    secrets = load_secrets()
    if args.csv_dir is None and "gcp_service_account" not in secrets:
        raise KeyError("Missing [gcp_service_account] in .streamlit/secrets.toml (or pass --csv-dir).")
    if not args.dry_run and "snowflake" not in secrets:
        raise KeyError("Missing [snowflake] in .streamlit/secrets.toml")

    raw_by_tab = (
        load_from_csv_dir(args.csv_dir)
        if args.csv_dir is not None
        else load_from_gsheets(secrets["gcp_service_account"])
    )

    staged_data: dict[str, list[dict]] = {}
    sheet_counts: dict[str, tuple[int, int]] = {}

    for tab_name in MIGRATION_ORDER:
        raw_records = raw_by_tab.get(tab_name, [])
        pk = TABLE_PK[tab_name]
        cleaned_rows = [
            clean_row(tab_name, r)
            for r in raw_records
            if str(r.get(pk, "")).strip() != ""
        ]
        deleted_cnt = sum(1 for r in cleaned_rows if r.get("is_deleted"))
        staged_data[tab_name] = cleaned_rows
        sheet_counts[tab_name] = (len(cleaned_rows), deleted_cnt)
        print(f"  Read {len(cleaned_rows)} rows ({deleted_cnt} soft-deleted) for '{tab_name}'.")

    if args.dry_run:
        print("\nDry run complete. No rows written to Snowflake.")
        return

    print("\nConnecting to Snowflake...")
    conn = snowflake.connector.connect(**build_snowflake_connect_kwargs(secrets["snowflake"]))
    try:
        with conn.cursor() as cur:
            for tab_name in MIGRATION_ORDER:
                rows = staged_data[tab_name]
                print(f"  Merging {len(rows)} rows into {tab_name.upper()}...")
                upsert_rows(cur, tab_name, rows)
            verify_parity(cur, sheet_counts)
    finally:
        conn.close()

    print("\nMigration completed successfully!")


if __name__ == "__main__":
    main()
