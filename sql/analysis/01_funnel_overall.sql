-- Q: Where do my applications drop off? Stage-by-stage funnel with conversion from the previous stage.
-- Techniques: CTE, UNION ALL, window function LAG, FIRST_VALUE
WITH stages AS (
    SELECT 1 AS step, 'Applied'     AS stage, COUNT(*)              AS apps FROM v_application_funnel
    UNION ALL SELECT 2, 'Viewed',      SUM(was_viewed OR got_response) FROM v_application_funnel
    UNION ALL SELECT 3, 'Any response', SUM(got_response)              FROM v_application_funnel
    UNION ALL SELECT 4, 'Shortlisted', SUM(was_shortlisted)            FROM v_application_funnel
    UNION ALL SELECT 5, 'Interview',   SUM(got_interview)              FROM v_application_funnel
    UNION ALL SELECT 6, 'Offer',       SUM(got_offer)                  FROM v_application_funnel
)
SELECT
    stage,
    apps,
    ROUND(100.0 * apps / LAG(apps) OVER (ORDER BY step), 1)          AS pct_of_previous_stage,
    ROUND(100.0 * apps / FIRST_VALUE(apps) OVER (ORDER BY step), 1)  AS pct_of_applied
FROM stages
ORDER BY step;
