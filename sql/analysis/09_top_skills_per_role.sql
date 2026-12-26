-- Q: What are the top 3 must-have skills for each role family?
-- Techniques: ROW_NUMBER() OVER (PARTITION BY ...) for top-N per group
WITH counts AS (
    SELECT j.role_family, s.name AS skill, COUNT(*) AS n_jobs
    FROM jobs j
    JOIN job_skills js ON js.job_id = j.job_id AND js.is_required = 1
    JOIN skills s      ON s.skill_id = js.skill_id
    GROUP BY j.role_family, s.name
),
ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY role_family ORDER BY n_jobs DESC, skill) AS rnk
    FROM counts
)
SELECT role_family, rnk, skill, n_jobs
FROM ranked
WHERE rnk <= 3
ORDER BY role_family, rnk;
