import pandas as pd
import requests
import streamlit as st

st.header("hello!\n This is a connection test")
@st.cache_data(ttl=3600)
def fetch_scep_data(https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock, bearer_token):
  headers = {
      "Authorization": f"Bearer {bearer_token}",
      "Accept": "application/json",
  }
  params = {"page": 1, "itemsPerPage": 500}  # Adjust based on API payload
  response = requests.get(https://azrpscefappgwweb.scef.iasp.tgscloud.net/api/v1/material/availability-on-stock, headers=headers, params=params)
  response.raise_for_status()
  data = response.json()
  # Adjust key based on actual JSON structure (e.g., data['items'] or data['results'])
  return pd.DataFrame(data["items"])
