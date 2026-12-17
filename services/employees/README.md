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

Orders are ordered by pickup_time (earliest first, missing times last), then created_at, then ID. Only the earliest PENDING order may be claimed, while earlier PICKING orders are shown as locked. A database transaction/advisory lock serializes competing claims and a unique partial index prevents one employee having two active orders. The assigned employee can finish their order (READY); other users cannot. Logout does not release the assigned order; the same employee can log in again and resume.

The queue refreshes every two seconds. Backend authorization and conflict handling—not the UI alone—enforce the rules.

This prototype uses single-process in-memory login sessions; restarts end sessions but assigned orders persist in Neon. Do not deploy as-is: add persistent sessions, rate limiting, HTTPS, replace test passwords, item scanning and supervisor recovery of abandoned orders. Finish is manual and does not enforce product scanning yet.

Tests: `python -m unittest services.employees.test_employees`.
