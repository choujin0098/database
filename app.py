"""LibriNova Public Library: small Flask/MySQL application for library_management.sql."""
import os
import hmac
from contextlib import contextmanager
from datetime import datetime
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, url_for, session
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "local-development-key-change-before-deployment")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("staff_id"):
            return redirect(url_for("staff_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@contextmanager
def connection():
    conn = mysql.connector.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "harbor_library"),
        charset="utf8mb4",
    )
    try:
        yield conn
    finally:
        conn.close()


def query(sql, params=(), one=False):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        rows = cursor.fetchone() if one else cursor.fetchall()
        cursor.close()
        return rows


@app.errorhandler(Error)
def database_error(error):
    app.logger.warning("Database operation failed: %s", error)
    return render_template("error.html", message="The library database is unavailable. Check that MySQL is running, the schema is initialized, and connection settings are correct."), 503


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


@app.route("/")
def home():
    return redirect(url_for("catalog"))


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
    return render_template("book.html", book=book)


@app.route("/about")
def about(): return render_template("about.html")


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
        card_number="LN-"+datetime.now().strftime("%y%m%d%H%M%S%f")
        with connection() as conn:
            cur=conn.cursor()
            cur.execute("INSERT INTO members(card_number,name,phone,email,address,status) VALUES (%s,%s,%s,%s,%s,'active')", (card_number,name,phone,email,address))
            conn.commit(); member_id=cur.lastrowid; cur.close()
        flash(f"Member registered successfully. Card number: {card_number} (member ID {member_id}).", "success")
        return redirect(url_for("member_register"))
    return render_template("member_register.html")


@app.route("/login")
def login():
    return render_template("login.html")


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
    return render_template("checkout.html")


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
    rows=query("""SELECT r.reservation_id,r.status,r.reserved_at,m.card_number,m.name,b.title,ROW_NUMBER() OVER(PARTITION BY r.book_id ORDER BY r.reserved_at) queue_position FROM reservations r JOIN members m ON m.member_id=r.member_id JOIN books b ON b.book_id=r.book_id WHERE r.status IN ('queued','ready') ORDER BY r.reserved_at""")
    books=query("SELECT book_id,title FROM books ORDER BY title")
    reports=query("SELECT status,COUNT(*) fine_count,COALESCE(SUM(amount),0) total_amount FROM fines GROUP BY status ORDER BY status")
    return render_template("reservations.html", reservations=rows, books=books, reports=reports)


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


@app.route("/staff/logout", methods=["POST"])
def staff_logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("catalog"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
