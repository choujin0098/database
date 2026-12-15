-- Librinova Library Management System---

-- All tables use ENGINE=InnoDB to support foreign keys (referential integrity)
-- and ACID (atomicity, consistency, isolation, durability) transactions (e.g., atomic checkout/return across loans and book_copies).

-- Create the database if it doesn't exist yet, using full UTF-8 (utf8mb4) and
-- MySQL 8.0's default accent-insensitive (ai), case-insensitive (ci) collation.
CREATE DATABASE IF NOT EXISTS librinova CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE librinova;

-- 1. Publishers: stores book publisher details (3NF, separated from books).
CREATE TABLE publishers (
    publisher_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, -- ignore negative sign
    name VARCHAR(200) NOT NULL UNIQUE,
    address VARCHAR(300),
    phone VARCHAR(30),
    email VARCHAR(254)
) ENGINE = InnoDB;

-- 2. Books: bibliographic title/edition records (1:N from publishers).
CREATE TABLE books (
    book_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, -- ignore negative sign
    isbn VARCHAR(20) UNIQUE,
    title VARCHAR(300) NOT NULL,
    edition VARCHAR(50),
    publisher_id BIGINT UNSIGNED,
    publication_year SMALLINT UNSIGNED,
    language_code VARCHAR(10),
    description TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_books_title (title), -- speeds up searching and sorting books by title
    -- rules
    CONSTRAINT fk_books_publisher FOREIGN KEY (publisher_id) REFERENCES publishers(publisher_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_books_year CHECK (
        publication_year IS NULL
        OR publication_year BETWEEN 1000 AND 2100
    )
) ENGINE = InnoDB;

-- 3. Authors: master author directory.
CREATE TABLE authors (
    author_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, -- ignore negative sign
    name VARCHAR(200) NOT NULL,
    biography TEXT,
    INDEX idx_authors_name (name) -- speeds up searching and sorting books by name
) ENGINE = InnoDB;

-- 4. Book_Authors: M:N bridge table linking books and authors with author_order.
CREATE TABLE book_authors (
    book_id BIGINT UNSIGNED NOT NULL, -- ignore negative sign
    author_id BIGINT UNSIGNED NOT NULL, -- ignore negative sign
    author_order SMALLINT UNSIGNED NOT NULL DEFAULT 1, -- ignore negative sign
    PRIMARY KEY (book_id, author_id),
    -- rules
    CONSTRAINT fk_ba_book FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_ba_author FOREIGN KEY (author_id) REFERENCES authors(author_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_author_order CHECK (author_order > 0)
) ENGINE = InnoDB;

-- 5. Categories: hierarchical book genres (self-referencing parent_category_id).
CREATE TABLE categories (
    category_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, -- ignore negative sign
    parent_category_id BIGINT UNSIGNED, -- ignore negative sign
    name VARCHAR(100) NOT NULL,
    description VARCHAR(300),
    UNIQUE KEY uq_category_parent_name (parent_category_id, name),
    -- rules
    CONSTRAINT fk_category_parent FOREIGN KEY (parent_category_id) REFERENCES categories(category_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE = InnoDB;

-- 6. Book_Categories: M:N bridge table linking books and categories.
CREATE TABLE book_categories (
    book_id BIGINT UNSIGNED NOT NULL,
    category_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (book_id, category_id),
    CONSTRAINT fk_bc_book FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_bc_category FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE = InnoDB;

-- 7. Book_Copies: individual printed physical copies with unique barcodes and status.
CREATE TABLE book_copies (
    copy_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    book_id BIGINT UNSIGNED NOT NULL,
    barcode VARCHAR(50) NOT NULL UNIQUE,
    status ENUM('available', 'on_loan', 'lost', 'maintenance') NOT NULL DEFAULT 'available',
    acquired_at DATE,
    copy_condition ENUM('new', 'good', 'fair', 'damaged') NOT NULL DEFAULT 'good',
    notes VARCHAR(500),
    INDEX idx_copies_book_status (book_id, status),
    CONSTRAINT fk_copies_book FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE = InnoDB;

-- 8. Members: registered library cardholders (M-1xxx) and account status.
CREATE TABLE members (
    member_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    card_number VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    date_of_birth DATE,
    phone VARCHAR(30),
    email VARCHAR(254),
    address VARCHAR(500),
    status ENUM('active', 'suspended', 'closed') NOT NULL DEFAULT 'active',
    joined_at DATE NOT NULL DEFAULT (CURRENT_DATE),
    expires_at DATE,
    INDEX idx_members_name (name),
    CONSTRAINT chk_member_dates CHECK (
        expires_at IS NULL
        OR expires_at >= joined_at
    )
) ENGINE = InnoDB;

-- 9. Staff: unified desk personnel directory for checkout/check-in accountability.
CREATE TABLE staff (
    staff_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    employee_number VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    phone VARCHAR(30),
    email VARCHAR(254),
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    hired_at DATE
) ENGINE = InnoDB;

-- 10. Loans: circulation borrowing transactions linking member, copy, and staff.
CREATE TABLE loans (
    loan_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    member_id BIGINT UNSIGNED NOT NULL,
    copy_id BIGINT UNSIGNED NOT NULL,
    checkout_staff_id BIGINT UNSIGNED,
    checkin_staff_id BIGINT UNSIGNED,
    borrowed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_at DATETIME NOT NULL,
    returned_at DATETIME,
    renewal_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    notes VARCHAR(500),
    active_copy_id BIGINT UNSIGNED GENERATED ALWAYS AS (
        CASE
            WHEN returned_at IS NULL THEN copy_id
            ELSE NULL
        END
    ) STORED,
    UNIQUE KEY uq_one_open_loan_per_copy (active_copy_id),
    INDEX idx_loans_member_returned (member_id, returned_at),
    INDEX idx_loans_due_open (due_at, returned_at),
    CONSTRAINT fk_loans_member FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    -- copy_id is also the base of generated active_copy_id; CASCADE is forbidden here by MySQL.
    -- copy_id is a surrogate key and is not updated, so keep the action RESTRICT.
    CONSTRAINT fk_loans_copy FOREIGN KEY (copy_id) REFERENCES book_copies(copy_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_loans_checkout_staff FOREIGN KEY (checkout_staff_id) REFERENCES staff(staff_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_loans_checkin_staff FOREIGN KEY (checkin_staff_id) REFERENCES staff(staff_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_loan_dates CHECK (
        due_at > borrowed_at
        AND (
            returned_at IS NULL
            OR returned_at >= borrowed_at
        )
    ),
    CONSTRAINT chk_renewals CHECK (renewal_count >= 0)
) ENGINE = InnoDB;

-- 11. Reservations: title-level hold queue with ready/expiry/fulfillment timestamps.
CREATE TABLE reservations (
    reservation_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    member_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NOT NULL,
    status ENUM(
        'queued',
        'ready',
        'fulfilled',
        'cancelled',
        'expired'
    ) NOT NULL DEFAULT 'queued',
    reserved_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ready_at DATETIME,
    expires_at DATETIME,
    fulfilled_at DATETIME,
    cancelled_at DATETIME,
    INDEX idx_reservation_queue (book_id, status, reserved_at),
    INDEX idx_reservation_member (member_id, status),
    CONSTRAINT fk_res_member FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_res_book FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_res_expiry CHECK (
        expires_at IS NULL
        OR ready_at IS NULL
        OR expires_at > ready_at
    )
) ENGINE = InnoDB;

-- 12. Fines: overdue, lost, or damage penalties linked to a specific loan.
CREATE TABLE fines (
    fine_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    loan_id BIGINT UNSIGNED NOT NULL,
    fine_type ENUM('overdue', 'lost', 'damage') NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    status ENUM('unpaid', 'paid', 'waived') NOT NULL DEFAULT 'unpaid',
    issued_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME,
    notes VARCHAR(500),
    INDEX idx_fines_status_date (status, issued_at),
    CONSTRAINT fk_fines_loan FOREIGN KEY (loan_id) REFERENCES loans(loan_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_fine_amount CHECK (amount >= 0)
) ENGINE = InnoDB;

-- Sample data
INSERT INTO publishers(name)
VALUES ('Harbor Press'),
('Meridian Books');
INSERT INTO books(
        isbn,
        title,
        edition,
        publisher_id,
        publication_year,
        language_code
    )
VALUES (
        '9786020000001',
        'The Rain Atlas',
        '1st',
        1,
        2021,
        'en'
    ),
    (
        '9786020000002',
        'Jakarta Stories',
        '2nd',
        2,
        2020,
        'en'
    ),
    (
        '9786020000003',
        'Database Foundations',
        '1st',
        1,
        2024,
        'en'
    );
INSERT INTO authors(name)
VALUES ('A. Rahman'),
('M. Santoso'),
('L. Chen');
INSERT INTO book_authors
VALUES (1, 1, 1),
(2, 2, 1),
(3, 3, 1);
INSERT INTO categories(name)
VALUES ('Fiction'),
('Technology'),
('Literature');
INSERT INTO book_categories
VALUES (1, 1),
(2, 3),
(3, 2);
INSERT INTO book_copies(
        book_id,
        barcode,
        status,
        acquired_at,
        copy_condition
    )
VALUES (1, 'HL-0001', 'available', '2024-01-10', 'good'),
    (1, 'HL-0002', 'on_loan', '2024-01-10', 'good'),
    (2, 'HL-0003', 'available', '2024-02-15', 'new'),
    (3, 'HL-0004', 'maintenance', '2025-01-05', 'fair');
INSERT INTO members(card_number, name, phone, email, status)
VALUES (
        'M-1001',
        'Nadia Putri',
        '081200000001',
        'nadia@example.test',
        'active'
    ),
    (
        'M-1002',
        'Bima Wijaya',
        '081200000002',
        'bima@example.test',
        'active'
    ),
    (
        'M-1003',
        'Rani Kusuma',
        '081200000003',
        'rani@example.test',
        'suspended'
    );
INSERT INTO members(card_number, name, phone, email, status)
VALUES (
        'M-1004',
        'Clara Lim',
        '+62-800-555-0104',
        'clara.lim@example.test',
        'active'
    ),
    (
        'M-1005',
        'Yusuf Pratama',
        '+62-800-555-0105',
        'yusuf.pratama@example.test',
        'active'
    ),
    (
        'M-1006',
        'Siti Amalia',
        '+62-800-555-0106',
        'siti.amalia@example.test',
        'active'
    ),
    (
        'M-1007',
        'Theo Hartono',
        '+62-800-555-0107',
        'theo.hartono@example.test',
        'active'
    );
INSERT INTO staff(employee_number, name, status)
VALUES ('E-01', 'Dewi Librarian', 'active'),
    ('E-02', 'Arif Assistant', 'active'),
    ('E-03', 'Maya Santoso', 'active'),
    ('E-04', 'Raka Wijaya', 'active'),
    ('E-05', 'Nina Prameswari', 'active');
INSERT INTO loans(
        member_id,
        copy_id,
        checkout_staff_id,
        borrowed_at,
        due_at,
        returned_at,
        renewal_count
    )
VALUES (
        1,
        2,
        1,
        '2026-11-15 10:00:00',
        '2026-11-29 18:00:00',
        NULL,
        0
    ),
    (
        2,
        3,
        2,
        '2026-11-01 09:00:00',
        '2026-11-15 18:00:00',
        '2026-11-14 16:00:00',
        0
    );
INSERT INTO reservations(member_id, book_id, status, reserved_at)
VALUES (2, 1, 'queued', '2026-11-20 11:30:00');
INSERT INTO fines(loan_id, fine_type, amount, status, notes)
VALUES (2, 'overdue', 5.00, 'unpaid', 'Sample overdue fine');

-- Demonstration queries (10+ required)
-- Q1 Catalog title/ISBN search
SELECT book_id,
    title,
    isbn,
    publication_year
FROM books
WHERE title LIKE '%Rain%'
    OR isbn = '9786020000001';
-- Q2 Catalog with authors and categories
SELECT b.title,
    GROUP_CONCAT(
        DISTINCT a.name
        ORDER BY ba.author_order SEPARATOR ', '
    ) authors,
    GROUP_CONCAT(
        DISTINCT c.name
        ORDER BY c.name SEPARATOR ', '
    ) categories
FROM books b
    LEFT JOIN book_authors ba ON ba.book_id = b.book_id
    LEFT JOIN authors a ON a.author_id = ba.author_id
    LEFT JOIN book_categories bc ON bc.book_id = b.book_id
    LEFT JOIN categories c ON c.category_id = bc.category_id
GROUP BY b.book_id,
    b.title;
-- Q3 Available copy count per title
SELECT b.book_id,
    b.title,
    SUM(
        CASE
            WHEN cp.status = 'available' THEN 1
            ELSE 0
        END
    ) available_copies
FROM books b
    LEFT JOIN book_copies cp ON cp.book_id = b.book_id
GROUP BY b.book_id,
    b.title;
-- Q4 Active loans
SELECT l.loan_id,
    m.card_number,
    m.name,
    b.title,
    cp.barcode,
    l.borrowed_at,
    l.due_at
FROM loans l
    JOIN members m ON m.member_id = l.member_id
    JOIN book_copies cp ON cp.copy_id = l.copy_id
    JOIN books b ON b.book_id = cp.book_id
WHERE l.returned_at IS NULL
ORDER BY l.due_at;
-- Q5 Overdue loans
SELECT l.loan_id,
    m.name,
    b.title,
    l.due_at,
    DATEDIFF(CURRENT_DATE, l.due_at) days_overdue
FROM loans l
    JOIN members m ON m.member_id = l.member_id
    JOIN book_copies cp ON cp.copy_id = l.copy_id
    JOIN books b ON b.book_id = cp.book_id
WHERE l.returned_at IS NULL
    AND l.due_at < CURRENT_TIMESTAMP
ORDER BY l.due_at;
-- Q6 Loan history for a member
SELECT l.loan_id,
    b.title,
    l.borrowed_at,
    l.due_at,
    l.returned_at
FROM loans l
    JOIN book_copies cp ON cp.copy_id = l.copy_id
    JOIN books b ON b.book_id = cp.book_id
WHERE l.member_id = 1
ORDER BY l.borrowed_at DESC;
-- Q7 Reservation queue by title
SELECT r.reservation_id,
    m.card_number,
    m.name,
    r.reserved_at,
    r.status,
    ROW_NUMBER() OVER (
        PARTITION BY r.book_id
        ORDER BY r.reserved_at
    ) queue_position
FROM reservations r
    JOIN members m ON m.member_id = r.member_id
WHERE r.status IN ('queued', 'ready');
-- Q8 Fine totals by status
SELECT status,
    COUNT(*) fine_count,
    SUM(amount) total_amount
FROM fines
GROUP BY status;
-- Q9 Inventory by category
SELECT c.name,
    COUNT(DISTINCT b.book_id) titles,
    COUNT(cp.copy_id) copies
FROM categories c
    LEFT JOIN book_categories bc ON bc.category_id = c.category_id
    LEFT JOIN books b ON b.book_id = bc.book_id
    LEFT JOIN book_copies cp ON cp.book_id = b.book_id
GROUP BY c.category_id,
    c.name;
-- Q10 Member with most active loans
SELECT m.member_id,
    m.name,
    COUNT(*) active_loans
FROM members m
    JOIN loans l ON l.member_id = m.member_id
WHERE l.returned_at IS NULL
GROUP BY m.member_id,
    m.name
ORDER BY active_loans DESC;
-- Q11 INSERT: add a new physical copy (run once; unique barcode).
INSERT INTO book_copies(
        book_id,
        barcode,
        status,
        acquired_at,
        copy_condition
    )
VALUES (2, 'HL-0005', 'available', CURRENT_DATE, 'good');
-- Q12 UPDATE: return loan 1 atomically and release its copy.
START TRANSACTION;
UPDATE loans
SET returned_at = CURRENT_TIMESTAMP,
    checkin_staff_id = 1
WHERE loan_id = 1
    AND returned_at IS NULL;
UPDATE book_copies
SET status = 'available'
WHERE copy_id = 2
    AND status = 'on_loan';
COMMIT;
-- Q13 DELETE: remove one classification link (not a historical loan record).
DELETE FROM book_categories
WHERE book_id = 3
    AND category_id = 2;
-- Checkout transaction pattern: lock member and copy, verify active/available,
-- INSERT loan and UPDATE copy status, then COMMIT; otherwise ROLLBACK.