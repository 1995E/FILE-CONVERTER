import os
import time
import pandas as pd
import requests
import streamlit as st

active_tab = st.segmented_control(
    "Navigation Tabs",
    ["Material Overview", "MRP Review"],
    default="Material Overview"
)

if active_tab == "Material Overview":
    CACHE_FILE = "SCEF_materials_cache.parquet"
    DEFAULT_URL = "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock"
    D_origin_url = "https://azrpscefappgwst.scef.iasp.tgscloud.net"

    
    st.set_page_config(page_title="SCEF Material Overview", layout="wide")
    st.title("SCEF Material Overview Extractor")
    
    # --- Sidebar: Configuration & Auth ---
    with st.sidebar:
      st.header("API Configuration")
      api_url = st.text_input("API Endpoint URL", value=DEFAULT_URL)
      origin_url = st.text_input("Origin URL", value=D_origin_url)
      #origin_url = st.text_input(
          #"Origin / Portal URL (from Request Headers)",
          #value="https://azrpscefappgwweb.scef.iasp.tgscloud.net",
          #help="Check the 'Origin' header in DevTools and paste it here if different.",
      #)
      auth_token = st.text_input(
          "Bearer Token (without 'Bearer ' prefix)", type="password"
      )
      extra_header_name = st.text_input(
          "Extra Header Name (Optional)",
          placeholder="e.g., Ocp-Apim-Subscription-Key", 
      )
      extra_header_val = st.text_input(
          "Extra Header Value (Optional)", type="password"
      )
      
      country = st.text_input("Country", value="Angola")
      apply_default_filter = st.checkbox(
          "Filter by Availability Status (At stock mini, Missing, OK)",
          value=False,
      )
      batch_size = st.number_input(
          "Rows per API Call (count)",
          min_value=25,
          max_value=300000,
          value=500,
          step=100,
      )
      max_pages = st.number_input(
          "Max Pages to Load (0 = All pages)",
          min_value=0,
          max_value=300000,
          value=5,
          step=1,
          help="Set to 0 to download everything, or set a page limit for quick testing.",
      )
      delay_sec = st.slider(
          "Delay between calls (sec)", 0.1, 2.0, 0.3
      )
      force_refresh = st.button("Fetch Fresh Data from Portal", type="primary")
    
    
    def fetch_all_materials(
        url,
        origin,
        token,
        extra_key,
        extra_val,
        country_name,
        use_status_filter,
        page_size,
        page_limit,
        delay,
    ):
      headers = {
          "Authorization": f"Bearer {token.strip()}",
          "Accept": "application/json, text/plain, */*",
          "Content-Type": "application/json",
          "Origin": origin.strip().rstrip("/"),
          "Referer": f"{origin.strip().rstrip('/')}/",
          "User-Agent": (
              "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
          ),
      }
    
      if extra_key.strip() and extra_val.strip():
        headers[extra_key.strip()] = extra_val.strip()
    
      filters = []
      if use_status_filter:
        filters = [{
            "name": "Availability status",
            "selected": ["At stock mini", "Missing", "OK"],
            "currentlyShown": 100,
        }]
    
      all_records = []
      offset = 0
      pages_fetched = 0
      estimated_total = (
          page_limit * page_size if page_limit > 0 else 261770
      )
    
      progress_bar = st.progress(0)
      status_text = st.empty()
    
      while True:
        if page_limit > 0 and pages_fetched >= page_limit:
          break
    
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
    
        if not response.ok:
          raise requests.exceptions.HTTPError(
              f"{response.status_code} {response.reason} | Server Response: {response.text}",
              response=response,
          )
    
        data = response.json()
    
        if isinstance(data, list):
          items = data
        elif isinstance(data, dict):
          items = data.get("items") or data.get("data") or data.get("results") or []
        else:
          items = []
    
        if not items:
          break
    
        all_records.extend(items)
        pages_fetched += 1
    
        progress = min(len(all_records) / max(estimated_total, 1), 0.99)
        progress_bar.progress(progress)
        limit_label = f"/{page_limit}" if page_limit > 0 else ""
        status_text.text(
            f"Page {pages_fetched}{limit_label} | Fetched {len(all_records):,} rows (Offset: {offset:,})..."
        )
    
        if len(items) < page_size:
          break
    
        offset += page_size
        time.sleep(delay)
    
      progress_bar.progress(1.0)
      status_text.success(
          f"Completed! Downloaded {len(all_records):,} records across {pages_fetched} page(s)."
      )
      return pd.DataFrame(all_records)
    
    
    # --- Main Execution Flow ---
    if force_refresh:
      if not api_url or not auth_token:
        st.error("Please enter both the API Endpoint URL and your Bearer Token.")
      else:
        try:
          df = fetch_all_materials(
              api_url,
              origin_url,
              auth_token,
              extra_header_name,
              extra_header_val,
              country,
              apply_default_filter,
              batch_size,
              max_pages,
              delay_sec,
          )
          df.to_parquet(CACHE_FILE, index=False)
        except Exception as e:
          st.error(f"Error fetching data: {e}")
    
    # Load from local cache if available
    if os.path.exists(CACHE_FILE):
      df = pd.read_parquet(CACHE_FILE)
      st.caption(
          f"Loaded **{len(df):,}** rows from local cache (`{CACHE_FILE}`)."
      )
    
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
elif active_tab == "MRP Review":
    
    CACHE_FILE = "scep_planned_orders_cache.parquet"
    DEFAULT_URL = "https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/mrp/list"  # Replace with exact URL from DevTools Network tab
    DEFAULT_ORIGIN_URL = "https://azrpscefappgwst.scef.iasp.tgscloud.net"
    
    st.set_page_config(page_title="SCEP Planned Orders Extractor", layout="wide")
    st.title("SCEP Planned Orders Extractor")
    
    # --- Sidebar: Configuration & Auth ---
    with st.sidebar:
      st.header("API Configuration")
      api_url = st.text_input(
          "Planned Orders API Endpoint URL",
          value=DEFAULT_URL,
          help="Check DevTools (F12 -> Network -> Fetch/XHR) on the Planned Orders page for the exact endpoint URL.",
      )
      origin_url = st.text_input(
          "Origin / Portal URL (from Request Headers)",
          value= DEFAULT_ORIGIN_URL,
      )
      auth_token = st.text_input(
          "Bearer Token (without 'Bearer ' prefix)", type="password"
      )
      extra_header_name = st.text_input(
          "Extra Header Name (Optional)",
          placeholder="e.g., Ocp-Apim-Subscription-Key",
      )
      extra_header_val = st.text_input(
          "Extra Header Value (Optional)", type="password"
      )
      country = st.text_input("Country", value="Angola")
      only_opened_orders = st.checkbox(
          "Filter by Planned Order Status = 'Opened'",
          value=False,
          help="Enable if you only want open planned orders.",
      )
      batch_size = st.number_input(
          "Rows per API Call (count)",
          min_value=25,
          max_value=5000,
          value=500,
          step=100,
      )
      max_pages = st.number_input(
          "Max Pages to Load (0 = All pages)",
          min_value=0,
          max_value=10000,
          value=5,
          step=1,
          help="Set to 0 to download everything, or set a page limit for quick testing.",
      )
      delay_sec = st.slider("Delay between calls (sec)", 0.1, 2.0, 0.3)
      force_refresh = st.button("Fetch Fresh Planned Orders", type="primary")
    
    
    def fetch_planned_orders(
        url,
        origin,
        token,
        extra_key,
        extra_val,
        country_name,
        filter_opened,
        page_size,
        page_limit,
        delay,
    ):
      headers = {
          "Authorization": f"Bearer {token.strip()}",
          "Accept": "application/json, text/plain, */*",
          "Content-Type": "application/json",
          "Origin": origin.strip().rstrip("/"),
          "Referer": f"{origin.strip().rstrip('/')}/",
          "User-Agent": (
              "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
          ),
      }
    
      if extra_key.strip() and extra_val.strip():
        headers[extra_key.strip()] = extra_val.strip()
    
      filters = []
      if filter_opened:
        filters = [{
            "name": "Planned Order Status",
            "selected": ["Opened"],
            "currentlyShown": 100,
        }]
    
      all_records = []
      offset = 0
      pages_fetched = 0
      estimated_total = page_limit * page_size if page_limit > 0 else 50000
    
      progress_bar = st.progress(0)
      status_text = st.empty()
    
      while True:
        if page_limit > 0 and pages_fetched >= page_limit:
          break
    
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
    
        if not response.ok:
          raise requests.exceptions.HTTPError(
              f"{response.status_code} {response.reason} | Server Response: {response.text}",
              response=response,
          )
    
        data = response.json()
    
        if isinstance(data, list):
          items = data
        elif isinstance(data, dict):
          items = data.get("items") or data.get("data") or data.get("results") or []
        else:
          items = []
    
        if not items:
          break
    
        all_records.extend(items)
        pages_fetched += 1
    
        progress = min(len(all_records) / max(estimated_total, 1), 0.99)
        progress_bar.progress(progress)
        limit_label = f"/{page_limit}" if page_limit > 0 else ""
        status_text.text(
            f"Page {pages_fetched}{limit_label} | Fetched {len(all_records):,} rows (Offset: {offset:,})..."
        )
    
        if len(items) < page_size:
          break
    
        offset += page_size
        time.sleep(delay)
    
      progress_bar.progress(1.0)
      status_text.success(
          f"Completed! Downloaded {len(all_records):,} planned order(s) across {pages_fetched} page(s)."
      )
      return pd.DataFrame(all_records)
    
    
    # --- Main Execution Flow ---
    if force_refresh:
      if not api_url or not auth_token:
        st.error(
            "Please enter both the Planned Orders API Endpoint URL and your Bearer Token."
        )
      else:
        try:
          df = fetch_planned_orders(
              api_url,
              origin_url,
              auth_token,
              extra_header_name,
              extra_header_val,
              country,
              only_opened_orders,
              batch_size,
              max_pages,
              delay_sec,
          )
          df.to_parquet(CACHE_FILE, index=False)
        except Exception as e:
          st.error(f"Error fetching data: {e}")
    
    # Load from local cache if available
    if os.path.exists(CACHE_FILE):
      df = pd.read_parquet(CACHE_FILE)
      st.caption(
          f"Loaded **{len(df):,}** planned order rows from local cache (`{CACHE_FILE}`)."
      )
    
      # Search & Filter Controls matching the Planned Orders screen
      col1, col2 = st.columns([2, 1])
      with col1:
        search_term = st.text_input(
            "Search by Planned Order N°, Material N°, Description, or Plant:", ""
        )
      with col2:
        # Auto-detect recommendation column if present in the JSON response
        rec_cols = [c for c in df.columns if "recommend" in c.lower()]
        selected_rec = "All"
        if rec_cols:
          rec_col = rec_cols[0]
          options = ["All"] + sorted(df[rec_col].dropna().astype(str).unique().tolist())
          selected_rec = st.selectbox("Filter by Recommendation:", options)
    
      filtered_df = df.copy()
      if selected_rec != "All" and rec_cols:
        filtered_df = filtered_df[filtered_df[rec_cols[0]].astype(str) == selected_rec]
    
      if search_term:
        mask = (
            filtered_df.astype(str)
            .apply(lambda col: col.str.contains(search_term, case=False, na=False))
            .any(axis=1)
        )
        filtered_df = filtered_df[mask]
    
      st.dataframe(filtered_df.head(1000), use_container_width=True)
      if len(filtered_df) > 1000:
        st.info(
            f"Showing first 1,000 of {len(filtered_df):,} matching rows for browser performance."
        )
    else:
      st.info(
          "No local Planned Orders data found. Paste the Planned Orders API URL and your fresh Bearer Token in the sidebar, then click **Fetch Fresh Planned Orders**."
      )
    
        
        
