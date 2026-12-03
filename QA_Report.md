# Testing summary

The preceding application version passed 52 tests (30 core tests and 22 regression tests). The original results are retained in `evidence/tests.txt`.

| Area | Checks |
|---|---|
| Authentication | Password hashing, invalid credentials, roles and concurrent setup |
| Records | CRUD, input validation, unique keys and linked deletion |
| Appointments | Time clashes, recorded appointment protection and concurrent booking |
| Reports | SQL results, CSV export and stale-result prevention |
| Database | Integrity, foreign keys and indexes |

Python syntax and bundled database checks passed. The complete final regression run passed all 52 tests in 15.667 seconds, with no failures or skips. See `evidence/recheck.txt`, `evidence/final_test_environment.txt` and `evidence/final_database_check.json`.  

- Windows testing: Completed.
- Automated tests: 53 passed, zero failed.
- Execution time: 65.967 seconds.
- Windows benchmark: Successfully completed.
 
