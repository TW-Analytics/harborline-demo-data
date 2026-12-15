# Harborline Marine Services — Demo Data

Synthetic data behind the **Tidewater Analytics "Small Business Command Center"** Power BI demo.

> **Harborline Marine Services is a fictional company.** Every customer, technician, vessel and dollar figure in this repository is generated. Any resemblance to a real business or person is coincidental.

## The company

A three-yard marine service business in Hampton Roads, Virginia:

| Yard | City | Slips | Service bays |
|---|---|---|---|
| Willoughby Bay Yard | Norfolk | 120 | 6 |
| Sunset Creek Yard | Hampton | 80 | 4 |
| Lynnhaven Yard | Virginia Beach | 150 | 7 |

The yards do repairs (engine, drive, electrical, hull and paint), seasonal work (spring commissioning, winterization, shrink wrap) and slip rentals. Customers can join a **Care Plan** service agreement.

## Data model (star schema)

| Table | Grain | Notes |
|---|---|---|
| `fact_work_orders` | one row per work order | labor and parts revenue and cost, turnaround, comeback flag, CSAT (1–5, about 40% surveyed) |
| `fact_slip_rentals` | location × month | slips available and occupied, slip revenue |
| `fact_tech_capacity` | technician × week | available hours (used for utilization) |
| `fact_revenue_targets` | location × month | budgeted service revenue |
| `dim_date` | day | calendar from 2025-01-01 to the end of the current year |
| `dim_location`, `dim_service`, `dim_technician`, `dim_customer` | | descriptive attributes |

Keys: `location_id`, `service_id`, `technician_id`, `customer_id`. Work orders join to `dim_date` on `open_date`.

## Refresh

`generator/generate.py` rebuilds every table from 2025-01-01 through the "as of" date. Each day is drawn from its own seed, so the past never changes between runs. Only new days are added, and open work orders close out as time passes.

A GitHub Action (`.github/workflows/refresh-data.yml`) runs every Monday and commits the updated CSVs. Power BI reads the raw files from this repo directly, so a scheduled refresh in the Power BI service always picks up the latest week.

```bash
pip install -r requirements.txt
python generator/generate.py --as-of 2026-12-14 --out data
```

## Built by

[Tidewater Analytics](https://www.twanalytics.llc) — data analytics and Power BI consulting for Hampton Roads businesses.
