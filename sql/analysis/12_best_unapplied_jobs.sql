-- Q: Which jobs have I NOT applied to yet that best fit my skills? (the daily to-do list)
-- Techniques: CTE with VALUES (my skills), anti-join (LEFT JOIN ... IS NULL), coverage ratio, recency filter
WITH my_skills(name) AS (
    VALUES ('SQL'), ('Python'), ('Pandas'), ('NumPy'), ('Excel'), ('Statistics'), ('Power BI'), ('Tableau'),
           ('Looker Studio'), ('Dashboarding'), ('BigQuery'), ('Requirements Gathering'), ('BRD/FRD'),
           ('Process Mapping'), ('Stakeholder Management'), ('UAT'), ('Payments'), ('Retail Banking'),
           ('Temenos T24'), ('Healthcare'), ('Operations'), ('Machine Learning'), ('GenAI / LLMs'),
           ('Prompt Engineering')
),
coverage AS (
    SELECT js.job_id,
           SUM(js.is_required)                                                  AS required_skills,
           SUM(CASE WHEN js.is_required = 1 AND m.name IS NOT NULL THEN 1 ELSE 0 END) AS required_i_have
    FROM job_skills js
    JOIN skills s ON s.skill_id = js.skill_id
    LEFT JOIN my_skills m ON m.name = s.name
    GROUP BY js.job_id
)
SELECT j.job_id, c.name AS company, j.title, j.location, j.work_mode, j.posted_date,
       cv.required_i_have || '/' || cv.required_skills                     AS must_haves_covered,
       ROUND(100.0 * cv.required_i_have / cv.required_skills, 0)           AS coverage_pct
FROM jobs j
JOIN companies c   ON c.company_id = j.company_id
JOIN coverage cv   ON cv.job_id = j.job_id
LEFT JOIN applications a ON a.job_id = j.job_id
WHERE a.application_id IS NULL
  AND j.posted_date >= date((SELECT MAX(posted_date) FROM jobs), '-21 days')
ORDER BY coverage_pct DESC, j.posted_date DESC
LIMIT 15;
