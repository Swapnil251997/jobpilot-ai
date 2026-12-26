-- Q: Which skills are linked to higher disclosed salaries (same seniority)?
-- Compares jobs WITH the skill against jobs WITHOUT it inside each seniority band, then averages.
-- Techniques: EXISTS subquery, self-comparison per group, filtering small samples
WITH paid AS (
    SELECT job_id, seniority, (salary_min_lpa + salary_max_lpa) / 2.0 AS mid_lpa
    FROM jobs
    WHERE salary_min_lpa IS NOT NULL
),
per_band AS (
    SELECT
        s.name AS skill,
        p.seniority,
        AVG(CASE WHEN EXISTS (SELECT 1 FROM job_skills js WHERE js.job_id = p.job_id AND js.skill_id = s.skill_id)
                 THEN p.mid_lpa END) AS with_skill,
        AVG(CASE WHEN NOT EXISTS (SELECT 1 FROM job_skills js WHERE js.job_id = p.job_id AND js.skill_id = s.skill_id)
                 THEN p.mid_lpa END) AS without_skill,
        SUM(CASE WHEN EXISTS (SELECT 1 FROM job_skills js WHERE js.job_id = p.job_id AND js.skill_id = s.skill_id)
                 THEN 1 ELSE 0 END) AS n_with
    FROM skills s CROSS JOIN paid p
    GROUP BY s.name, p.seniority
)
SELECT
    skill,
    SUM(n_with)                                       AS paid_jobs_with_skill,
    ROUND(AVG(with_skill - without_skill), 2)         AS avg_premium_lpa
FROM per_band
WHERE with_skill IS NOT NULL AND without_skill IS NOT NULL
GROUP BY skill
HAVING SUM(n_with) >= 15
ORDER BY avg_premium_lpa DESC
LIMIT 10;
