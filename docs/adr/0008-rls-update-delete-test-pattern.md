# ADR-0008: Test RLS-blocked UPDATE/DELETE via affected-row-count, not thrown exceptions

**Decision**: pgTAP tests that assert a role cannot UPDATE/DELETE a row (e.g. viewer, editor-on-delete) check that the statement affects 0 rows via a small `exec_affected_rows()` helper (`GET DIAGNOSTICS row_count`), not `throws_ok()`.

**Context**: The first version of `tests/db/001_tenant_isolation_and_roles.sql` used `throws_ok()` for these cases and failed 4/14 when run against the real Geonerv project. Investigation showed the RLS itself was correct — Postgres silently excludes rows a `USING` clause doesn't match from `UPDATE`/`DELETE`, affecting 0 rows, rather than raising an exception. Only a failed `WITH CHECK` (rejecting a row after it was already matched and about to be written) raises an exception.

**Alternatives**: Keeping `throws_ok()` and treating the failures as expected — rejected, this would have shipped a permanently-red test suite and trained the team to ignore failures.

**Consequences**: Documented directly in the test file's header comment so the next person adding an RLS test for UPDATE/DELETE doesn't repeat the mistake. All 14 tests pass against the real project as of 2026-09-12 (`tests/db/README.md`).
