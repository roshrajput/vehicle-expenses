"""
Snowflake CRUD operations via snowflake-connector-python.

All reads filter out soft-deleted rows (is_deleted = FALSE) by default.
Uses @st.cache_data for fast navigation and clears cache on write/update.
"""

from datetime import date, datetime
import pandas as pd
import streamlit as st
import snowflake.connector
from cryptography.hazmat.primitives import serialization

from utils.constants import (
    TAB_COLUMNS,
    TAB_USERS, TAB_VEHICLES, TAB_FUEL, TAB_SERVICE, TAB_MISC,
    DATE_COLUMNS, TIMESTAMP_COLUMNS, BOOL_COLUMNS, INT_COLUMNS, FLOAT_COLUMNS,
)


# ---------------------------------------------------------------------------
# DDL definitions (used only if tables are missing)
# ---------------------------------------------------------------------------
_TABLE_DDLS = {
    TAB_USERS: """
        CREATE TABLE IF NOT EXISTS USERS (
            USER_ID            VARCHAR(32)    NOT NULL,
            USERNAME           VARCHAR(100)   NOT NULL,
            PASSWORD           VARCHAR(255)   NOT NULL,
            DISPLAY_NAME       VARCHAR(150),
            EMAIL              VARCHAR(255),
            SECURITY_QUESTION  VARCHAR(255),
            SECURITY_ANSWER    VARCHAR(255),
            CREATED_AT         TIMESTAMP_NTZ  DEFAULT CURRENT_TIMESTAMP() NOT NULL,
            IS_DELETED         BOOLEAN        DEFAULT FALSE NOT NULL,
            UPDATED_AT         TIMESTAMP_NTZ,
            CONSTRAINT PK_USERS PRIMARY KEY (USER_ID)
        )
    """,
    TAB_VEHICLES: """
        CREATE TABLE IF NOT EXISTS VEHICLES (
            VEHICLE_ID        VARCHAR(32)    NOT NULL,
            USER_ID           VARCHAR(32)    NOT NULL,
            VEHICLE_NAME      VARCHAR(150)   NOT NULL,
            VEHICLE_TYPE      VARCHAR(50),
            MAKE              VARCHAR(100),
            MODEL             VARCHAR(100),
            YEAR              NUMBER(4, 0),
            REGISTRATION_NO   VARCHAR(50),
            FUEL_TYPE         VARCHAR(50),
            INSURANCE_EXPIRY  DATE,
            PUCC_EXPIRY       DATE,
            CREATED_AT        TIMESTAMP_NTZ  DEFAULT CURRENT_TIMESTAMP() NOT NULL,
            IS_DELETED        BOOLEAN        DEFAULT FALSE NOT NULL,
            UPDATED_AT        TIMESTAMP_NTZ,
            CONSTRAINT PK_VEHICLES PRIMARY KEY (VEHICLE_ID),
            CONSTRAINT FK_VEHICLES_USER FOREIGN KEY (USER_ID) REFERENCES USERS (USER_ID)
        )
    """,
    TAB_FUEL: """
        CREATE TABLE IF NOT EXISTS FUEL_EXPENSES (
            EXPENSE_ID            VARCHAR(32)    NOT NULL,
            VEHICLE_ID            VARCHAR(32)    NOT NULL,
            USER_ID               VARCHAR(32)    NOT NULL,
            DATE                  DATE           NOT NULL,
            ODO_READING_KM        NUMBER(12, 2),
            TRIP_KM               NUMBER(10, 2),
            FUEL_QUANTITY_LITERS  NUMBER(10, 3),
            FUEL_RATE_PER_LITER   NUMBER(10, 2),
            TOTAL_FUEL_COST       NUMBER(12, 2),
            IS_FULL_TANK          BOOLEAN        DEFAULT TRUE NOT NULL,
            IS_FIRST_FILL         BOOLEAN        DEFAULT FALSE NOT NULL,
            FUEL_TYPE             VARCHAR(50),
            FUEL_SUB_TYPE         VARCHAR(100),
            PUMP_COMPANY          VARCHAR(100),
            PUMP_LOCATION         VARCHAR(250),
            COMMENTS              VARCHAR(1000),
            CREATED_AT            TIMESTAMP_NTZ  DEFAULT CURRENT_TIMESTAMP() NOT NULL,
            IS_DELETED            BOOLEAN        DEFAULT FALSE NOT NULL,
            UPDATED_AT            TIMESTAMP_NTZ,
            CONSTRAINT PK_FUEL_EXPENSES PRIMARY KEY (EXPENSE_ID),
            CONSTRAINT FK_FUEL_VEHICLE FOREIGN KEY (VEHICLE_ID) REFERENCES VEHICLES (VEHICLE_ID),
            CONSTRAINT FK_FUEL_USER    FOREIGN KEY (USER_ID)    REFERENCES USERS (USER_ID)
        )
    """,
    TAB_SERVICE: """
        CREATE TABLE IF NOT EXISTS SERVICE_EXPENSES (
            EXPENSE_ID          VARCHAR(32)    NOT NULL,
            VEHICLE_ID          VARCHAR(32)    NOT NULL,
            USER_ID             VARCHAR(32)    NOT NULL,
            DATE                DATE           NOT NULL,
            ODO_READING_KM      NUMBER(12, 2),
            SERVICE_TYPE        VARCHAR(100),
            TOTAL_SERVICE_COST  NUMBER(12, 2),
            PARTS_DETAILS       VARCHAR(2000),
            COMMENTS            VARCHAR(2000),
            CREATED_AT          TIMESTAMP_NTZ  DEFAULT CURRENT_TIMESTAMP() NOT NULL,
            IS_DELETED          BOOLEAN        DEFAULT FALSE NOT NULL,
            UPDATED_AT          TIMESTAMP_NTZ,
            CONSTRAINT PK_SERVICE_EXPENSES PRIMARY KEY (EXPENSE_ID),
            CONSTRAINT FK_SERVICE_VEHICLE FOREIGN KEY (VEHICLE_ID) REFERENCES VEHICLES (VEHICLE_ID),
            CONSTRAINT FK_SERVICE_USER    FOREIGN KEY (USER_ID)    REFERENCES USERS (USER_ID)
        )
    """,
    TAB_MISC: """
        CREATE TABLE IF NOT EXISTS MISC_EXPENSES (
            EXPENSE_ID  VARCHAR(32)    NOT NULL,
            VEHICLE_ID  VARCHAR(32)    NOT NULL,
            USER_ID     VARCHAR(32)    NOT NULL,
            DATE        DATE           NOT NULL,
            AMOUNT      NUMBER(12, 2),
            CATEGORY    VARCHAR(100),
            COMMENTS    VARCHAR(1000),
            CREATED_AT  TIMESTAMP_NTZ  DEFAULT CURRENT_TIMESTAMP() NOT NULL,
            IS_DELETED  BOOLEAN        DEFAULT FALSE NOT NULL,
            UPDATED_AT  TIMESTAMP_NTZ,
            CONSTRAINT PK_MISC_EXPENSES PRIMARY KEY (EXPENSE_ID),
            CONSTRAINT FK_MISC_VEHICLE FOREIGN KEY (VEHICLE_ID) REFERENCES VEHICLES (VEHICLE_ID),
            CONSTRAINT FK_MISC_USER    FOREIGN KEY (USER_ID)    REFERENCES USERS (USER_ID)
        )
    """,
}


# ---------------------------------------------------------------------------
# Connection Helpers
# ---------------------------------------------------------------------------
def build_snowflake_connect_kwargs(cfg: dict) -> dict:
    """Build snowflake.connector.connect kwargs from a secrets dict.

    Supports RSA key-pair auth (`private_key`), PAT/token (`token`), or `password`.
    """
    kwargs = {
        "account": cfg["account"],
        "user": cfg["user"],
        "warehouse": cfg.get("warehouse", "AUTOEXPENSE_WH"),
        "database": cfg.get("database", "AUTOEXPENSE_DB"),
        "schema": cfg.get("schema", "APP"),
        "autocommit": True,
    }
    if cfg.get("role"):
        kwargs["role"] = cfg["role"]

    if cfg.get("private_key"):
        pem_text = str(cfg["private_key"]).replace("\\n", "\n").strip()
        passphrase = cfg.get("private_key_passphrase")
        p_key = serialization.load_pem_private_key(
            pem_text.encode("utf-8"),
            password=passphrase.encode("utf-8") if passphrase else None,
        )
        kwargs["private_key"] = p_key.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    elif cfg.get("token"):
        kwargs["password"] = cfg["token"]
    elif cfg.get("password"):
        kwargs["password"] = cfg["password"]

    if cfg.get("authenticator"):
        kwargs["authenticator"] = cfg["authenticator"]

    return kwargs


@st.cache_resource(show_spinner=False)
def _get_connection():
    """Create and cache a Snowflake connection across Streamlit reruns."""
    cfg = dict(st.secrets["snowflake"])
    return snowflake.connector.connect(**build_snowflake_connect_kwargs(cfg))


def _ensure_connection():
    """Return an open Snowflake connection, reconnecting if closed."""
    conn = _get_connection()
    if conn.is_closed():
        _get_connection.clear()
        conn = _get_connection()
    return conn


def _run_with_reconnect(fn):
    """Execute a DB callback, retrying once if the Snowflake session expired."""
    try:
        return fn(_ensure_connection())
    except snowflake.connector.errors.Error:
        _get_connection.clear()
        return fn(_get_connection())


def check_connection() -> tuple[bool, str]:
    """Test if Snowflake connection is valid without waking the compute warehouse."""
    try:
        if "snowflake" not in st.secrets:
            return False, "Missing `[snowflake]` section in `.streamlit/secrets.toml`."

        cfg = dict(st.secrets["snowflake"])
        for req in ("account", "user"):
            if not cfg.get(req):
                return False, f"Missing `{req}` in `[snowflake]` secrets."
        if not (cfg.get("private_key") or cfg.get("password") or cfg.get("token")):
            return False, "Missing `private_key` (or `password`/`token`) in `[snowflake]` secrets."

        def _probe(conn):
            with conn.cursor() as cur:
                # SELECT 1 runs in Cloud Services and does not resume the warehouse
                cur.execute("SELECT 1")
                cur.fetchone()

        _run_with_reconnect(_probe)
        db = cfg.get("database", "AUTOEXPENSE_DB")
        schema = cfg.get("schema", "APP")
        return True, f"Connected to Snowflake ({db}.{schema}) successfully!"
    except Exception as e:
        return False, str(e)


# ---------------------------------------------------------------------------
# Cache Management
# ---------------------------------------------------------------------------
def clear_db_cache():
    """Clear all cached query results after any write/update/delete operation."""
    get_all_records.clear()
    get_records_by_user.clear()
    get_records_by_vehicle.clear()


# Backward-compatible alias in case any caller imports the old name
clear_sheet_cache = clear_db_cache


# ---------------------------------------------------------------------------
# Schema Initialization (metadata-only check first so warehouse stays idle)
# ---------------------------------------------------------------------------
def initialize_tables():
    """Ensure all 5 Snowflake tables exist without waking the warehouse if already present."""
    cfg = dict(st.secrets["snowflake"])
    db = cfg.get("database", "AUTOEXPENSE_DB")
    schema = cfg.get("schema", "APP")

    def _init(conn):
        with conn.cursor() as cur:
            cur.execute(f"SHOW TABLES IN SCHEMA {db}.{schema}")
            existing = {row[1].upper() for row in cur.fetchall()}

            for table_name in (TAB_USERS, TAB_VEHICLES, TAB_FUEL, TAB_SERVICE, TAB_MISC):
                if table_name.upper() not in existing:
                    cur.execute(_TABLE_DDLS[table_name])

    _run_with_reconnect(_init)


# ---------------------------------------------------------------------------
# Type Coercion & Normalization
# ---------------------------------------------------------------------------
def coerce_value_for_db(col: str, val):
    """Convert UI/migration Python values to clean Snowflake SQL parameter values."""
    if col in BOOL_COLUMNS:
        if isinstance(val, bool):
            return val
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return False
        return str(val).strip().upper() in ("TRUE", "1", "YES")

    if col in DATE_COLUMNS:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, date):
            return val
        s = str(val).strip()
        if not s:
            return None
        parsed = pd.to_datetime(s, errors="coerce")
        return None if pd.isna(parsed) else parsed.date()

    if col in TIMESTAMP_COLUMNS:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        if isinstance(val, datetime):
            return val.replace(tzinfo=None)
        s = str(val).strip()
        if not s:
            return None
        parsed = pd.to_datetime(s, errors="coerce")
        return None if pd.isna(parsed) else parsed.to_pydatetime().replace(tzinfo=None)

    if col in INT_COLUMNS:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        s = str(val).strip()
        if not s:
            return None
        try:
            return int(float(s))
        except (ValueError, TypeError):
            return None

    if col in FLOAT_COLUMNS:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        s = str(val).strip()
        if not s:
            return None
        try:
            return float(s)
        except (ValueError, TypeError):
            return None

    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val)


def _format_date_cell(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    return str(val)[:10]


def _format_ts_cell(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    return str(val)


def _format_int_cell(val):
    if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
        return ""
    try:
        return int(val)
    except (ValueError, TypeError):
        return ""


def _normalize_dataframe(df: pd.DataFrame, tab_name: str) -> pd.DataFrame:
    """Lowercase column names and normalize Snowflake types for UI compatibility."""
    expected_cols = TAB_COLUMNS[tab_name]
    if df.empty:
        return pd.DataFrame(columns=expected_cols)

    df = df.copy()
    df.columns = [str(c).lower() for c in df.columns]

    for col in expected_cols:
        if col not in df.columns:
            df[col] = None

    df = df[expected_cols]

    for col in expected_cols:
        if col in DATE_COLUMNS:
            df[col] = df[col].apply(_format_date_cell)
        elif col in TIMESTAMP_COLUMNS:
            df[col] = df[col].apply(_format_ts_cell)
        elif col in BOOL_COLUMNS:
            df[col] = df[col].fillna(False).astype(bool)
        elif col in INT_COLUMNS:
            df[col] = df[col].apply(_format_int_cell)
        elif col in FLOAT_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = df[col].apply(lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))

    return df.reset_index(drop=True)


def _validate_table(tab_name: str) -> tuple[str, list[str]]:
    if tab_name not in TAB_COLUMNS:
        raise ValueError(f"Unknown table '{tab_name}'.")
    return tab_name.upper(), TAB_COLUMNS[tab_name]


def _query_df(tab_name: str, sql: str, params: tuple = ()) -> pd.DataFrame:
    def _exec(conn):
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description] if cur.description else []
            return pd.DataFrame(rows, columns=cols)

    raw_df = _run_with_reconnect(_exec)
    return _normalize_dataframe(raw_df, tab_name)


# ---------------------------------------------------------------------------
# READ helpers
# ---------------------------------------------------------------------------
@st.cache_data(ttl=60, show_spinner=False)
def get_all_records(tab_name: str, include_deleted: bool = False) -> pd.DataFrame:
    """Return every row of *tab_name* as a DataFrame."""
    table_sql, cols = _validate_table(tab_name)
    select_cols = ", ".join(c.upper() for c in cols)
    where = "" if include_deleted else "WHERE COALESCE(IS_DELETED, FALSE) = FALSE"
    sql = f"SELECT {select_cols} FROM {table_sql} {where}"
    return _query_df(tab_name, sql)


@st.cache_data(ttl=60, show_spinner=False)
def get_records_by_user(tab_name: str, user_id: str,
                        include_deleted: bool = False) -> pd.DataFrame:
    """Rows where user_id matches, filtered directly in Snowflake."""
    table_sql, cols = _validate_table(tab_name)
    if "user_id" not in cols:
        return pd.DataFrame(columns=cols)
    select_cols = ", ".join(c.upper() for c in cols)
    deleted_clause = "" if include_deleted else "AND COALESCE(IS_DELETED, FALSE) = FALSE"
    sql = f"SELECT {select_cols} FROM {table_sql} WHERE USER_ID = %s {deleted_clause}"
    return _query_df(tab_name, sql, (str(user_id),))


@st.cache_data(ttl=60, show_spinner=False)
def get_records_by_vehicle(tab_name: str, vehicle_id: str,
                           include_deleted: bool = False) -> pd.DataFrame:
    """Rows where vehicle_id matches, filtered directly in Snowflake."""
    table_sql, cols = _validate_table(tab_name)
    if "vehicle_id" not in cols:
        return pd.DataFrame(columns=cols)
    select_cols = ", ".join(c.upper() for c in cols)
    deleted_clause = "" if include_deleted else "AND COALESCE(IS_DELETED, FALSE) = FALSE"
    sql = f"SELECT {select_cols} FROM {table_sql} WHERE VEHICLE_ID = %s {deleted_clause}"
    return _query_df(tab_name, sql, (str(vehicle_id),))


def get_records_by_user_list(tab_name: str, user_id: str,
                             include_deleted: bool = False) -> list[dict]:
    """Rows where user_id matches, as a list of dicts."""
    df = get_records_by_user(tab_name, user_id, include_deleted)
    if df.empty:
        return []
    return df.to_dict(orient="records")


def get_records_by_vehicle_list(tab_name: str, vehicle_id: str,
                                include_deleted: bool = False) -> list[dict]:
    """Rows where vehicle_id matches, as a list of dicts."""
    df = get_records_by_vehicle(tab_name, vehicle_id, include_deleted)
    if df.empty:
        return []
    return df.to_dict(orient="records")


# ---------------------------------------------------------------------------
# WRITE / UPDATE / SOFT-DELETE helpers
# ---------------------------------------------------------------------------
def append_record(tab_name: str, data_dict: dict):
    """Insert a single row into *tab_name*."""
    table_sql, cols = _validate_table(tab_name)
    insert_cols = [c for c in cols if c in data_dict]
    if not insert_cols:
        raise ValueError(f"No valid columns supplied for insert into '{tab_name}'.")

    col_names_sql = ", ".join(c.upper() for c in insert_cols)
    placeholders = ", ".join(["%s"] * len(insert_cols))
    params = tuple(coerce_value_for_db(c, data_dict.get(c)) for c in insert_cols)
    sql = f"INSERT INTO {table_sql} ({col_names_sql}) VALUES ({placeholders})"

    def _exec(conn):
        with conn.cursor() as cur:
            cur.execute(sql, params)

    _run_with_reconnect(_exec)
    clear_db_cache()


def update_record(tab_name: str, id_column: str, record_id: str,
                  updates: dict) -> bool:
    """Update specific columns of the row identified by *id_column* == *record_id*."""
    table_sql, cols = _validate_table(tab_name)
    if id_column not in cols:
        raise ValueError(f"Invalid id column '{id_column}' for '{tab_name}'.")

    valid_updates = [(k, coerce_value_for_db(k, v)) for k, v in updates.items() if k in cols and k != id_column]
    if not valid_updates:
        return False

    set_clause = ", ".join(f"{k.upper()} = %s" for k, _ in valid_updates)
    params = tuple(v for _, v in valid_updates) + (str(record_id).strip(),)
    sql = f"UPDATE {table_sql} SET {set_clause} WHERE {id_column.upper()} = %s"

    def _exec(conn):
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.rowcount

    rowcount = _run_with_reconnect(_exec)
    if rowcount and rowcount > 0:
        clear_db_cache()
        return True
    return False


def soft_delete_record(tab_name: str, id_column: str,
                       record_id: str) -> bool:
    """Mark a record as deleted (soft delete — row stays archived in Snowflake)."""
    from utils.helpers import now_ist
    return update_record(tab_name, id_column, record_id, {
        "is_deleted": True,
        "updated_at": now_ist(),
    })
