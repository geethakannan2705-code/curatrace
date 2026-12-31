# ================================================================
#  CuraTrace (formerly ORACLE) - Autonomous Public Health Knowledge Discovery Engine
#  ONE file. Run it with F5 and choose from the menu.
#
#  Team: Srinivasan V, S V Esakki Roshan, Barath S
#  Data: NFHS-5 district factsheets (2019-21), 707 districts
#
#  Version 2 (top 10 round). What changed since version 1:
#    1. The luck check (Benjamini-Hochberg) now covers EVERY pair in
#       memory, not just the 300 pairs of one session. Memory re-checks
#       old results as evidence grows.
#    2. Research sessions are now repeatable: session 1, 2, 3... always
#       pick the same pairs on any computer.
#    3. The A/B/C proof has a new Version D (never repeats, but does not
#       learn). It shows how much of the gain comes from LEARNING.
#    4. The program name is one setting (NAME), easy to change later.
#  Version 3 adds: development check, failure detective (option 7), and
#    change over time: NFHS-4 -> NFHS-5 links and an NFHS-6 retest (option 9).
# ================================================================

import os
import re
import html
import difflib
import random
import sqlite3
from datetime import datetime
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests

# ---------------- SETTINGS ----------------
NAME     = "CuraTrace"   # project name (renamed from ORACLE, Dec 2026)
PREFIX   = "CT"       # start of every Evidence Card ID, e.g. CT-0001

# The folder for all files. On Windows: C:\CuraTrace\data (an older C:\ORACLE\data
# folder still works). On a web server (Linux): the 'data' folder next to this file.
# CURATRACE_FOLDER can point somewhere else.
def _windows_folder():
    for f in (r"C:\CuraTrace\data", r"C:\ORACLE\data"):
        if os.path.isdir(f):
            return f
    return r"C:\CuraTrace\data"


FOLDER   = os.environ.get("CURATRACE_FOLDER") or os.environ.get("ORACLE_FOLDER") or (
    _windows_folder() if os.name == "nt"
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
RAW      = os.path.join(FOLDER, "India.csv")
READY    = os.path.join(FOLDER, "nfhs5_ready.csv")
PROFILE  = os.path.join(FOLDER, "profile.csv")
DB       = os.path.join(FOLDER, "curatrace_memory.db")
if not os.path.exists(DB) and os.path.exists(os.path.join(FOLDER, "oracle_memory.db")):
    DB = os.path.join(FOLDER, "oracle_memory.db")    # memory saved before the rename
CARDS_TXT  = os.path.join(FOLDER, "evidence_cards.txt")
CARDS_HTML = os.path.join(FOLDER, "evidence_cards.html")
ABC_CSV  = os.path.join(FOLDER, "abc_results.csv")
URL      = "https://raw.githubusercontent.com/SaiSiddhardhaKalla/NFHS/main/India.csv"

# NFHS-6 (2023-24) district fact sheets, PROVISIONAL. Values were parsed from the
# official IIPS fact sheet PDFs by N. K. Patra (github.com/nabinpatra007).
NFHS6    = os.path.join(FOLDER, "nfhs6_district.csv")
URL6     = ("https://raw.githubusercontent.com/nabinpatra007/nfhs6-district-data-india/"
            "main/data/all_india_nfhs6_district.csv")
MIN_CHANGE = 0.2      # smallest link we care about between CHANGES (changes are noisier)

DATASET  = "NFHS-5 district factsheets"
PERIOD   = "2019-21"
MIN_RHO  = 0.3        # smallest strength we care about
ZERO_LIMIT = 0.10     # indicators with more than 10% zeros are unreliable
MIN_HOLD = 30         # fewest hidden-state districts needed for a fair re-test
SEED     = 42         # fixed, so results can be reproduced

KNOWN = {("Female population age 6 years and above who ever attended school (%)",
          "Women who are literate (%)")}

# The "development score" of a district: how well-off it is. NFHS-5 has no
# wealth figure per district, so we combine four strong signs of wealth and
# schooling. Part 5 asks: does a link still hold once this is held steady?
DEVELOPMENT = ["Households using clean fuel for cooking (%)",
               "Population living in households that use an improved sanitation facility (%)",
               "Population living in households with electricity (%)",
               "Women with 10 or more years of schooling (%)"]
MIN_PARTIAL = 0.2     # smallest link we care about AFTER removing development
MIN_STATE   = 10      # fewest districts in a state to study it on its own


def title(text):
    print("\n" + "=" * 64)
    print(text)
    print("=" * 64)


def clean_names(df):
    """Same name cleaning everywhere: hidden spaces, double spaces, one typo."""
    for col in ["State", "District", "Indicator", "Category"]:
        df[col] = df[col].astype(str).str.strip().str.split().str.join(" ")
    df["Indicator"] = df["Indicator"].str.replace("MaleBlood", "Male Blood")
    return df


# ================================================================
#  PART 1: PREPARE DATA  (download -> clean -> quality check)
# ================================================================
def prepare_data():
    title("PART 1: PREPARE DATA")
    os.makedirs(FOLDER, exist_ok=True)

    # 1a. Download (only the first time)
    if not os.path.exists(RAW):
        print("Downloading NFHS-5 district data...")
        pd.read_csv(URL, low_memory=False).to_csv(RAW, index=False)
    data = pd.read_csv(RAW, low_memory=False)
    print("Raw file:", data.shape)

    # 1b. Six data fixes
    data = clean_names(data)
    merged = "Dadra & Nagar Haveli and Daman & Diu"
    data["State"] = data["State"].replace({"Dadra & Nagar Haveli": merged, "Daman & Diu": merged})
    wrong = (data["District"] == "Sahibganj") & data["DISTRICT"].astype(str).str.startswith("Saraikela")
    data.loc[wrong, "District"] = "Saraikela-Kharsawan"
    alcohol = "Men age 15 years and above who consume alcohol (%)"
    rows = data[(data["District"] == "Surajpur") & (data["Indicator"] == alcohol)]
    if len(rows) == 2:
        data.loc[rows.index[0], "District"] = "Sukma"
    data = data[data["District"] != "Data Not Available"]

    per_district = data.groupby(["State", "District"]).size()
    print(f"After 6 fixes: {data['State'].nunique()} states/UTs, "
          f"{len(per_district)} districts, {data['Indicator'].nunique()} indicators")
    if (per_district != 104).any():
        print("WARNING: some districts do not have 104 indicators")

    # 1c. Reshape: one row per district
    wide = data.pivot(index=["State", "District"], columns="Indicator", values="NFHS 5").reset_index()
    names = wide[["State", "District"]]
    values = wide.drop(columns=["State", "District"])

    # 1d. Quality check: zeros are often hidden 'not published' values
    profile = pd.DataFrame({"districts": values.count(), "zeros": (values == 0).sum(),
                            "min": values.min(), "max": values.max(),
                            "mean": values.mean().round(1)})
    profile["zero_share"] = (profile["zeros"] / len(values)).round(3)
    profile["usable"] = profile["zero_share"] <= ZERO_LIMIT
    good = profile[profile["usable"]].index
    ready = values[good].replace(0, np.nan)
    ready = pd.concat([names, ready], axis=1)

    ready.to_csv(READY, index=False)
    profile.to_csv(PROFILE)
    n = len(good)
    print(f"Quality check: {n} usable indicators, {len(profile) - n} set aside (too many zeros)")
    print(f"Possible pairs to test: {n * (n - 1) // 2}")
    print("Saved:", READY)


# ================================================================
#  SHARED: load data and topics
# ================================================================
def load_all():
    if not os.path.exists(READY):
        prepare_data()
    data = pd.read_csv(READY)
    indicators = [c for c in data.columns if c not in ("State", "District")]

    raw = clean_names(pd.read_csv(RAW, low_memory=False))
    topic = raw.drop_duplicates("Indicator").set_index("Indicator")["Category"]
    topic = topic.str.replace(r" among (men|women|Children and Women|Adults)$", "", regex=True)
    topic = topic.replace({
        "Current Use of Family Planning Methods": "Family Planning",
        "Unmet Need for Family Planning":         "Family Planning",
        "Quality of Family Planning Services":    "Family Planning",
        "Delivery Care":                          "Mother and Baby Care",
        "Maternal and Child Health":              "Mother and Baby Care",
    }).to_dict()
    return data, indicators, topic


def is_obvious(x, y, topic):
    return topic.get(x) == topic.get(y) or (x, y) in KNOWN or (y, x) in KNOWN


def split_states(data, parts):
    """Split STATES (not districts) into groups, e.g. parts=[0.7, 0.3]."""
    rng = random.Random(SEED)
    states = sorted(data["State"].unique())
    rng.shuffle(states)
    groups, start = [], 0
    for i, share in enumerate(parts):
        end = len(states) if i == len(parts) - 1 else start + round(len(states) * share)
        groups.append(data[data["State"].isin(states[start:end])])
        start = end
    return groups


# ================================================================
#  PART 2: RESEARCH SESSION WITH MEMORY
# ================================================================
COLUMNS = ["run_id", "tested_at", "x", "y", "topic_x", "topic_y", "dataset", "period",
           "n_disc", "rho_disc", "p_disc", "p_disc_adj", "n_hold", "rho_hold", "p_hold",
           "label", "reason"]


def open_memory():
    con = sqlite3.connect(DB)
    # Version 1 memories did not save the raw p-value (p_disc), which the
    # new luck check needs. Keep the old table safely and start a new one.
    cols = [row[1] for row in con.execute("PRAGMA table_info(experiments)")]
    if cols and "p_disc" not in cols:
        con.execute("ALTER TABLE experiments RENAME TO experiments_v1")
        print("Old (version 1) memory kept as table 'experiments_v1'. Starting a new memory.")
    con.execute("""
        CREATE TABLE IF NOT EXISTS experiments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT, tested_at TEXT,
            x TEXT, y TEXT, topic_x TEXT, topic_y TEXT,
            dataset TEXT, period TEXT,
            n_disc INTEGER, rho_disc REAL, p_disc REAL, p_disc_adj REAL,
            n_hold INTEGER, rho_hold REAL, p_hold REAL,
            label TEXT, reason TEXT)""")
    return con


def judge(p_adj, rho_disc, n_hold, rho_hold, p_hold):
    """The rules that turn numbers into a label and a reason.
    Used for every experiment, old and new, so the rules are always the same."""
    if p_adj >= 0.05:
        return "Rejected", "not significant after BH"
    if abs(rho_disc) < MIN_RHO:
        return "Pattern", "significant but too weak"
    # It passed on the discovery states, so now the surprise test
    if n_hold < MIN_HOLD:
        return "Supported", "failed on hidden states: too few districts"
    if (rho_hold > 0) != (rho_disc > 0):
        return "Supported", "failed on hidden states: direction flipped"
    if p_hold >= 0.05:
        return "Supported", "failed on hidden states: not significant"
    if abs(rho_hold) < MIN_RHO / 2:
        return "Supported", "failed on hidden states: much weaker"
    return "Validated", "held on hidden states"


def recheck_memory(con, holdout):
    """Apply the luck check to EVERY tested pair in memory at once.

    Benjamini-Hochberg must see all the tests together. As memory grows,
    the bar moves a little, so an old result can change its label.
    Returns how many earlier results changed."""
    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ? AND p_disc IS NOT NULL",
                      con, params=(DATASET,))
    if mem.empty:
        return 0
    mem["p_disc_adj"] = multipletests(mem["p_disc"], method="fdr_bh")[1]

    changed = 0
    for _, r in mem.iterrows():
        # Re-test on hidden states only once per pair, then reuse the numbers
        n_hold, rho_hold, p_hold = r["n_hold"], r["rho_hold"], r["p_hold"]
        needs_hold = r["p_disc_adj"] < 0.05 and abs(r["rho_disc"]) >= MIN_RHO
        if needs_hold and pd.isna(n_hold):
            both = holdout[[r["x"], r["y"]]].dropna()
            n_hold = len(both)
            rho_hold, p_hold = (stats.spearmanr(both[r["x"]], both[r["y"]])
                                if n_hold >= 3 else (0.0, 1.0))
            rho_hold, p_hold = float(rho_hold), float(p_hold)
        label, reason = judge(r["p_disc_adj"], r["rho_disc"],
                              0 if pd.isna(n_hold) else n_hold, rho_hold, p_hold)
        if pd.notna(r["label"]) and r["label"] != label:      # an OLD result changed
            changed += 1
        con.execute("""UPDATE experiments SET p_disc_adj = ?, n_hold = ?, rho_hold = ?,
                       p_hold = ?, label = ?, reason = ? WHERE id = ?""",
                    (float(r["p_disc_adj"]),
                     None if pd.isna(n_hold) else int(n_hold),
                     None if pd.isna(rho_hold) else float(rho_hold),
                     None if pd.isna(p_hold) else float(p_hold),
                     label, reason, int(r["id"])))
    con.commit()
    return changed


def research_session(budget=300):
    title("PART 2: RESEARCH SESSION WITH MEMORY")
    data, indicators, topic = load_all()
    discovery, holdout = split_states(data, [0.7, 0.3])
    con = open_memory()

    done = set()
    for x, y in con.execute("SELECT x, y FROM experiments WHERE dataset = ?", (DATASET,)):
        done.add((x, y)); done.add((y, x))
    print("Experiments already in memory:", len(done) // 2)

    # Repeatable: session 1 always picks the same pairs, then session 2, ...
    session_no = con.execute("SELECT COUNT(DISTINCT run_id) FROM experiments "
                             "WHERE dataset = ?", (DATASET,)).fetchone()[0] + 1
    rnd = random.Random(SEED * 1000 + session_no)
    print("This is research session number", session_no)

    # Choose NEW hypotheses (memory says what to skip)
    all_pairs = list(combinations(indicators, 2))
    rnd.shuffle(all_pairs)
    new_pairs = [p for p in all_pairs if p not in done][:budget]
    print("New hypotheses to test:", len(new_pairs))
    if not new_pairs:
        print("Every pair has been tested. Memory is complete!")
        con.close()
        return

    # Test on discovery states (labels are decided later, all together)
    run_id = f"run-{session_no:03d}-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    now = datetime.now().isoformat(timespec="seconds")
    for x, y in new_pairs:
        r = dict.fromkeys(COLUMNS)
        r.update(run_id=run_id, tested_at=now, x=x, y=y, topic_x=topic.get(x),
                 topic_y=topic.get(y), dataset=DATASET, period=PERIOD)
        if is_obvious(x, y, topic):
            r["label"], r["reason"] = "Rejected", "obvious: same topic"
        else:
            both = discovery[[x, y]].dropna()
            if len(both) < 100:
                r["label"], r["reason"] = "Rejected", "too few districts"
            else:
                rho, p = stats.spearmanr(both[x], both[y])
                r.update(n_disc=len(both), rho_disc=float(rho), p_disc=float(p))
        con.execute(f"INSERT INTO experiments ({', '.join(COLUMNS)}) "
                    f"VALUES ({', '.join('?' * len(COLUMNS))})", [r[c] for c in COLUMNS])
    con.commit()

    # Luck check across ALL of memory, then the surprise test on hidden states
    changed = recheck_memory(con, holdout)

    session = pd.read_sql("SELECT reason FROM experiments WHERE run_id = ?", con, params=(run_id,))
    print("\n--- THIS SESSION ---")
    print(session["reason"].value_counts().to_string())
    if changed:
        print(f"\nMemory re-check: {changed} earlier results changed label, "
              "because the luck check now covers more tests.")

    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(DATASET,))
    con.close()
    print(f"\n--- MEMORY NOW HOLDS {len(mem)} EXPERIMENTS ---")
    print(mem["label"].value_counts().to_string())

    useful = mem[mem["reason"] != "obvious: same topic"].copy()
    useful["topics"] = useful.apply(lambda r: " + ".join(sorted([r["topic_x"], r["topic_y"]])), axis=1)
    learned = useful.groupby("topics")["label"].agg(
        tried="size", validated=lambda s: (s == "Validated").sum())
    learned["success_rate"] = (learned["validated"] / learned["tried"]).round(2)
    learned = learned[learned["tried"] >= 5].sort_values("success_rate", ascending=False)
    print("\nMost promising topic pairs:")
    print(learned.head(5).to_string())
    print("\nLeast promising topic pairs:")
    print(learned.tail(5).to_string())


# ================================================================
#  PART 3: EVIDENCE CARDS
# ================================================================
def evidence_cards(how_many=10):
    title("PART 3: EVIDENCE CARDS")
    con = open_memory()
    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(DATASET,))
    con.close()
    if mem.empty:
        print("Memory is empty - running a research session first.")
        research_session()
        con = open_memory()
        mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(DATASET,))
        con.close()
    con = open_memory()
    try:
        dev = pd.read_sql("SELECT * FROM development_check", con).set_index("id")
        notes = pd.read_sql("SELECT * FROM failure_notes", con).set_index("id")["note"]
    except Exception:                       # Part 5 has not been run yet
        dev, notes = pd.DataFrame(), pd.Series(dtype=str)
    con.close()
    data, _, _ = load_all()
    tn = data[data["State"] == "Tamil Nadu"]
    n_tested = int(mem["p_disc"].notna().sum())

    mem["strength"] = mem["rho_hold"].abs()
    failed = mem[mem["reason"].str.startswith("failed", na=False) & mem["rho_hold"].notna()]
    chosen = pd.concat([
        mem[mem["label"] == "Validated"].sort_values("strength", ascending=False).head(how_many),
        failed.sort_values("strength").head(3)])

    def words(rho):
        s = abs(rho)
        size = "weak" if s < 0.3 else "moderate" if s < 0.5 else "strong"
        return size + (" positive (both go up together)" if rho > 0
                       else " negative (one goes up, the other down)")

    def dev_line(i):
        if i not in dev.index:
            return "Not checked (run option 7)"
        d = dev.loc[i]
        return (f"{d['verdict']}: rho {d['rho_disc']:+.2f} -> {d['rho_partial']:+.2f} after holding "
                f"wealth and schooling steady (hidden states: {d['rho_partial_hold']:+.2f})")

    cards = []
    for _, r in chosen.iterrows():
        both = tn[[r["x"], r["y"]]].dropna()
        if len(both) >= 10:
            rt, pt = stats.spearmanr(both[r["x"]], both[r["y"]])
            tn_line = f"rho = {rt:+.2f}, p = {pt:.3f}, n = {len(both)} districts"
        else:
            tn_line = "not enough Tamil Nadu districts"
        passed = r["label"] == "Validated"
        validation = (f"PASSED. Hidden states: rho = {r['rho_hold']:+.2f}, p = {r['p_hold']:.1e}, "
                      f"n = {int(r['n_hold'])} districts" if passed else
                      f"FAILED ({r['reason']}). Hidden states: rho = {r['rho_hold']:+.2f}, "
                      f"p = {r['p_hold']:.2f}, n = {int(r['n_hold'])} districts")
        cards.append({
            "Discovery ID": f"{PREFIX}-{int(r['id']):04d}",
            "Evidence level": "VALIDATED" if passed else "FAILED VALIDATION",
            "Hypothesis": f"Across districts, '{r['x']}' is associated with '{r['y']}'",
            "Topics": f"{r['topic_x']}  x  {r['topic_y']}",
            "Data": f"{r['dataset']} ({r['period']}), district level",
            "Method": f"Spearman rank correlation; Benjamini-Hochberg correction across all "
                      f"{n_tested} pairs tested so far; re-test on 30% of states held out",
            "Discovery result": f"rho = {r['rho_disc']:+.2f} ({words(r['rho_disc'])}), "
                                f"corrected p = {r['p_disc_adj']:.1e}, n = {int(r['n_disc'])} districts",
            "Independent validation": validation,
            "Tamil Nadu case study": tn_line,
            "Development check": dev_line(r["id"]) if passed else "-",
            "Why it failed": "-" if passed else notes.get(r["id"], "Run option 7 to find out."),
            "Alternative explanations": "Both may be driven by a third factor such as wealth, "
                                        "urbanisation or education (confounding).",
            "Limitations": "Association, NOT cause. District averages do not apply to individuals. "
                           "Cross-sectional data from 2019-21 (partly COVID period).",
            "Reproduce": f"run_id {r['run_id']}, memory row id {int(r['id'])}, seed {SEED}",
        })

    lines = []
    for c in cards:
        lines.append("=" * 70)
        lines += [f"{k:<25}: {v}" for k, v in c.items()]
    text = "\n".join(lines + ["=" * 70])
    print(text)
    with open(CARDS_TXT, "w", encoding="utf-8") as f:
        f.write(text)

    page = [f"<html><head><meta charset='utf-8'><title>{NAME} Evidence Cards</title><style>"
            "body{font-family:Arial;background:#f4f4f4;margin:30px}"
            ".card{background:white;border-radius:10px;padding:18px 24px;margin:18px 0;"
            "box-shadow:0 1px 4px #0002;max-width:900px}"
            ".tag{color:white;padding:3px 10px;border-radius:12px;font-weight:bold}"
            "td{padding:4px 10px;vertical-align:top}td.k{color:#555;width:200px}</style></head><body>",
            f"<h1>{NAME} - Evidence Cards</h1>",
            f"<p>{len(mem)} experiments in memory &middot; {(mem['label'] == 'Validated').sum()} "
            f"validated &middot; failures kept on record. Associations only, never causes.</p>"]
    for c in cards:
        colour = "#1a7f37" if c["Evidence level"] == "VALIDATED" else "#b00020"
        page.append(f"<div class='card'><h3>{c['Discovery ID']} <span class='tag' "
                    f"style='background:{colour}'>{c['Evidence level']}</span></h3><table>")
        for k, v in list(c.items())[2:]:
            page.append(f"<tr><td class='k'>{k}</td><td>{html.escape(str(v))}</td></tr>")
        page.append("</table></div>")
    with open(CARDS_HTML, "w", encoding="utf-8") as f:
        f.write("\n".join(page + ["</body></html>"]))
    print("\nSaved:", CARDS_TXT)
    print("Saved:", CARDS_HTML, " <- double-click to open in your browser")


# ================================================================
#  PART 5: DEEPER CHECKS
#   5a. Development check: does a validated link survive once we hold
#       district development (wealth + schooling) steady?
#   5b. Failure detective: WHY did a link fail on the hidden states?
# ================================================================
def development_score(table):
    """0 to 1 for each district: the average rank of the four DEVELOPMENT
    indicators (0 = least developed in this group, 1 = most developed)."""
    return table[DEVELOPMENT].rank(pct=True).mean(axis=1)


def partial_spearman(table, x, y):
    """Spearman correlation of x and y after removing the development score.
    How: rank everything, take away the straight-line effect of development
    from x and from y, then correlate what is left over (the 'residuals')."""
    t = pd.DataFrame({"x": table[x], "y": table[y], "d": development_score(table)}).dropna()
    n = len(t)
    if n < 30:
        return 0.0, 1.0, n
    r = t.rank()
    rx = r["x"] - np.polyval(np.polyfit(r["d"], r["x"], 1), r["d"])
    ry = r["y"] - np.polyval(np.polyfit(r["d"], r["y"], 1), r["d"])
    rho = float(np.corrcoef(rx, ry)[0, 1])
    # t-test with n - 3 degrees of freedom (one variable removed)
    tval = rho * np.sqrt((n - 3) / max(1e-12, 1 - rho ** 2))
    p = float(2 * stats.t.sf(abs(tval), n - 3))
    return rho, p, n


def state_breakdown(table, x, y):
    """Correlation inside each state that has enough districts."""
    out = []
    for state, g in table.groupby("State"):
        both = g[[x, y]].dropna()
        if len(both) >= MIN_STATE:
            rho, p = stats.spearmanr(both[x], both[y])
            out.append((state, float(rho), float(p), len(both)))
    return out


def explain_failure(discovery, holdout, x, y, rho_disc):
    """Look for the reason a link failed, in plain words."""
    notes = []
    sign = 1 if rho_disc > 0 else -1
    hidden = state_breakdown(holdout, x, y)
    flipped = [s for s in hidden if s[1] * sign < -0.1]
    if hidden:
        notes.append(f"In the hidden states it went the opposite way in {len(flipped)} of "
                     f"{len(hidden)} states big enough to check")
    if flipped:
        worst = sorted(flipped, key=lambda s: s[1] * sign)[:3]
        notes.append("strongest reversals: " + ", ".join(
            f"{s[0]} (rho {s[1]:+.2f}, {s[3]} districts)" for s in worst))
    inside = state_breakdown(discovery, x, y)
    if inside:
        avg = float(np.mean([s[1] for s in inside]))
        if abs(avg) < abs(rho_disc) / 2:
            notes.append(f"even in the discovery states the link was weak INSIDE states "
                         f"(average rho {avg:+.2f} vs {rho_disc:+.2f} overall), so it mostly "
                         f"came from differences BETWEEN regions")
    rho_p, p_p, _ = partial_spearman(discovery, x, y)
    if abs(rho_p) < MIN_PARTIAL:
        notes.append(f"after holding development steady it shrank to rho {rho_p:+.2f}, "
                     f"so wealth and schooling may explain it")
    return "; ".join(notes) + "." if notes else "No clear single reason found."


def deeper_checks():
    title("PART 5: DEEPER CHECKS")
    con = open_memory()
    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(DATASET,))
    if mem.empty:
        con.close()
        print("Memory is empty - run some research sessions first (option 2).")
        return
    data, _, _ = load_all()
    discovery, holdout = split_states(data, [0.7, 0.3])

    con.execute("DROP TABLE IF EXISTS development_check")
    con.execute("""CREATE TABLE development_check (
        id INTEGER PRIMARY KEY, rho_disc REAL, rho_partial REAL, p_partial REAL,
        p_partial_adj REAL, rho_partial_hold REAL, p_partial_hold REAL, verdict TEXT)""")
    con.execute("DROP TABLE IF EXISTS failure_notes")
    con.execute("CREATE TABLE failure_notes (id INTEGER PRIMARY KEY, note TEXT)")

    # 5a. Development check on every validated link
    val = mem[mem["label"] == "Validated"]
    val = val[~val["x"].isin(DEVELOPMENT) & ~val["y"].isin(DEVELOPMENT)].copy()
    skipped = (mem["label"] == "Validated").sum() - len(val)
    rows = []
    for _, r in val.iterrows():
        rho_p, p_p, _ = partial_spearman(discovery, r["x"], r["y"])
        rho_h, p_h, _ = partial_spearman(holdout, r["x"], r["y"])
        rows.append([int(r["id"]), r["rho_disc"], rho_p, p_p, rho_h, p_h])
    dev = pd.DataFrame(rows, columns=["id", "rho_disc", "rho_partial", "p_partial",
                                      "rho_partial_hold", "p_partial_hold"])
    if not dev.empty:
        dev["p_partial_adj"] = multipletests(dev["p_partial"], method="fdr_bh")[1]
        survives = ((dev["p_partial_adj"] < 0.05) & (dev["rho_partial"].abs() >= MIN_PARTIAL) &
                    (np.sign(dev["rho_partial_hold"]) == np.sign(dev["rho_partial"])) &
                    (dev["p_partial_hold"] < 0.05))
        dev["verdict"] = np.where(survives, "Survives development check",
                                  "Explained by development")
        dev.to_sql("development_check", con, if_exists="append", index=False)

    # 5b. Failure detective on every link that failed the surprise test
    failed = mem[mem["reason"].str.startswith("failed", na=False)]
    for _, r in failed.iterrows():
        note = explain_failure(discovery, holdout, r["x"], r["y"], r["rho_disc"])
        con.execute("INSERT INTO failure_notes (id, note) VALUES (?, ?)", (int(r["id"]), note))
    con.commit()
    con.close()

    n_surv = int((dev["verdict"] == "Survives development check").sum()) if not dev.empty else 0
    print(f"Development check on {len(dev)} validated links "
          f"({skipped} skipped because they ARE development indicators):")
    print(f"  Survive development check : {n_surv}")
    print(f"  Explained by development  : {len(dev) - n_surv}")
    if n_surv:
        top = dev[dev["verdict"] == "Survives development check"].copy()
        top["strength"] = top["rho_partial"].abs()
        top = top.sort_values("strength", ascending=False).head(5).merge(mem[["id", "x", "y"]], on="id")
        print("\nStrongest links that remain after removing development (the real surprises):")
        for _, r in top.iterrows():
            print(f"  {PREFIX}-{r['id']:04d}  rho {r['rho_disc']:+.2f} -> {r['rho_partial']:+.2f}  "
                  f"{r['x'][:45]}  <->  {r['y'][:45]}")
    print(f"\nFailure detective explained {len(failed)} failed links. Example:")
    if len(failed):
        r = failed.iloc[0]
        print(f"  {PREFIX}-{int(r['id']):04d}: {r['x'][:40]} <-> {r['y'][:40]}")
        print("  " + explain_failure(discovery, holdout, r["x"], r["y"], r["rho_disc"]))
    print("\nSaved in memory: tables development_check and failure_notes")


# ================================================================
#  PART 8: CHANGE OVER TIME  (NFHS-4 2015-16 -> NFHS-5 2019-21 -> NFHS-6 2023-24)
#   8a. Changing together: did districts that improved in one thing also
#       improve in another between NFHS-4 and NFHS-5?
#   8b. NFHS-6 retest: do the NFHS-5 findings hold again on brand-new data?
#       ("a failed idea is not false forever": failures get a second chance)
# ================================================================
def load_nfhs4():
    """NFHS-4 values for the same districts (from the NFHS-5 district fact sheets).
    A 0 means 'no comparable NFHS-4 value' (for example a new district)."""
    raw = clean_names(pd.read_csv(RAW, low_memory=False))
    merged = "Dadra & Nagar Haveli and Daman & Diu"
    raw["State"] = raw["State"].replace({"Dadra & Nagar Haveli": merged, "Daman & Diu": merged})
    wrong = (raw["District"] == "Sahibganj") & raw["DISTRICT"].astype(str).str.startswith("Saraikela")
    raw.loc[wrong, "District"] = "Saraikela-Kharsawan"
    alcohol = "Men age 15 years and above who consume alcohol (%)"
    rows = raw[(raw["District"] == "Surajpur") & (raw["Indicator"] == alcohol)]
    if len(rows) == 2:
        raw.loc[rows.index[0], "District"] = "Sukma"
    raw = raw[raw["District"] != "Data Not Available"]
    wide = raw.pivot_table(index=["State", "District"], columns="Indicator", values="NFHS 4",
                           aggfunc="first").reset_index()
    return wide.replace(0, np.nan)


def _key(name):
    """Indicator name -> simple key, so 'weight-for-height)14 (%)' matches 'weight for height) (%)'."""
    s = str(name).lower().replace("fo rheight", "for height")
    s = re.sub(r"(?<=[a-z)])\d{1,2}(?=\s*[(,]|\s*$)", "", s)   # footnote numbers
    s = re.sub(r",\s*\d{1,2}(?=\s*\()", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def nfhs6_mapping(indicators, n6):
    """Match each NFHS-5 indicator to its NFHS-6 twin (same wording, same sex)."""
    six = n6.drop_duplicates(["category", "indicator"])[["category", "indicator"]]
    cands = []
    for _, r in six.iterrows():
        sex = r["category"].strip().lower() if r["category"].strip().lower() in ("women", "men") else ""
        cands.append((sex, _key(r["indicator"]), r["indicator"]))
    best = {}
    for ind in indicators:
        sex, name = "", ind
        for word, tag in (("Female ", "women"), ("Male ", "men")):
            if ind.startswith(word):
                sex, name = tag, ind[len(word):]
        k5 = _key(name)
        if k5.startswith("elevatedbloodpressureortakingmedicine"):
            k5 = "elevatedbloodpressuresystolic"
        for csex, k6, orig in cands:
            if csex != sex:
                continue
            ok = k5 == k6 or (len(k5) >= 25 and k6.startswith(k5[:45])) or (len(k6) >= 25 and k5.startswith(k6[:45]))
            if ok:
                score = difflib.SequenceMatcher(None, k5, k6).ratio()
                if ind not in best or score > best[ind][1]:
                    best[ind] = ((csex, k6), score)
    # one NFHS-6 indicator may belong to only one NFHS-5 indicator: keep the closest
    owner = {}
    for ind, (target, score) in best.items():
        if target not in owner or score > best[owner[target]][1]:
            owner[target] = ind
    return {ind: target for target, ind in owner.items()}


def load_nfhs6(indicators=None):
    """NFHS-6 district table with columns named like NFHS-5, plus the mapping used."""
    if not os.path.exists(NFHS6):
        print("Downloading NFHS-6 (provisional) district data...")
        pd.read_csv(URL6).to_csv(NFHS6, index=False)
    n6 = pd.read_csv(NFHS6)
    if indicators is None:
        indicators = [c for c in pd.read_csv(READY, nrows=1).columns if c not in ("State", "District")]
    mapping = nfhs6_mapping(indicators, n6)
    n6["sex"] = n6["category"].str.strip().str.lower().where(
        n6["category"].str.strip().str.lower().isin(["women", "men"]), "")
    n6["key"] = n6["indicator"].map(_key)
    rev = {target: ind for ind, target in mapping.items()}
    n6["ind5"] = [rev.get((sx, k)) for sx, k in zip(n6["sex"], n6["key"])]
    n6 = n6.dropna(subset=["ind5"])
    wide = n6.pivot_table(index=["state", "district"], columns="ind5", values="nfhs6_value",
                          aggfunc="first").reset_index()
    wide = wide.rename(columns={"state": "State", "district": "District"})
    for c in wide.columns[2:]:
        wide[c] = pd.to_numeric(wide[c], errors="coerce").astype(float)
    wide = wide.replace(0, np.nan)
    return wide, mapping


def time_checks():
    title("PART 8: CHANGE OVER TIME (NFHS-4 -> NFHS-5 -> NFHS-6)")
    con = open_memory()
    mem = pd.read_sql("SELECT * FROM experiments WHERE dataset = ?", con, params=(DATASET,))
    if mem.empty:
        con.close()
        print("Memory is empty - run some research sessions first (option 2).")
        return
    data, indicators, topic = load_all()

    # ---------- 8a. Changing together (NFHS-4 -> NFHS-5) ----------
    n4 = load_nfhs4()
    both = data.merge(n4, on=["State", "District"], suffixes=("", "__4"))
    change = pd.DataFrame({"State": both["State"], "District": both["District"]})
    for ind in indicators:
        if ind + "__4" in both.columns:
            change[ind] = both[ind] - both[ind + "__4"]
    usable = [c for c in indicators if c in change.columns and change[c].notna().sum() >= 300]
    print(f"NFHS-4 -> NFHS-5: {len(usable)} indicators have a comparable change in 300+ districts")
    disc, hold = split_states(change, [0.7, 0.3])
    rows = []
    for x, y in combinations(usable, 2):
        if is_obvious(x, y, topic):
            continue
        a = disc[[x, y]].dropna()
        if len(a) < 100:
            continue
        rho, p = stats.spearmanr(a[x], a[y])
        b = hold[[x, y]].dropna()
        rh, ph = stats.spearmanr(b[x], b[y]) if len(b) >= MIN_HOLD else (0.0, 1.0)
        rows.append([x, y, topic.get(x), topic.get(y), len(a), float(rho), float(p),
                     len(b), float(rh), float(ph)])
    ch = pd.DataFrame(rows, columns=["x", "y", "topic_x", "topic_y", "n_disc", "rho_disc", "p_disc",
                                     "n_hold", "rho_hold", "p_hold"])
    ch["p_disc_adj"] = multipletests(ch["p_disc"], method="fdr_bh")[1]
    strong = (ch["p_disc_adj"] < 0.05) & (ch["rho_disc"].abs() >= MIN_CHANGE)
    held = strong & (np.sign(ch["rho_hold"]) == np.sign(ch["rho_disc"])) & (ch["p_hold"] < 0.05) & \
        (ch["rho_hold"].abs() >= MIN_CHANGE / 2)
    ch["verdict"] = np.select([held, strong], ["Validated change link", "Failed on hidden states"],
                              "Not a change link")
    ch.to_sql("change_links", con, if_exists="replace", index=False)
    print(f"  pairs of changes tested: {len(ch)}")
    print(f"  passed luck check + strength (|rho| >= {MIN_CHANGE}): {int(strong.sum())}")
    print(f"  validated on hidden states: {int(held.sum())}")

    # ---------- 8b. NFHS-6 retest ----------
    n6, mapping = load_nfhs6(indicators)
    print(f"\nNFHS-6 (provisional): {len(n6)} districts, {len(mapping)} of {len(indicators)} "
          "indicators matched to NFHS-5")
    pd.DataFrame([(k, v[0], v[1]) for k, v in mapping.items()],
                 columns=["nfhs5_indicator", "nfhs6_sex", "nfhs6_key"]).to_sql(
        "nfhs6_mapping", con, if_exists="replace", index=False)
    tested = mem[mem["p_disc"].notna()]
    keep = tested[tested["label"].isin(["Validated", "Supported"])]
    rows = []
    for _, r in keep.iterrows():
        if r["x"] not in n6.columns or r["y"] not in n6.columns:
            continue
        t = n6[[r["x"], r["y"]]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(t) < 100 or t[r["x"]].nunique() < 3 or t[r["y"]].nunique() < 3:
            continue
        rho6, p6 = stats.spearmanr(t[r["x"]], t[r["y"]])
        rows.append([int(r["id"]), r["label"], len(t), float(rho6), float(p6), float(r["rho_disc"])])
    rt = pd.DataFrame(rows, columns=["id", "label_nfhs5", "n6", "rho6", "p6", "rho_nfhs5"])
    if not rt.empty:
        rt["p6_adj"] = multipletests(rt["p6"], method="fdr_bh")[1]
        again = (np.sign(rt["rho6"]) == np.sign(rt["rho_nfhs5"])) & (rt["p6_adj"] < 0.05) & \
            (rt["rho6"].abs() >= MIN_RHO / 2)
        rt["verdict"] = np.where(rt["label_nfhs5"] == "Validated",
                                 np.where(again, "Held again in NFHS-6", "Did not hold in NFHS-6"),
                                 np.where(again, "Second chance: holds in NFHS-6", "Still fails in NFHS-6"))
    rt.to_sql("nfhs6_retest", con, if_exists="replace", index=False)
    con.commit()
    con.close()
    if rt.empty:
        print("No findings could be retested.")
        return
    v = rt["verdict"].value_counts()
    nv = int((rt["label_nfhs5"] == "Validated").sum())
    nf = len(rt) - nv
    print(f"  validated NFHS-5 findings retested on NFHS-6: {nv}")
    print(f"    held again: {v.get('Held again in NFHS-6', 0)}   did not hold: {v.get('Did not hold in NFHS-6', 0)}")
    print(f"  failed NFHS-5 findings given a second chance: {nf}")
    print(f"    now hold: {v.get('Second chance: holds in NFHS-6', 0)}   still fail: {v.get('Still fails in NFHS-6', 0)}")
    print("\nSaved in memory: tables change_links, nfhs6_retest, nfhs6_mapping")


# ================================================================
#  PART 6: DASHBOARD (opens in your web browser)
# ================================================================
def open_dashboard():
    import subprocess, sys
    here = os.path.dirname(os.path.abspath(__file__))
    app = os.path.join(here, "curatrace_dashboard.py")
    if not os.path.exists(app):
        print("curatrace_dashboard.py must be in the same folder as curatrace.py:", here)
        return
    # IDLE runs Python as 'pythonw.exe' (no window). Streamlit needs the
    # normal 'python.exe', so use that one if it is there.
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):
        console = python[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(console):
            python = console
    try:
        import streamlit  # noqa: F401  (only checking it is installed)
    except ImportError:
        print("Streamlit is not installed. In Command Prompt type:  py -m pip install streamlit plotly")
        return
    print("Starting the dashboard... your browser will open in about 10 seconds.")
    print("To stop it later, close the black window that appears.")
    # headless = no 'Email:' question on the first run; we open the browser ourselves
    subprocess.Popen([python, "-m", "streamlit", "run", app, "--server.headless", "true",
                      "--server.port", "8501", "--browser.gatherUsageStats", "false"],
                     cwd=here, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    import time, webbrowser
    time.sleep(8)
    webbrowser.open("http://localhost:8501")
    print("If the page is blank, wait a few seconds and press Reload in the browser.")


# ================================================================
#  PART 4: THE A/B/C/D EXPERIMENT (does memory help, and WHY?)
# ================================================================
VERSIONS = {
    "A": "A: no memory",
    "D": "D: no repeats, no learning",
    "B": "B: memory (learns)",
    "C": "C: memory + validation",
}


def experiment_setup():
    """Shared by option 4 and the dashboard: three state groups and every
    pair's correlation in each group, worked out once."""
    data, indicators, topic = load_all()
    pool = [p for p in combinations(indicators, 2) if not is_obvious(p[0], p[1], topic)]
    disc, valid, exam = split_states(data, [0.5, 0.25, 0.25])

    def corr(table, x, y):
        both = table[[x, y]].dropna()
        if len(both) < 30:
            return 0.0, 1.0
        rho, p = stats.spearmanr(both[x], both[y])
        return float(rho), float(p)

    R = {p: {"disc": corr(disc, *p), "valid": corr(valid, *p), "exam": corr(exam, *p)} for p in pool}
    return {"pool": pool, "R": R, "topic": topic, "sizes": (len(disc), len(valid), len(exam)),
            "exam_states": sorted(exam["State"].unique())}


def holds(rho_ref, test):
    """Does a re-test agree? Same direction, significant, not much weaker."""
    rho, p = test
    return (rho > 0) == (rho_ref > 0) and p < 0.05 and abs(rho) >= MIN_RHO / 2


def run_version(S, version, seed, budget=600, round_size=50, curve=False):
    """One run of one version (A, B, C or D). With curve=True it also returns
    how many exam-passing findings it had after every round."""
    pool, R, topic = S["pool"], S["R"], S["topic"]

    def topics_of(p):
        return " + ".join(sorted([topic.get(p[0]), topic.get(p[1])]))

    def passing(tested):
        """Luck check across EVERYTHING this version has tested so far."""
        if not tested:
            return set()
        adj = multipletests([R[p]["disc"][1] for p in tested], method="fdr_bh")[1]
        ok = set()
        for p, a in zip(tested, adj):
            good = a < 0.05 and abs(R[p]["disc"][0]) >= MIN_RHO
            if version == "C":
                good = good and holds(R[p]["disc"][0], R[p]["valid"])
            if good:
                ok.add(p)
        return ok

    def real(found):
        return sum(1 for p in found if holds(R[p]["disc"][0], R[p]["exam"]))

    rnd = random.Random(seed)
    tested, tested_set, score, points = [], set(), {}, [(0, 0)]
    used = repeats_used = 0
    while used < budget:
        if version == "A":                            # random, may repeat
            batch = [rnd.choice(pool) for _ in range(round_size)]
        else:
            fresh = [p for p in pool if p not in tested_set]
            if not fresh:
                break
            rnd.shuffle(fresh)
            if version in "BC":                       # learn from memory
                fresh.sort(key=lambda p: (score.get(topics_of(p), [0, 0])[0] + 1) /
                                         (score.get(topics_of(p), [0, 0])[1] + 2), reverse=True)
                best = int(round_size * 0.8)                  # 80% best ideas
                batch = fresh[:best]
                batch += rnd.sample(fresh[best:], min(round_size - best, len(fresh) - best))
            else:                                     # D: fresh, but random order
                batch = fresh[:round_size]
        used += len(batch)
        new_this_round = []
        for p in batch:
            if p in tested_set:
                repeats_used += 1
            else:
                tested_set.add(p); tested.append(p); new_this_round.append(p)
        if version in "BC" or curve:
            ok = passing(tested)
            if version in "BC":                       # update what memory has learned
                for p in new_this_round:
                    s_, t = score.get(topics_of(p), [0, 0])
                    score[topics_of(p)] = [s_ + (p in ok), t + 1]
            if curve:
                points.append((used, real(ok)))
    reported = passing(tested)
    n_real = real(reported)
    result = {"tests": used, "repeats": repeats_used, "reported": len(reported),
              "pass_exam": n_real, "false_alarms": len(reported) - n_real}
    return (result, points) if curve else result


def abc_experiment(budget=600, round_size=50, repeats=10):
    title("PART 4: THE A/B/C/D EXPERIMENT")
    print("Pre-computing correlations... (about 20 seconds)")
    S = experiment_setup()
    d_n, v_n, e_n = S["sizes"]
    print(f"Discovery: {d_n} districts | Validation: {v_n} | FINAL EXAM: {e_n}")
    print("Exam states (no version sees them):", ", ".join(S["exam_states"]))

    rows = []
    for seed in range(repeats):
        for v in VERSIONS:
            res = run_version(S, v, seed, budget, round_size)
            res["version"], res["seed"] = v, seed
            rows.append(res)
    results = pd.DataFrame(rows)
    summary = results.groupby("version")[["tests", "repeats", "reported",
                                           "pass_exam", "false_alarms"]].mean().round(1)
    summary["pass_exam_sd"] = results.groupby("version")["pass_exam"].std().round(1)
    summary["false_alarm_rate"] = (summary["false_alarms"] / summary["reported"]).round(3)
    summary = summary.loc[list(VERSIONS)]
    summary.index = list(VERSIONS.values())

    print(f"\nRESULTS (average of {repeats} runs, each version gets {budget} tests)")
    print(summary.to_string())
    a, d, b, c = summary["pass_exam"]
    fa = summary["false_alarm_rate"]
    print(f"\nFindings that PASS the final exam:  A = {a}   D = {d}   B = {b}   C = {c}")
    print(f"Memory (B) vs no memory (A): {(b / a - 1):+.0%}")
    print(f"  of which: not repeating   (D vs A): {(d / a - 1):+.0%}")
    print(f"            LEARNING        (B vs D): {(b / d - 1):+.0%}")
    print("False alarm rate:  " + "   ".join(f"{k} = {v:.1%}" for k, v in zip(VERSIONS, fa)))
    results.to_csv(ABC_CSV, index=False)
    print("Saved:", ABC_CSV)


def run_everything():
    """Fill the whole memory, then run every check, ready for the dashboard."""
    prepare_data()
    while True:
        con = open_memory()
        tested = con.execute("SELECT COUNT(*) FROM experiments WHERE dataset = ?",
                             (DATASET,)).fetchone()[0]
        con.close()
        _, indicators, _ = load_all()
        if tested >= len(indicators) * (len(indicators) - 1) // 2:
            break
        research_session()
    deeper_checks()
    time_checks()
    evidence_cards()
    abc_experiment()


# ================================================================
#  MENU
# ================================================================
def menu():
    while True:
        print("\n" + "=" * 64)
        print(f" {NAME} - Autonomous Public Health Knowledge Discovery Engine")
        print("=" * 64)
        print(" 1. Prepare data (download, clean, quality check)")
        print(" 2. Run a research session (memory)")
        print(" 3. Make Evidence Cards")
        print(" 4. Run the A/B/C/D experiment")
        print(" 5. Run everything (1 -> 2 until memory is full -> 5 -> 3 -> 4)")
        print(" 6. Reset memory (delete the memory file)")
        print(" 7. Deeper checks (development check + failure detective)")
        print(" 8. Open the dashboard in your browser")
        print(" 9. Change over time (NFHS-4 -> NFHS-5 -> NFHS-6 retest)")
        print(" 0. Exit")
        choice = input("Choose: ").strip()
        if choice == "1":
            prepare_data()
        elif choice == "2":
            research_session()
        elif choice == "3":
            evidence_cards()
        elif choice == "4":
            abc_experiment()
        elif choice == "5":
            run_everything()
        elif choice == "6":
            if os.path.exists(DB):
                os.remove(DB)
            print("Memory reset.")
        elif choice == "7":
            deeper_checks()
        elif choice == "8":
            open_dashboard()
        elif choice == "9":
            time_checks()
        elif choice == "0":
            print("Goodbye!")
            break
        else:
            print("Please type a number from the menu.")


if __name__ == "__main__":
    menu()
