import math
import os
import time
import pandas as pd
import requests
import streamlit as st

CACHE_FILE = "scep_materials_cache.parquet"
DEFAULT_URL = "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock"

st.set_page_config(page_title="SCEP Material Overview", layout="wide")
st.title("SCEP Material Overview Extractor")

# --- Sidebar: Configuration & Auth ---
with st.sidebar:
  st.header("API Configuration")
  api_url = st.text_input("API Endpoint URL", value=DEFAULT_URL)
  auth_token = st.text_input(
      "Bearer Token (without 'Bearer ' prefix)", type="password"
  )
  country = st.text_input("Country", value="Angola")
  apply_default_filter = st.checkbox(
      "Filter by Availability Status (At stock mini, Missing, OK)",
      value=False,
      help="Uncheck to pull all rows without status filtering.",
  )
  batch_size = st.number_input(
      "Rows per API Call (count)",
      min_value=25,
      max_value=10000,
      value=2000,
      step=500,
  )
  delay_sec = st.slider(
      "Delay between calls (sec)",
      0.1,
      2.0,
      0.3,
      help="Prevents server overload",
  )
  force_refresh = st.button("Fetch Fresh Data from Portal", type="primary")


def fetch_all_materials(
    url, token, country_name, use_status_filter, page_size, delay
):
  headers = {
      "Authorization": f"Bearer {token.strip()}",
      "Accept": "application/json, text/plain, */*",
      "Content-Type": "application/json",
  }

  filters = []
  if use_status_filter:
    filters = [{
        "name": "Availability status",
        "selected": ["At stock mini", "Missing", "OK"],
        "currentlyShown": 100,
    }]

  all_records = []
  offset = 0
  estimated_total = 261770  # Used for progress bar estimation

  progress_bar = st.progress(0)
  status_text = st.empty()

  while True:
    payload = {
        "apiName": None,
        "count": page_size,
        "country": country_name,
        "currentFilters": filters,
        "offset": offset,
        "sortColumn": None,
        "sortDirection": None,
        "viewName": None,
    }

    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()

    # The Preview tab shows the response is a direct JSON list of objects
    if isinstance(data, list):
      items = data
    elif isinstance(data, dict):
      items = data.get("items") or data.get("data") or data.get("results") or []
    else:
      items = []

    if not items:
      break

    all_records.extend(items)

    # Update Streamlit UI progress
    progress = min(len(all_records) / max(estimated_total, 1), 0.99)
    progress_bar.progress(progress)
    status_text.text(
        f"Fetched {len(all_records):,} rows (Offset: {offset:,})..."
    )

    # Stop when the server returns fewer rows than requested (final page reached)
    if len(items) < page_size:
      break

    offset += page_size
    time.sleep(delay)

  progress_bar.progress(1.0)
  status_text.success(f"Completed! Downloaded {len(all_records):,} records.")
  return pd.DataFrame(all_records)


# --- Main Execution Flow ---
if force_refresh:
  if not api_url or not auth_token:
    st.error("Please enter both the API Endpoint URL and your Bearer Token.")
  else:
    try:
      df = fetch_all_materials(
          api_url,
          auth_token,
          country,
          apply_default_filter,
          batch_size,
          delay_sec,
      )
      df.to_parquet(CACHE_FILE, index=False)
    except requests.exceptions.HTTPError as http_err:
      st.error(
          f"HTTP Error: {http_err}\n\n"
          "**Tip:** If you see 401 or 403, grab a fresh Bearer token from DevTools "
          "or lower 'Rows per API Call' (e.g., to 500 or 1000) in case the server caps page size."
      )
    except Exception as e:
      st.error(f"Error fetching data: {e}")

# Load from local cache if available
if os.path.exists(CACHE_FILE):
  df = pd.read_parquet(CACHE_FILE)
  st.caption(
      f"Loaded **{len(df):,}** rows from local cache (`{CACHE_FILE}`)."
  )

  # Quick Filter Example
  search_term = st.text_input("Filter by Material Number or Description:", "")
  if search_term:
    mask = (
        df.astype(str)
        .apply(lambda col: col.str.contains(search_term, case=False, na=False))
        .any(axis=1)
    )
    st.dataframe(df[mask], use_container_width=True)
  else:
    st.dataframe(df.head(1000), use_container_width=True)
    st.info(
        "Showing first 1,000 rows for browser performance. Use search to filter across all rows."
    )
else:
  st.info(
      "No local data found. Paste your fresh Bearer Token in the sidebar and click **Fetch Fresh Data from Portal**."
  )
