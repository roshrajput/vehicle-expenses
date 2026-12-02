"""
Authentication helpers — login, register, session guard, and password security.
"""

import hashlib
import re
import secrets
import time
import streamlit as st

from utils.db import get_all_records, get_records_by_user, append_record, update_record
from utils.constants import TAB_USERS, TAB_VEHICLES
from utils.helpers import generate_id, now_ist

# 10 minutes inactivity timeout
INACTIVITY_TIMEOUT_SECONDS = 10 * 60


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a cryptographically secure salt."""
    if not salt:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    )
    return f"pbkdf2:sha256:100000${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """
    Verify a password against stored PBKDF2 hash, or legacy plaintext.
    Maintains 100% backward compatibility for existing users without disruption.
    """
    if not stored_hash:
        return False

    stored_str = str(stored_hash).strip()
    if stored_str.startswith("pbkdf2:sha256:"):
        try:
            parts = stored_str.split("$")
            if len(parts) == 3:
                salt = parts[1]
                expected_dk = parts[2]
                computed_dk = hashlib.pbkdf2_hmac(
                    "sha256",
                    plain_password.encode("utf-8"),
                    salt.encode("utf-8"),
                    100000,
                ).hex()
                return secrets.compare_digest(computed_dk, expected_dk)
        except Exception:
            return False

    # Backward-compatible fallback for legacy plaintext passwords
    return secrets.compare_digest(plain_password, stored_str)


def authenticate(username: str, password: str) -> dict | None:
    """
    Return the user dict if credentials match, else None.
    Automatically upgrades legacy plaintext passwords to PBKDF2 hashes in Snowflake.
    Strips raw/hashed password from the returned dictionary to secure session state.
    """
    df = get_all_records(TAB_USERS)
    if df.empty:
        return None

    clean_user = username.strip().lower()
    user_match = df[df["username"].astype(str).str.strip().str.lower() == clean_user]
    if user_match.empty:
        return None

    user_row = user_match.iloc[0]
    stored_pw = str(user_row.get("password", "")).strip()

    if not verify_password(password, stored_pw):
        return None

    # Seamless migration: if stored password is still plaintext, upgrade to secure hash now
    if not stored_pw.startswith("pbkdf2:sha256:"):
        try:
            new_hash = hash_password(password)
            user_id = str(user_row["user_id"])
            update_record(TAB_USERS, "user_id", user_id, {"password": new_hash})
        except Exception:
            pass  # Non-blocking if sheet update fails

    user_dict = user_row.to_dict()
    user_dict.pop("password", None)  # Never expose password in session state
    user_dict.pop("security_answer", None)
    return user_dict


def _normalize_answer(val: str) -> str:
    return str(val or "").strip().lower()


def _normalize_reg_no(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(val or "").upper())


def register_user(username: str, password: str,
                  display_name: str, email: str = "",
                  security_question: str = "",
                  security_answer: str = "") -> tuple:
    """Create a new user with hashed password and optional recovery question. Returns (user_dict, message)."""
    df = get_all_records(TAB_USERS)
    clean_user = username.strip()
    if not df.empty and clean_user.lower() in df["username"].astype(str).str.strip().str.lower().values:
        return None, "Username already exists!"

    hashed_pw = hash_password(password)
    clean_ans = _normalize_answer(security_answer)
    user_data = {
        "user_id": generate_id(),
        "username": clean_user,
        "password": hashed_pw,
        "display_name": display_name.strip(),
        "email": email.strip(),
        "security_question": security_question.strip() if clean_ans else "",
        "security_answer": hash_password(clean_ans) if clean_ans else "",
        "created_at": now_ist(),
        "is_deleted": False,
        "updated_at": "",
    }
    append_record(TAB_USERS, user_data)
    safe_user = {k: v for k, v in user_data.items() if k not in ("password", "security_answer")}
    return safe_user, "Registration successful! You can now log in."


def get_recovery_challenge(username: str) -> dict | None:
    """Determine how an existing or new user can verify ownership to reset their password."""
    clean_user = username.strip().lower()
    if not clean_user:
        return None

    df = get_all_records(TAB_USERS)
    if df.empty:
        return None

    match = df[df["username"].astype(str).str.strip().str.lower() == clean_user]
    if match.empty:
        return None

    user_row = match.iloc[0]
    user_id = str(user_row["user_id"])
    sec_q = str(user_row.get("security_question", "") or "").strip()
    sec_a = str(user_row.get("security_answer", "") or "").strip()

    if sec_q and sec_a:
        return {
            "mode": "security_question",
            "question": sec_q,
            "user_id": user_id,
            "username": str(user_row["username"]),
        }

    # Existing users without a security question: verify using a registered vehicle number
    v_df = get_records_by_user(TAB_VEHICLES, user_id)
    if not v_df.empty and "registration_no" in v_df.columns:
        valid_regs = [
            _normalize_reg_no(r)
            for r in v_df["registration_no"].tolist()
            if len(_normalize_reg_no(r)) >= 4
        ]
        if valid_regs:
            return {
                "mode": "vehicle_reg",
                "question": "Enter any one of your registered Vehicle Registration Numbers (e.g. MH-12-AB-1234)",
                "user_id": user_id,
                "username": str(user_row["username"]),
            }

    stored_email = str(user_row.get("email", "") or "").strip()
    if stored_email:
        return {
            "mode": "email",
            "question": "Enter the Email Address registered on your account",
            "user_id": user_id,
            "username": str(user_row["username"]),
        }

    return {
        "mode": "none",
        "question": "",
        "user_id": user_id,
        "username": str(user_row["username"]),
    }


def reset_password_with_recovery(
    username: str,
    answer: str,
    new_password: str,
    new_question: str = "",
    new_answer: str = "",
) -> tuple[bool, str]:
    """Verify recovery challenge and update the user's PBKDF2 password hash."""
    if len(new_password or "") < 6:
        return False, "New password must be at least 6 characters long."

    challenge = get_recovery_challenge(username)
    if not challenge:
        return False, "Account not found or verification failed."

    mode = challenge["mode"]
    user_id = challenge["user_id"]

    df = get_all_records(TAB_USERS)
    user_row = df[df["user_id"].astype(str) == user_id].iloc[0]

    verified = False
    if mode == "security_question":
        stored_hash = str(user_row.get("security_answer", "") or "").strip()
        verified = verify_password(_normalize_answer(answer), stored_hash)
    elif mode == "vehicle_reg":
        norm_input = _normalize_reg_no(answer)
        if len(norm_input) >= 4:
            v_df = get_records_by_user(TAB_VEHICLES, user_id)
            for reg in v_df.get("registration_no", []):
                norm_reg = _normalize_reg_no(reg)
                if len(norm_reg) >= 4 and secrets.compare_digest(norm_input, norm_reg):
                    verified = True
                    break
    elif mode == "email":
        stored_email = str(user_row.get("email", "") or "").strip().lower()
        clean_input = str(answer or "").strip().lower()
        if stored_email and clean_input:
            verified = secrets.compare_digest(clean_input, stored_email)
    else:
        return False, "No recovery question, vehicle registration number, or email is on file for this account."

    if not verified:
        return False, "Verification answer did not match our records. Please try again."

    updates = {
        "password": hash_password(new_password),
        "updated_at": now_ist(),
    }
    clean_new_ans = _normalize_answer(new_answer)
    if mode != "security_question" and new_question.strip() and clean_new_ans:
        updates["security_question"] = new_question.strip()
        updates["security_answer"] = hash_password(clean_new_ans)

    if not update_record(TAB_USERS, "user_id", user_id, updates):
        return False, "Could not update password. Please try again."

    return True, "Password updated successfully! You can now sign in with your new password."


def check_session_timeout() -> bool:
    """Check if the user's active session has exceeded 10 minutes of inactivity.

    If inactive > 10 min, clears session, sets timeout alert, and redirects to login.
    Otherwise updates last_activity_time to the current timestamp.
    """
    if "user" not in st.session_state or st.session_state.user is None:
        return True

    now = time.time()
    last_act = st.session_state.get("last_activity_time")

    if last_act is not None and (now - last_act) > INACTIVITY_TIMEOUT_SECONDS:
        logout()
        st.session_state["session_timeout_msg"] = (
            "⚠️ You were logged out due to 10 minutes of inactivity. Please sign in again."
        )
        st.switch_page("pages/login.py")
        st.stop()
        return False

    st.session_state["last_activity_time"] = now
    return True


def require_auth():
    """Call at the top of every protected page.

    Enforces active authentication and 10-minute inactivity timeout.
    """
    if "user" not in st.session_state or st.session_state.user is None:
        st.switch_page("pages/login.py")
        st.stop()
    check_session_timeout()


def get_current_user() -> dict | None:
    """Return the logged-in user dict, or None."""
    return st.session_state.get("user")


def logout():
    """Clear session and redirect to login."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
