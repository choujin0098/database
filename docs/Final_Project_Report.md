# Final Project Report
## Database Technology: Library Management System (LibriNova Public Library)

**Course Code:** COMP6799001 — Database Technology  
**Class:** L3AC — Group A5  

**By:**
- Muhammad Dafi Arib Asyrofi — 2902718944
- Trisha Satishbhai Patel — 2902711162
- Jinshuo Zhou — 2902723175

**Computer Science Study Program**  
**Faculty of Computing & Creative Arts**  
**Binus University International**  
**2026**

---

## Chapter 1: Introduction & Business Scenario

### 1.1 Business Background
**LibriNova Public Library** is a physical-collection public library in Jakarta that manages book titles, multiple printed copies per title, member registrations, circulation desk checkouts/renewals/returns, title reservations, and overdue/damaged-item fines.

Without a centralized relational database, tracking which physical copy (**barcode**) is on the shelf versus loaned out, which member holds an active reservation, and which staff member processed a transaction leads to data redundancy, lost inventory, and inconsistent records. Management requires a normalized MySQL database and a simple web interface to support both public catalog browsing and staff desk operations.

### 1.2 Business Objectives
- Maintain accurate and consistent catalog, member, and circulation records.
- Track individual physical book copies (**book_copies**) separately from book titles (**books**).
- Enforce atomic transactions during checkout and return so loan records and copy availability stay synchronized.
- Provide staff with live operational metrics, reservation queue management, and fine summaries.

### 1.3 Project Scope
- **In Scope**: Public catalog search/filtering; book details and live copy availability; staff-only copy barcode viewing and copy addition; member registration (**M-1xxx** card numbers) and searchable directory; physical checkout, renewal (+7 days), and return; title reservation queue (**queued**, **ready** with 3-day expiry, **fulfilled**, **cancelled**); fine tracking and resolution (**unpaid**, **paid**, **waived**); staff transaction accountability (**checkout_staff_id**, **checkin_staff_id**).
- **Outside the Scope**: Online self-service borrowing or member logins/passwords, e-book reading, multi-branch operations, payment gateway integration, and granular staff role/permission separation (staff share a unified desk login).

### 1.4 Stakeholders & Business Processes
- **Public Visitors (Anonymous)**: Browse, search, and filter the online catalog (**OPAC**) and check copy availability before visiting.
- **Registered Members (M-1xxx Cardholders)**: Check book availability online and visit the physical library desk with their card number for borrowing, renewals, returns, holds, and fines.
- **Library Staff (Librarian / Desk Staff)**: Sign in to the staff portal to register members, view/add physical copy barcodes, process checkouts/renewals/returns, manage reservation queues, and resolve fines.

### 1.5 Detailed Business Rules
- **Catalog & Copies**: Each book title (**books**) has a unique **isbn** and may have multiple physical copies (**book_copies**), each with a unique **barcode** and status (**available**, **on_loan**, **lost**, **maintenance**).
- **Member & Staff Identity**: Each member has a unique **card_number** (**M-1xxx**) and **status** (**active**, **suspended**, **expired**). Only **active** members can check out books or place reservations. Each staff member has a unique **employee_number** and **status**.
- **Checkout, Renewal & Return**: Only **available** copies can be checked out; checkout inserts a **loans** row and updates **book_copies.status** to **on_loan** in one transaction. Renewing extends **due_at** by 7 days and increments **renewal_count**. Returning sets **returned_at**, **checkin_staff_id**, and sets **book_copies.status** back to **available**.
- **Reservations & Fines**: A member can have at most one active (**queued** or **ready**) reservation per book title. Marking a hold **ready** sets **ready_at** and a 3-day **expires_at**. Unpaid fines (**unpaid**) can be resolved as **paid** or **waived** with **resolved_at** recorded.

---

## Chapter 2: Database Design

### 2.1 Entity–Relationship Diagram (ERD)
*(Insert **docs/mermaid-diagram.png** here when exporting to PDF.)*

The database (**librinova**) consists of **12 interrelated tables**:
- **Catalog**: **publishers**, **books**, **authors**, **book_authors**, **categories**, **book_categories**, **book_copies**
- **People**: **members**, **staff**
- **Circulation & Fines**: **loans**, **reservations**, **fines**

**Key Relationships & Cardinalities**:
- **publishers (1) ── (N) books**: One publisher publishes many books.
- **books (M) ── (N) authors** via **book_authors**: A book can have multiple authors; an author can write multiple books.
- **books (M) ── (N) categories** via **book_categories**: A book can belong to multiple categories.
- **categories (1) ── (N) categories**: Self-referencing **parent_category_id** for subcategories.
- **books (1) ── (N) book_copies**: One title has one or more physical printed copies.
- **members (1) ── (N) loans** & **book_copies (1) ── (N) loans**: Each loan links one member to one physical copy.
- **staff (1) ── (N) loans**: Records **checkout_staff_id** and **checkin_staff_id**.
- **members (1) ── (N) reservations** & **books (1) ── (N) reservations**: Members place holds on book titles.
- **loans (1) ── (N) fines**: Overdue or damaged loans can generate fines.

### 2.2 Normalization (1NF → 2NF → 3NF)
- **First Normal Form (1NF)**:
  - Removed repeating groups (e.g., multiple authors or multiple categories stored in a single book row, and multiple copies of the same title). Every column holds atomic values, and each table has a primary key.
- **Second Normal Form (2NF)**:
  - Removed partial dependencies on composite keys. In **book_authors(book_id, author_id, author_order)** and **book_categories(book_id, category_id)**, non-key attributes depend on the full composite key, while book details (**title**, **isbn**) depend only on **book_id** in **books**.
- **Third Normal Form (3NF)**:
  - Removed transitive dependencies. Publisher details (**name**, **address**, **phone**, **email**) are separated into **publishers** referenced by **books.publisher_id**; member details are separated into **members** referenced by **loans.member_id**; staff details are separated into **staff**.

### 2.3 Keys and Referential Integrity
- **Primary Keys (**PK**)**: Auto-increment **BIGINT** surrogate keys on all main entities; composite PKs **(book_id, author_id)** and **(book_id, category_id)** on junction tables.
- **Unique Keys (**UK**)**: **books.isbn**, **book_copies.barcode**, **members.card_number**, **staff.employee_number**, **publishers.name**.
- **Foreign Keys (**FK**)**: Enforced across all relationships (**books.publisher_id**, **book_copies.book_id**, **loans.member_id**, **loans.copy_id**, **loans.checkout_staff_id**, **loans.checkin_staff_id**, **reservations.member_id**, **reservations.book_id**, **fines.loan_id**).

### 2.4 Table Structures
*(Include **DESCRIBE <table>;** screenshots or column tables for **publishers**, **books**, **authors**, **book_authors**, **categories**, **book_categories**, **book_copies**, **members**, **staff**, **loans**, **reservations**, **fines** from **sql/library_management.sql**.)*

---

## Chapter 3: Implementation

### 3.1 UI Design
*(Insert screenshots of the running Flask application with brief explanations:)*
1. **Catalog Page (**/catalog**)**: Public searchable/filterable/paginated book catalog.
2. **Book Details Page (**/books/<id>**)**: Shows metadata, live available copy count, and (when signed in as staff) physical copy barcodes and an **Add copy** form.
3. **Reader Account (**/login**) & Staff Login (**/staff/login**)**: Visitor guidance and staff authentication.
4. **Operations Dashboard (**/dashboard**)**: Live metrics for active loans, overdue loans, open reservations, and active members.
5. **Members Page (**/members/register**)**: New member registration (generating **M-1xxx** card numbers) and searchable members directory.
6. **Checkout & Active Loans (**/circulation/checkout**)**: Transactional checkout form, active loans table, **Renew (+7d)**, and **Return** actions.
7. **Holds & Reports (**/reservations**)**: Reservation queue (**Ready**, **Fulfill**, **Cancel**) and fine summary + resolution (**Paid**, **Waive**).

### 3.2 Functionality Implementation
The web application is built with **Python (Flask)** and connects directly to **MySQL (**librinova**)** using **mysql-connector-python** with parameterized SQL queries (**%s** placeholders) and explicit database transactions (**conn.start_transaction()**, **commit()**, **rollback()**).

### 3.3 SQL Code Appendix
- **DDL & Seed Data**: See **sql/library_management.sql** and **sql/populate_people.sql**.
- **Common Application Queries** (10+ queries covering **SELECT**, **INSERT**, **UPDATE**, **DELETE**):
  1. **Catalog Search & Availability (**SELECT** + **JOIN** + **GROUP BY**)**:
     ```sql
     SELECT b.book_id, b.title, b.isbn, b.publication_year,
            GROUP_CONCAT(DISTINCT a.name ORDER BY ba.author_order SEPARATOR ', ') AS authors,
            SUM(cp.status = 'available') AS available
     FROM books b
     LEFT JOIN book_authors ba ON ba.book_id = b.book_id
     LEFT JOIN authors a ON a.author_id = ba.author_id
     LEFT JOIN book_copies cp ON cp.book_id = b.book_id
     GROUP BY b.book_id
     ORDER BY b.title;
     ```
  2. **Register Member (**INSERT**)**:
     ```sql
     INSERT INTO members(card_number, name, phone, email, address, status)
     VALUES (%s, %s, %s, %s, %s, 'active');
     ```
  3. **Add Physical Copy (**INSERT**)**:
     ```sql
     INSERT INTO book_copies(book_id, barcode, status)
     VALUES (%s, %s, 'available');
     ```
  4. **Transactional Checkout (**INSERT** + **UPDATE**)**:
     ```sql
     INSERT INTO loans(member_id, copy_id, checkout_staff_id, due_at)
     VALUES (%s, %s, %s, %s);

     UPDATE book_copies SET status = 'on_loan'
     WHERE copy_id = %s AND status = 'available';
     ```
  5. **Return Book (**UPDATE**)**:
     ```sql
     UPDATE loans SET returned_at = NOW(), checkin_staff_id = %s WHERE loan_id = %s;
     UPDATE book_copies SET status = 'available' WHERE copy_id = %s;
     ```
  6. **Renew Loan (**UPDATE**)**:
     ```sql
     UPDATE loans
     SET due_at = DATE_ADD(due_at, INTERVAL 7 DAY), renewal_count = renewal_count + 1
     WHERE loan_id = %s AND returned_at IS NULL;
     ```
  7. **Reservation Queue with Window Function (**SELECT** + **ROW_NUMBER()**)**:
     ```sql
     SELECT r.reservation_id, r.status, r.reserved_at, m.card_number, m.name, b.title,
            ROW_NUMBER() OVER(PARTITION BY r.book_id ORDER BY r.reserved_at) AS queue_position
     FROM reservations r
     JOIN members m ON m.member_id = r.member_id
     JOIN books b ON b.book_id = r.book_id
     WHERE r.status IN ('queued', 'ready')
     ORDER BY r.reserved_at;
     ```
  8. **Mark Reservation Ready (**UPDATE**)**:
     ```sql
     UPDATE reservations
     SET status = 'ready', ready_at = NOW(), expires_at = DATE_ADD(NOW(), INTERVAL 3 DAY)
     WHERE reservation_id = %s AND status = 'queued';
     ```
  9. **Fine Summary Report (**SELECT** + **GROUP BY**)**:
     ```sql
     SELECT status, COUNT(*) AS fine_count, COALESCE(SUM(amount), 0) AS total_amount
     FROM fines
     GROUP BY status;
     ```
  10. **Resolve Fine (**UPDATE**)**:
      ```sql
      UPDATE fines SET status = %s, resolved_at = NOW()
      WHERE fine_id = %s AND status = 'unpaid';
      ```
  11. **Cleanup Cancelled Reservations (**DELETE**)**:
      ```sql
      DELETE FROM reservations
      WHERE status = 'cancelled' AND cancelled_at < NOW() - INTERVAL 1 YEAR;
      ```

---

## Chapter 4: Conclusion

### 4.1 Achievements
We designed and implemented a 12-table 3NF relational database for **LibriNova Public Library** and connected it to a live Flask web interface supporting catalog browsing, member management, transactional circulation (checkout, renewal, return), reservation queues, and fine reporting.

### 4.2 Challenges
Ensuring consistency between the ERD, MySQL constraints, and UI workflows—especially separating book titles from physical copies and handling transactional updates—required careful schema and query design.

### 4.3 Lessons Learned
Normalization to 3NF and strict foreign-key constraints prevent data anomalies, while pairing raw parameterized SQL with database transactions keeps inventory and loan state reliable.
