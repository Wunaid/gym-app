import json
import random
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import requests
import streamlit as st
from openai import OpenAI

RAW = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main"
client = OpenAI(base_url="http://127.0.0.1:1234/v1", api_key="lm-studio")

FOCUS = {
    "Full body": ["quadriceps", "chest", "lats", "shoulders", "hamstrings", "abdominals", "glutes", "biceps", "triceps"],
    "Upper body": ["chest", "lats", "shoulders", "middle back", "biceps", "triceps"],
    "Lower body": ["quadriceps", "hamstrings", "glutes", "calves", "adductors", "abductors"],
    "Push (chest, shoulders, triceps)": ["chest", "shoulders", "triceps"],
    "Pull (back, biceps)": ["lats", "middle back", "biceps", "traps"],
    "Core": ["abdominals", "lower back"],
}
GOALS = {
    "Muscle gain": dict(sets=3, reps="8-12", rest=90, cardio=0.0),
    "Fat loss": dict(sets=3, reps="12-15", rest=45, cardio=0.25),
    "Endurance": dict(sets=2, reps="15-20", rest=30, cardio=0.35),
}
LEVELS = {
    "beginner": {"beginner"},
    "intermediate": {"beginner", "intermediate"},
    "expert": {"beginner", "intermediate", "expert"},
}
EQUIPMENT = ["body only", "dumbbell", "barbell", "machine", "cable", "kettlebells",
             "bands", "e-z curl bar", "medicine ball", "exercise ball", "foam roll", "other"]
ACTIVITY = {"Mostly sitting": 1.2, "Lightly active": 1.375, "Moderately active": 1.55, "Very active": 1.725}

# ---- events ----
EVENTS_FILE = Path("events.json")
EVENT_TYPES = {
    "Sunrise HIIT": ("Fast, high-energy intervals to wake you up.", 40),
    "Yoga Flow": ("Slow stretching and breathing for all levels.", 60),
    "Strength Workshop": ("Learn squat, deadlift and press technique with a coach.", 75),
    "Spin Challenge": ("Music-driven indoor cycling session.", 45),
    "Boxing Basics": ("Pad work and footwork, no experience needed.", 50),
    "Park Boot Camp": ("Outdoor circuits with bodyweight and bands.", 55),
    "Mobility Clinic": ("Fix tight hips and shoulders with guided drills.", 45),
    "Partner Workout": ("Bring a friend and train in pairs.", 50),
    "Core Blast": ("A focused abs and lower-back session.", 30),
    "Fun Run 5K": ("Easy social run, all paces welcome.", 40),
}
LOCATIONS = ["Main Studio", "Outdoor Park", "Rooftop Terrace", "Weights Floor", "Cycle Room"]
COACHES = ["Alex", "Sam", "Priya", "Marco", "Lena", "Jordan"]
START_HOURS = [7, 9, 12, 17, 18, 19]

CSS = """<style>
.stApp, [data-testid="stHeader"], [data-testid="stSidebar"] {background:#000;}
[data-testid="stSidebar"] {border-right:1px solid #262626;}
.block-container {max-width:1000px;}
.stTabs [data-baseweb="tab"] p {font-size:1.05rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#333;}
html, body, .stApp, .stApp p, .stApp span, .stApp label, .stApp li, .stApp div,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
[data-testid="stMetricLabel"], [data-testid="stMetricValue"],
[data-testid="stWidgetLabel"], [data-testid="stExpander"] summary,
.stTabs [data-baseweb="tab"] p, [data-testid="stSidebar"] * {color:#fff !important;}
[data-testid="stCaptionContainer"] {opacity:0.85;}
input, textarea, [data-baseweb="select"] *, [data-baseweb="input"] * {color:#fff !important;}
input::placeholder, textarea::placeholder {color:#bbb !important;}
[data-baseweb="select"] > div, [data-baseweb="input"] > div, input, textarea {background:#111 !important;}
[data-baseweb="popover"] *, [data-baseweb="menu"] * {background:#111; color:#fff !important;}
.stButton button[kind="primary"], .stButton button[kind="primary"] * {color:#fff !important;}
</style>"""
THEME = """[theme]
base="dark"
primaryColor="#3b8cff"
backgroundColor="#000000"
secondaryBackgroundColor="#111111"
textColor="#ffffff"
"""


@st.cache_data(ttl=86400)
def load_exercises():
    return requests.get(f"{RAW}/dist/exercises.json", timeout=30).json()


def img_url(e, i=0):
    imgs = e.get("images") or []
    return f"{RAW}/exercises/{imgs[i]}" if len(imgs) > i else None


def get_model():
    try:
        ids = [m.id for m in client.models.list().data if "embed" not in m.id.lower()]
        return ids[0] if ids else None
    except Exception:
        return None


def pool(exercises, category, muscles, level, equipment):
    ok = set(equipment) | {"body only"}
    return [e for e in exercises
            if e.get("category") == category
            and e.get("level") in LEVELS[level]
            and (e.get("equipment") or "body only") in ok
            and (not muscles or set(e.get("primaryMuscles", [])) & set(muscles))]


def block(section, ex, detail, minutes):
    return {"section": section, "exercise": ex,
            "title": ex["name"] if ex else section,
            "detail": detail, "minutes": minutes}


def build_plan(exercises, minutes, goal, level, equipment, focus, seed):
    rnd = random.Random(seed)
    g = GOALS[goal]
    muscles = FOCUS[focus]
    warm = 3 if minutes < 30 else 5
    cool = 2 if minutes < 30 else 5
    main = minutes - warm - cool
    cardio_min = round(main * g["cardio"])
    if cardio_min < 5:
        cardio_min = 0
    strength_min = main - cardio_min

    plan = [block("Warm-up", None,
                  "Easy cardio (walk, bike or jump rope), then arm and leg circles. "
                  "Do 1-2 light sets of your first exercise.", warm)]

    # strength: round-robin across muscles, compound lifts first
    per_ex = g["sets"] * (40 + g["rest"]) / 60
    n = max(1, int(strength_min // per_ex))
    cands = pool(exercises, "strength", muscles, level, equipment)
    by_muscle = {m: [e for e in cands if e["primaryMuscles"][0] == m] for m in muscles}
    for m in by_muscle:
        rnd.shuffle(by_muscle[m])
        by_muscle[m].sort(key=lambda e: e.get("mechanic") != "compound")
    order = [m for m in muscles if by_muscle[m]]
    chosen = []
    while len(chosen) < n and order:
        for m in list(order):
            if len(chosen) >= n:
                break
            if by_muscle[m]:
                chosen.append(by_muscle[m].pop(0))
            else:
                order.remove(m)
    chosen.sort(key=lambda e: e.get("mechanic") != "compound")
    for e in chosen:
        plan.append(block("Strength", e,
                          f"{g['sets']} sets x {g['reps']} reps, rest {g['rest']}s",
                          round(per_ex, 1)))

    if cardio_min:
        cardio = pool(exercises, "cardio", None, level, equipment)
        if cardio:
            plan.append(block("Cardio", rnd.choice(cardio),
                              f"{cardio_min} min at a steady, talkable pace", cardio_min))
        else:
            plan.append(block("Cardio", None,
                              f"{cardio_min} min brisk walk, bike or jog", cardio_min))

    # cool-down stretches for the muscles trained
    worked = {m for e in chosen for m in e.get("primaryMuscles", [])}
    stretches = pool(exercises, "stretching", worked, level, equipment)
    rnd.shuffle(stretches)
    k = 1 if cool < 5 else 3
    if stretches:
        for e in stretches[:k]:
            plan.append(block("Cool-down", e, "Hold 30-45 seconds each side, breathe slowly",
                              round(cool / min(k, len(stretches)), 1)))
    else:
        plan.append(block("Cool-down", None, "Slow walk and gentle stretching", cool))
    return plan


def ask_ai(system, messages, max_tokens=600):
    model = get_model()
    if not model:
        return None, "Could not reach LM Studio. Start the server and load a model."
    try:
        r = client.chat.completions.create(
            model=model, temperature=0.4, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system + " /no_think"}] + messages)
        text = r.choices[0].message.content or ""
        return re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.DOTALL).strip(), None
    except Exception as e:
        return None, str(e)


def nutrition(sex, age, height, weight, activity, goal):
    # Mifflin-St Jeor estimate
    bmr = 10 * weight + 6.25 * height - 5 * age + (5 if sex == "Male" else -161)
    factor = {"Muscle gain": 1.10, "Fat loss": 0.85, "Endurance": 1.0}[goal]
    kcal = max(bmr * ACTIVITY[activity] * factor, bmr, 1500 if sex == "Male" else 1200)
    protein = weight * {"Muscle gain": 1.8, "Fat loss": 1.6, "Endurance": 1.4}[goal]
    fat = kcal * 0.25 / 9
    carbs = max(0, (kcal - protein * 4 - fat * 9) / 4)
    return round(kcal), round(protein), round(carbs), round(fat)


def show_plan(plan):
    total = 0
    for b in plan:
        total += b["minutes"]
        with st.container(border=True):
            ex = b["exercise"]
            if ex:
                a, c = st.columns([1, 4])
                u = img_url(ex)
                if u:
                    a.image(u, width=140)
                c.markdown(f"**{b['section']}: {ex['name']}**")
                c.write(b["detail"])
                c.caption(f"{', '.join(ex.get('primaryMuscles', []))} | "
                          f"{ex.get('equipment') or 'body only'} | about {b['minutes']} min")
                with c.expander("How to do it"):
                    for n, step in enumerate(ex.get("instructions", []), 1):
                        st.write(f"{n}. {step}")
            else:
                st.markdown(f"**{b['section']}**")
                st.write(b["detail"])
                st.caption(f"about {b['minutes']} min")
    st.success(f"Total: about {round(total)} minutes")


# ---- events: generate, save, book ----
def make_events(n=6):
    rnd = random.Random()
    now = datetime.now()
    events = []
    for kind in rnd.sample(list(EVENT_TYPES), min(n, len(EVENT_TYPES))):
        desc, mins = EVENT_TYPES[kind]
        start = (now + timedelta(days=rnd.randint(1, 14))).replace(
            hour=rnd.choice(START_HOURS), minute=rnd.choice([0, 30]), second=0, microsecond=0)
        capacity = rnd.choice([8, 12, 15, 20, 25])
        events.append({
            "id": uuid.uuid4().hex[:8],
            "name": kind,
            "desc": desc,
            "start": start.isoformat(),
            "minutes": mins,
            "location": rnd.choice(LOCATIONS),
            "coach": rnd.choice(COACHES),
            "capacity": capacity,
            "taken": rnd.randint(0, capacity - 3),  # spots already filled by others
            "attendees": [],
        })
    events.sort(key=lambda e: e["start"])
    return events


def load_events():
    if EVENTS_FILE.exists():
        try:
            return json.loads(EVENTS_FILE.read_text())
        except Exception:
            pass
    events = make_events()
    save_events(events)
    return events


def save_events(events):
    EVENTS_FILE.write_text(json.dumps(events, indent=2))


def spots_left(e):
    return e["capacity"] - e["taken"] - len(e["attendees"])


def has_booked(e, name):
    return name.strip().lower() in [a.lower() for a in e["attendees"]]


st.set_page_config(page_title="Gym App", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

# write the dark theme file (overwrites the old light one; restart Streamlit once to apply)
config = Path(".streamlit/config.toml")
config.parent.mkdir(exist_ok=True)
if not config.exists() or config.read_text() != THEME:
    config.write_text(THEME)

exercises = load_exercises()
st.title("Gym App")
model_name = get_model()
st.sidebar.write("LM Studio (menus only):", f"connected ({model_name})" if model_name else "not connected")
st.sidebar.header("About you")
level = st.sidebar.selectbox("Level", list(LEVELS))
equipment = st.sidebar.multiselect("Equipment you have", EQUIPMENT, default=["body only", "dumbbell"])

tab_plan, tab_events, tab_food, tab_lib = st.tabs(["Today's Plan", "Events", "Nutrition", "Exercise Library"])

with tab_plan:
    c1, c2, c3 = st.columns(3)
    minutes = c1.slider("Minutes available today", 15, 120, 45, 5)
    goal = c2.selectbox("Goal", list(GOALS))
    focus = c3.selectbox("Focus today", list(FOCUS))

    if st.button("Make my plan", type="primary"):
        st.session_state["plan"] = build_plan(exercises, minutes, goal, level, equipment, focus, random.random())

    if "plan" in st.session_state:
        show_plan(st.session_state["plan"])
        st.caption("General fitness information, not medical advice. Stop if something hurts.")

with tab_events:
    events = load_events()
    top1, top2 = st.columns([3, 1])
    who = top1.text_input("Your name (used to book and cancel)", key="who")
    top2.write("")
    top2.write("")
    if top2.button("Generate new events"):
        save_events(make_events())
        st.rerun()

    mine = [e for e in events if who.strip() and has_booked(e, who)]
    if mine:
        st.success("You're booked for: " + ", ".join(
            f"{e['name']} ({datetime.fromisoformat(e['start']):%a %d %b, %H:%M})" for e in mine))

    for e in events:
        start = datetime.fromisoformat(e["start"])
        end = start + timedelta(minutes=e["minutes"])
        left = spots_left(e)
        booked = bool(who.strip()) and has_booked(e, who)
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(f"**{e['name']}**")
            a.write(e["desc"])
            a.caption(f"{start:%A %d %b, %H:%M}-{end:%H:%M} | {e['location']} | Coach {e['coach']}")
            b.metric("Spots left", left)
            if booked:
                if b.button("Cancel booking", key=f"cancel_{e['id']}"):
                    e["attendees"] = [x for x in e["attendees"] if x.lower() != who.strip().lower()]
                    save_events(events)
                    st.rerun()
            elif left <= 0:
                b.button("Full", key=f"full_{e['id']}", disabled=True)
            else:
                if b.button("Book", key=f"book_{e['id']}", type="primary"):
                    if not who.strip():
                        st.warning("Enter your name above first.")
                    else:
                        e["attendees"].append(who.strip())
                        save_events(events)
                        st.rerun()
            if e["attendees"]:
                st.caption("Booked: " + ", ".join(e["attendees"]))

with tab_food:
    f1, f2, f3 = st.columns(3)
    sex = f1.selectbox("Sex", ["Female", "Male"])
    age = f2.number_input("Age", 18, 80, 25)
    height = f3.number_input("Height (cm)", 130, 220, 170)
    f4, f5, f6 = st.columns(3)
    weight = f4.number_input("Weight (kg)", 35, 200, 65)
    activity = f5.selectbox("Daily activity", list(ACTIVITY), index=1)
    food_goal = f6.selectbox("Nutrition goal", list(GOALS))
    kcal, protein, carbs, fat = nutrition(sex, age, height, weight, activity, food_goal)
    for col, label, value in zip(st.columns(4), ["Calories", "Protein", "Carbs", "Fat"],
                                 [f"{kcal} kcal", f"{protein} g", f"{carbs} g", f"{fat} g"]):
        col.metric(label, value)
    diet = st.selectbox("Diet style", ["No preference", "Vegetarian", "Vegan", "Halal"])
    avoid = st.text_input("Allergies or foods to avoid")
    if st.button("Make a one-day menu", type="primary"):
        with st.spinner("Writing your menu..."):
            menu, err = ask_ai(
                "You are a sensible nutrition assistant. Write a one-day menu with breakfast, lunch, "
                "dinner and one snack, with portions. Strictly exclude foods the user avoids.",
                [{"role": "user", "content": f"About {kcal} kcal, {protein} g protein, {carbs} g carbs, "
                  f"{fat} g fat. Diet: {diet}. Avoid: {avoid or 'nothing'}."}], 900)
        st.session_state["menu"] = menu or f"Menu unavailable: {err}"
    if "menu" in st.session_state:
        st.markdown(st.session_state["menu"])
    st.caption("Estimates for healthy adults, not medical advice. AI menus can be wrong, so check "
               "ingredients for allergens. See a dietitian if you are pregnant or have a health condition.")

with tab_lib:
    l1, l2, l3 = st.columns(3)
    muscles = sorted({m for e in exercises for m in e.get("primaryMuscles", [])})
    equips = sorted({e.get("equipment") or "none" for e in exercises})
    muscle = l1.selectbox("Muscle", ["All"] + muscles)
    equip = l2.selectbox("Equipment", ["All"] + equips)
    text = l3.text_input("Search")
    res = [
        e for e in exercises
        if (muscle == "All" or muscle in e.get("primaryMuscles", []))
        and (equip == "All" or (e.get("equipment") or "none") == equip)
        and text.lower() in e["name"].lower()
    ]
    st.caption(f"{len(res)} exercises")
    for e in res[:30]:
        with st.expander(e["name"]):
            a, b = st.columns([1, 2])
            for i in range(2):
                u = img_url(e, i)
                if u:
                    a.image(u)
            b.write(f"**Primary:** {', '.join(e.get('primaryMuscles', []))}")
            b.write(f"**Secondary:** {', '.join(e.get('secondaryMuscles', [])) or '-'}")
            b.write(f"**Equipment:** {e.get('equipment')}  |  **Level:** {e.get('level')}")
            for n, step in enumerate(e.get("instructions", []), 1):
                b.write(f"{n}. {step}")