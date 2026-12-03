# Testing summary

The preceding application version passed 52 tests (30 core tests and 22 regression tests). The original results are retained in `evidence/tests.txt`.

| Area | Checks |
|---|---|
| Authentication | Password hashing, invalid credentials, roles and concurrent setup |
| Records | CRUD, input validation, unique keys and linked deletion |
| Appointments | Time clashes, recorded appointment protection and concurrent booking |
| Reports | SQL results, CSV export and stale-result prevention |
| Database | Integrity, foreign keys and indexes |

The final interface revision removes redundant labels and replaces placeholder appointment notes. Python syntax and bundled database checks passed. The complete final regression run passed all 52 tests in 15.667 seconds, with no failures or skips. See `evidence/recheck.txt`, `evidence/final_test_environment.txt` and `evidence/final_database_check.json`. The Windows launcher was inspected but native Windows execution has not been tested.

The screenshots in `evidence/screenshots` show the final revision, captured on Linux with a virtual display using a temporary database copy. Tests used the same platform; native Windows execution remains unverified.

The isolated 100,000-row benchmark measures indexed SQL query performance, not end-to-end GUI speed. The application does not implement database encryption, audit logging, rate limiting or password recovery.
