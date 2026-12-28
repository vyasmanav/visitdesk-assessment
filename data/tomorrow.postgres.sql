-- Run in psql against a dataset seeded for tomorrow.
SELECT t.name AS technician, s.slot, v.id AS visit, c.name AS customer, v.status
FROM schedule s
JOIN technicians t ON t.id = s.tech_id
JOIN visits v ON v.id = s.visit_id
JOIN customers c ON c.id = v.customer_id
WHERE s.day = to_char(CURRENT_DATE + 1, 'YYYY-MM-DD')
ORDER BY t.name, s.slot;
