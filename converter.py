import math
import os
import time
import pandas as pd
import requests
import streamlit as st

CACHE_FILE = "scep_materials_cache.parquet"

st.set_page_config(page_title="SCEP Material Overview", layout="wide")
st.title("SCEP Material Overview Extractor")

# --- Sidebar: Configuration & Auth ---
with st.sidebar:
  st.header("API Configuration")
  api_url = st.text_input("API Endpoint URL", placeholder="https://...")
  auth_token = st.text_input("Bearer Token (or Cookie)", type="password")
  batch_size = st.number_input(
      "Rows per API Call", min_value=100, max_value=10000, value=2000, step=500
  )
  delay_sec = st.slider(
      "Delay between calls (sec)", 0.1, 2.0, 0.3, help="Prevents server overload"
  )
  force_refresh = st.button("Fetch Fresh Data from Portal", type="primary")


def fetch_all_materials(url, token, page_size, delay):
  headers = {
      "Authorization": f"Bearer {token}",  # Change to "Cookie": token if using cookies
      "Accept": "application/json",
      "Content-Type": "application/json",
  }

  all_records = []
  page = 1
  total_records = None

  progress_bar = st.progress(0)
  status_text = st.empty()

  while True:
    # Adjust parameter names to match your Network tab (e.g., page/limit, skip/top, offset/size)
    params = {"page": page, "pageSize": page_size}

    # NOTE: If your request in DevTools is a POST request, use requests.post(..., json=payload) instead
    response = requests.get(url, headers=headers, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()

    # Adjust these keys based on your JSON response structure
    items = payload.get("items", [])
    if total_records is None:
      total_records = payload.get("totalCount", 261770)

    if not items:
      break

    all_records.extend(items)

    # Update Streamlit UI progress
    total_pages = math.ceil(total_records / page_size)
    progress = min(page / max(total_pages, 1), 1.0)
    progress_bar.progress(progress)
    status_text.text(
        f"Fetched {len(all_records):,} / {total_records:,} rows (Page"
        f" {page}/{total_pages})..."
    )

    if len(all_records) >= total_records:
      break

    page += 1
    time.sleep(delay)

  status_text.success(f"Completed! Downloaded {len(all_records):,} records.")
  return pd.DataFrame(all_records)


# --- Main Execution Flow ---
if force_refresh:
  if not api_url or not auth_token:
    st.error("Please enter both the API Endpoint URL and your Token/Cookie.")
  else:
    try:
      df = fetch_all_materials(api_url, auth_token, batch_size, delay_sec)
      # Save locally as Parquet (fast compression for 260k+ rows)
      df.to_parquet(CACHE_FILE, index=False)
    except Exception as e:
      st.error(f"Error fetching data: {e}")

# Load from local cache if available
if os.path.exists(CACHE_FILE):
  df = pd.read_parquet(CACHE_FILE)
  st.caption(
      f"Loaded **{len(df):,}** rows from local cache (`{CACHE_FILE}`)."
  )

  # Quick Filter Example
  search_term = st.text_input(
      "Filter by Material Number or Description:", ""
  )
  if search_term:
    mask = df.astype(str).apply(
        lambda col: col.str.contains(search_term, case=False, na=False)
    ).any(axis=1)
    st.dataframe(df[mask], use_container_width=True)
  else:
    st.dataframe(df.head(1000), use_container_width=True)
    st.info("Showing first 1,000 rows for browser performance. Use search or export to inspect all rows.")
else:
  st.info(
      "No local data found. Paste your API URL and Token in the sidebar and click **Fetch Fresh Data from Portal**."
  )
