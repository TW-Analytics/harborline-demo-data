"""
Harborline Marine Services - synthetic data generator
=====================================================

Builds a star-schema dataset for a FICTIONAL three-location marine services
company in Hampton Roads, Virginia. It powers the Tidewater Analytics
"Small Business Command Center" Power BI demo.

History is deterministic: every day is generated from its own seed, so a run
on any date reproduces the same past and simply extends the data up to the
"as of" date. A weekly GitHub Action re-runs this to keep the demo current.

Planted stories the dashboard should surface:
  1. Strong seasonality: spring commissioning and fall winterization peaks.
  2. Virginia Beach books the most revenue but discounts parts heavily,
     so its gross margin trails the other yards.
  3. A parts supplier price increase from March 2026 was never passed on to
     customers, so parts margin steps down company-wide.
  4. Care Plan members visit more often and churn far less than everyone else.
  5. Hampton is short-staffed in spring: turnaround times balloon and
     satisfaction scores dip from April to June.
  6. One Virginia Beach technician has a high comeback (rework) rate, and
     comebacks are done free of charge.

Usage:
    python generator/generate.py                 # as of today
    python generator/generate.py --as-of 2026-12-14 --out data
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

START = dt.date(2025, 1, 1)
HORIZON = dt.date(2029, 12, 31)          # customer pool is built to here
SUPPLIER_INCREASE = dt.date(2026, 3, 1)  # story 3
SUPPLIER_INCREASE_PCT = 0.14
MASTER_SEED = 20250101


def seed_for(*parts) -> int:
    """Stable seed from any values (independent of Python's hash salt)."""
    key = "|".join(str(p) for p in parts).encode()
    return int(hashlib.sha256(key).hexdigest()[:12], 16) ^ MASTER_SEED


# ---------------------------------------------------------------------------
# Static dimensions
# ---------------------------------------------------------------------------

LOCATIONS = pd.DataFrame([
    # id, name, city, slips, service_bays, labor_rate, parts_markup, slip_rate, opened
    ("NOR", "Willoughby Bay Yard", "Norfolk",        120, 6, 145.0, 0.62, 520.0, "2009-04-01"),
    ("HAM", "Sunset Creek Yard",   "Hampton",         80, 4, 140.0, 0.60, 430.0, "2014-03-15"),
    ("VB",  "Lynnhaven Yard",      "Virginia Beach", 150, 7, 150.0, 0.18, 610.0, "2017-05-01"),
], columns=["location_id", "location_name", "city", "slips", "service_bays",
            "labor_rate", "parts_markup", "monthly_slip_rate", "opened_date"])

# id, name, category, std_hours, std_parts_cost
SERVICES = pd.DataFrame([
    ("S01", "Spring commissioning",          "Commissioning", 4.0, 180),
    ("S02", "Haul-out & bottom paint",       "Hull & Paint",  6.0, 650),
    ("S03", "Engine service",                "Engine",        3.0, 220),
    ("S04", "Engine repair",                 "Engine",        8.0, 900),
    ("S05", "Outdrive & lower unit",         "Drive Systems", 5.0, 450),
    ("S06", "Electrical & electronics",      "Electrical",    4.0, 380),
    ("S07", "Fiberglass & gelcoat repair",   "Hull & Paint",  7.0, 300),
    ("S08", "Detailing",                     "Cosmetic",      3.0,  60),
    ("S09", "Winterization",                 "Winterization", 3.0, 140),
    ("S10", "Shrink wrap",                   "Winterization", 1.5, 120),
    ("S11", "Canvas & upholstery",           "Cosmetic",      4.0, 350),
    ("S12", "Pre-purchase inspection",       "Inspection",    2.5,   0),
], columns=["service_id", "service_name", "service_category",
            "std_labor_hours", "std_parts_cost"])

# Relative demand by service and month (Jan..Dec) - story 1
SEASON = {
    "S01": [0.2, 1.0, 3.5, 4.0, 2.5, 0.6, 0.2, 0.1, 0.1, 0.1, 0.1, 0.1],
    "S02": [0.6, 1.8, 2.6, 2.4, 1.6, 0.8, 0.5, 0.5, 1.2, 1.0, 0.5, 0.4],
    "S03": [0.6, 0.8, 1.4, 1.6, 1.6, 1.4, 1.3, 1.2, 1.1, 1.0, 0.7, 0.5],
    "S04": [0.5, 0.6, 0.9, 1.1, 1.4, 1.6, 1.7, 1.6, 1.2, 0.9, 0.6, 0.5],
    "S05": [0.4, 0.5, 0.9, 1.2, 1.4, 1.5, 1.5, 1.4, 1.1, 0.8, 0.5, 0.4],
    "S06": [0.7, 0.8, 1.1, 1.3, 1.3, 1.2, 1.2, 1.1, 1.0, 0.9, 0.8, 0.7],
    "S07": [0.9, 1.1, 1.3, 1.2, 1.0, 0.9, 0.9, 0.9, 1.0, 1.0, 1.0, 0.9],
    "S08": [0.2, 0.4, 1.0, 1.8, 2.0, 1.8, 1.5, 1.3, 1.0, 0.6, 0.3, 0.2],
    "S09": [0.2, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.4, 3.0, 4.0, 1.5],
    "S10": [0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 2.2, 3.5, 1.2],
    "S11": [0.5, 0.7, 1.2, 1.4, 1.2, 1.0, 0.9, 0.8, 0.8, 0.7, 0.6, 0.5],
    "S12": [0.3, 0.5, 0.9, 1.3, 1.4, 1.3, 1.2, 1.1, 1.0, 0.8, 0.5, 0.3],
}

# Overall shop load by month (multiplies order volume)
LOAD = [0.55, 0.65, 1.05, 1.30, 1.30, 1.10, 1.00, 0.95, 0.90, 1.05, 1.00, 0.65]
# Budget seasonality (share of an average month), set from the 2025 plan
TARGET_SEASON = [0.72, 0.72, 0.98, 1.36, 1.40, 1.18, 1.15, 1.08, 1.00, 0.98, 0.72, 0.70]
WEEKDAY = [1.15, 1.05, 1.0, 1.0, 0.95, 0.45, 0.0]   # Mon..Sun (closed Sunday)

TECH_NAMES = [
    "Marcus Bell", "Dana Whitfield", "Luis Ortega", "Kevin Tran", "Rachel Moore",
    "Andre Simmons", "Tom Kowalski", "Jasmine Reed", "Eli Navarro", "Brian Foster",
    "Chris Delgado", "Monica Hayes", "Sam Pritchard", "Owen Gallagher",
    "Tyler Brooks", "Nina Patel", "Jake Holloway",
]


def build_technicians() -> pd.DataFrame:
    rng = np.random.default_rng(seed_for("techs"))
    roster = {"NOR": 6, "HAM": 4, "VB": 7}
    rows, i = [], 0
    for loc, n in roster.items():
        for k in range(n):
            role = "Lead Technician" if k == 0 else rng.choice(
                ["Marine Technician", "Marine Technician", "Senior Technician",
                 "Apprentice"], p=[0.45, 0.15, 0.25, 0.15])
            cost = {"Lead Technician": 42, "Senior Technician": 36,
                    "Marine Technician": 30, "Apprentice": 21}[role]
            hire = dt.date(2012, 1, 1) + dt.timedelta(days=int(rng.integers(0, 4600)))
            rows.append((f"T{i + 1:02d}", TECH_NAMES[i], loc, role,
                         float(cost + rng.integers(-2, 3)), hire.isoformat()))
            i += 1
    techs = pd.DataFrame(rows, columns=["technician_id", "technician_name",
                                        "location_id", "role", "hourly_cost",
                                        "hire_date"])
    # comeback propensity - story 6 (one VB tech is the outlier)
    techs["comeback_rate"] = 0.03
    vb_ids = techs.loc[techs.location_id == "VB", "technician_id"].tolist()
    techs.loc[techs.technician_id == vb_ids[3], "comeback_rate"] = 0.14
    return techs


def build_customers() -> pd.DataFrame:
    rng = np.random.default_rng(seed_for("customers"))
    first = ["James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael",
             "Linda", "David", "Elizabeth", "William", "Barbara", "Richard",
             "Susan", "Joseph", "Jessica", "Thomas", "Sarah", "Carlos", "Karen",
             "Daniel", "Lisa", "Matthew", "Nancy", "Anthony", "Ashley", "Mark",
             "Emily", "Paul", "Angela", "Steven", "Megan", "Andrew", "Rachel"]
    last = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
            "Davis", "Wilson", "Anderson", "Taylor", "Thomas", "Moore", "Martin",
            "Jackson", "White", "Harris", "Clark", "Lewis", "Walker", "Hall",
            "Young", "King", "Wright", "Scott", "Green", "Baker", "Adams",
            "Nelson", "Carter", "Mitchell", "Roberts", "Turner", "Phillips"]
    vessel_words = ["Sea", "Salt", "Tide", "Wind", "Blue", "Harbor", "Knot",
                    "Reel", "Wave", "Lucky", "Second", "Bay", "Gull", "Marsh"]
    vessel_tails = ["Dancer", "Therapy", "Runner", "Escape", "Chaser", "Spirit",
                    "Time", "Daze", "Hunter", "Dream", "Wind", "Jewel"]

    rows = []
    base = {"NOR": 640, "HAM": 430, "VB": 760}         # existing at START
    monthly_new = {"NOR": 16, "HAM": 10, "VB": 22}
    care_rate = {"NOR": 0.30, "HAM": 0.22, "VB": 0.18}
    channels = ["Google search", "Referral", "Marina walk-in", "Boat show",
                "Facebook", "Repeat slip tenant"]
    ch_p = [0.30, 0.26, 0.16, 0.10, 0.10, 0.08]

    def make(loc: str, acquired: dt.date):
        ctype = rng.choice(["Recreational", "Charter", "Commercial fishing"],
                           p=[0.80, 0.12, 0.08])
        length = int(np.clip(rng.normal({"Recreational": 26, "Charter": 38,
                                         "Commercial fishing": 44}[ctype], 7), 16, 70))
        btype = ("Sportfish" if ctype != "Recreational" else
                 rng.choice(["Center console", "Cruiser", "Sailboat",
                             "Bowrider", "Pontoon", "Trawler"],
                            p=[0.32, 0.18, 0.16, 0.14, 0.10, 0.10]))
        member = bool(rng.random() < care_rate[loc] * (1.4 if ctype != "Recreational" else 1.0))
        # churn - story 4: annual hazard by segment
        hazard = 0.07 if member else (0.12 if ctype == "Commercial fishing" else 0.36)
        dormant_after_days = int(rng.exponential(365.0 / hazard))
        return dict(
            location_id=loc,
            customer_name=f"{rng.choice(first)} {rng.choice(last)}",
            vessel_name=f"{rng.choice(vessel_words)} {rng.choice(vessel_tails)}",
            customer_type=ctype, boat_type=btype, boat_length_ft=length,
            care_plan_member=member,
            acquisition_channel=rng.choice(channels, p=ch_p),
            acquired_date=acquired,
            dormant_date=acquired + dt.timedelta(days=dormant_after_days),
        )

    for loc in ("NOR", "HAM", "VB"):
        for _ in range(base[loc]):
            acq = dt.date(2014, 1, 1) + dt.timedelta(days=int(rng.integers(0, 4017)))
            c = make(loc, acq)
            # existing customers who would already have churned are dropped
            if c["dormant_date"] > START:
                rows.append(c)
        month = START
        while month <= HORIZON:
            season = LOAD[month.month - 1]
            n = rng.poisson(monthly_new[loc] * season)
            for _ in range(n):
                acq = month + dt.timedelta(days=int(rng.integers(0, 28)))
                rows.append(make(loc, acq))
            month = (month.replace(day=1) + dt.timedelta(days=32)).replace(day=1)

    cust = pd.DataFrame(rows).sort_values(["acquired_date", "location_id"]).reset_index(drop=True)
    cust.insert(0, "customer_id", [f"C{i:05d}" for i in range(1, len(cust) + 1)])
    return cust


# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------

def build_work_orders(as_of: dt.date, cust: pd.DataFrame,
                      techs: pd.DataFrame) -> pd.DataFrame:
    svc = SERVICES.set_index("service_id")
    svc_ids = SERVICES.service_id.tolist()
    loc = LOCATIONS.set_index("location_id")
    acq = pd.to_datetime(cust.acquired_date).dt.date.values
    dor = pd.to_datetime(cust.dormant_date).dt.date.values
    weight = (1.0
              + 1.0 * cust.care_plan_member.values
              + np.where(cust.customer_type.values == "Commercial fishing", 1.8, 0)
              + np.where(cust.customer_type.values == "Charter", 1.0, 0))
    orders = []
    day = START
    while day <= as_of:
        for loc_id in ("NOR", "HAM", "VB"):
            rng = np.random.default_rng(seed_for("orders", day.isoformat(), loc_id))
            wk = WEEKDAY[day.weekday()]
            if wk == 0:
                continue
            growth = 1.0 + 0.06 * ((day - START).days / 365.0)
            bays = loc.at[loc_id, "service_bays"]
            lam = bays * 0.92 * LOAD[day.month - 1] * wk * growth
            n = rng.poisson(lam)
            if n == 0:
                continue
            pool = np.where((cust.location_id.values == loc_id) & (acq <= day) & (dor > day))[0]
            if len(pool) == 0:
                continue
            p = weight[pool] / weight[pool].sum()
            chosen = rng.choice(pool, size=n, p=p)
            sw = np.array([SEASON[s][day.month - 1] for s in svc_ids]) + 1e-6
            services = rng.choice(svc_ids, size=n, p=sw / sw.sum())
            loc_techs = techs[techs.location_id == loc_id]
            for ci, sid in zip(chosen, services):
                t = loc_techs.iloc[rng.integers(0, len(loc_techs))]
                length = cust.at[ci, "boat_length_ft"]
                size_f = 0.7 + length / 60.0
                hours = round(float(svc.at[sid, "std_labor_hours"] * size_f
                                    * rng.lognormal(0, 0.28)), 1)
                hours = max(hours, 0.5)
                comeback = bool(rng.random() < t.comeback_rate)
                labor_rev = 0.0 if comeback else round(hours * loc.at[loc_id, "labor_rate"], 2)
                labor_cost = round(hours * t.hourly_cost, 2)
                base_parts = svc.at[sid, "std_parts_cost"] * size_f * rng.lognormal(0, 0.35)
                if comeback:
                    base_parts *= 0.4
                markup = loc.at[loc_id, "parts_markup"]
                # story 3: cost rises, price list does not
                cost_mult = 1.0 + (SUPPLIER_INCREASE_PCT if day >= SUPPLIER_INCREASE else 0.0)
                parts_cost = round(base_parts * cost_mult, 2)
                parts_rev = 0.0 if comeback else round(base_parts * (1 + markup), 2)
                # turnaround - story 5
                ta = 1 + hours / 6.0 + rng.exponential(1.6)
                if loc_id == "HAM" and day.month in (4, 5, 6):
                    ta *= 2.4
                elif LOAD[day.month - 1] >= 1.3:
                    ta *= 1.25
                ta_days = int(round(ta))
                close = day + dt.timedelta(days=ta_days)
                closed = close <= as_of
                # draw unconditionally so history never shifts between runs
                surveyed, noise = rng.random() < 0.42, rng.normal(0, 0.45)
                csat = None
                if closed and surveyed:
                    score = 4.6 - 0.12 * max(ta_days - 3, 0) - (1.6 if comeback else 0)
                    csat = int(np.clip(round(score + noise), 1, 5))
                orders.append((
                    loc_id, cust.at[ci, "customer_id"], t.technician_id, sid,
                    day.isoformat(), close.isoformat() if closed else None,
                    "Closed" if closed else "Open", hours, labor_rev, labor_cost,
                    parts_rev, parts_cost, comeback, ta_days if closed else None, csat,
                ))
        day += dt.timedelta(days=1)

    wo = pd.DataFrame(orders, columns=[
        "location_id", "customer_id", "technician_id", "service_id",
        "open_date", "close_date", "status", "labor_hours", "labor_revenue",
        "labor_cost", "parts_revenue", "parts_cost", "is_comeback",
        "turnaround_days", "csat_score"])
    wo.insert(0, "work_order_id", [f"WO{i:06d}" for i in range(1, len(wo) + 1)])
    wo["csat_score"] = wo["csat_score"].astype("Int64")
    wo["turnaround_days"] = wo["turnaround_days"].astype("Int64")
    return wo


def month_starts(as_of: dt.date):
    m = START
    while m <= as_of:
        yield m
        m = (m + dt.timedelta(days=32)).replace(day=1)


def build_slip_rentals(as_of: dt.date) -> pd.DataFrame:
    occ_season = [0.62, 0.62, 0.70, 0.82, 0.92, 0.96, 0.97, 0.96, 0.90, 0.80, 0.70, 0.64]
    rows = []
    for m in month_starts(as_of):
        for _, l in LOCATIONS.iterrows():
            rng = np.random.default_rng(seed_for("slips", m.isoformat(), l.location_id))
            occ = occ_season[m.month - 1] + rng.normal(0, 0.025)
            if l.location_id == "HAM" and m >= dt.date(2026, 1, 1):
                occ -= 0.06            # Hampton slips softening in 2026
            occ = float(np.clip(occ, 0.3, 1.0))
            occupied = int(round(l.slips * occ))
            rate = l.monthly_slip_rate * (1.04 if m.year >= 2026 else 1.0)
            rows.append((m.isoformat(), l.location_id, int(l.slips), occupied,
                         round(occupied * rate, 2)))
    return pd.DataFrame(rows, columns=["month_start", "location_id", "slips_available",
                                       "slips_occupied", "slip_revenue"])


def build_tech_capacity(as_of: dt.date, techs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    wk = START - dt.timedelta(days=START.weekday())
    while wk <= as_of:
        for _, t in techs.iterrows():
            rng = np.random.default_rng(seed_for("cap", wk.isoformat(), t.technician_id))
            hours = 44.0
            if rng.random() < 0.06:
                hours -= 8 * int(rng.integers(1, 6))   # PTO / training
            rows.append((wk.isoformat(), t.technician_id, t.location_id, hours))
        wk += dt.timedelta(days=7)
    return pd.DataFrame(rows, columns=["week_start", "technician_id", "location_id",
                                       "available_hours"])


def build_targets(as_of: dt.date) -> pd.DataFrame:
    # Plan: 2025 budget near run-rate, 9%/yr growth target from there
    base = {"NOR": 194000, "HAM": 128000, "VB": 205000}
    rows = []
    end = max(as_of, dt.date(as_of.year, 12, 1))
    m = START
    while m <= end:
        for loc_id, b in base.items():
            growth = 1.0 + 0.09 * ((m - START).days / 365.0)
            rows.append((m.isoformat(), loc_id,
                         round(b * TARGET_SEASON[m.month - 1] * growth, -2)))
        m = (m + dt.timedelta(days=32)).replace(day=1)
    return pd.DataFrame(rows, columns=["month_start", "location_id", "revenue_target"])


def build_dates(as_of: dt.date) -> pd.DataFrame:
    end = dt.date(as_of.year, 12, 31)
    d = pd.date_range(START, end, freq="D")
    return pd.DataFrame({
        "date": d.date,
        "year": d.year,
        "quarter": "Q" + d.quarter.astype(str),
        "month_num": d.month,
        "month_name": d.strftime("%b"),
        "year_month": d.strftime("%Y-%m"),
        "week_start": (d - pd.to_timedelta(d.weekday, unit="D")).date,
        "weekday_num": d.weekday + 1,
        "weekday_name": d.strftime("%a"),
        "season": pd.Series(d.month).map({12: "Winter", 1: "Winter", 2: "Winter",
                                          3: "Spring", 4: "Spring", 5: "Spring",
                                          6: "Summer", 7: "Summer", 8: "Summer",
                                          9: "Fall", 10: "Fall", 11: "Fall"}).values,
        "is_past": d.date <= as_of,
    })


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as-of", default=dt.date.today().isoformat())
    ap.add_argument("--out", default="data")
    args = ap.parse_args()
    as_of = dt.date.fromisoformat(args.as_of)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    techs = build_technicians()
    cust_all = build_customers()
    wo = build_work_orders(as_of, cust_all, techs)

    cust = cust_all[cust_all.acquired_date <= as_of].copy()
    last_visit = wo.groupby("customer_id").open_date.max()
    cust["last_visit_date"] = cust.customer_id.map(last_visit)
    cust = cust.drop(columns=["dormant_date"])     # the "truth" stays hidden

    tables = {
        "dim_location": LOCATIONS,
        "dim_service": SERVICES,
        "dim_technician": techs.drop(columns=["comeback_rate"]),
        "dim_customer": cust,
        "dim_date": build_dates(as_of),
        "fact_work_orders": wo,
        "fact_slip_rentals": build_slip_rentals(as_of),
        "fact_tech_capacity": build_tech_capacity(as_of, techs),
        "fact_revenue_targets": build_targets(as_of),
    }
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
        print(f"{name:24s} {len(df):>7,d} rows")
    (out / "_as_of.txt").write_text(as_of.isoformat() + "\n")


if __name__ == "__main__":
    main()
