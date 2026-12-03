CREATE SCHEMA IF NOT EXISTS bi;

CREATE OR REPLACE VIEW bi.return_funnel AS
WITH offer_counts AS (
    SELECT count(*) AS created,
           count(*) FILTER (WHERE status = 'Approved') AS approved
    FROM public.ai_offers
), task_counts AS (
    SELECT count(*) AS tasks,
           count(*) FILTER (WHERE status = 'Записан в МИС') AS booked
    FROM public.call_tasks
)
SELECT stage, stage_order, records
FROM offer_counts, task_counts,
LATERAL (VALUES ('Офферы созданы', 1, created), ('Офферы одобрены', 2, approved),
                ('Задачи оператору', 3, tasks), ('Записан в МИС', 4, booked))
AS stages(stage, stage_order, records);

CREATE OR REPLACE VIEW bi.return_summary AS
SELECT count(*) AS tasks,
       count(*) FILTER (WHERE status = 'Записан в МИС') AS booked,
       coalesce(round(100.0 * count(*) FILTER (WHERE status = 'Записан в МИС')
           / nullif(count(*), 0), 1), 0) AS booking_rate_pct,
       coalesce(sum(expected_revenue) FILTER (WHERE status = 'Записан в МИС'), 0)
           AS expected_booked_revenue
FROM public.call_tasks;
