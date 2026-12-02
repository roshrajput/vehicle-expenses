# 🚗 AutoExpense OS — Vehicle Expense & Mileage Tracker

A consumer-grade, modern Streamlit SaaS web application to track vehicle fuel efficiency, service records, and fleet expenses backed by **Snowflake**.

## ✨ Features

- **🔐 Consumer-grade Auth & Setup**:
  - Sign in or register accounts stored in the `USERS` table in Snowflake with PBKDF2-HMAC-SHA256 password hashing.
  - Interactive setup assistant to configure `.streamlit/secrets.toml` with RSA key-pair or password/PAT credentials.
- **🚗 My Garage (Vehicle Fleet Management)**:
  - Real-time fleet overview: Total fleet spend, vehicle count, and Snowflake sync status.
  - Spec cards with authentic Indian registration number plates, technical specifications, and lifetime spend per vehicle.
  - Add, edit, and soft-delete vehicles with a confirmation dialog.
- **⛽ Smart Fuel Fill-Up Logging**:
  - Date, Odometer reading, Trip meter, and Litres filled.
  - **Smart Rate / Cost Calculator**: Enter *either* Rate/Litre *or* Total Bill — the other auto-computes!
  - **Full-Tank Flag**: Computes accurate km/l mileage using the consecutive full-tank method.
  - Modern financial transaction stream with quick edit and soft-delete actions.
- **🔧 Service & Maintenance Logging**:
  - Classify repairs (Regular Service, Tyres, Battery, Insurance, Body Work, Electrical).
  - Odometer at service, parts and labour cost breakdown, and workshop notes.
- **📦 Miscellaneous & Tolls**:
  - Log FASTag, expressway tolls, parking tickets, car washes, and fines.
- **📊 Executive Analytics Dashboard**:
  - **8 Live KPI Metric Cards**: Last Month Total (with comparison delta), Current Month Running Total, Real km/L Fuel Mileage, Total Distance Tracked, Running Cost per km (₹/km), Filtered Spend, Average Fill-up Bill, and Next Service Due Schedule.
  - **Interactive Plotly Visualizations**:
    - Monthly Spending Trajectory (Fuel, Service, Misc, and Total line)
    - Category Allocation (Donut chart with custom tooltips)
    - Spend Comparison by Vehicle (Horizontal bar chart)
    - Fuel Price Trajectory over time (₹ / Litre)
  - Date range filters and vehicle filtering.
  - 🔄 One-click Snowflake cache sync button.
- **🛡️ Soft Delete (No Hard Deletes)**:
  - Deleted entries receive `IS_DELETED = TRUE`, permanently archiving historical data in Snowflake while hiding them in the UI.
- **⏰ Streamlit Community Cloud Keep-Alive**:
  - Scheduled GitHub Actions Playwright workflow (`.github/workflows/keep_alive.yml`) pings the app every 12 hours using a Cloud-Services-only `SELECT 1` probe (0 Snowflake warehouse credits consumed).

---

## 🛠️ Quick Start & Snowflake Setup

### 1. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Generate RSA Key Pair (Recommended)
```powershell
python scripts/generate_snowflake_keys.py
```

### 3. Create Snowflake Objects
Run [`sql/snowflake_ddl.sql`](sql/snowflake_ddl.sql) in **Snowsight** (replacing `<RSA_PUBLIC_KEY_WITHOUT_HEADERS>` with the output from step 2).

### 4. Configure Secrets
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in your Snowflake account, user, and private key (or set the same `[snowflake]` block in **Streamlit Community Cloud → App Settings → Secrets**).

### 5. Migrate Existing Google Sheets Data (One-Time)
Keep `[gcp_service_account]` temporarily in `.streamlit/secrets.toml` alongside `[snowflake]`, temporarily install `gspread google-auth`, and run:
```powershell
python scripts/migrate_sheets_to_snowflake.py --dry-run
python scripts/migrate_sheets_to_snowflake.py
```

### 6. Enable Streamlit Community Cloud Anti-Sleep Workflow
In your GitHub repository: **Settings → Secrets and variables → Actions → Variables**, add:
- `STREAMLIT_APP_URL` = `https://<your-app>.streamlit.app`

### 7. Launch App
```powershell
streamlit run app.py
```

---

## 📁 Project Architecture

```
Vehicle Expense/
├── .github/workflows/
│   └── keep_alive.yml           # Scheduled Playwright ping for Community Cloud
├── .streamlit/
│   ├── config.toml              # Tailwind-inspired Slate & Azure theme
│   ├── secrets.toml.example     # Snowflake credentials template
│   └── secrets.toml             # Live credentials (git-ignored)
├── scripts/
│   ├── generate_snowflake_keys.py      # RSA-2048 PKCS#8 key-pair generator
│   ├── keep_alive.py                   # Playwright Community Cloud wake/ping script
│   └── migrate_sheets_to_snowflake.py  # Idempotent Google Sheets -> Snowflake migration
├── sql/
│   └── snowflake_ddl.sql        # Warehouse, DB, schema, role, service user & tables
├── app.py                       # App entry point, router, and Setup Assistant
├── pages/
│   ├── login.py                 # Modern SaaS authentication & registration
│   ├── home.py                  # My Garage fleet management & spec cards
│   ├── expenses.py              # Fuel, Service & Misc transaction logger
│   └── dashboard.py             # Executive KPI metrics & Plotly charts
├── utils/
│   ├── __init__.py
│   ├── ui.py                    # Plus Jakarta Sans design system, badges & cards
│   ├── auth.py                  # User session & registration logic
│   ├── constants.py             # Table/column schemas, dropdown categories, currency (₹)
│   ├── helpers.py               # ID generator, date formatting, currency formatters
│   └── db.py                    # Snowflake connector wrapper, cache control & soft-delete
├── requirements.txt
├── .gitignore
└── README.md
```
