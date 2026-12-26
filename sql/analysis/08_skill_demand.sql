-- Q: Which skills does the market ask for most in my target roles?
-- Techniques: many-to-many join through a bridge table, share-of-total via window SUM
SELECT
    s.name                                          AS skill,
    s.category,
    COUNT(*)                                        AS jobs_mentioning,
    SUM(js.is_required)                             AS jobs_requiring,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM jobs), 1) AS pct_of_all_jobs
FROM job_skills js
JOIN skills s ON s.skill_id = js.skill_id
GROUP BY s.skill_id
ORDER BY jobs_mentioning DESC
LIMIT 20;
