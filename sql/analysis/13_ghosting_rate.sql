-- Q: Where do I get ghosted? Applications older than 21 days with no response at all, by source.
-- Techniques: date filter relative to the latest data date, conditional aggregation
WITH ref AS (SELECT MAX(applied_date) AS as_of FROM applications)
SELECT
    f.source                                            AS job_source,
    COUNT(*)                                            AS apps_older_than_21d,
    SUM(CASE WHEN f.got_response = 0 THEN 1 ELSE 0 END) AS ghosted,
    ROUND(100.0 * AVG(CASE WHEN f.got_response = 0 THEN 1.0 ELSE 0 END), 1) AS ghosted_pct
FROM v_application_funnel f, ref
WHERE f.applied_date <= date(ref.as_of, '-21 days')
GROUP BY f.source
ORDER BY ghosted_pct DESC;
