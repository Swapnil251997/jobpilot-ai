-- Q: How much does applying early matter?
-- Techniques: CASE bucketing on a computed date difference, ordered buckets
SELECT
    CASE
        WHEN days_to_apply <= 1  THEN '0-1 days'
        WHEN days_to_apply <= 3  THEN '2-3 days'
        WHEN days_to_apply <= 7  THEN '4-7 days'
        WHEN days_to_apply <= 14 THEN '8-14 days'
        ELSE '15+ days'
    END                                     AS applied_after_posting,
    COUNT(*)                                AS applications,
    ROUND(AVG(match_score), 1)              AS avg_match_score,
    ROUND(100.0 * AVG(was_shortlisted), 1)  AS shortlist_rate_pct
FROM v_application_funnel
GROUP BY applied_after_posting
ORDER BY MIN(days_to_apply);
