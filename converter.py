import time
from io import BytesIO

import pandas as pd
import requests
import streamlit as st
from sqlalchemy import create_engine

# ==========================================================
# PAGE CONFIG
# ==========================================================
st.set_page_config(
    page_title="SCEF Extractor",
    layout="wide"
)

# ==========================================================
# DATABASE
# ==========================================================
DB_FILE = "scef_data.db"
engine = create_engine(f"sqlite:///{DB_FILE}")

# ==========================================================
# CONFIGURATION
# ==========================================================
ORIGIN_URL = "https://azrpscefappgwst.scef.iasp.tgscloud.net"

CONFIG = {
    "Material Overview": {
        "title": "SCEF Material Overview",
        "endpoint": "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock",
        "table": "material_overview",
        "button": "Refresh Materials",
        "default_filter": {
            "name": "Availability status",
            "selected": ["At stock mini", "Missing", "OK"],
            "currentlyShown": 100,
        },
    },

    "MRP Review": {
        "title": "SCEF Planned Orders",
        "endpoint": "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/mrp/list",
        "table": "planned_orders",
        "button": "Refresh Planned Orders",
        "default_filter": {
            "name": "Planned Order Status",
            "selected": ["Opened"],
            "currentlyShown": 100,
        },
    },
}

# ==========================================================
# SESSION STATE
# ==========================================================
if "auth_token" not in st.session_state:
    st.session_state.auth_token = ""

# ==========================================================
# DATABASE FUNCTIONS
# ==========================================================
def save_to_database(df, table_name):

    df.to_sql(
        table_name,
        engine,
        if_exists="replace",
        index=False
    )


@st.cache_data(show_spinner=False)
def load_from_database(table_name):

    try:
        return pd.read_sql(
            f"SELECT * FROM {table_name}",
            engine
        )

    except Exception:
        return pd.DataFrame()


# ==========================================================
# API FUNCTIONS
# ==========================================================
def build_headers(token, origin, extra_key=None, extra_val=None):

    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": origin.rstrip("/"),
        "Referer": f"{origin.rstrip('/')}/",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
    }

    if extra_key and extra_val:
        headers[extra_key.strip()] = extra_val.strip()

    return headers


def fetch_paginated_data(
    url,
    headers,
    country,
    filters,
    page_size,
    page_limit,
    delay,
    title="records"
):

    session = requests.Session()

    all_records = []
    offset = 0
    pages = 0

    progress = st.progress(0)
    status = st.empty()

    while True:

        if page_limit > 0 and pages >= page_limit:
            break

        payload = {
            "apiName": None,
            "count": page_size,
            "country": country,
            "currentFilters": filters,
            "offset": offset,
            "sortColumn": None,
            "sortDirection":
