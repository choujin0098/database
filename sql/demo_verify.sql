-- Live Demo Verification Queries for LibriNova (librinova)
-- Highlight any single query below and run it in SQLTools after an action in the UI.
USE librinova;

-- 0. Show all 12 tables in the database
SHOW TABLES;

-- 1. Check newly registered members (after Member Registration)
SELECT member_id, card_number, name, email, phone, address, status, joined_at
FROM members
ORDER BY member_id DESC
LIMIT 5;

-- 2. Check physical book copies & availability (after Add Copy / Checkout / Return)
SELECT bc.copy_id, b.title, bc.barcode, bc.status
FROM book_copies bc
JOIN books b ON b.book_id = bc.book_id
ORDER BY bc.copy_id DESC;

-- 3. Check active & recent loans (after Checkout / Renew / Return)
SELECT l.loan_id, m.card_number, m.name AS member_name, bc.barcode,
       l.borrowed_at, l.due_at, l.returned_at, l.renewal_count,
       s_out.employee_number AS checkout_staff, s_in.employee_number AS checkin_staff
FROM loans l
JOIN members m ON m.member_id = l.member_id
JOIN book_copies bc ON bc.copy_id = l.copy_id
JOIN staff s_out ON s_out.staff_id = l.checkout_staff_id
LEFT JOIN staff s_in ON s_in.staff_id = l.checkin_staff_id
ORDER BY l.loan_id DESC
LIMIT 10;

-- 4. Check reservation queue & lifecycle timestamps (after Add / Ready / Fulfill / Cancel)
SELECT r.reservation_id, m.card_number, b.title, r.status,
       r.reserved_at, r.ready_at, r.expires_at, r.fulfilled_at, r.cancelled_at
FROM reservations r
JOIN members m ON m.member_id = r.member_id
JOIN books b ON b.book_id = r.book_id
ORDER BY r.reservation_id DESC;

-- 5. Check fines & resolution status (after Paid / Waive)
SELECT f.fine_id, f.loan_id, f.fine_type, f.amount, f.status, f.issued_at, f.resolved_at
FROM fines f
ORDER BY f.fine_id DESC;

-- 6. Quick inspect: SELECT * FROM <table_name> (all 12 tables)
SELECT * FROM publishers;
SELECT * FROM books;
SELECT * FROM authors;
SELECT * FROM book_authors;
SELECT * FROM categories;
SELECT * FROM book_categories;
SELECT * FROM book_copies;
SELECT * FROM members;
SELECT * FROM staff;
SELECT * FROM loans;
SELECT * FROM reservations;
SELECT * FROM fines;

-- 7. Table structures: DESCRIBE <table_name> (all 12 tables, for report screenshots)
DESCRIBE publishers;
DESCRIBE books;
DESCRIBE authors;
DESCRIBE book_authors;
DESCRIBE categories;
DESCRIBE book_categories;
DESCRIBE book_copies;
DESCRIBE members;
DESCRIBE staff;
DESCRIBE loans;
DESCRIBE reservations;
DESCRIBE fines;
