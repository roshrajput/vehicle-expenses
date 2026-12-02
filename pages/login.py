"""
Login / Register / Forgot Password page for Vehicle Expense Tracker.
Provides a modern, consumer-grade SaaS authentication UI.
"""

import time
import streamlit as st
from utils.auth import (
    authenticate,
    get_recovery_challenge,
    register_user,
    reset_password_with_recovery,
)
from utils.constants import APP_NAME, APP_VERSION, SECURITY_QUESTIONS
from utils.helpers import escape_html
from utils.ui import apply_custom_css

MAX_RECOVERY_ATTEMPTS = 5

# ── Global Styling ──────────────────────────────────────────────────────────
apply_custom_css()

# ── Redirect if already logged in ───────────────────────────────────────────
if st.session_state.get("user") is not None:
    st.switch_page("pages/home.py")

# ── Top Hero Banner ─────────────────────────────────────────────────────────
st.markdown(
    f"""
    <div style="text-align: center; margin: 24px 0 32px 0;">
        <div style="display: inline-flex; align-items: center; justify-content: center; width: 64px; height: 64px; background: linear-gradient(135deg, #2563EB, #1D4ED8); border-radius: 18px; box-shadow: 0 10px 20px -5px rgba(37,99,235,0.4); margin-bottom: 16px;">
            <span style="font-size: 2rem;">🚗</span>
        </div>
        <h1 style="margin: 0; font-size: 2.2rem; font-weight: 800; color: #0F172A; letter-spacing: -0.03em;">{APP_NAME}</h1>
        <p style="margin: 8px auto 0 auto; max-width: 480px; font-size: 1rem; color: #64748B; line-height: 1.5;">
            Track fuel efficiency, maintenance bills, and vehicle expenses seamlessly backed by Snowflake.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Centered Auth Card Container (Responsive across mobile & desktop) ──────
col_l, main_col, col_r = st.columns([1, 2.4, 1])

with col_l:
    st.markdown('<div class="hide-on-mobile"></div>', unsafe_allow_html=True)

with col_r:
    st.markdown('<div class="hide-on-mobile"></div>', unsafe_allow_html=True)

with main_col:
    # Feature Badges
    st.markdown(
        """
        <div style="display: flex; justify-content: center; gap: 8px; margin-bottom: 20px; flex-wrap: wrap;">
            <span class="badge badge-blue">⛽ Smart km/L Mileage</span>
            <span class="badge badge-amber">🔧 Service Alerts</span>
            <span class="badge badge-green">❄️ Snowflake Cloud Secure</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.get("session_timeout_msg"):
        st.warning(st.session_state.pop("session_timeout_msg"))

    login_tab, register_tab, forgot_tab = st.tabs(["🔐 Sign In", "✨ Create Account", "🔑 Forgot Password"])

    # ── Login Tab ────────────────────────────────────────────────────────────
    with login_tab:
        with st.form("login_form"):
            st.markdown("### Welcome Back")
            st.caption("Sign in to access your garage and expense analytics.")
            st.write("")

            username = st.text_input("Username", placeholder="e.g. roshan").strip()
            password = st.text_input("Password", type="password", placeholder="Enter your password")

            st.write("")
            submitted = st.form_submit_button("Sign In →", use_container_width=True, type="primary")

        if submitted:
            if not username or not password:
                st.error("Please enter both username and password.")
            else:
                user_dict = authenticate(username, password)
                if user_dict:
                    st.session_state.user = user_dict
                    st.session_state["last_activity_time"] = time.time()
                    st.session_state.pop("recovery_challenge", None)
                    st.session_state.pop("recovery_attempts", None)
                    st.success(f"Welcome back, {user_dict.get('display_name', username)}! Redirecting...")
                    st.rerun()
                else:
                    st.error("Invalid username or password. Please try again.")

    # ── Register Tab ─────────────────────────────────────────────────────────
    with register_tab:
        with st.form("register_form"):
            st.markdown("### Get Started")
            st.caption("Create a new account and set up a recovery question in case you forget your password.")
            st.write("")

            new_username = st.text_input("Choose Username *", placeholder="e.g. roshan").strip()
            new_password = st.text_input("Password *", type="password", placeholder="Minimum 6 characters")
            display_name = st.text_input("Full Name / Display Name *", placeholder="e.g. Roshan Sharma").strip()
            email = st.text_input("Email Address (optional)", placeholder="e.g. roshan@example.com").strip()

            st.markdown("---")
            st.markdown("##### 🛡️ Account Recovery Setup")
            sec_question = st.selectbox("Security Question *", SECURITY_QUESTIONS)
            sec_answer = st.text_input(
                "Security Answer *",
                type="password",
                placeholder="Case-insensitive answer (stored securely hashed)",
            )

            st.write("")
            reg_submitted = st.form_submit_button("Create My Account →", use_container_width=True, type="primary")

        if reg_submitted:
            if not new_username or not new_password:
                st.error("Username and password are required.")
            elif len(new_password) < 6:
                st.error("Password must be at least 6 characters long.")
            elif not display_name:
                st.error("Display name is required.")
            elif not sec_answer.strip():
                st.error("Please provide a security answer for password recovery.")
            else:
                user_dict, msg = register_user(
                    new_username,
                    new_password,
                    display_name,
                    email,
                    security_question=sec_question,
                    security_answer=sec_answer,
                )
                if user_dict:
                    st.success(msg)
                    st.info("👉 Switch to the **Sign In** tab to log in with your new credentials.")
                else:
                    st.error(msg)

    # ── Forgot Password Tab ──────────────────────────────────────────────────
    with forgot_tab:
        st.markdown("### Reset Your Password")
        st.caption(
            "Verify your identity using your Security Question, or (for existing accounts) any registered Vehicle Registration Number."
        )
        st.write("")

        attempts = st.session_state.get("recovery_attempts", 0)
        if attempts >= MAX_RECOVERY_ATTEMPTS:
            st.error("Too many failed recovery attempts in this session. Please refresh the page to try again.")
        else:
            with st.form("forgot_lookup_form"):
                rec_username = st.text_input(
                    "Username *",
                    value=st.session_state.get("recovery_username", ""),
                    placeholder="e.g. roshan",
                ).strip()
                lookup_btn = st.form_submit_button("Continue →", use_container_width=True)

            if lookup_btn:
                if not rec_username:
                    st.error("Please enter your username.")
                else:
                    challenge = get_recovery_challenge(rec_username)
                    if not challenge:
                        st.session_state["recovery_attempts"] = attempts + 1
                        st.session_state.pop("recovery_challenge", None)
                        st.error("No active account found for that username.")
                    elif challenge["mode"] == "none":
                        st.session_state.pop("recovery_challenge", None)
                        st.warning(
                            "This account has no security question, vehicle registration number, or email on file for self-service recovery."
                        )
                    else:
                        st.session_state["recovery_username"] = rec_username
                        st.session_state["recovery_challenge"] = challenge

            challenge = st.session_state.get("recovery_challenge")
            if challenge:
                st.markdown(
                    f"""
                    <div style="background: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 10px; padding: 12px 14px; margin: 12px 0; font-size: 0.9rem; color: #1E3A8A;">
                        <b>Verification Prompt:</b> {escape_html(challenge['question'])}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                with st.form("forgot_reset_form"):
                    rec_answer = st.text_input(
                        "Your Answer *",
                        type="password" if challenge["mode"] == "security_question" else "default",
                        placeholder="e.g. MH-12-AB-1234" if challenge["mode"] == "vehicle_reg" else "Enter your answer",
                    )
                    new_pw = st.text_input("New Password *", type="password", placeholder="Minimum 6 characters")
                    confirm_pw = st.text_input("Confirm New Password *", type="password", placeholder="Re-enter new password")

                    upgrade_q = ""
                    upgrade_a = ""
                    if challenge["mode"] != "security_question":
                        st.caption("Optional: Set a Security Question now for future resets.")
                        upgrade_q = st.selectbox("Set Security Question", [""] + SECURITY_QUESTIONS, format_func=lambda x: "— Skip for now —" if x == "" else x)
                        upgrade_a = st.text_input("Set Security Answer", type="password", placeholder="Optional recovery answer")

                    reset_btn = st.form_submit_button("🔒 Reset Password", use_container_width=True, type="primary")

                if reset_btn:
                    if not rec_answer.strip() or not new_pw or not confirm_pw:
                        st.error("Please fill in the verification answer and both password fields.")
                    elif new_pw != confirm_pw:
                        st.error("New passwords do not match.")
                    else:
                        ok, msg = reset_password_with_recovery(
                            challenge["username"],
                            rec_answer,
                            new_pw,
                            new_question=upgrade_q,
                            new_answer=upgrade_a,
                        )
                        if ok:
                            st.session_state.pop("recovery_challenge", None)
                            st.session_state.pop("recovery_username", None)
                            st.session_state.pop("recovery_attempts", None)
                            st.success(msg)
                            st.info("👉 Switch to the **Sign In** tab to log in.")
                        else:
                            st.session_state["recovery_attempts"] = st.session_state.get("recovery_attempts", 0) + 1
                            st.error(msg)

    # Trust note
    st.markdown(
        f"""
        <div style="text-align: center; margin-top: 24px; font-size: 0.8rem; color: #94A3B8;">
            🔒 All expense logs and vehicle data are safely stored in your private Snowflake database.
            <div style="margin-top: 6px; font-size: 0.75rem; color: #94A3B8;">{APP_NAME} {APP_VERSION}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
