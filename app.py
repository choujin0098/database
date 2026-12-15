"""LibriNova Public Library: small Flask/MySQL application for library_management.sql."""

# Standard library imports: env vars, constant-time password check, context manager, dates, decorators.
import os
import hmac
from contextlib import contextmanager
from datetime import datetime
from functools import wraps

# Third-party imports: Flask web framework and MySQL connector.
from flask import Flask, abort, flash, redirect, render_template, request, url_for, session
import mysql.connector
from mysql.connector import Error

# Initialize Flask app, session secret key, and secure cookie settings.
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "local-development-key-change-before-deployment")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


# Decorator that blocks access to staff-only routes unless staff_id is in the session.
def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("staff_id"):
            return redirect(url_for("staff_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@contextmanager
# Open a new MySQL connection using environment variables (with local defaults).
def connection():
    conn = mysql.connector.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "librinova"),
        charset="utf8mb4",
    )
    try:
        yield conn
    finally:
        conn.close()


# Run a parameterized SELECT query and return rows as dictionaries (or one row if one=True).
def query(sql, params=(), one=False):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        rows = cursor.fetchone() if one else cursor.fetchall()
        cursor.close()
        return rows


# Global handler for MySQL errors: logs the error and returns a 503 error page instead of crashing.
@app.errorhandler(Error)
def database_error(error):
    app.logger.warning("Database operation failed: %s", error)
    return render_template("error.html", message="The library database is unavailable. Check that MySQL is running, the schema is initialized, and connection settings are correct."), 503


# Global handler for 404 Not Found: renders the custom 404 page.
@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


# Root URL ("/"): redirects visitors straight to the public catalog.
@app.route("/")
def home():
    return redirect(url_for("catalog"))


# Staff-only operations dashboard: fetches collection totals, 4 newest books, and live loan/hold/member counts.
@app.route("/dashboard")
@staff_required
def dashboard():
    stats = query("""SELECT (SELECT COUNT(*) FROM books) titles,
        (SELECT COUNT(*) FROM book_copies WHERE status='available') available,
        (SELECT COUNT(*) FROM categories) categories""", one=True)
    books = query("""SELECT b.book_id,b.title,b.publication_year,b.description,
        GROUP_CONCAT(DISTINCT a.name ORDER BY ba.author_order SEPARATOR ', ') authors,
        GROUP_CONCAT(DISTINCT c.name ORDER BY c.name SEPARATOR ', ') categories,
        SUM(cp.status='available') available
        FROM books b LEFT JOIN book_authors ba ON ba.book_id=b.book_id
        LEFT JOIN authors a ON a.author_id=ba.author_id
        LEFT JOIN book_categories bc ON bc.book_id=b.book_id
        LEFT JOIN categories c ON c.category_id=bc.category_id
        LEFT JOIN book_copies cp ON cp.book_id=b.book_id
        GROUP BY b.book_id ORDER BY b.created_at DESC LIMIT 4""")
    dashboard = query("""SELECT (SELECT COUNT(*) FROM loans WHERE returned_at IS NULL) active_loans,
        (SELECT COUNT(*) FROM loans WHERE returned_at IS NULL AND due_at<CURRENT_TIMESTAMP) overdue,
        (SELECT COUNT(*) FROM reservations WHERE status IN ('queued','ready')) open_holds,
        (SELECT COUNT(*) FROM members WHERE status='active') active_members""", one=True)
    return render_template("home.html", stats=stats, books=books, dashboard=dashboard)


# Public catalog: search by title/ISBN/author, filter by category, and paginate results.
@app.route("/catalog")
def catalog():
    term = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 9
    categories = query("SELECT category_id,name FROM categories ORDER BY name")
    where = " WHERE (%s='' OR b.title LIKE %s OR b.isbn LIKE %s OR a.name LIKE %s) AND (%s='' OR c.category_id=%s)"
    params = (term, f"%{term}%", f"%{term}%", f"%{term}%", category, category or None)
    total = query("SELECT COUNT(DISTINCT b.book_id) total FROM books b LEFT JOIN book_authors ba ON ba.book_id=b.book_id LEFT JOIN authors a ON a.author_id=ba.author_id LEFT JOIN book_categories bc ON bc.book_id=b.book_id LEFT JOIN categories c ON c.category_id=bc.category_id" + where, params, one=True)["total"]
    books = query("""SELECT b.book_id,b.title,b.isbn,b.publication_year,
        GROUP_CONCAT(DISTINCT a.name ORDER BY ba.author_order SEPARATOR ', ') authors,
        GROUP_CONCAT(DISTINCT c.name ORDER BY c.name SEPARATOR ', ') categories,
        SUM(cp.status='available') available
        FROM books b LEFT JOIN book_authors ba ON ba.book_id=b.book_id
        LEFT JOIN authors a ON a.author_id=ba.author_id LEFT JOIN book_categories bc ON bc.book_id=b.book_id
        LEFT JOIN categories c ON c.category_id=bc.category_id LEFT JOIN book_copies cp ON cp.book_id=b.book_id""" + where + " GROUP BY b.book_id ORDER BY b.title LIMIT %s OFFSET %s", params + (per_page, (page-1)*per_page))
    return render_template("catalog.html", books=books, categories=categories, term=term, category=category, page=page, pages=max(1, (total+per_page-1)//per_page), total=total)


# Book details: shows metadata, available copy count, and (for staff) physical copy barcodes.
@app.route("/books/<int:book_id>")
def book_detail(book_id):
    book = query("""SELECT b.*,p.name publisher,GROUP_CONCAT(DISTINCT a.name ORDER BY ba.author_order SEPARATOR ', ') authors,
        GROUP_CONCAT(DISTINCT c.name ORDER BY c.name SEPARATOR ', ') categories,
        SUM(cp.status='available') available,COUNT(cp.copy_id) copies
        FROM books b LEFT JOIN publishers p ON p.publisher_id=b.publisher_id
        LEFT JOIN book_authors ba ON ba.book_id=b.book_id LEFT JOIN authors a ON a.author_id=ba.author_id
        LEFT JOIN book_categories bc ON bc.book_id=b.book_id LEFT JOIN categories c ON c.category_id=bc.category_id
        LEFT JOIN book_copies cp ON cp.book_id=b.book_id WHERE b.book_id=%s GROUP BY b.book_id""", (book_id,), one=True)
    if not book: abort(404)
    copies_list = query("SELECT copy_id,barcode,status FROM book_copies WHERE book_id=%s ORDER BY copy_id", (book_id,)) if session.get("staff_id") else []
    return render_template("book.html", book=book, copies_list=copies_list)


# Staff-only: add a new physical copy barcode for a book.
@app.route("/books/<int:book_id>/copies", methods=["POST"])
@staff_required
def add_book_copy(book_id):
    barcode = request.form.get("barcode", "").strip()[:64]
    if not barcode:
        flash("Please enter a barcode.", "error")
        return redirect(url_for("book_detail", book_id=book_id))
    with connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO book_copies(book_id,barcode,status) VALUES (%s,%s,'available')", (book_id, barcode))
            conn.commit()
            flash(f"Added physical copy {barcode}.", "success")
        except Exception:
            conn.rollback()
            flash("Could not add copy (barcode may already exist).", "error")
        cur.close()
    return redirect(url_for("book_detail", book_id=book_id))


# Public visitor info page: displays library hours, location, and membership instructions.
@app.route("/about")
def about(): return render_template("about.html")


# Staff-only: register a new member (auto-generating M-1xxx card) and list/search members.
@app.route("/members/register", methods=["GET", "POST"])
@staff_required
def member_register():
    if request.method == "POST":
        name=request.form.get("name", "").strip()[:200]
        email=request.form.get("email", "").strip()[:254] or None
        phone=request.form.get("phone", "").strip()[:30] or None
        address=request.form.get("address", "").strip()[:500] or None
        if not name:
            flash("Please enter the member's name.", "error")
            return render_template("member_register.html")
        with connection() as conn:
            cur=conn.cursor()
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(card_number, 3) AS UNSIGNED)), 1000) FROM members WHERE card_number REGEXP '^M-[0-9]+$'")
            next_num = cur.fetchone()[0] + 1
            card_number = f"M-{next_num}"
            cur.execute("INSERT INTO members(card_number,name,phone,email,address,status) VALUES (%s,%s,%s,%s,%s,'active')", (card_number,name,phone,email,address))
            conn.commit(); member_id=cur.lastrowid; cur.close()
        flash(f"Member registered successfully. Card number: {card_number} (member ID {member_id}).", "success")
        return redirect(url_for("member_register"))
    q = request.args.get("q", "").strip()
    members = query("SELECT member_id,card_number,name,email,phone,address,status FROM members WHERE (%s='' OR name LIKE %s OR card_number LIKE %s OR email LIKE %s) ORDER BY member_id DESC LIMIT 50", (q, f"%{q}%", f"%{q}%", f"%{q}%"))
    return render_template("member_register.html", members=members, q=q)


# Public reader account info page: explains that online member login is not supported and directs visitors to the desk.
@app.route("/login")
def login():
    return render_template("login.html")


# Staff-only: check out an available copy to an active member (atomic transaction) and list active loans.
@app.route("/circulation/checkout", methods=["GET", "POST"])
@staff_required
def checkout():
    if request.method == "POST":
        card=request.form.get("card_number", "").strip(); barcode=request.form.get("barcode", "").strip()
        try:
            due=datetime.strptime(request.form.get("due_at", ""), "%Y-%m-%dT%H:%M")
            if due <= datetime.now(): raise ValueError
        except ValueError:
            flash("Choose a due date and time in the future.", "error"); return redirect(url_for("checkout"))
        with connection() as conn:
            conn.start_transaction(); cur=conn.cursor(dictionary=True)
            cur.execute("SELECT member_id,status FROM members WHERE card_number=%s FOR UPDATE", (card,)); member=cur.fetchone()
            cur.execute("SELECT cp.copy_id,cp.status,b.title FROM book_copies cp JOIN books b ON b.book_id=cp.book_id WHERE cp.barcode=%s FOR UPDATE", (barcode,)); copy=cur.fetchone()
            if not member or member["status"]!="active":
                conn.rollback(); flash("Member card not found or member is not active.", "error")
            elif not copy or copy["status"]!="available":
                conn.rollback(); flash("Copy not found or not currently available.", "error")
            else:
                cur.execute("INSERT INTO loans(member_id,copy_id,checkout_staff_id,due_at) VALUES (%s,%s,%s,%s)", (member["member_id"],copy["copy_id"],session["staff_id"],due))
                cur.execute("UPDATE book_copies SET status='on_loan' WHERE copy_id=%s AND status='available'", (copy["copy_id"],))
                if cur.rowcount!=1: conn.rollback(); flash("Copy availability changed. Please try again.", "error")
                else: conn.commit(); flash(f"Checkout recorded for {copy['title']}.", "success")
            cur.close()
        return redirect(url_for("checkout"))
    active_loans = query("""SELECT l.loan_id,b.title,bc.barcode,m.name member_name,m.card_number,l.borrowed_at,l.due_at,(l.due_at < NOW()) is_overdue
        FROM loans l JOIN book_copies bc ON bc.copy_id=l.copy_id JOIN books b ON b.book_id=bc.book_id JOIN members m ON m.member_id=l.member_id
        WHERE l.returned_at IS NULL ORDER BY l.due_at ASC""")
    return render_template("checkout.html", active_loans=active_loans)


# Staff-only: return an active loan (sets returned_at, checkin_staff_id, and copy status='available').
@app.route("/circulation/return/<int:loan_id>", methods=["POST"])
@staff_required
def return_book(loan_id):
    with connection() as conn:
        conn.start_transaction(); cur=conn.cursor(dictionary=True)
        cur.execute("SELECT loan_id,copy_id FROM loans WHERE loan_id=%s AND returned_at IS NULL FOR UPDATE", (loan_id,))
        loan=cur.fetchone()
        if not loan:
            conn.rollback(); flash("Active loan not found or already returned.", "error")
        else:
            cur.execute("UPDATE loans SET returned_at=NOW(), checkin_staff_id=%s WHERE loan_id=%s", (session["staff_id"], loan_id))
            cur.execute("UPDATE book_copies SET status='available' WHERE copy_id=%s", (loan["copy_id"],))
            conn.commit(); flash("Book returned and copy marked available.", "success")
        cur.close()
    return redirect(url_for("checkout"))


# Staff-only: extend an active loan's due_at by 7 days and increment renewal_count.
@app.route("/circulation/renew/<int:loan_id>", methods=["POST"])
@staff_required
def renew_loan(loan_id):
    with connection() as conn:
        cur=conn.cursor()
        cur.execute("UPDATE loans SET due_at=DATE_ADD(due_at, INTERVAL 7 DAY), renewal_count=renewal_count+1 WHERE loan_id=%s AND returned_at IS NULL", (loan_id,))
        conn.commit(); changed=cur.rowcount; cur.close()
    flash("Loan renewed by 7 days." if changed else "Active loan not found.", "success" if changed else "error")
    return redirect(url_for("checkout"))


# Staff-only: add a reservation to the queue, view active holds, and view/manage fines.
@app.route("/reservations", methods=["GET", "POST"])
@staff_required
def reservations():
    if request.method == "POST":
        card=request.form.get("card_number", "").strip(); book_id=request.form.get("book_id", type=int)
        with connection() as conn:
            cur=conn.cursor(dictionary=True)
            cur.execute("SELECT member_id FROM members WHERE card_number=%s AND status='active'", (card,)); member=cur.fetchone()
            cur.execute("SELECT book_id FROM books WHERE book_id=%s", (book_id,)); book=cur.fetchone()
            if not member or not book: flash("Check the active member card and selected book.", "error")
            else:
                cur.execute("SELECT reservation_id FROM reservations WHERE member_id=%s AND book_id=%s AND status IN ('queued','ready')", (member['member_id'],book_id))
                if cur.fetchone(): flash("This member already has an active reservation for this title.", "error")
                else: cur.execute("INSERT INTO reservations(member_id,book_id) VALUES (%s,%s)", (member['member_id'],book_id)); conn.commit(); flash("Reservation added to the queue.", "success")
            cur.close()
        return redirect(url_for("reservations"))
    rows=query("""SELECT r.reservation_id,r.status,r.reserved_at,r.ready_at,r.expires_at,m.card_number,m.name,b.title,ROW_NUMBER() OVER(PARTITION BY r.book_id ORDER BY r.reserved_at) queue_position FROM reservations r JOIN members m ON m.member_id=r.member_id JOIN books b ON b.book_id=r.book_id WHERE r.status IN ('queued','ready') ORDER BY r.reserved_at""")
    books=query("SELECT book_id,title FROM books ORDER BY title")
    reports=query("SELECT status,COUNT(*) fine_count,COALESCE(SUM(amount),0) total_amount FROM fines GROUP BY status ORDER BY status")
    fines_list=query("""SELECT f.fine_id,f.fine_type,f.amount,f.status,f.issued_at,m.name member_name,m.card_number,b.title
        FROM fines f JOIN loans l ON l.loan_id=f.loan_id JOIN members m ON m.member_id=l.member_id
        JOIN book_copies bc ON bc.copy_id=l.copy_id JOIN books b ON b.book_id=bc.book_id ORDER BY f.issued_at DESC LIMIT 30""")
    return render_template("reservations.html", reservations=rows, books=books, reports=reports, fines_list=fines_list)


# Staff-only: mark an unpaid fine as paid or waived and record resolved_at.
@app.route("/fines/<int:fine_id>/<action>", methods=["POST"])
@staff_required
def fine_action(fine_id, action):
    if action not in ("paid", "waived"): abort(404)
    with connection() as conn:
        cur=conn.cursor()
        cur.execute("UPDATE fines SET status=%s, resolved_at=NOW() WHERE fine_id=%s AND status='unpaid'", (action, fine_id))
        conn.commit(); changed=cur.rowcount; cur.close()
    flash(f"Fine marked {action}." if changed else "Fine could not be updated.", "success" if changed else "error")
    return redirect(url_for("reservations"))


# Staff-only: update a reservation's status (ready with 3-day expiry, fulfilled, or cancelled).
@app.route("/reservations/<int:reservation_id>/<action>", methods=["POST"])
@staff_required
def reservation_action(reservation_id, action):
    updates = {
        "ready": ("UPDATE reservations SET status='ready', ready_at=NOW(), expires_at=DATE_ADD(NOW(), INTERVAL 3 DAY) WHERE reservation_id=%s AND status='queued'", "Reservation marked ready (expires in 3 days)."),
        "fulfill": ("UPDATE reservations SET status='fulfilled', fulfilled_at=NOW() WHERE reservation_id=%s AND status IN ('queued','ready')", "Reservation marked fulfilled."),
        "cancel": ("UPDATE reservations SET status='cancelled', cancelled_at=NOW() WHERE reservation_id=%s AND status IN ('queued','ready')", "Reservation cancelled."),
    }
    if action not in updates:
        abort(404)
    sql, msg = updates[action]
    with connection() as conn:
        cur=conn.cursor()
        cur.execute(sql, (reservation_id,))
        conn.commit()
        changed = cur.rowcount
        cur.close()
    flash(msg if changed else "Reservation could not be updated.", "success" if changed else "error")
    return redirect(url_for("reservations"))


# Staff sign-in: verifies active employee_number in MySQL and LIBRARIAN_PASSWORD from env.
@app.route("/staff/login", methods=["GET", "POST"])
def staff_login():
    if request.method == "POST":
        employee_number=request.form.get("employee_number", "").strip()
        password=request.form.get("password", "")
        configured_password=os.environ.get("LIBRARIAN_PASSWORD", "")
        if not configured_password:
            flash("Staff sign-in is not configured. Set LIBRARIAN_PASSWORD in the server environment.", "error")
            return render_template("staff_login.html")
        staff=query("SELECT staff_id,name FROM staff WHERE employee_number=%s AND status='active'", (employee_number,), one=True)
        if not staff or not hmac.compare_digest(password, configured_password):
            flash("Employee number or password is incorrect.", "error")
            return render_template("staff_login.html")
        session.clear(); session["staff_id"]=staff["staff_id"]; session["staff_name"]=staff["name"]
        destination=request.args.get("next", "")
        return redirect(destination if destination.startswith("/") and not destination.startswith("//") else url_for("dashboard"))
    return render_template("staff_login.html")


# Staff sign-out: clears the session cookie, flashes a confirmation, and redirects to the catalog.
@app.route("/staff/logout", methods=["POST"])
def staff_logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("catalog"))


# Entry point when running `python app.py` directly (debug mode only if FLASK_DEBUG=1).
if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
