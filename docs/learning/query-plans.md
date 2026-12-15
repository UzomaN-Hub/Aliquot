# Query plans and EXPLAIN ANALYZE

**What it is.** Before Postgres runs a query it picks a *plan*: which index to use, which table to read whole, and how to join. `EXPLAIN` shows the plan. `EXPLAIN ANALYZE` also runs the query and shows the real time and row counts of each step.

**Words you'll see**
- **Seq Scan:** reads every row of a table. Fine for 50 tests; terrible for a million samples.
- **Index Scan / Index Only Scan / Bitmap Heap Scan:** jumps to the rows it needs through an index.
- **Nested Loop / Hash Join:** two ways of joining tables. A hash join builds a lookup table once, so it's better for big joins.
- **Execution Time / Planning Time:** milliseconds spent running and planning.

**Why we test it on a million samples.** With a handful of rows Postgres reads tables whole because that's quicker, and every screen feels instant. The missing index only hurts after years of data, when it's too late. So we build a big dataset and check every screen's queries against it.

**What goes wrong without it:** a screen that took 5 ms on day one takes 5 seconds in year three, and the lab's busiest hour freezes.

**Try it yourself** (from `apps/api`, Docker running):
```
uv run python -m app.scripts.perf_seed --labs 2 --samples 20000
uv run python -m app.scripts.perf_explain
```
pip equivalent: activate the virtual environment, then `python -m app.scripts.perf_seed …`.

**Where it's used in Aliquot**
- `apps/api/app/scripts/perf_seed.py`: the dataset, in SQL with `generate_series`. While building it we replaced `OFFSET n LIMIT 1` per row (slower with every row) with a numbered join. That is the same lesson in miniature.
- `apps/api/app/scripts/perf_explain.py`: the hook that explains each SELECT the API runs.
- `.github/workflows/performance.yml`: runs it on a million samples on GitHub's machine.
- Decision 064.
