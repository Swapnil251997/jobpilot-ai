-- Q: Does sending the "right" resume variant for the role family actually pay off?
-- Variant B = core BA, O = operations/MIS/BI/data, G = GenAI-oriented.
-- Techniques: CASE mapping, GROUP BY on a derived flag, HAVING
WITH tagged AS (
    SELECT
        *,
        CASE role_family
            WHEN 'Business Analyst'    THEN 'B'
            WHEN 'AI Business Analyst' THEN 'G'
            WHEN 'Other'               THEN NULL
            ELSE 'O'
        END AS intended_variant
    FROM v_application_funnel
)
SELECT
    role_family,
    CASE WHEN resume_variant = intended_variant THEN 'Matched variant' ELSE 'Mismatched variant' END AS variant_choice,
    COUNT(*)                                AS applications,
    ROUND(100.0 * AVG(was_shortlisted), 1)  AS shortlist_rate_pct
FROM tagged
WHERE intended_variant IS NOT NULL
GROUP BY role_family, variant_choice
HAVING COUNT(*) >= 5
ORDER BY role_family, variant_choice;
