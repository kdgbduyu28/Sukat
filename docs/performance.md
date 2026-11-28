# Performance notes

All numbers below were measured on 2026-11-23 on an Apple
Silicon MacBook (Postgres 18.4 from Postgres.app, default settings:
`shared_buffers` = 128 MB). Each figure is the median of several runs after
one warm-up run, timed in Python around the full metric call (Django ORM +
Postgres). Run them yourself with `make bench`.

## Dataset

| Table | Rows | Size on disk |
|---|---:|---:|
| `survey_brandrating` | 10,000,000 | 1,246 MB |
| `survey_respondent` | 1,000,000 | 129 MB |
| `survey_ratingsummary` | 447,634 | 60 MB |
| `survey_respondentsummary` | 296,616 | 40 MB |

Whole database: about 1.4 GB. Generating it (`make seed`) takes about 2¾
minutes, most of it Python building the random rows; the `COPY` into
Postgres is fast.

The rating summary is **22× smaller** than the ratings table. The respondent
summary is only **3.4× smaller** than the respondents table: with 24 waves ×
20 brands × 6 age bands × 3 genders × 12 regions × 5 fuel types, the grid
has up to ~518k cells, which is close to 1M respondents. That's why the
NPS gains below are small. The key point for scale: **the grid doesn't grow
with the data.** At hundreds of millions of ratings the rating summary is still ~450k rows.

## Results: raw tables vs summary tables

Final state (after `VACUUM ANALYZE`, with the index changes described below).

### Everyone

| Metric | Raw tables (ms) | Summary tables (ms) | Faster by |
|---|---:|---:|---:|
| NPS trend | 125.1 | 41.2 | 3× |
| Brand funnel | 707.4 | 43.7 | 16× |
| NPS by region | 56.6 | 16.8 | 3× |
| Consideration by age (Velora) | 438.4 | 7.3 | 60× |

### Last 12 months, London, aged 25–44

| Metric | Raw tables (ms) | Summary tables (ms) | Faster by |
|---|---:|---:|---:|
| NPS trend | 71.2 | 25.0 | 3× |
| Brand funnel | 129.3 | 30.4 | 4× |
| NPS by region | 35.7 | 12.8 | 3× |
| Consideration by age (Velora) | 87.9 | 6.5 | 14× |

### Funnel for people who drive Velora

The rating summary has no "current brand" column, so this one always goes to
the raw tables: **224.5 ms**. The dashboard's "under the hood" strip shows
`source: raw` when this happens.

## What changed the raw numbers: VACUUM, not indexes

I benchmarked in steps to see what each change actually did.

| Step | Raw funnel, everyone | Raw funnel, London 25–44 | Funnel, Velora drivers |
|---|---:|---:|---:|
| 1. Straight after the bulk load (Django's default FK indexes) | 2,146 ms | 2,111 ms | 3,188 ms |
| 2. After `VACUUM ANALYZE` | 746 ms | 135 ms | 264 ms |
| 3. Plus a covering index on ratings (387 MB) | 734 ms | 134 ms | 214 ms |
| 4. Plus composite indexes on (wave, brand) | 710 ms | 130 ms | 214 ms |

**Step 2 did almost all the work.** Rows written by a big `COPY` aren't yet
marked as visible to everyone. Until `VACUUM` runs, Postgres has to check
each row's transaction status as it reads it, and it can't trust the
visibility map for index-only scans. The raw funnel's plan was the same
before and after (parallel sequential scan → hash join → aggregate), but the
scan of `survey_brandrating` itself went from ~700 ms to ~125 ms per worker.
So `seed_survey` now runs `VACUUM ANALYZE` after every load. In production
the same applies after any large import: autovacuum gets there eventually,
but not straight away.

**Step 3, a covering index** `(rated_brand_id, respondent_id) INCLUDE
(aware, considered, preferred)`, helped one query by ~20% and cost 387 MB.
**Not kept.**

**Step 4, the composite indexes** on `respondent (wave_id, current_brand_id)`,
`respondentsummary (wave_id, current_brand_id)` and `ratingsummary (wave_id,
rated_brand_id)`, were **never used** (`pg_stat_user_indexes.idx_scan = 0`).
Dashboard queries read a large share of each table, and for that a
sequential scan beats jumping around an index. **Not kept.**

**Dropped one of Django's default indexes.** Django indexes every foreign
key. `survey_brandrating.rated_brand_id` (62 MB) had zero scans across every
benchmark, so it's now `db_index=False` (migration 0002). That means 62 MB
less and faster bulk loads. The cost: deleting a brand would scan the
ratings table to check the foreign key, which is fine for a rare admin
action.

**The index that matters** is the default one on
`survey_brandrating.respondent_id`. Filtered raw queries use it: Postgres
finds the ~24k matching respondents first, then fetches only their ratings:

```
Nested Loop  (actual time=16.403..98.026 rows=79400 loops=3)
  -> Hash Join  (rows=7940 loops=3)                        -- matching respondents
       -> Parallel Seq Scan on survey_respondent
  -> Index Scan using survey_brandrating_respondent_id_... -- just their ratings
Execution Time: 121.635 ms
```

## Reading an EXPLAIN plan

The raw "everyone" funnel, after VACUUM:

```
Finalize GroupAggregate                  (actual time=911..912 rows=20)
  -> Gather Merge (2 workers)
     -> Partial HashAggregate            -- each worker counts its share
        -> Hash Join                     -- rating → brand name
           -> Parallel Seq Scan on survey_brandrating   rows=3.3M per worker
           -> Seq Scan on survey_brand   rows=20
Execution Time: 912.554 ms
```

Read it bottom-up: three processes (the main one plus 2 workers) each scan a
third of the 10M ratings, join them to the 20 brands, count per brand, then
the partial counts are merged. There's no index to use because it needs
every row. The summary version runs the same shape over 447k rows: **41 ms**.

## How this would scale to hundreds of millions of rows

- **Summaries do the heavy lifting.** Their size depends on the number of
  dimension combinations, not on respondents, so dashboard latency stays flat
  as raw data grows. Rebuild them after each load (cron or a Celery task), or
  incrementally per wave.
- **Partition the raw tables by wave** (`PARTITION BY RANGE (wave month)`).
  A date filter then skips whole months (partition pruning), and old waves
  can be archived by detaching a partition.
- **Keep VACUUM/ANALYZE in the load pipeline.** As shown above, that's worth
  more than any index here.
- **Read replica for the dashboard** so heavy reads never slow down data
  loads; **Redis cache** for repeated identical filter combinations.
- **Check index use regularly** (`pg_stat_user_indexes`). Every index costs
  space and write time, so drop the ones nobody uses.
- **On MariaDB/MySQL instead**: no materialized views, so
  summaries are plain tables refreshed by a job (as here); no partial indexes;
  InnoDB tables are clustered on the primary key, so choose it with the main
  access path in mind; `EXPLAIN ANALYZE` exists from MariaDB 10.1 as
  `ANALYZE FORMAT=JSON`.
