-- Q: Which application channel gets me shortlisted most often — and is the gap just better-matched jobs?
-- Techniques: aggregation, conditional averages, RANK() window, comparison against overall rate
WITH by_channel AS (
    SELECT
        channel,
        COUNT(*)                              AS applications,
        ROUND(AVG(match_score), 1)            AS avg_match_score,
        ROUND(100.0 * AVG(got_response), 1)   AS response_rate_pct,
        ROUND(100.0 * AVG(was_shortlisted), 1) AS shortlist_rate_pct
    FROM v_application_funnel
    GROUP BY channel
),
overall AS (SELECT 100.0 * AVG(was_shortlisted) AS rate FROM v_application_funnel)
SELECT
    b.*,
    ROUND(b.shortlist_rate_pct / o.rate, 2)            AS lift_vs_overall,
    RANK() OVER (ORDER BY b.shortlist_rate_pct DESC)   AS shortlist_rank
FROM by_channel b CROSS JOIN overall o
ORDER BY shortlist_rank;
