import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from nsepython import nse_quote, nse_fetch_hist
from datetime import datetime, timedelta
from streamlit_autorefresh import st_autorefresh

# --- Page Config ---
st.set_page_config(page_title="NSE Zone Scanner", layout="wide")
st.title("📊 NSE Zone Scanner")

# --- Auto-refresh ---
default_refresh = 30
st_autorefresh(interval=default_refresh*1000, limit=None, key="auto_refresh")

# --- Stock Categories ---
categories = {
    "NIFTY50": ["RELIANCE","TCS","HDFCBANK","INFY","ICICIBANK","SBIN","KOTAKBANK","LT"],
    "NIFTY100": ["ADANIPORTS","ASIANPAINT","BAJAJ-AUTO","BHARTIARTL"],
    "NIFTY200": ["BAJAJFINSV","CIPLA","DRREDDY","HCLTECH"],
    "NIFTY500": ["ACC","APOLLOHOSP","BHEL","HINDALCO"]
}

# --- Centre Controls ---
st.markdown("<h3 style='text-align: center;'>Settings</h3>", unsafe_allow_html=True)
col1, col2, col3, col4 = st.columns(4)
with col1:
    timeframe = st.selectbox("Timeframe", ["1m","5m","15m","75m","125m","1h","2h","4h",
                                           "daily","weekly","quarterly","half-yearly","yearly"], index=1)
with col2:
    zone_type = st.multiselect("Zone Type", ["Supply","Demand","Both"], default=["Both"])
with col3:
    fresh_option = st.radio("Zone Status", ["Fresh","Tested","All"], index=0)
with col4:
    refresh_interval = st.number_input("Refresh Interval (seconds)", 5, 300, default_refresh)

# --- Stock Category Buttons ---
st.markdown("<h4 style='text-align: center;'>Select Stock Category</h4>", unsafe_allow_html=True)
cat_col1, cat_col2, cat_col3, cat_col4 = st.columns(4)
selected_category = None
with cat_col1:
    if st.button("NIFTY50"): selected_category = "NIFTY50"
with cat_col2:
    if st.button("NIFTY100"): selected_category = "NIFTY100"
with cat_col3:
    if st.button("NIFTY200"): selected_category = "NIFTY200"
with cat_col4:
    if st.button("NIFTY500"): selected_category = "NIFTY500"

if selected_category is None:
    selected_category = "NIFTY50"

# --- Stock multiselect ---
stocks_in_cat = categories[selected_category]
selected_assets = st.multiselect(f"Select Stocks ({selected_category})", stocks_in_cat, default=stocks_in_cat[:5])

# --- Helper Functions ---
def aggregate_long_term(df_daily, timeframe):
    if timeframe=="weekly":
        return df_daily.resample("W").agg({"Open":"first","High":"max","Low":"min","Close":"last"})
    elif timeframe=="quarterly":
        return df_daily.resample("Q").agg({"Open":"first","High":"max","Low":"min","Close":"last"})
    elif timeframe=="half-yearly":
        return df_daily.resample("2Q").agg({"Open":"first","High":"max","Low":"min","Close":"last"})
    elif timeframe=="yearly":
        return df_daily.resample("Y").agg({"Open":"first","High":"max","Low":"min","Close":"last"})
    return df_daily

def get_latest_candle(symbol, timeframe):
    try:
        intraday_map = {"1m":"1m","5m":"5m","15m":"15m","75m":"75m","125m":"125m",
                        "1h":"60m","2h":"120m","4h":"240m"}
        if timeframe in intraday_map:
            df = nse_fetch_hist(symbol, intraday_map[timeframe], days=1)
            if df.empty:
                return None
            last = df.iloc[-1]
            return {"time": pd.to_datetime(last.name), "open": last["Open"], 
                    "high": last["High"], "low": last["Low"], "close": last["Close"]}
        else:
            # Fetch daily historical OHLC
            df_daily = nse_fetch_hist(symbol, "1d", days=365*5)
            if df_daily.empty:
                quote = nse_quote(symbol)
                candle = {
                    "time": datetime.now(),
                    "open": float(quote['open']),
                    "high": float(quote['dayHigh']),
                    "low": float(quote['dayLow']),
                    "close": float(quote['lastPrice'])
                }
                return candle
            df_long = aggregate_long_term(df_daily, timeframe)
            last = df_long.iloc[-1]
            return {"time": pd.to_datetime(last.name), "open": last["Open"], 
                    "high": last["High"], "low": last["Low"], "close": last["Close"]}
    except Exception as e:
        st.warning(f"Could not fetch data for {symbol}: {e}")
        return None

def detect_zone(candle):
    body = abs(candle["close"]-candle["open"])
    range_ = candle["high"]-candle["low"]
    if range_ == 0:
        return None
    if body / range_ < 0.2:
        return "Demand" if candle["close"] > candle["open"] else "Supply"
    return None

# --- Scan Stocks ---
zones = []
for asset in selected_assets:
    candle = get_latest_candle(asset, timeframe)
    if candle:
        z_type = detect_zone(candle)
        if z_type:
            zones.append({
                "pair": asset,
                "time": candle["time"],
                "high": candle["high"],
                "low": candle["low"],
                "zone_type": z_type,
                "fresh": True,
                "distance": round(abs(candle["close"] - candle["high"]), 2)
            })

df_zones = pd.DataFrame(zones)
for col in ["pair","time","high","low","zone_type","fresh","distance"]:
    if col not in df_zones.columns:
        df_zones[col] = pd.Series(dtype="object")

# --- Apply Filters ---
if zone_type and "Both" not in zone_type:
    df_zones = df_zones[df_zones["zone_type"].isin(zone_type)]
if fresh_option == "Fresh":
    df_zones = df_zones[df_zones["fresh"]==True]
elif fresh_option == "Tested":
    df_zones = df_zones[df_zones["fresh"]==False]

# --- Display Table ---
st.subheader("Latest Detected Zones")
if df_zones.empty:
    st.info("No zones detected yet.")
else:
    st.dataframe(df_zones.tail(20))

# --- Plot Zones ---
if not df_zones.empty:
    fig = go.Figure()
    for _, row in df_zones.iterrows():
        color = "Green" if row["zone_type"]=="Demand" else "Red"
        opacity = 0.5 if row["fresh"] else 0.2
        x0 = pd.to_datetime(row["time"])
        x1 = datetime.now()
        fig.add_shape(
            type="rect",
            x0=x0,
            x1=x1,
            y0=row["low"],
            y1=row["high"],
            line=dict(color=color),
            fillcolor=color,
            opacity=opacity
        )
    fig.update_xaxes(type="date")
    st.plotly_chart(fig)
