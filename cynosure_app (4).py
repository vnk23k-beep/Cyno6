
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
import streamlit as st

APP_TITLE = "Cynosure 2025 — Event Finder, Timeline & Live Roster"

# ---------- Utility ----------
def norm_text(s: str) -> str:
    if not s:
        return ""
    s = s.strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s

def event_key(name: str) -> str:
    return norm_text(name)

def name_key(name: str) -> str:
    return norm_text(name)

# ---------- Load data ----------
DATA_PATH = Path(__file__).with_name("cynosure_events.json")
if not DATA_PATH.exists():
    st.error("Data file 'cynosure_events.json' not found next to the app. Please place it alongside the app file.")
    st.stop()

with open(DATA_PATH, "r", encoding="utf-8") as f:
    DATA = json.load(f)

EVENTS = DATA.get("events", [])
EVENTS_BY_KEY = {event_key(ev["name"]): ev for ev in EVENTS}

# ---------- Shared store ----------
STORE_PATH = Path(__file__).with_name("participants_store.json")
DEFAULT_STORE = {"participants": [], "completions": [], "messages": [], "sessions": [], "event_meta": {}}

if not STORE_PATH.exists():
    STORE_PATH.write_text(json.dumps(DEFAULT_STORE, ensure_ascii=False, indent=2), encoding="utf-8")

def load_store():
    try:
        store = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        store = dict(DEFAULT_STORE)
    # Backfill keys & fields
    changed = False
    for p in store.get("participants", []):
        if "name_key" not in p:
            p["name_key"] = name_key(p.get("name",""))
            changed = True
        if "event_key" not in p:
            # Derive from stored event name if present
            p["event_key"] = event_key(p.get("event",""))
            changed = True
        if "email" not in p:
            p["email"] = ""
            changed = True
        if "subcat" not in p:
            p["subcat"] = ""
            changed = True
    for m in store.get("messages", []):
        if "to_key" not in m:
            m["to_key"] = name_key(m.get("to",""))
            changed = True
        if "from_key" not in m:
            m["from_key"] = name_key(m.get("from",""))
            changed = True
        if "event_key" not in m:
            m["event_key"] = event_key(m.get("event",""))
            changed = True
    store.setdefault("event_meta", {})
    if changed:
        save_store(store)
    return store

def save_store(store):
    STORE_PATH.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")

def upsert_session(name, role):
    if not name:
        return
    store = load_store()
    now = datetime.now().isoformat()
    nk = name_key(name)
    found = False
    for s in store["sessions"]:
        if s.get("name_key") == nk:
            s["last_seen"] = now
            s["name"] = name
            s["role"] = role
            found = True
            break
    if not found:
        store["sessions"].append({"name": name, "name_key": nk, "role": role, "last_seen": now})
    save_store(store)

def get_online(within_minutes=5):
    store = load_store()
    now = datetime.now()
    online = []
    for s in store["sessions"]:
        try:
            dt = datetime.fromisoformat(s["last_seen"])
            if (now - dt) <= timedelta(minutes=within_minutes):
                online.append(s)
        except Exception:
            continue
    online.sort(key=lambda x: (x.get("role",""), x.get("name","").lower()))
    return online

# ---------- Time parsing ----------
def parse_datetime_fields(ev):
    date_str = ev.get("date") or ev.get("date_info_duty","")
    time_str = ev.get("time","")
    # Normalize known dates
    day = None
    if "26" in date_str and "2025" in date_str:
        day = "2025-09-26"
    elif "27" in date_str and "2025" in date_str:
        day = "2025-09-27"
    elif "Full Day" in date_str or "Full Day event" in date_str:
        if "26" in date_str:
            day = "2025-09-26"
        elif "27" in date_str:
            day = "2025-09-27"
    # Time parsing
    start_time = None
    end_time = None
    tline = (time_str or "").replace("A.M.", "a.m.").replace("P.M.", "p.m.").replace("Noon","noon").replace("NOON","noon")
    rng = re.split(r"\bto\b|-|–|—", tline)
    def try_parse(s):
        s = s.strip().replace("a.m.","AM").replace("p.m.","PM").replace("noon","12:00 PM")
        for fmt in ("%I:%M %p","%I %p"):
            try:
                return datetime.strptime(s, fmt).time()
            except Exception:
                pass
        return None
    if len(rng) >= 1 and rng[0].strip():
        start_time = try_parse(rng[0])
    if len(rng) >= 2 and rng[1].strip():
        end_time = try_parse(rng[1])
    start_dt = end_dt = None
    if day and start_time:
        start_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=start_time.hour, minute=start_time.minute)
    elif day:
        start_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=9, minute=0)
    if day and end_time:
        end_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=end_time.hour, minute=end_time.minute)
    return start_dt, end_dt

def time_badge(start_dt, end_dt):
    now = datetime.now()
    if not start_dt:
        return "⏱️ Time TBD"
    if now < start_dt:
        delta = start_dt - now
        hrs = int(delta.total_seconds() // 3600)
        mins = int((delta.total_seconds() % 3600) // 60)
        return f"🕒 Starts in {hrs}h {mins}m"
    elif end_dt and now > end_dt:
        return "✅ Completed"
    else:
        return "🔴 On-going"

# ---------- Messaging ----------
def send_message(to_name, from_name, ev_name, text, to_role="participant"):
    store = load_store()
    msg = {
        "to": to_name,
        "to_key": name_key(to_name),
        "from": from_name,
        "from_key": name_key(from_name),
        "event": ev_name,
        "event_key": event_key(ev_name),
        "to_role": to_role,
        "text": text.strip(),
        "timestamp": datetime.now().isoformat(),
    }
    store["messages"].append(msg)
    save_store(store)

def get_thread(ev_key, participant_name_key):
    store = load_store()
    msgs = []
    for m in store["messages"]:
        if m.get("event_key") == ev_key and (m.get("to_key") == participant_name_key or m.get("from_key") == participant_name_key):
            msgs.append(m)
    msgs.sort(key=lambda x: x["timestamp"])
    return msgs

# ---------- Participants ----------
def get_event_meta(ev_name):
    store = load_store()
    meta = store["event_meta"].get(ev_name, {})
    meta.setdefault("subcategories", [])
    return meta

def save_event_meta(ev_name, meta):
    store = load_store()
    store["event_meta"][ev_name] = meta
    save_store(store)

def participant_rows(ev_name, subcat_filter=None):
    store = load_store()
    evk = event_key(ev_name)
    rows = [p for p in store["participants"] if p.get("event_key") == evk]
    if subcat_filter and subcat_filter != "All":
        rows = [p for p in rows if (p.get("subcat") or "General") == subcat_filter]
    # stable sort
    rows.sort(key=lambda x: (x.get("subcat") or "General", x.get("name","").lower()))
    return rows

def upsert_participant(ev_name, pname, phone, email, grade, subcat):
    store = load_store()
    evk = event_key(ev_name)
    nk = name_key(pname)
    sc = subcat if subcat != "General" else ""
    found = False
    for p in store["participants"]:
        if p.get("event_key") == evk and p.get("name_key") == nk and (p.get("subcat") or "") == sc:
            p["name"] = pname.strip()
            p["phone"] = phone.strip()
            p["email"] = email.strip()
            p["grade"] = grade.strip()
            found = True
            break
    if not found:
        store["participants"].append({
            "event": ev_name, "event_key": evk,
            "name": pname.strip(), "name_key": nk,
            "phone": phone.strip(), "email": email.strip(),
            "grade": grade.strip(), "subcat": sc
        })
    save_store(store)

def remove_participant(ev_name, pname, subcat_display):
    store = load_store()
    evk = event_key(ev_name)
    nk = name_key(pname)
    sc = "" if subcat_display == "General" else subcat_display
    store["participants"] = [p for p in store["participants"] if not (p.get("event_key")==evk and p.get("name_key")==nk and (p.get("subcat") or "")==sc)]
    save_store(store)

# ---------- Search ----------
def search_events(query, filters):
    results = []
    qn = norm_text(query or "")
    for ev in EVENTS:
        hay = " ".join([
            ev.get("name",""),
            ev.get("category",""),
            ev.get("age_category",""),
            ev.get("teacher_in_charge",""),
            ev.get("brochure_block",""),
        ]).lower()
        # token-based contains
        ok_q = True if not qn else all(tok in hay for tok in qn.split())
        if not ok_q:
            continue
        ok = True
        if filters.get("category") and filters["category"] != "All":
            ok &= (ev.get("category") == filters["category"])
        if filters.get("day") and filters["day"] != "All":
            d = ev.get("date") or ev.get("date_info_duty","")
            if filters["day"] == "Day 1 (26 Sep)":
                ok &= ("26" in d)
            elif filters["day"] == "Day 2 (27 Sep)":
                ok &= ("27" in d)
        if ok:
            results.append(ev)
    return results

def search_participant(name_query):
    if not name_query:
        return []
    store = load_store()
    nk = name_key(name_query)
    matches = [p for p in store["participants"] if nk in p.get("name_key","")]
    ev_keys = {p["event_key"] for p in matches}
    return [EVENTS_BY_KEY[k] for k in ev_keys if k in EVENTS_BY_KEY]

# ---------- UI ----------
st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(APP_TITLE)
st.info(f"🕒 Now: {datetime.now().strftime('%a %d %b %Y, %I:%M %p')}")
st.caption("Enter your **full name** (case is ignored). Admins must also enter their name after the password.")

# Login
role = st.radio("Choose how to continue", ["Admin (password)", "Participant (name only)"], horizontal=True)
is_admin = False
current_user = None
admin_name = None

if role.startswith("Admin"):
    pwd = st.text_input("Enter admin password", type="password")
    if pwd == "vxxxk":
        is_admin = True
        admin_name = st.text_input("Admin full name (for messages)").strip() or None
        if admin_name:
            upsert_session(admin_name, "admin")
            st.success(f"Hello {admin_name}! Admin mode enabled.")
    else:
        if pwd:
            st.error("Incorrect password")
else:
    current_user = st.text_input("Enter your full name (case-insensitive):").strip() or None
    if current_user:
        upsert_session(current_user, "participant")
        # Greeting based on soonest event
        store = load_store()
        nk = name_key(current_user)
        my_ev_keys = [p["event_key"] for p in store["participants"] if p.get("name_key")==nk]
        soonest = None
        for ek in my_ev_keys:
            ev = EVENTS_BY_KEY.get(ek)
            if not ev: continue
            sd, ed = parse_datetime_fields(ev)
            if sd and (soonest is None or sd < soonest[0]):
                soonest = (sd, ed, ev)
        if not my_ev_keys:
            st.warning("No events assigned to your name yet.")
        else:
            if soonest:
                sd, ed, ev = soonest
                now = datetime.now()
                if ed and now > ed:
                    st.success(f"Hello {current_user}! Your event **{ev['name']}** is completed.")
                elif sd and now < sd:
                    delta = sd - now
                    st.success(f"Hello {current_user}! Your event **{ev['name']}** starts in {int(delta.total_seconds()//3600)}h {int((delta.total_seconds()%3600)//60)}m.")
                else:
                    st.success(f"Hello {current_user}! Your event **{ev['name']}** is on-going.")

# Tabs
tab1, tab2, tab3, tab4, tab5 = st.tabs(["🔎 Search", "🗓️ Timeline", "🧑‍🎓 Your Events", "✉️ Messages", "🟢 Currently Online"])

def event_card(ev, is_admin=False, current_user=None, admin_name=None):
    start_dt, end_dt = parse_datetime_fields(ev)
    st.markdown(f"### {ev['name']}")

    col1, col2, col3 = st.columns([1,1,1])
    with col1:
        st.write(f"**Category:** {ev.get('category','')}")
        st.write(f"**Age:** {ev.get('age_category','')}")
    with col2:
        st.write(f"**Date:** {ev.get('date') or ev.get('date_info_duty','')}")
        st.write(f"**Time:** {ev.get('time','')}")
        st.write(f"**Venue:** {ev.get('venue','')}")
    with col3:
        st.write(f"**Teacher:** {ev.get('teacher_in_charge','')}")
        st.write(time_badge(start_dt, end_dt))

    with st.expander("Open full brochure details (word-for-word)"):
        block = ev.get("brochure_block","Details not found in brochure.")
        st.code(block)  # formatted verbatim
        # ICS
        def _ics(ev, start_dt, end_dt):
            def fmt(dt):
                return dt.strftime("%Y%m%dT%H%M%S")
            uid = f"{ev['name']}-{fmt(start_dt) if start_dt else 'NA'}@cynosure"
            dtstart = fmt(start_dt) if start_dt else ""
            dtend = fmt(end_dt) if end_dt else ""
            body = "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Cynosure//EN\nBEGIN:VEVENT\nUID:"+uid+"\nSUMMARY:"+ev['name']+"\n"
            if dtstart: body += "DTSTART:"+dtstart+"\n"
            if dtend: body += "DTEND:"+dtend+"\n"
            if ev.get("venue"): body += "LOCATION:"+ev['venue']+"\n"
            body += "DESCRIPTION:"+ (block.replace("\n"," \\n ")[:1800]) +"\nEND:VEVENT\nEND:VCALENDAR"
            return body.encode("utf-8")
        st.download_button("➕ Add to calendar (.ics)", data=_ics(ev, start_dt, end_dt), file_name=f"{ev['name']}.ics", mime="text/calendar")

    st.divider()
    # Subcategories
    meta = get_event_meta(ev["name"])
    subcats = ["General"] + [sc for sc in meta.get("subcategories", [])]
    st.subheader("Participants")
    if ev.get("participants_line"):
        st.caption(f"From brochure: {ev['participants_line']}")

    sub_flt_col1, sub_flt_col2 = st.columns([1,1])
    with sub_flt_col1:
        sub_filter = st.selectbox("Show roster for category (within this event)", ["All"] + subcats, key=f"subflt_{ev['name']}")
    with sub_flt_col2:
        if is_admin:
            with st.expander("Manage event categories (for this event's roster)"):
                new_sc = st.text_input("Add a category (e.g., Junior, Senior, Group A)").strip()
                if st.button("Add category", key=f"addsc_{ev['name']}") and new_sc and new_sc not in meta["subcategories"] and new_sc != "General":
                    meta["subcategories"].append(new_sc)
                    save_event_meta(ev["name"], meta)
                    st.success("Category added.")
                if meta["subcategories"]:
                    rm_sc = st.selectbox("Remove category", ["--"] + meta["subcategories"], key=f"rmsc_{ev['name']}")
                    if rm_sc != "--":
                        meta["subcategories"] = [s for s in meta["subcategories"] if s != rm_sc]
                        save_event_meta(ev["name"], meta)
                        st.warning(f"Removed category {rm_sc}")

    ev_participants = participant_rows(ev["name"], sub_filter)

    # Admin participant editor: single & multi-add with [+]
    if is_admin:
        st.markdown("**Quick add / update (single):**")
        with st.form(f"add_one_{ev['name']}"):
            pname = st.text_input("Participant full name")
            phone = st.text_input("Phone number")
            email = st.text_input("Email ID")
            grade = st.text_input("Grade / Std")
            subcat_pick = st.selectbox("Assign to category for this event", subcats, key=f"one_subcat_{ev['name']}")
            submitted = st.form_submit_button("Save")
        if submitted and pname.strip():
            upsert_participant(ev["name"], pname, phone, email, grade, subcat_pick)
            st.success("Saved.")

        # Multi-add
        st.markdown("**Bulk add (multiple):**")
        if f"rows_{ev['name']}" not in st.session_state:
            st.session_state[f"rows_{ev['name']}"] = 1
        cols_btn = st.columns([1,1,6])
        if cols_btn[0].button("➕ Add another", key=f"plus_{ev['name']}"):
            st.session_state[f"rows_{ev['name']}"] += 1
        if cols_btn[1].button("➖ Remove last", key=f"minus_{ev['name']}"):
            st.session_state[f"rows_{ev['name']}"] = max(1, st.session_state[f"rows_{ev['name']}"] - 1)

        n = st.session_state[f"rows_{ev['name']}"]
        bulk_entries = []
        for i in range(n):
            with st.expander(f"Participant #{i+1}"):
                bname = st.text_input("Full name", key=f"bn_{ev['name']}_{i}")
                bphone = st.text_input("Phone", key=f"bp_{ev['name']}_{i}")
                bemail = st.text_input("Email", key=f"be_{ev['name']}_{i}")
                bgrade = st.text_input("Grade/Std", key=f"bg_{ev['name']}_{i}")
                bsub = st.selectbox("Category", subcats, key=f"bs_{ev['name']}_{i}")
                bulk_entries.append((bname,bphone,bemail,bgrade,bsub))
        if st.button("Save all", key=f"saveall_{ev['name']}"):
            count = 0
            for (bname,bphone,bemail,bgrade,bsub) in bulk_entries:
                if bname.strip():
                    upsert_participant(ev["name"], bname, bphone, bemail, bgrade, bsub)
                    count += 1
            st.success(f"Saved {count} participant(s).")

        # Remove option (respects current sub-filter)
        if ev_participants:
            rm = st.selectbox("Remove participant (current category view)", ["--"] + [f"{p['name']}" for p in ev_participants], key=f"rm_{ev['name']}")
            if rm != "--":
                remove_participant(ev["name"], rm, sub_filter if sub_filter!="All" else (ev_participants[0].get("subcat") or "General"))
                st.warning(f"Removed {rm}")
    else:
        st.info("Only admins can edit participants.")

    # Roster display + message buttons/threads
    if ev_participants:
        for idx, p in enumerate(ev_participants, start=1):
            cc1, cc2, cc3, cc4 = st.columns([2,2,1,2])
            with cc1:
                sc = (p.get("subcat") or "General")
                st.write(f"{idx}. **{p['name']}** — _{sc}_")
                st.caption(f"Grade: {p.get('grade','')}")
            with cc2:
                st.write((p.get("phone","") or ""))
                st.caption((p.get("email","") or ""))
            with cc3:
                if is_admin and p.get("name"):
                    if st.button(f"Message", key=f"msgbtn_{ev['name']}_{idx}"):
                        st.session_state[f"open_msg_{ev['name']}_{idx}"] = True
            with cc4:
                # Last message snippet
                thread = get_thread(event_key(ev["name"]), p.get("name_key",""))
                if thread:
                    last = thread[-1]
                    who = "You" if is_admin and last.get("from_key")==name_key(admin_name or "Admin") else last.get("from")
                    st.caption(f"Last: {who}: {last['text'][:50]}{'...' if len(last['text'])>50 else ''}")

            # Thread expander
            if (is_admin and st.session_state.get(f"open_msg_{ev['name']}_{idx}")) or (current_user and name_key(current_user)==p.get("name_key")):
                with st.expander(f"Messages with {p['name']}"):
                    # show history
                    thread = get_thread(event_key(ev["name"]), p.get("name_key",""))
                    if not thread:
                        st.caption("No messages yet.")
                    else:
                        for m in thread:
                            stamp = m["timestamp"]
                            direction = "Admin → You" if m["to_role"]=="participant" and m["to_key"]==p.get("name_key") else f"{m['from']} → Admins"
                            st.markdown(f"**{stamp}** — {direction}")
                            st.write(m["text"])
                    # compose
                    if current_user and name_key(current_user)==p.get("name_key",""):
                        msg = st.text_area("Your message to Admins", key=f"pmsg_{ev['name']}_{idx}")
                        if st.button("Send to Admins", key=f"psend_{ev['name']}_{idx}") and msg.strip():
                            send_message("Admins", current_user, ev["name"], msg.strip(), to_role="admin")
                            st.success("Message sent.")
                    if is_admin and admin_name:
                        msg2 = st.text_area("Admin reply", key=f"amsg_{ev['name']}_{idx}")
                        if st.button("Send to Participant", key=f"asend_{ev['name']}_{idx}") and msg2.strip():
                            send_message(p["name"], admin_name, ev["name"], msg2.strip(), to_role="participant")
                            st.success("Message sent to participant.")
                            st.session_state[f"open_msg_{ev['name']}_{idx}"] = False
    else:
        st.caption("No participants added yet.")

    # Participant controls
    if current_user:
        # Find entries for this participant for this event
        store = load_store()
        nk = name_key(current_user)
        evk = event_key(ev["name"])
        my_entries = [p for p in store["participants"] if p.get("event_key")==evk and p.get("name_key")==nk]
        if my_entries:
            st.subheader("Your Event Control")
            now = datetime.now()
            if start_dt and now >= start_dt and (not end_dt or now <= end_dt + timedelta(hours=1)):
                at_venue = st.checkbox("I am at the venue", key=f"venue_{ev['name']}")
                if st.button("Mark event completed"):
                    store["completions"].append({"event": ev["name"], "event_key": evk, "name": current_user, "name_key": nk, "timestamp": datetime.now().isoformat(), "at_venue": bool(at_venue)})
                    save_store(store)
                    st.success("Marked completed.")
            else:
                if start_dt:
                    delta_min = (start_dt - now).total_seconds()/60
                    if 0 < delta_min <= 30:
                        st.warning("⏰ Your event starts in 30 minutes or less.")
                    if 0 < delta_min <= 10:
                        st.error("⏰ Your event starts in 10 minutes — are you at the venue?")

with tab1:
    search_mode = st.radio("Search for", ["Events", "Participants"], horizontal=True)
    if search_mode == "Events":
        q = st.text_input("Search events/teachers/keywords:", placeholder="e.g., debate, Kamini, football, band, ‘policy’ ...")
        colf1, colf2 = st.columns([1,1])
        with colf1:
            categories = ["All"] + sorted({ev.get("category","") for ev in EVENTS})
            pick_cat = st.selectbox("Filter by category", categories)
        with colf2:
            pick_day = st.selectbox("Filter by day", ["All","Day 1 (26 Sep)","Day 2 (27 Sep)"])
        results = search_events(q, {"category": pick_cat, "day": pick_day})
        st.write(f"Found {len(results)} events.")
        for ev in results:
            with st.container(border=True):
                event_card(ev, is_admin=is_admin and bool(admin_name), current_user=current_user, admin_name=admin_name)
    else:
        pq = st.text_input("Search participant by name (case-insensitive)").strip()
        presults = search_participant(pq)
        if pq and not presults:
            st.warning("No events found for that participant.")
        else:
            st.write(f"Found {len(presults)} event(s) with matching participant.")
            for ev in presults:
                with st.container(border=True):
                    event_card(ev, is_admin=is_admin and bool(admin_name), current_user=current_user, admin_name=admin_name)

with tab2:
    st.subheader("Event Timeline")
    events_with_time = []
    for ev in EVENTS:
        start_dt, end_dt = parse_datetime_fields(ev)
        events_with_time.append((start_dt, end_dt, ev))
    events_with_time.sort(key=lambda x: (x[0] or datetime(9999,1,1)))
    for start_dt, end_dt, ev in events_with_time:
        left, right = st.columns([2,6])
        with left:
            st.markdown(f"**{ev['name']}**")
            st.caption(ev.get("category",""))
            st.write(ev.get("venue",""))
        with right:
            badge = time_badge(start_dt, end_dt)
            st.write(badge)
            if start_dt:
                st.write(f"Start: {start_dt.strftime('%d %b %Y, %I:%M %p')}")
            if end_dt:
                st.write(f"End: {end_dt.strftime('%d %b %Y, %I:%M %p')}")
            st.caption(ev.get("time","") or ev.get("date_info_duty",""))

with tab3:
    if not current_user:
        st.info("Enter your name above to see your events.")
    else:
        store = load_store()
        nk = name_key(current_user)
        my_ev_keys = {p["event_key"] for p in store["participants"] if p.get("name_key")==nk}
        my_events = [EVENTS_BY_KEY[k] for k in my_ev_keys if k in EVENTS_BY_KEY]
        if not my_events:
            st.warning("No events assigned to your name yet.")
        else:
            for ev in my_events:
                with st.container(border=True):
                    event_card(ev, is_admin=False, current_user=current_user)

with tab4:
    st.subheader("Messages (All)")
    store = load_store()
    if current_user and not (is_admin and admin_name):
        # Participant view: see your messages across events and send
        nk = name_key(current_user)
        my_msgs = [m for m in store["messages"] if (m.get("to_key")==nk or m.get("from_key")==nk)]
        if not my_msgs:
            st.caption("No messages yet.")
        else:
            for m in sorted(my_msgs, key=lambda x: x["timestamp"], reverse=True):
                direction = "Admin → You" if (m["to_role"]=="participant" and m["to_key"]==nk) else "You → Admins"
                ev = EVENTS_BY_KEY.get(m["event_key"], {"name": m.get("event","")})
                st.markdown(f"**{m['timestamp']}** — {direction} — **{ev['name']}**")
                st.write(m["text"])
                st.divider()
        # compose generic
        my_ev_names = sorted([EVENTS_BY_KEY[k]["name"] for k in {p["event_key"] for p in store["participants"] if p.get("name_key")==nk} if k in EVENTS_BY_KEY])
        if my_ev_names:
            ev_pick = st.selectbox("Choose event for this message", my_ev_names)
            msg = st.text_area("Write a message to Admins")
            if st.button("Send to Admins (general)") and msg.strip():
                send_message("Admins", current_user, ev_pick, msg.strip(), to_role="admin")
                st.success("Sent to Admins.")
    else:
        if not (is_admin and admin_name):
            st.info("Admins: enter password and your name to view all messages.")
        else:
            # Admin: view all
            who = st.text_input("Filter by participant (optional)").strip().lower()
            evf = st.text_input("Filter by event (optional)").strip().lower()
            msgs = store["messages"]
            filtered = []
            for m in msgs:
                pn = (m.get("to") or "") + " " + (m.get("from") or "")
                en = m.get("event","")
                if who and who not in pn.lower(): continue
                if evf and evf not in en.lower(): continue
                filtered.append(m)
            for m in sorted(filtered, key=lambda x: x["timestamp"], reverse=True):
                st.markdown(f"**{m['timestamp']}** — To *{m['to']}* from **{m['from']}** — **{m['event']}**")
                st.write(m["text"])
                # quick reply if from participant
                if m["to_role"] == "admin":
                    with st.expander(f"Reply to {m['from']} about {m['event']}"):
                        reply = st.text_area("Message")
                        if st.button("Send reply", key=f"reply_{m['from']}_{m['timestamp']}") and reply.strip():
                            send_message(m["from"], admin_name or "Admin", m["event"], reply.strip(), to_role="participant")
                            st.success("Reply sent.")
                st.divider()

with tab5:
    st.subheader("Currently Online (last 5 minutes)")
    online = get_online()
    if not online:
        st.caption("No one online right now.")
    else:
        for s in online:
            st.markdown(f"- **{s['name']}** ({s['role']}) — *last seen {s['last_seen']}*")

st.divider()
st.caption("Data source: Duty list & Brochure. Times/venues parsed best-effort; details open verbatim from brochure block. Use one deployed app URL so edits, rosters & messages are shared.")
