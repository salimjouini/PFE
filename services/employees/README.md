# Employees and picking service

1. Run schema.sql in Neon. This adds picking timestamps and an index enforcing at most one active order per employee. It does not delete existing records.
2. Keep DATABASE_URL in the existing PFE root .env; never commit it.
3. From PFE root:

```powershell
python -m pip install -r services/employees/requirements.txt
python -m services.employees.migrate_demo_passwords
python -m uvicorn services.employees.main:app --port 8001 --reload
```

The password migration converts only the three previously created demo accounts employee1/pass123, employee2/pass456, employee3/pass789 if their stored value still matches the original plaintext. Already hashed accounts remain unchanged.

Employee frontend runs separately on 5173, proxied to 8001. Open an incognito window or different browser for a second employee; tabs in the same browser profile share the login cookie.

Orders are ordered by pickup_time (earliest first, missing times last), then created_at, then ID. Only the earliest PENDING order may be claimed, while earlier PICKING orders are shown as locked. A database transaction/advisory lock serializes competing claims and a unique partial index prevents one employee having two active orders. The assigned employee can finish their order (READY) only after each item has an outcome; other users cannot. Logout does not release the assigned order; the same employee can log in again and resume.

The queue refreshes every two seconds. Backend authorization and conflict handling—not the UI alone—enforce the rules.

This prototype uses single-process in-memory login sessions; restarts end sessions but assigned orders persist in Neon. Do not deploy as-is: add persistent sessions, rate limiting, HTTPS, replace test passwords, item scanning and supervisor recovery of abandoned orders. Finish requires item outcomes but does not enforce product scanning yet.

Tests: `python -m unittest services.employees.test_employees`.


## Guided picking (Sprint 04)

Run **guided_picking.sql**, then **automatic_substitution.sql** in Neon, after schema.sql, before starting the updated service.
It adds item outcomes and the last known picker location without deleting existing records.
Previously prepared orders are not retrospectively marked picked.

- Each newly claimed order starts at B1-N (the B1 entrance).
- Simulated graph: 12 parallel aisles, five section nodes per aisle, 2 m between consecutive nodes, and 4 m between neighbouring aisle ends. Only the two cross-corridors permit aisle changes.
- Storage precedence: AMBIENT, FRIDGE, FROZEN. Within the current group, Dijkstra finds shortest walking distances and greedy nearest-neighbour chooses the next product (ties by order line ID). This is not a globally optimal tour.
- The assigned employee sees one product, quantity, location and image when available. Picked saves progress and selects the next product from the saved location.
- Unavailable automatically selects and displays the best available same-category/same-storage substitute, ranked by similarity to the original name and walking distance from the last attempted shelf. The employee cannot choose from a list. Known insufficient stock and previously attempted products are excluded; unknown stock requires a physical check. If the substitute is also unavailable, the next best substitute replaces it. After at most three substitute attempts, or when no eligible match remains, the original line becomes UNAVAILABLE and picking continues.
- The original product and price remain unchanged; the replacement ID and outcome are recorded separately. No inventory adjustments, customer approval, price reconciliation, allergy checks or partial quantity handling are implemented. The picker location is an estimate based on the last attempted or resolved item, not GPS. Active substitute IDs and failed product IDs are persisted in Neon; the order resumes the same substitute after a refresh. Only the server chooses the replacement, and stale confirmations for an old displayed product are rejected.
- Finish is allowed only once all lines are resolved. All item actions are authorized and sequence-checked on the server.

Tests: `python -m unittest services.employees.test_employees services.employees.test_routing`.

