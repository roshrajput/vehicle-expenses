"""
Constants and configuration for the Vehicle Expense Tracker.
"""

# ---------------------------------------------------------------------------
# Application Metadata
# ---------------------------------------------------------------------------
APP_NAME = "AutoExpense OS"
APP_VERSION = "v1.3.0"
APP_RELEASE_DATE = "November 2026"


def _resolve_git_hash() -> str:
    """Dynamically determine git short hash for internal debugging."""
    try:
        import subprocess
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL
        ).decode("utf-8").strip()
    except Exception:
        return ""


GIT_COMMIT_HASH = _resolve_git_hash()

# ---------------------------------------------------------------------------
# Snowflake Tables (keeping TAB_* symbol names for module compatibility)
# ---------------------------------------------------------------------------
TAB_USERS = "Users"
TAB_VEHICLES = "Vehicles"
TAB_FUEL = "Fuel_Expenses"
TAB_SERVICE = "Service_Expenses"
TAB_MISC = "Misc_Expenses"

# ---------------------------------------------------------------------------
# Column headers for each tab
# ---------------------------------------------------------------------------
USERS_COLUMNS = [
    "user_id", "username", "password", "display_name", "email",
    "security_question", "security_answer",
    "created_at", "is_deleted", "updated_at",
]

VEHICLES_COLUMNS = [
    "vehicle_id", "user_id", "vehicle_name", "vehicle_type", "make",
    "model", "year", "registration_no", "fuel_type",
    "insurance_expiry", "pucc_expiry",
    "created_at", "is_deleted", "updated_at",
]

FUEL_COLUMNS = [
    "expense_id", "vehicle_id", "user_id", "date", "odo_reading_km",
    "trip_km", "fuel_quantity_liters", "fuel_rate_per_liter",
    "total_fuel_cost", "is_full_tank", "is_first_fill",
    "fuel_type", "fuel_sub_type", "pump_company", "pump_location",
    "comments", "created_at", "is_deleted", "updated_at",
]

SERVICE_COLUMNS = [
    "expense_id", "vehicle_id", "user_id", "date", "odo_reading_km",
    "service_type", "total_service_cost", "parts_details", "comments",
    "created_at", "is_deleted", "updated_at",
]

MISC_COLUMNS = [
    "expense_id", "vehicle_id", "user_id", "date", "amount",
    "category", "comments",
    "created_at", "is_deleted", "updated_at",
]

# Mapping table name -> column list
TAB_COLUMNS = {
    TAB_USERS: USERS_COLUMNS,
    TAB_VEHICLES: VEHICLES_COLUMNS,
    TAB_FUEL: FUEL_COLUMNS,
    TAB_SERVICE: SERVICE_COLUMNS,
    TAB_MISC: MISC_COLUMNS,
}

# Primary key column for each table
TABLE_PK = {
    TAB_USERS: "user_id",
    TAB_VEHICLES: "vehicle_id",
    TAB_FUEL: "expense_id",
    TAB_SERVICE: "expense_id",
    TAB_MISC: "expense_id",
}

# Column type metadata used for Snowflake write coercion & read normalization
DATE_COLUMNS = {"date", "insurance_expiry", "pucc_expiry"}
TIMESTAMP_COLUMNS = {"created_at", "updated_at"}
BOOL_COLUMNS = {"is_deleted", "is_full_tank", "is_first_fill"}
INT_COLUMNS = {"year"}
FLOAT_COLUMNS = {
    "odo_reading_km", "trip_km", "fuel_quantity_liters",
    "fuel_rate_per_liter", "total_fuel_cost", "total_service_cost", "amount",
}

# ---------------------------------------------------------------------------
# Dropdown options
# ---------------------------------------------------------------------------
VEHICLE_TYPES = ["Car", "Bike", "Truck", "Bus", "Auto", "Other"]
FUEL_TYPES = ["Petrol", "Diesel", "CNG", "Electric", "Hybrid"]
FUEL_SUB_TYPES = {
    "Petrol": [
        "", "Regular Petrol", "XP95", "XP100",
        "Speed", "Speed 97", "Power", "Power 95", "Power 99", "V-Power", "Other",
    ],
    "Diesel": [
        "", "Regular Diesel", "XtraMile", "Hi-Speed Diesel",
        "Turbojet", "V-Power Diesel", "Other",
    ],
    "CNG": ["", "Regular CNG", "Bio-CNG", "Other"],
    "Electric": ["", "AC Slow Charging", "DC Fast Charging", "Home Charging", "Other"],
    "Hybrid": ["", "Regular Petrol", "XP95", "Speed", "Power", "V-Power", "Other"],
}
PUMP_COMPANIES = [
    "",
    "IndianOil (IOCL)",
    "Bharat Petroleum (BPCL)",
    "Hindustan Petroleum (HPCL)",
    "Shell",
    "Jio-bp",
    "Nayara Energy",
    "Reliance",
    "Other",
]
SERVICE_TYPES = [
    "Regular Service", "Repair", "Tyre Change", "Battery",
    "Insurance", "Body Work", "Electrical", "Other",
]
MISC_CATEGORIES = [
    "Toll", "Parking", "Car Wash", "Accessories",
    "Fine / Challan", "FASTag Recharge", "Other",
]
SECURITY_QUESTIONS = [
    "What is your first vehicle's registration number?",
    "In what city were you born?",
    "What was the name of your first school?",
    "What is your mother's maiden name?",
    "What was your childhood nickname?",
]

# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
CURRENCY = "₹"
DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
