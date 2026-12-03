CREATE OR REPLACE VIEW bi_clinic_monthly SQL SECURITY DEFINER AS
SELECT toStartOfMonth(visit_date) AS month,
       count() AS visits,
       countIf(total_sum > 0) AS paid_visits,
       sum(total_sum) AS recorded_revenue,
       round(sum(total_sum) / nullIf(countIf(total_sum > 0), 0), 2) AS avg_check
FROM v_all_visits
GROUP BY month;

CREATE OR REPLACE VIEW bi_rfm_segments SQL SECURITY DEFINER AS
SELECT rfm_segment, count() AS patients,
       round(avg(recency_days), 1) AS avg_recency,
       round(avg(frequency_count), 1) AS avg_frequency,
       round(avg(monetary_sum), 2) AS avg_ltv,
       sum(monetary_sum) AS total_ltv
FROM mart_patient_rfm FINAL
GROUP BY rfm_segment;
