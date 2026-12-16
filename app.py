"""Smart Roster Management System: SQLite + greedy, rule-based scheduler."""
import calendar, datetime as dt, sqlite3
import pandas as pd
import streamlit as st

DB = "roster.db"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
RULES = ["365", "No holidays", "No Sundays/holidays"]

def con(): return sqlite3.connect(DB)
def load(t):
    with con() as c: return pd.read_sql(f"select * from {t}", c)
def save(t, df):
    with con() as c: df.to_sql(t, c, if_exists="replace", index=False)

# ---------- sample data ----------
def seed():
    names = """Aarav Diya Vihaan Ananya Arjun Isha Kabir Meera Rohan Sara Aditya Kavya Nikhil Priya Rahul Sneha
    Imran Fatima Joseph Divya Karan Lakshmi Varun Nisha Sanjay Pooja Farhan Anjali Deepak Riya Manoj Zoya""".split()
    leads = ["Neha", "Vikram", "Asha", "Suresh"]
    emp, proc, asg = [], [], []
    def person(i, p):
        emp.append(dict(name=names[i], pod=f"Pod {'ABCD'[p]}", pod_lead=leads[p],
            shift="Evening" if p == 3 else "Day", weekly_off=DAYS[(i + 5) % 7], max_load=4))
    def process(b, pr, p, rule, need=1, peak="-", peak_min=1):
        proc.append(dict(brand=b, process=pr, rule=rule, min_staff=need, peak_day=peak,
                         peak_min=peak_min, shift="Evening" if p == 3 else "Day"))
    singles = """GlowLeaf UrbanKart PureBite FitNest Bloomly ChaiCo SnugWear PetPal AquaPure DeskJoy
    LumaSkin TrailGear BabyNest SpiceBox ZenMat VoltAudio""".split()
    i = 0
    for n, b in enumerate(singles):          # 16 single-resource brands
        p = n // 4
        person(i, p)
        for pr in ["CS", "ACC" if n % 2 else "NDR"]:
            process(b, pr, p, RULES[n % 3]); asg.append(dict(employee=names[i], brand=b, process=pr))
        i += 1
    for p, b in enumerate(["MegaMart", "StyleHive", "HomeHaat", "NutriMax"]):  # 4 multi-person
        process(b, "CS", p, "365", 1, "Mon", 2); process(b, "ACC", p, "No Sundays/holidays")
        process(b, "NDR", p, "No holidays")
        for prs in [["CS"], ["ACC", "CS"], ["NDR"]]:
            person(i, p)
            asg += [dict(employee=names[i], brand=b, process=x) for x in prs]
            i += 1
    for p in range(4):                        # one floater (backup) per pod
        person(i, p); i += 1
    y = dt.date.today().year
    hol = [(f"{y}-12-25", "Christmas"), (f"{y+1}-01-01", "New Year"), (f"{y+1}-01-14", "Pongal"),
           (f"{y+1}-01-26", "Republic Day")]
    save("employees", pd.DataFrame(emp)); save("processes", pd.DataFrame(proc))
    save("assignments", pd.DataFrame(asg)); save("holidays", pd.DataFrame(hol, columns=["date", "name"]))
    save("leaves", pd.DataFrame([("Aarav", f"{y+1}-01-08", "Leave"), ("Priya", f"{y+1}-01-18", "Comp-off")],
                                columns=["employee", "date", "type"]))
    save("roster", pd.DataFrame(columns=["date", "employee", "status"]))
    save("covers", pd.DataFrame(columns=["date", "brand", "process", "employee"]))

# ---------- scheduling ----------
def required(rule, d, hols):
    if rule == "365": return True
    if str(d) in hols: return False
    return not (rule == RULES[2] and d.weekday() == 6)

def need(p, d): return int(p.peak_min if DAYS[d.weekday()] == p.peak_day else p.min_staff)

class Data:
    def __init__(s):
        s.emp, s.proc, s.asg = load("employees"), load("processes"), load("assignments")
        s.hols = set(load("holidays").date.astype(str))
        s.leave = {(r.employee, str(r.date)): r.type for r in load("leaves").itertuples()}
        s.e = {r.name: r for r in s.emp.itertuples(index=False)}
        s.p = {(r.brand, r.process): r for r in s.proc.itertuples()}
        s.own = {n: [(a.brand, a.process) for a in s.asg.itertuples()
                     if a.employee == n and (a.brand, a.process) in s.p] for n in s.e}

    def open_for(s, n, d):   # does the employee have any work that day?
        return not s.own[n] and str(d) not in s.hols or any(required(s.p[k].rule, d, s.hols) for k in s.own[n])

def staff(x, st_, cov, key, d):
    own = [n for n in x.e if key in x.own[n] and st_.get((n, str(d))) == "W"]
    extra = [c[3] for c in cov if c[:3] == (str(d), *key)]
    return own + [n for n in extra if st_.get((n, str(d))) == "W" and n not in own]

def load_of(x, cov, n, d):
    return len(x.own[n]) + sum(c[0] == str(d) and c[3] == n for c in cov)

def candidates(x, stat, cov, key, d, include_off=False):
    p, out = x.p[key], []
    for n, e in x.e.items():
        s = stat.get((n, str(d)))
        ok = s == "W" or include_off and s in ("WO", "H")
        if ok and e.shift == p.shift and n not in staff(x, stat, cov, key, d) and load_of(x, cov, n, d) < e.max_load:
            pod = {x.e[m].pod for m in x.e if key in x.own[m]}
            knows = any(k[1] == key[1] for k in x.own[n])
            out.append((s != "W", e.pod not in pod, not knows, load_of(x, cov, n, d), n))
    return [c[-1] for c in sorted(out)]

def generate(year, month):
    x = Data()
    dates = [dt.date(year, month, i) for i in range(1, calendar.monthrange(year, month)[1] + 1)]
    stat = {(n, str(d)): x.leave.get((n, str(d))) or ("W" if x.open_for(n, d) else "H") for n in x.e for d in dates}
    weeks = {}
    for d in dates: weeks.setdefault(d.isocalendar()[1], []).append(d)
    order = sorted(x.e, key=lambda n: (not x.own[n], n))   # floaters last
    for week in weeks.values():
        for n in order:
            if any(stat[n, str(d)] != "W" for d in week): continue
            prev = max([d for d in dates if d < week[0] and stat[n, str(d)] != "W"],
                       default=dates[0] - dt.timedelta(days=1))
            if len(week) < 4 and (week[-1] - prev).days <= 7: continue
            def cost(d):
                gaps = sum(required(x.p[k].rule, d, x.hols) and len(staff(x, stat, [], k, d)) <= need(x.p[k], d)
                           for k in x.own[n])
                crowd = sum(stat[m, str(d)] == "WO" for m in x.e if x.e[m].pod == x.e[n].pod)
                return (((d - prev).days > 7) * 1000 + gaps * 100 + crowd * 10 + (DAYS[d.weekday()] != x.e[n].weekly_off))
            stat[n, str(min(week, key=cost))] = "WO"
    for n in order:          # safety pass: never more than 6 working days in a row
        run = 0
        for d in dates:
            run = run + 1 if stat[n, str(d)] == "W" else 0
            if run == 7: stat[n, str(d)], run = "WO", 0
    cov = []
    for d in dates:          # automatic backup cover
        for k, p in x.p.items():
            if not required(p.rule, d, x.hols): continue
            while len(staff(x, stat, cov, k, d)) < need(p, d):
                c = candidates(x, stat, cov, k, d)
                if not c: break
                cov.append((str(d), *k, c[0]))
    save("roster", pd.DataFrame([(d, n, s) for (n, d), s in stat.items()], columns=["date", "employee", "status"]))
    save("covers", pd.DataFrame(cov, columns=["date", "brand", "process", "employee"]))

def current():
    stat = {(r.employee, r.date): r.status for r in load("roster").itertuples()}
    return stat, [tuple(r) for r in load("covers").itertuples(index=False)]

def validate(x, stat, cov):
    out, dates = [], sorted({d for _, d in stat})
    def add(level, date, who, msg): out.append(dict(level=level, date=date, subject=who, issue=msg))
    for ds in dates:
        d = dt.date.fromisoformat(ds)
        for k, p in x.p.items():
            if required(p.rule, d, x.hols):
                have = len(staff(x, stat, cov, k, d))
                if have < need(p, d): add("Mandatory", ds, " / ".join(k), f"Coverage gap: {have} of {need(p, d)} staff")
        for n, e in x.e.items():
            if stat.get((n, ds)) != "W": continue
            if load_of(x, cov, n, d) > e.max_load: add("Mandatory", ds, n, "Overloaded")
            if any(x.p[k].shift != e.shift for k in x.own[n]): add("Mandatory", ds, n, "Shift mismatch")
            if (n, ds) in x.leave: add("Mandatory", ds, n, "Scheduled to work during approved leave")
            if DAYS[d.weekday()] == e.weekly_off: add("Preference", ds, n, "Working on preferred weekly off")
    for n in x.e:
        run = 0
        for ds in dates:
            run = run + 1 if stat.get((n, ds)) == "W" else 0
            if run == 7: add("Mandatory", ds, n, "7 consecutive working days")
    return pd.DataFrame(out, columns=["level", "date", "subject", "issue"])

def set_status(name, date, status):
    r, c = load("roster"), load("covers")
    r.loc[(r.employee == name) & (r.date == date), "status"] = status
    if status != "W": c = c[~((c.employee == name) & (c.date == date))]
    save("roster", r); save("covers", c)

# ---------- UI ----------
st.set_page_config("Smart Roster", "🗓️", layout="wide")
with con() as c:
    empty = not c.execute("select 1 from sqlite_master where name='employees'").fetchone()
if empty: seed()

st.title("Smart Roster Management")
today = dt.date.today()
nxt = (today.replace(day=1) + dt.timedelta(days=32))
year = st.sidebar.number_input("Year", 2025, 2035, nxt.year)
month = st.sidebar.selectbox("Month", range(1, 13), nxt.month - 1, format_func=lambda m: calendar.month_name[m])
prefix = f"{year}-{month:02d}"
if st.sidebar.button("Generate roster", type="primary"): generate(year, month)
if st.sidebar.button("Reset sample data"): seed(); st.rerun()
if not any(load("roster").date.astype(str).str.startswith(prefix)): generate(year, month)

x = Data(); stat, cov = current(); issues = validate(x, stat, cov)
hard = issues[issues.level == "Mandatory"]
a, b, c_, d_ = st.columns(4)
a.metric("Employees", len(x.e)); b.metric("Brands", x.proc.brand.nunique())
c_.metric("Mandatory conflicts", len(hard)); d_.metric("Preference warnings", len(issues) - len(hard))
t1, t2, t3, t4 = st.tabs(["Roster views", "Conflicts", "Make a change", "Manage data"])

COLORS = {"W": "#c8e6c9", "WO": "#cfd8dc", "H": "#bbdefb", "Leave": "#ffcc80", "Comp-off": "#e1bee7",
          "Unavailable": "#ef9a9a"}
def grid(names):
    g = pd.DataFrame({ds[-2:]: [stat.get((n, ds), "") for n in names]
                      for ds in sorted({d for _, d in stat})}, index=names)
    st.dataframe(g.style.map(lambda v: f"background-color:{COLORS[v]};color:#111" if v in COLORS else ""))
    st.download_button("Download CSV", g.to_csv(), f"roster_{prefix}.csv")

with t1:
    st.caption("W working, WO weekly off, H closed/holiday, Leave, Comp-off, Unavailable")
    view = st.radio("View", ["Company", "Pod", "Brand", "Process", "Employee"], horizontal=True)
    if view == "Company": grid(list(x.e))
    elif view == "Pod":
        pod = st.selectbox("Pod", sorted(x.emp["pod"].unique()))
        st.write("Lead:", x.emp[x.emp["pod"] == pod].pod_lead.iloc[0])
        grid([n for n in x.e if x.e[n].pod == pod])
    elif view == "Employee":
        n = st.selectbox("Employee", list(x.e)); st.write("Assignments:", x.own[n]); grid([n])
        st.dataframe(pd.DataFrame([c for c in cov if c[3] == n], columns=["date", "brand", "process", "cover"]))
    else:
        col = "brand" if view == "Brand" else "process"
        v = st.selectbox(view, sorted(x.proc[col].unique()))
        keys = [k for k in x.p if k[0 if col == "brand" else 1] == v]
        rows = []
        for ds in sorted({d for _, d in stat}):
            for k in keys:
                day = dt.date.fromisoformat(ds)
                req = need(x.p[k], day) if required(x.p[k].rule, day, x.hols) else 0
                who = staff(x, stat, cov, k, day)
                rows.append((ds, *k, req, ", ".join(who), "OK" if len(who) >= req else "GAP"))
        st.dataframe(pd.DataFrame(rows, columns=["date", "brand", "process", "needed", "working", "coverage"]),
                     hide_index=True)
        grid([n for n in x.e if any(k in x.own[n] for k in keys)])

with t2:
    if hard.empty:
        st.success("No mandatory conflicts. This roster can be published.")
        if st.button("Publish roster"): st.success(f"Roster {prefix} approved")
    else: st.error("Resolve mandatory conflicts before publishing.")
    st.dataframe(issues.sort_values(["level", "date"]), hide_index=True)

with t3:
    st.subheader("Change an employee's day")
    n = st.selectbox("Who", list(x.e), key="who")
    day = st.date_input("Date", dt.date(year, month, 10), dt.date(year, month, 1),
                        dt.date(year, month, calendar.monthrange(year, month)[1]))
    new = st.selectbox("New status", ["Unavailable", "Leave", "Comp-off", "WO", "W"])
    if st.button("Apply change"):
        lv = load("leaves"); lv = lv[~((lv.employee == n) & (lv.date == str(day)))]
        if new in ("Unavailable", "Leave", "Comp-off"): lv.loc[len(lv)] = [n, str(day), new]
        save("leaves", lv); set_status(n, str(day), new); st.rerun()
    st.subheader("Resolve coverage gaps")
    gaps = hard[hard.issue.str.startswith("Coverage")]
    if gaps.empty: st.info("No coverage gaps.")
    else:
        opts = list(zip(gaps.date, gaps.subject))
        g = st.selectbox("Gap", opts, format_func=" | ".join)
        key = tuple(g[1].split(" / "))
        cands = candidates(x, stat, cov, key, dt.date.fromisoformat(g[0]), include_off=True)
        if not cands: st.warning("No eligible backup. Hire, cross-train, or renegotiate coverage.")
        else:
            pick = st.selectbox("Recommended backups (best first)", cands,
                format_func=lambda m: f"{m} ({'working' if stat[m, g[0]] == 'W' else 'off day, owed a comp-off'})")
            if st.button("Assign backup"):
                set_status(pick, g[0], "W")
                cv = load("covers"); cv.loc[len(cv)] = [g[0], *key, pick]; save("covers", cv); st.rerun()

with t4:
    st.write("Add, edit or delete rows, save, then regenerate the roster.")
    table = st.selectbox("Table", ["employees", "processes", "assignments", "holidays", "leaves"])
    edited = st.data_editor(load(table), num_rows="dynamic", key=table, hide_index=True)
    if st.button("Save table"):
        if edited.isna().any().any(): st.error("Fill every cell before saving.")
        else: save(table, edited); st.success("Saved. Click Generate roster.")
