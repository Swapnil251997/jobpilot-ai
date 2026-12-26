-- Q: How many days does each stage transition take (applied -> viewed -> shortlisted -> interview -> outcome)?
-- Techniques: LAG over an event log partitioned by application, average gap per transition
WITH ordered AS (
    SELECT application_id, event_type, event_date,
           LAG(event_type) OVER (PARTITION BY application_id ORDER BY event_date, event_id) AS prev_event,
           LAG(event_date) OVER (PARTITION BY application_id ORDER BY event_date, event_id) AS prev_date
    FROM application_events
    WHERE event_type <> 'recruiter_reply'
)
SELECT
    prev_event || ' -> ' || event_type                            AS transition,
    COUNT(*)                                                      AS occurrences,
    ROUND(AVG(julianday(event_date) - julianday(prev_date)), 1)   AS avg_days
FROM ordered
WHERE prev_event IS NOT NULL
GROUP BY transition
HAVING COUNT(*) >= 5
ORDER BY occurrences DESC;
