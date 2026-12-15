"""페이지 간 이동 (admin.py 에서 채움)"""
import streamlit as st

PAGES = {}


def go_daily(market, date):
    st.session_state["daily_mk"] = market
    st.session_state[f"daily_d_{market}"] = date
    if "daily" in PAGES:
        st.switch_page(PAGES["daily"])
