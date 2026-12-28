SELECT s.day, t.name AS technician, s.slot, v.id AS visit, c.name AS customer, v.status
FROM schedule s JOIN technicians t ON s.tech_id=t.id
JOIN visits v ON s.visit_id=v.id JOIN customers c ON v.customer_id=c.id
WHERE s.day=? ORDER BY t.name, s.slot;
