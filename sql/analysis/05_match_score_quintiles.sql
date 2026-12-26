-- Q: Is the NLP match score predictive? Shortlist rate by match-score quintile.
-- Techniques: NTILE window function, MIN/MAX per bucket
WITH ranked AS (
    SELECT match_score, was_shortlisted, got_interview,
           NTILE(5) OVER (ORDER BY match_score) AS quintile
    FROM v_application_funnel
)
SELECT
    quintile,
    MIN(match_score)                         AS score_from,
    MAX(match_score)                         AS score_to,
    COUNT(*)                                 AS applications,
    ROUND(100.0 * AVG(was_shortlisted), 1)   AS shortlist_rate_pct,
    ROUND(100.0 * AVG(got_interview), 1)     AS interview_rate_pct
FROM ranked
GROUP BY quintile
ORDER BY quintile;
