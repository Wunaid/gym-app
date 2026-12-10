import datetime as dt
import time
from pathlib import Path

import pandas as pd
import streamlit as st

FILE = Path("workouts.csv")
COLS = ["date", "exercise", "sets", "reps", "kg"]

st.title("My progress")
log = pd.read_csv(FILE) if FILE.exists() else pd.DataFrame(columns=COLS)
tab_log, tab_stats, tab_timer = st.tabs(["Log a workout", "Progress", "Rest timer"])

with tab_log:
    planned = [b["exercise"]["name"] for b in st.session_state.get("plan", [])
               if b["section"] == "Strength" and b["exercise"]]
    pick = st.selectbox("From today's plan", ["Type my own"] + planned)
    with st.form("add", clear_on_submit=True):
        own = st.text_input("Exercise name (if typing your own)")
        a, b, c = st.columns(3)
        sets = a.number_input("Sets", 1, 20, 3)
        reps = b.number_input("Reps", 1, 100, 10)
        kg = c.number_input("Weight (kg, 0 for body weight)", 0.0, 500.0, 0.0, 2.5)
        date = st.date_input("Date", dt.date.today(), max_value=dt.date.today())
        if st.form_submit_button("Save workout", type="primary"):
            name = own.strip() if pick == "Type my own" else pick
            if name:
                log.loc[len(log)] = [str(date), name, sets, reps, kg]
                log.to_csv(FILE, index=False)
                st.success(f"Saved {name}.")
            else:
                st.warning("Enter an exercise name.")

with tab_stats:
    if log.empty:
        st.info("Save your first workout to see progress here.")
    else:
        dates = pd.to_datetime(log["date"]).dt.date
        week = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
        a, b, c = st.columns(3)
        a.metric("Days trained this week", dates[dates >= week].nunique())
        b.metric("Total days trained", dates.nunique())
        c.metric("Total sets", int(log["sets"].sum()))
        name = st.selectbox("Exercise", sorted(log["exercise"].unique()))
        one = log[log["exercise"] == name]
        value = "kg" if one["kg"].max() > 0 else "reps"
        st.metric("Personal best", f"{one[value].max():g} {value}")
        st.line_chart(one.groupby("date")[value].max())
        st.dataframe(log.sort_values("date", ascending=False), hide_index=True)
        st.download_button("Download my log", log.to_csv(index=False), "workouts.csv")
        if st.button("Delete last saved entry"):
            log.iloc[:-1].to_csv(FILE, index=False)
            st.rerun()

with tab_timer:
    seconds = st.select_slider("Rest (seconds)", [30, 45, 60, 90, 120, 180], 90)
    if st.button("Start rest"):
        bar = st.progress(0.0)
        for s in range(seconds):
            bar.progress(s / seconds, text=f"{seconds - s} seconds left")
            time.sleep(1)
        bar.progress(1.0, text="Rest over. Next set!")
