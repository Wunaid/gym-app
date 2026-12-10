import datetime as dt
import json
from pathlib import Path

import streamlit as st

FILE = Path("bookings.json")
# Sample data: replace with your real trainers and classes
SERVICES = [
    # name, type, with, minutes, price, spots, weekdays (0=Mon), times
    ("Personal training", "Training", "Alex", 60, 40, 1, [0, 1, 2, 3, 4], ["09:00", "11:00", "17:00"]),
    ("Form check", "Training", "Sam", 30, 20, 1, [1, 3, 5], ["10:00", "16:00"]),
    ("HIIT class", "Class", "Sam", 45, 12, 12, [0, 2, 4], ["07:00", "18:00"]),
    ("Yoga class", "Class", "Mia", 60, 10, 15, [1, 3, 5, 6], ["08:00", "19:00"]),
]


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(items):
    FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


st.title("Book a session")
name = st.text_input("Your name").strip()
c1, c2 = st.columns(2)
day = c1.date_input("Date", dt.date.today(), min_value=dt.date.today())
kind = c2.radio("Show", ["All", "Training", "Class"], horizontal=True)
bookings = load()
if "message" in st.session_state:
    st.success(st.session_state.pop("message"))

shown = 0
for title, group, coach, mins, price, spots, days, times in SERVICES:
    if day.weekday() not in days or kind not in ("All", group):
        continue
    shown += 1
    with st.container(border=True):
        st.subheader(title)
        st.write(f"With {coach}, {mins} minutes, ${price}")
        for col, time in zip(st.columns(4), times):
            slot = {"service": title, "date": str(day), "time": time}
            taken = [b for b in bookings if all(b[k] == v for k, v in slot.items())]
            left = spots - len(taken)
            mine = any(b["name"].lower() == name.lower() for b in taken)
            past = dt.datetime.combine(day, dt.time.fromisoformat(time)) <= dt.datetime.now()
            label = f"{time} (booked)" if mine else f"{time} (full)" if left < 1 else time
            if col.button(label, key=f"{title}{day}{time}", disabled=mine or past or left < 1):
                if not name:
                    st.warning("Enter your name first.")
                else:
                    save(bookings + [{**slot, "name": name}])
                    st.session_state["message"] = f"Booked {title} on {day} at {time}."
                    st.rerun()
            if spots > 1:
                col.caption(f"{left} spots left")
if not shown:
    st.info("Nothing on this day. Pick another date.")

st.header("My bookings")
if not name:
    st.caption("Enter your name to see your bookings.")
for i, b in enumerate(bookings):
    if name and b["name"].lower() == name.lower() and b["date"] >= str(dt.date.today()):
        a, c = st.columns([4, 1])
        a.write(f"{b['service']}, {b['date']} at {b['time']}")
        if c.button("Cancel", key=f"cancel{i}"):
            save(bookings[:i] + bookings[i + 1:])
            st.rerun()
