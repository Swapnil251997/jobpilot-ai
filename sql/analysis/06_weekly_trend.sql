-- Q: Am I keeping a steady application rhythm? Weekly volume, 4-week rolling average and running total.
-- Techniques: strftime date bucketing, window frames (ROWS BETWEEN), running SUM
WITH weekly AS (
    SELECT
        date(applied_date, 'weekday 1', '-7 days') AS week_start,   -- Monday of the week
        COUNT(*)                                  AS applications,
        SUM(was_shortlisted)                      AS shortlisted
    FROM v_application_funnel
    GROUP BY week_start
)
SELECT
    week_start,
    applications,
    shortlisted,
    ROUND(AVG(applications) OVER (ORDER BY week_start ROWS BETWEEN 3 PRECEDING AND CURRENT ROW), 1) AS rolling_4wk_avg,
    SUM(applications) OVER (ORDER BY week_start)                                                    AS running_total
FROM weekly
ORDER BY week_start;
