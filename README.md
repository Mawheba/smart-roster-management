# Smart Roster Management System

**Live app:** https://mawheba-smart-roster.streamlit.app/

## Run locally
    pip install -r requirements.txt
    streamlit run app.py
No API keys or secrets are needed, so there is no `.env.example`.

## Approach note
Python, Streamlit, Pandas, SQLite and AI assistance. All code is in `app.py`: sample data, database, scheduler, validator, UI. The scheduler is deterministic and rule-based, so every decision can be explained and tested.

## Assumptions
- One weekly off per week; at most 6 working days in a row.
- A process needs `min_staff` people (`peak_min` on `peak_day`).
- `max_load` is the number of brand-process duties one person can handle per day.
- Day and Evening shifts must match. One floater per pod acts as backup.
- Holidays and names are fictional or sample values, editable in the app.

## How I think
1. **Data model:** tables for employees (pod, lead, shift, preferred off, capacity), processes (one row per brand and process with its calendar and staffing), assignments (many-to-many), leaves, holidays, roster (date, employee, status) and covers (temporary backup duty).
2. **Generation and checks:** apply leave and closed days; pick each weekly off by cost (rest limit, then coverage, then pod crowding, then preference); add backup cover for shortages. A separate validator then checks coverage, overload, shift, leave and consecutive days (mandatory), and preferred offs (preference).
3. **Single vs multi brands:** same model. A single-resource brand has no internal redundancy, so it relies on floaters. Multi-person brands can cover each other.
4. **Sole owner unavailable:** each affected process is flagged as a gap. Backups are ranked: already working, same pod, knows the process, lightest load. An off-day backup is marked as owed a comp-off.
5. **Conflicts / short staffing:** coverage outranks preferences. If nobody is eligible the gap stays visible and publishing is blocked.
6. **Automated vs human:** generation, initial backup cover and validation are automatic. Changes after generation, callbacks and publishing are the manager's call, since they affect people.
7. **Doubling scale:** PostgreSQL, logins and roles, stored monthly versions, and an optimisation solver (OR-Tools CP-SAT) instead of greedy choices.
8. **One more week:** keep manual edits across regeneration and months, automatic comp-off ledger, audit log, tests, approval workflow.

## Known limitations
One month is stored at a time (changing month regenerates and drops manual day edits; leaves are kept). All visitors share one database, and hosted data can reset on restart. Publishing is a confirmation only.
