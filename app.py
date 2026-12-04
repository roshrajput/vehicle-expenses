"""
Vehicle Expense Tracker — Main Entry Point
Uses st.navigation / st.Page for multi-page routing.
Includes Snowflake connection check and first-time setup assistant.
"""

import json
import os
import streamlit as st
from streamlit.components.v1 import html
from utils.db import check_connection, initialize_tables
from utils.constants import APP_NAME, APP_VERSION
from utils.auth import check_session_timeout
from utils.ui import apply_custom_css

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AutoExpense OS",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Apply SaaS Theme ────────────────────────────────────────────────────────
apply_custom_css()

# ── Inject Vercel Web Analytics ─────────────────────────────────────────────
with open("vercel_analytics.html") as f:
    analytics_html = f.read()
    html(analytics_html)

# ── Check Snowflake connection (Cloud Services probe — 0 warehouse credits) ──
is_connected, message = check_connection()

if not is_connected:
    st.markdown(
        """
        <div style="text-align: center; margin: 30px 0 24px 0;">
            <div style="display: inline-flex; align-items: center; justify-content: center; width: 64px; height: 64px; background: linear-gradient(135deg, #2563EB, #1D4ED8); border-radius: 18px; box-shadow: 0 10px 20px -5px rgba(37,99,235,0.4); margin-bottom: 16px;">
                <span style="font-size: 2rem;">❄️</span>
            </div>
            <h1 style="margin: 0; font-size: 2.2rem; font-weight: 800; color: #0F172A; letter-spacing: -0.03em;">Welcome to AutoExpense OS</h1>
            <p style="margin: 6px auto 0 auto; max-width: 520px; font-size: 1rem; color: #64748B;">
                Connect your Snowflake database to activate real-time vehicle expense tracking.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns([1, 1], gap="large")

    with col1:
        with st.container(border=True):
            st.markdown("### 🔑 Step 1: Configure Snowflake Credentials")
            st.markdown(
                """
                Enter your Snowflake connection details below to save `.streamlit/secrets.toml` locally
                (or paste the `[snowflake]` section into **Streamlit Community Cloud → App Settings → Secrets**).
                """
            )
            with st.form("sf_setup_form"):
                sf_account = st.text_input("Account Identifier *", placeholder="e.g. abc12345.ap-south-1 or ORG-ACCT")
                sf_user = st.text_input("Service User *", value="AUTOEXPENSE_SVC")
                sf_role = st.text_input("Role", value="AUTOEXPENSE_APP_ROLE")
                sf_wh = st.text_input("Warehouse", value="AUTOEXPENSE_WH")
                sf_db = st.text_input("Database", value="AUTOEXPENSE_DB")
                sf_schema = st.text_input("Schema", value="APP")
                sf_key_file = st.file_uploader(
                    "Upload RSA Private Key (.p8 / .pem)",
                    type=["p8", "pem", "key"],
                    help="Generated via python scripts/generate_snowflake_keys.py",
                )
                sf_password = st.text_input(
                    "Or Password / PAT (if not using key-pair)",
                    type="password",
                )
                save_sf = st.form_submit_button("💾 Save & Test Connection", type="primary", use_container_width=True)

            if save_sf:
                if not sf_account.strip() or not sf_user.strip():
                    st.error("Account Identifier and User are required.")
                elif sf_key_file is None and not sf_password:
                    st.error("Upload an RSA private key (.p8) or provide a Password / PAT.")
                else:
                    lines = [
                        "[snowflake]",
                        f"account = {json.dumps(sf_account.strip())}",
                        f"user = {json.dumps(sf_user.strip())}",
                        f"role = {json.dumps(sf_role.strip())}",
                        f"warehouse = {json.dumps(sf_wh.strip())}",
                        f"database = {json.dumps(sf_db.strip())}",
                        f"schema = {json.dumps(sf_schema.strip())}",
                    ]
                    if sf_key_file is not None:
                        pem_str = sf_key_file.getvalue().decode("utf-8").strip()
                        lines.append(f'private_key = """\n{pem_str}\n"""')
                    else:
                        lines.append(f"password = {json.dumps(sf_password)}")

                    os.makedirs(".streamlit", exist_ok=True)
                    with open(".streamlit/secrets.toml", "w", encoding="utf-8") as f:
                        f.write("\n".join(lines) + "\n")

                    st.success("✅ Saved `[snowflake]` configuration to `.streamlit/secrets.toml`!")
                    st.rerun()

    with col2:
        with st.container(border=True):
            st.markdown("### ❄️ Step 2: Run Snowflake DDL")
            st.markdown(
                """
                1. Generate an RSA key pair with `python scripts/generate_snowflake_keys.py`.
                2. Execute `sql/snowflake_ddl.sql` in **Snowsight** to create the warehouse, database, role, service user, and 5 tables.
                3. If migrating existing Google Sheets data, run `python scripts/migrate_sheets_to_snowflake.py`.
                """
            )
            st.write("")
            st.markdown(
                f"""
                <div style="background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 10px; padding: 12px 16px; font-size: 0.88rem; color: #92400E; margin-bottom: 16px;">
                    <b>Current Status:</b> {message}
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("🔄 Retry Connection", key="retry_conn"):
                st.rerun()

    st.stop()


# ── One-time Snowflake table check (metadata-only if tables already exist) ──
if not st.session_state.get("db_initialized"):
    try:
        initialize_tables()
        st.session_state.db_initialized = True
    except Exception as e:
        st.error(f"Failed to verify or initialize Snowflake tables: {e}")
        st.stop()

# ── Define pages ─────────────────────────────────────────────────────────────
login_page = st.Page("pages/login.py", title="Login / Register", icon="🔐", default=True)
home_page = st.Page("pages/home.py", title="My Garage", icon="🚗")
expenses_page = st.Page("pages/expenses.py", title="Log Expense", icon="⛽")
dashboard_page = st.Page("pages/dashboard.py", title="Analytics", icon="📊")

# ── Navigation: unauthenticated → login only; authenticated → main pages ────
if st.session_state.get("user") is None:
    nav = st.navigation([login_page])
else:
    check_session_timeout()
    nav = st.navigation([home_page, expenses_page, dashboard_page])

nav.run()

# ── Sidebar Version Footer ───────────────────────────────────────────────────
curr_user = st.session_state.get("user")
with st.sidebar:
    st.write("")
    if curr_user:
        u_name = curr_user.get("display_name", curr_user.get("username", "Driver"))
        st.caption(f"👤 {u_name} &nbsp;·&nbsp; {APP_VERSION}")
    else:
        st.caption(f"{APP_NAME} {APP_VERSION}")
