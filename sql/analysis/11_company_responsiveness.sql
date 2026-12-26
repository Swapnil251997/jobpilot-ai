-- Q: Which companies and industries actually respond? (min 3 applications to be fair)
-- Techniques: GROUP BY two levels, HAVING, DENSE_RANK within industry
WITH co AS (
    SELECT industry, company,
           COUNT(*)                               AS applications,
           ROUND(100.0 * AVG(got_response), 1)    AS response_rate_pct,
           ROUND(100.0 * AVG(was_shortlisted), 1) AS shortlist_rate_pct
    FROM v_application_funnel
    GROUP BY industry, company
    HAVING COUNT(*) >= 3
)
SELECT *,
       DENSE_RANK() OVER (PARTITION BY industry ORDER BY shortlist_rate_pct DESC) AS rank_in_industry
FROM co
ORDER BY industry, rank_in_industry;
