SELECT sku, COUNT(*) AS active_days, SUM(units) AS total_units, AVG(units) AS avg_units FROM sales GROUP BY sku ORDER BY total_units DESC;
SELECT substr(date,1,7) AS month, sku, SUM(units) AS monthly_units FROM sales GROUP BY month, sku ORDER BY month, sku;
