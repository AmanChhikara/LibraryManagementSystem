"""
Library Management System - Streamlit Web App (Advanced)

Files contained in this single file (copy parts into separate files if you want):
- app.py      -> This Streamlit app (the code below)
- README.md   -> At the end of this file (as a comment block)
- requirements.txt -> At the end of this file (as a comment block)

How to use:
1. Save the entire contents of this canvas as `app.py` in a new folder.
2. (Optional) Split README and requirements into files using the blocks at the bottom.
3. Install dependencies:
    python -m pip install -r requirements.txt
4. Run:
    streamlit run app.py

This advanced version includes:
- Register / Login (users stored in `users` table)
- Member management (members table)
- Book management (books table)
- Issue / Return workflow with `issue_log` table (timestamps recorded)
- Dashboard metrics and CSV export
- Secure-ish password hashing (sha256 + app salt). For production use a stronger hashing (bcrypt) and HTTPS.

DB file created: `library.db`

"""

import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import hashlib
import io

DB_PATH = "library.db"
APP_SALT = "lib_app_salt_2025"  # demo salt; change for your deployment

# ---------- Database helpers ----------

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()
    # users table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT
        )
        """
    )
    # members table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            created_at TEXT
        )
        """
    )
    # books table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            isbn TEXT UNIQUE,
            year INTEGER,
            copies INTEGER DEFAULT 1,
            issued INTEGER DEFAULT 0
        )
        """
    )
    # issue log
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS issue_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER,
            member_id INTEGER,
            issue_date TEXT,
            return_date TEXT,
            FOREIGN KEY(book_id) REFERENCES books(id),
            FOREIGN KEY(member_id) REFERENCES members(id)
        )
        """
    )
    conn.commit()
    conn.close()


def hash_password(password: str) -> str:
    h = hashlib.sha256()
    h.update((password + APP_SALT).encode('utf-8'))
    return h.hexdigest()


# User functions
def register_user(username, password):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (username.strip(), hash_password(password), datetime.utcnow().isoformat()))
        conn.commit()
        return True, "User registered successfully"
    except sqlite3.IntegrityError:
        return False, "Username already exists"
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()


def authenticate_user(username, password):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = ?", (username.strip(),))
    row = cur.fetchone()
    conn.close()
    if not row:
        return False
    return row['password_hash'] == hash_password(password)


# Member functions

def add_member(name, email=None):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO members (name, email, created_at) VALUES (?, ?, ?)",
                    (name.strip(), email.strip() if email else None, datetime.utcnow().isoformat()))
        conn.commit()
        return True, "Member added"
    except sqlite3.IntegrityError:
        return False, "Email already exists"
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()


def get_all_members():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM members ORDER BY name")
    rows = cur.fetchall()
    conn.close()
    return rows


def delete_member(member_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM members WHERE id = ?", (member_id,))
    conn.commit()
    conn.close()


# Book functions (similar to earlier)

def add_book(title, author, isbn, year, copies):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO books (title, author, isbn, year, copies, issued) VALUES (?, ?, ?, ?, ?, 0)",
            (title.strip(), author.strip(), isbn.strip() if isbn else None, year if year else None, copies),
        )
        conn.commit()
        return True, "Book added successfully."
    except sqlite3.IntegrityError as e:
        return False, f"Error: {e}"
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()


def get_all_books():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM books ORDER BY title")
    rows = cur.fetchall()
    conn.close()
    return rows


def search_books(query):
    q = f"%{query.strip()}%"
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ? ORDER BY title",
        (q, q, q),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def get_book_by_id(book_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM books WHERE id = ?", (book_id,))
    row = cur.fetchone()
    conn.close()
    return row


def update_copies(book_id, delta_copies):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE books SET copies = copies + ? WHERE id = ?", (delta_copies, book_id))
    conn.commit()
    conn.close()


def delete_book(book_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM books WHERE id = ?", (book_id,))
    conn.commit()
    conn.close()


def issue_book(book_id, member_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT copies, issued FROM books WHERE id = ?", (book_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return False, "Book not found."
    copies, issued = row[0], row[1]
    available = copies - issued
    if available <= 0:
        conn.close()
        return False, "No available copies to issue."
    cur.execute("UPDATE books SET issued = issued + 1 WHERE id = ?", (book_id,))
    cur.execute("INSERT INTO issue_log (book_id, member_id, issue_date, return_date) VALUES (?, ?, ?, NULL)",
                (book_id, member_id, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return True, "Book issued successfully."


def return_book(log_id):
    # Mark return_date on issue_log and decrement issued in books
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM issue_log WHERE id = ?", (log_id,))
    rec = cur.fetchone()
    if not rec:
        conn.close()
        return False, "Issue record not found."
    if rec['return_date'] is not None:
        conn.close()
        return False, "Book already returned."
    # decrement issued
    cur.execute("UPDATE books SET issued = issued - 1 WHERE id = ?", (rec['book_id'],))
    cur.execute("UPDATE issue_log SET return_date = ? WHERE id = ?", (datetime.utcnow().isoformat(), log_id))
    conn.commit()
    conn.close()
    return True, "Book returned successfully."


def get_issue_logs():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT il.id as log_id, b.title as book_title, m.name as member_name, il.issue_date, il.return_date "
        "FROM issue_log il LEFT JOIN books b ON il.book_id = b.id LEFT JOIN members m ON il.member_id = m.id "
        "ORDER BY il.issue_date DESC"
    )
    rows = cur.fetchall()
    conn.close()
    return rows


# ---------- Streamlit UI ----------

st.set_page_config(page_title="Library Management System", layout="wide")
init_db()

# Session state for auth
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
if 'username' not in st.session_state:
    st.session_state.username = None


st.title("📚 Advanced Library Management System")

# --- Authentication flows ---
with st.sidebar:
    st.header("Account")
    if not st.session_state.logged_in:
        auth_choice = st.selectbox("Login / Register", ["Login", "Register"])
        if auth_choice == "Register":
            st.subheader("Create account")
            new_user = st.text_input("Username", key="reg_user")
            new_pass = st.text_input("Password", type="password", key="reg_pass")
            if st.button("Register", key="reg_btn"):
                if not new_user or not new_pass:
                    st.error("Provide username and password")
                else:
                    ok, msg = register_user(new_user, new_pass)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
        else:
            st.subheader("Login")
            username = st.text_input("Username", key="login_user")
            password = st.text_input("Password", type="password", key="login_pass")
            if st.button("Login", key="login_btn"):
                if authenticate_user(username, password):
                    st.session_state.logged_in = True
                    st.session_state.username = username
                    st.success(f"Logged in as {username}")
                else:
                    st.error("Invalid credentials")
    else:
        st.markdown(f"**Logged in as:** {st.session_state.username}")
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.session_state.username = None
            st.experimental_rerun()


# If not logged in, show info and prevent access to main app
if not st.session_state.logged_in:
    st.info("Please register or login from the left sidebar to use the system.")
    st.stop()

# Main menu
menu = st.sidebar.selectbox("Menu", [
    "Dashboard",
    "Books",
    "Members",
    "Issue/Return",
    "Issue History",
    "Export Data",
    "Admin"
])

# Dashboard
if menu == "Dashboard":
    st.header("Dashboard")
    books = get_all_books()
    members = get_all_members()
    logs = get_issue_logs()
    total_books = sum([r['copies'] for r in books]) if books else 0
    total_titles = len(books)
    total_members = len(members)
    total_issued = sum([r['issued'] for r in books]) if books else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Titles", total_titles)
    c2.metric("Total Copies", total_books)
    c3.metric("Members", total_members)
    c4.metric("Currently Issued", total_issued)

    st.subheader("Recent Issue Logs")
    df_logs = pd.DataFrame(logs)
    if df_logs.empty:
        st.info("No issue history yet.")
    else:
        st.dataframe(df_logs)

# Books management
elif menu == "Books":
    st.header("Books Management")
    tab1, tab2 = st.tabs(["Add Book", "View / Search / Delete"])
    with tab1:
        st.subheader("Add a new book")
        with st.form("add_book_form"):
            title = st.text_input("Title")
            author = st.text_input("Author")
            isbn = st.text_input("ISBN (optional)")
            year = st.number_input("Year (optional)", min_value=0, max_value=9999, value=0)
            copies = st.number_input("Number of copies", min_value=1, max_value=1000, value=1)
            submitted = st.form_submit_button("Add Book")
            if submitted:
                if not title or not author:
                    st.error("Title and Author required")
                else:
                    y = year if year != 0 else None
                    ok, msg = add_book(title, author, isbn, y, copies)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
    with tab2:
        st.subheader("View and manage books")
        rows = get_all_books()
        if not rows:
            st.info("No books added yet.")
        else:
            df = pd.DataFrame(rows)
            df_display = df.rename(columns={"id": "ID", "title": "Title", "author": "Author", "isbn": "ISBN", "year": "Year", "copies": "Copies", "issued": "Issued"})
            st.dataframe(df_display)
            st.write("---")
            st.subheader("Search")
            q = st.text_input("Search by title/author/isbn")
            if st.button("Search Books"):
                if not q:
                    st.warning("Enter a query")
                else:
                    res = search_books(q)
                    if not res:
                        st.info("No results")
                    else:
                        st.dataframe(pd.DataFrame(res))
            st.write("---")
            st.subheader("Delete a book")
            bid = st.number_input("Book ID to delete", min_value=1, value=1)
            if st.button("Delete Book"):
                if get_book_by_id(bid) is None:
                    st.error("Book not found")
                else:
                    delete_book(bid)
                    st.success("Book deleted")

# Members
elif menu == "Members":
    st.header("Member Management")
    tab1, tab2 = st.tabs(["Add Member", "View / Delete"])
    with tab1:
        st.subheader("Add member")
        with st.form("add_member_form"):
            name = st.text_input("Name")
            email = st.text_input("Email (optional)")
            submitted = st.form_submit_button("Add Member")
            if submitted:
                if not name:
                    st.error("Name required")
                else:
                    ok, msg = add_member(name, email)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
    with tab2:
        st.subheader("All Members")
        rows = get_all_members()
        if not rows:
            st.info("No members yet")
        else:
            df = pd.DataFrame(rows)
            st.dataframe(df)
            st.write("---")
            mid = st.number_input("Member ID to delete", min_value=1, value=1)
            if st.button("Delete Member"):
                delete_member(mid)
                st.success("Member deleted if existed")

# Issue / Return
elif menu == "Issue/Return":
    st.header("Issue and Return Books")
    st.subheader("Issue a book")
    books = get_all_books()
    members = get_all_members()
    if not books:
        st.info("No books available")
    elif not members:
        st.info("Add members before issuing books")
    else:
        df_books = pd.DataFrame(books)[['id','title','author','copies','issued']].rename(columns={'id':'ID'})
        st.dataframe(df_books)
        cols = st.columns(3)
        with cols[0]:
            book_id = st.number_input("Book ID to issue", min_value=1, value=1)
        with cols[1]:
            member_id = st.number_input("Member ID", min_value=1, value=1)
        with cols[2]:
            if st.button("Issue"):
                ok, msg = issue_book(book_id, member_id)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)
    st.write("---")
    st.subheader("Return a book")
    logs = get_issue_logs()
    if not logs:
        st.info("No issue records")
    else:
        df_logs = pd.DataFrame(logs)
        st.dataframe(df_logs)
        log_id = st.number_input("Issue Log ID to return", min_value=1, value=1)
        if st.button("Return Book"):
            ok, msg = return_book(log_id)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

# Issue history
elif menu == "Issue History":
    st.header("Issue History")
    logs = get_issue_logs()
    if not logs:
        st.info("No logs yet")
    else:
        df = pd.DataFrame(logs)
        st.dataframe(df)

# Export data
elif menu == "Export Data":
    st.header("Export Data as CSV")
    if st.button("Export all tables"):
        # books
        books = pd.DataFrame(get_all_books())
        members = pd.DataFrame(get_all_members())
        logs = pd.DataFrame(get_issue_logs())
        # prepare zip-like download? we'll provide separate downloads
        if not books.empty:
            st.download_button("Download books.csv", books.to_csv(index=False).encode('utf-8'), file_name='books.csv')
        if not members.empty:
            st.download_button("Download members.csv", members.to_csv(index=False).encode('utf-8'), file_name='members.csv')
        if not logs.empty:
            st.download_button("Download issue_logs.csv", logs.to_csv(index=False).encode('utf-8'), file_name='issue_logs.csv')

# Admin - create sample data, reset DB
elif menu == "Admin":
    st.header("Admin Tools")
    st.warning("These tools are for demo and testing. Use carefully.")
    if st.button("Create sample admin user (admin/admin)"):
        ok, msg = register_user('admin', 'admin')
        if ok:
            st.success("Admin user created (username: admin, password: admin)")
        else:
            st.info(msg)
    if st.button("Create sample data"):
        # sample members
        add_member('Alice','alice@example.com')
        add_member('Bob','bob@example.com')
        # sample books
        add_book('Introduction to Algorithms','Cormen','9780262033848',2009,3)
        add_book('Clean Code','Robert C. Martin','9780132350884',2008,2)
        st.success('Sample members and books added')
    if st.button("Reset database (drops all data)"):
        if st.confirm == True:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("DROP TABLE IF EXISTS issue_log")
            cur.execute("DROP TABLE IF EXISTS books")
            cur.execute("DROP TABLE IF EXISTS members")
            cur.execute("DROP TABLE IF EXISTS users")
            conn.commit()
            conn.close()
            init_db()
            st.success("Database reset. All data removed.")

# Footer with run info
st.sidebar.markdown("---")
st.sidebar.markdown("**Run:** `streamlit run app.py`")
st.sidebar.markdown("**Database:** library.db (auto-created)")


# ---------------- README and requirements (copy to files if you like) ----------------

"""
README.md

# Advanced Library Management System (Streamlit + SQLite)

This project is a resume-ready web app built with Streamlit and SQLite. It supports user registration/login, member management, book management, issue/return workflow, issue history logs, dashboard metrics, and CSV export.

## Features
- Register & login users (stored in SQLite)
- Add / view / delete books
- Add / view / delete members
- Issue & return books with timestamps
- View issue history and export data as CSV
- Simple admin tools to add sample data or reset the DB

## Run locally
1. Save `app.py` and `requirements.txt` into a folder
2. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Run app:
   ```bash
   streamlit run app.py
   ```

## Notes
- Passwords are hashed with sha256 + a demo salt. For production, use `bcrypt` or `passlib` and secure hosting.
- The DB file `library.db` is created in the same folder as `app.py`.


requirements.txt

streamlit
pandas

"""
