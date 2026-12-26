-- Q: Cohort view — of the applications sent each week, what share got a response within 7, 14 and 30 days?
-- Techniques: cohort analysis, conditional aggregation on time-since-event, right-censoring guard
WITH base AS (
    SELECT
        date(applied_date, 'weekday 1', '-7 days')                       AS cohort_week,
        applied_date,
        julianday(first_response_date) - julianday(applied_date)         AS days_to_response
    FROM v_application_funnel
),
ref AS (SELECT MAX(applied_date) AS as_of FROM applications)
SELECT
    cohort_week,
    COUNT(*)                                                                         AS applications,
    ROUND(100.0 * AVG(CASE WHEN days_to_response <= 7  THEN 1.0 ELSE 0 END), 1)      AS responded_7d_pct,
    ROUND(100.0 * AVG(CASE WHEN days_to_response <= 14 THEN 1.0 ELSE 0 END), 1)      AS responded_14d_pct,
    -- only show 30-day rate once the whole cohort is at least 30 days old
    CASE WHEN date(cohort_week, '+36 days') <= ref.as_of
         THEN ROUND(100.0 * AVG(CASE WHEN days_to_response <= 30 THEN 1.0 ELSE 0 END), 1)
    END                                                                              AS responded_30d_pct
FROM base, ref
GROUP BY cohort_week
ORDER BY cohort_week;
