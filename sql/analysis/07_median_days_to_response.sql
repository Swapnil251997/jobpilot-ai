-- Q: How long do recruiters take to reply, by channel? (median, since a few slow replies skew the mean)
-- SQLite has no MEDIAN(), so it is computed with ROW_NUMBER and COUNT windows.
-- Techniques: julianday arithmetic, ROW_NUMBER + COUNT OVER (PARTITION BY), median from middle rows
WITH waits AS (
    SELECT channel,
           julianday(first_response_date) - julianday(applied_date) AS days_waited
    FROM v_application_funnel
    WHERE first_response_date IS NOT NULL
),
ordered AS (
    SELECT channel, days_waited,
           ROW_NUMBER() OVER (PARTITION BY channel ORDER BY days_waited) AS rn,
           COUNT(*)     OVER (PARTITION BY channel)                      AS n
    FROM waits
)
SELECT
    channel,
    MAX(n)                                   AS responses,
    ROUND(AVG(days_waited), 1)               AS median_days_to_response
FROM ordered
WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
GROUP BY channel
ORDER BY median_days_to_response;
