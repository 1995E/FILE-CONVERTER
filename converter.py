import os
import time
from io import BytesIO

import pandas as pd
import requests
import streamlit as st

# ==========================================================
# PAGE CONFIG
# ==========================================================
st.set_page_config(
    page_title="SCEF Extractor",
    layout="wide"
)

# ==========================================================
# CONFIGURATION
# ==========================================================
ORIGIN_URL = "https://azrpscefappgwst.scef.iasp.tgscloud.net"

CONFIG = {
    "Material Overview": {
        "title": "SCEF Material Overview",
        "endpoint": "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock",
        "cache": "scef_materials_cache.parquet",
        "button": "Fetch Fresh Materials",
        "default_filter": {
            "name": "Availability status",
            "selected": ["At stock mini", "Missing", "OK"],
            "currentlyShown": 100,
        },
    },

    "MRP Review": {
        "title": "SCEF Planned Orders",
        "endpoint": "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/mrp/list",
        "cache": "scef_planned_orders_cache.parquet",
        "button": "Fetch Fresh Planned Orders",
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
# UTILITY FUNCTIONS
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


@st.cache_data(show_spinner=False)
def load_cache(cache_file):
    if os.path.exists(cache_file):
        return pd.read_parquet(cache_file)

    return pd.DataFrame()


def save_cache(df, cache_file):
    df.to_parquet(cache_file, index=False)


def global_search(df, search_term):

    if not search_term:
        return df

    mask = (
        df.astype(str)
        .agg(" ".join, axis=1)
        .str.contains(search_term, case=False, na=False)
    )

    return df.loc[mask]


def create_excel_download(df, filename):

    buffer = BytesIO()

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)

    st.download_button(
        "📥 Download Excel",
        data=buffer.getvalue(),
        file_name=filename,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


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

    progress_bar = st.progress(0)
    status_placeholder = st.empty()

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
            "sortDirection": None,
            "viewName": None,
        }

        response = session.post(
            url,
            headers=headers,
            json=payload,
            timeout=60,
        )

        response.raise_for_status()

        data = response.json()

        if isinstance(data, list):
            items = data

        elif isinstance(data, dict):
            items = (
                data.get("items")
                or data.get("data")
                or data.get("results")
                or []
            )

        else:
            items = []

        if not items:
            break

        all_records.extend(items)

        pages += 1

        status_placeholder.text(
            f"Page {pages:,} | Downloaded {len(all_records):,} {title}"
        )

        progress_bar.progress(
            min(0.99, pages / max(page_limit, pages + 1))
        )

        if len(items) < page_size:
            break

        offset += page_size

        time.sleep(delay)

    progress_bar.progress(1.0)

    status_placeholder.success(
        f"✅ Completed. Downloaded {len(all_records):,} {title}"
    )

    return pd.DataFrame(all_records)


# ==========================================================
# NAVIGATION
# ==========================================================
active_tab = st.segmented_control(
    "Navigation Tabs",
    ["Material Overview", "MRP Review"],
    default="Material Overview",
)

cfg = CONFIG[active_tab]

st.title(cfg["title"])

# ==========================================================
# SIDEBAR
# ==========================================================
with st.sidebar:

    st.header("API Configuration")

    api_url = st.text_input(
        "API Endpoint URL",
        value=cfg["endpoint"]
    )

    origin_url = st.text_input(
        "Origin URL",
        value=ORIGIN_URL
    )

    auth_token = st.text_input(
        "Bearer Token",
        value=st.session_state.auth_token,
        type="password"
    )

    st.session_state.auth_token = auth_token

    extra_header_name = st.text_input(
        "Extra Header Name (Optional)",
        placeholder="e.g. Ocp-Apim-Subscription-Key"
    )

    extra_header_val = st.text_input(
        "Extra Header Value (Optional)",
        type="password"
    )

    country = st.text_input(
        "Country",
        value="Angola"
    )

    enable_default_filter = st.checkbox(
        "Apply Default Filter",
        value=False
    )

    batch_size = st.number_input(
        "Rows per API Call",
        min_value=25,
        max_value=300000,
        value=500,
        step=100,
    )

    max_pages = st.number_input(
        "Max Pages (0 = All)",
        min_value=0,
        max_value=100000,
        value=5,
        step=1,
    )

    delay_sec = st.slider(
        "Delay Between Calls",
        0.1,
        2.0,
        0.3,
    )

    force_refresh = st.button(
        cfg["button"],
        type="primary"
    )

# ==========================================================
# FETCH DATA
# ==========================================================
if force_refresh:

    if not auth_token:

        st.error("Please provide a valid Bearer Token.")

    else:

        filters = []

        if enable_default_filter:
            filters = [cfg["default_filter"]]

        headers = build_headers(
            auth_token,
            origin_url,
            extra_header_name,
            extra_header_val
        )

        try:

            fresh_df = fetch_paginated_data(
                url=api_url,
                headers=headers,
                country=country,
                filters=filters,
                page_size=batch_size,
                page_limit=max_pages,
                delay=delay_sec,
                title=active_tab.lower(),
            )

            save_cache(
                fresh_df,
                cfg["cache"]
            )

            st.success(
                f"Saved {len(fresh_df):,} rows into cache."
            )

            st.cache_data.clear()

        except Exception as e:

            st.exception(e)

# ==========================================================
# LOAD CACHE
# ==========================================================
df = load_cache(cfg["cache"])

# ==========================================================
# DISPLAY DATA
# ==========================================================
if not df.empty:

    st.caption(
        f"Loaded {len(df):,} rows from cache."
    )

    col1, col2 = st.columns([3, 1])

    with col1:

        search_term = st.text_input(
            "Search All Columns"
        )

    with col2:

        if active_tab == "MRP Review":

            rec_cols = [
                c
                for c in df.columns
                if "recommend" in c.lower()
            ]

            recommendation = "All"

            if rec_cols:

                recommendation = st.selectbox(
                    "Recommendation",
                    ["All"]
                    + sorted(
                        df[rec_cols[0]]
                        .dropna()
                        .astype(str)
                        .unique()
                        .tolist()
                    )
                )
        else:
            recommendation = "All"

    filtered_df = df.copy()

    if (
        active_tab == "MRP Review"
        and recommendation != "All"
        and len(rec_cols) > 0
    ):
        filtered_df = filtered_df[
            filtered_df[rec_cols[0]].astype(str)
            == recommendation
        ]

    filtered_df = global_search(
        filtered_df,
        search_term
    )

    # Metrics
    m1, m2 = st.columns(2)

    with m1:
        st.metric(
            "Total Rows",
            f"{len(filtered_df):,}"
        )

    with m2:
        st.metric(
            "Columns",
            len(filtered_df.columns)
        )

    create_excel_download(
        filtered_df,
        f"{active_tab.replace(' ', '_')}.xlsx"
    )

    st.dataframe(
        filtered_df.head(1000),
        use_container_width=True,
        height=650,
    )

    if len(filtered_df) > 1000:

        st.info(
            f"Showing first 1,000 rows out of "
            f"{len(filtered_df):,} matching rows."
        )

else:

    st.info(
        "No cached data found. "
        "Enter your Bearer Token and click Fetch."
    )
