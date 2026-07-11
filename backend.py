import sqlite3
from datetime import datetime

DB_PATH = "budget.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            budget REAL DEFAULT 0.0
        )
    """)

    #  Category budgets table
    c.execute("""
        CREATE TABLE IF NOT EXISTS category_budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            category TEXT,
            budget REAL DEFAULT 0.0,
            UNIQUE(username, category)
        )
    """)

    # Transactions table
    c.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            type TEXT,              -- 'expense' or 'income'
            amount REAL,
            category TEXT,
            date TEXT,              -- YYYY-MM-DD
            description TEXT
        )
    """)

    conn.commit()
    conn.close()



def create_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username, password, budget) VALUES (?, ?, ?)", (username, password, 0.0))
        conn.commit()
        return True, "User registered successfully."
    except sqlite3.IntegrityError:
        return False, "Username already exists."
    finally:
        conn.close()


def authenticate_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT password FROM users WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()
    return row is not None and row[0] == password


def get_budget(username):
    if not username:
        return 0.0
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT budget FROM users WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0


def set_budget(username, amount):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET budget=? WHERE username=?", (float(amount), username))
    conn.commit()
    conn.close()

# CATEGORY BUDGETS

def set_category_budget(username, category, amount):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO category_budgets(username, category, budget)
            VALUES (?, ?, ?)
            ON CONFLICT(username, category) DO UPDATE SET budget=excluded.budget
        """, (username, category, float(amount)))
        conn.commit()
    finally:
        conn.close()


def get_category_budget(username, category):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT budget FROM category_budgets WHERE username=? AND category=?", (username, category))
    row = c.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0


def category_budget_status(username):
    """Return remaining budget per category"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Get all category budgets
    c.execute("SELECT category, budget FROM category_budgets WHERE username=?", (username,))
    rows = c.fetchall()
    result = {}
    for cat, cat_budget in rows:
        c.execute("""
            SELECT SUM(amount) FROM transactions
            WHERE username=? AND type='expense' AND category=?
        """, (username, cat))
        spent_row = c.fetchone()
        spent = float(spent_row[0]) if spent_row and spent_row[0] else 0.0
        result[cat] = {
            "budget": float(cat_budget),
            "spent": spent,
            "remaining": max(0.0, float(cat_budget) - spent)
        }
    conn.close()
    return result



# TRANSACTION MANAGEMENT
def add_transaction(username, ttype, amount, category, date_iso, description=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO transactions (username, type, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (username, ttype, float(amount), category, date_iso, description))
    conn.commit()
    conn.close()


def list_transactions(username, limit=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    q = """
        SELECT id, type, amount, category, date, description
        FROM transactions
        WHERE username=?
        ORDER BY date(date) DESC, id DESC
    """
    if limit:
        q += f" LIMIT {int(limit)}"
    c.execute(q, (username,))
    rows = c.fetchall()
    conn.close()

    return [
        {"id": r[0], "type": r[1], "amount": float(r[2]), "category": r[3], "date": r[4], "description": r[5]}
        for r in rows
    ]


def delete_transaction(txn_id, username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM transactions WHERE id=? AND username=?", (txn_id, username))
    conn.commit()
    affected = c.rowcount
    conn.close()
    return affected > 0



# QUERY & REPORTING HELPERS

def transactions_in_range(username, start_iso, end_iso, ttype=None, category=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    q = """
        SELECT id, type, amount, category, date, description
        FROM transactions
        WHERE username=? AND date BETWEEN ? AND ?
    """
    params = [username, start_iso, end_iso]
    if ttype:
        q += " AND type=?"
        params.append(ttype)
    if category:
        q += " AND category=?"
        params.append(category)
    q += " ORDER BY date(date) DESC, id DESC"
    c.execute(q, tuple(params))
    rows = c.fetchall()
    conn.close()

    return [
        {"id": r[0], "type": r[1], "amount": float(r[2]), "category": r[3], "date": r[4], "description": r[5]}
        for r in rows
    ]


def category_breakdown_in_range(username, start_iso, end_iso):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT category, SUM(amount) FROM transactions
        WHERE username=? AND type='expense' AND date BETWEEN ? AND ?
        GROUP BY category
    """, (username, start_iso, end_iso))
    rows = c.fetchall()
    conn.close()

    return {cat or "Uncategorized": float(total) for cat, total in rows}

# ANALYTICS & FORECASTING

def _month_key(date_iso):
    return date_iso[:7]


def monthly_totals(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, type, amount FROM transactions WHERE username=?
    """, (username,))
    rows = c.fetchall()
    conn.close()

    totals = {}
    for date_str, ttype, amount in rows:
        mk = _month_key(date_str)
        amt = float(amount)
        if ttype == "expense":
            amt = -abs(amt)
        else:
            amt = abs(amt)
        totals.setdefault(mk, 0.0)
        totals[mk] += amt
    return dict(sorted(totals.items()))


def forecast_next_month(username, months_to_use=3):
    totals = monthly_totals(username)
    if not totals:
        return 0.0, []
    months_sorted = sorted(totals.keys())
    last_months = months_sorted[-months_to_use:]
    values = [totals[m] for m in last_months]
    avg = sum(values) / len(values) if values else 0.0
    return float(avg), last_months

# CHART DATA 
def category_expense_summary(username):
    """Return category totals for barchart and piechart."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT category, SUM(amount)
        FROM transactions
        WHERE username=? AND type='expense'
        GROUP BY category
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return {cat or "Uncategorized": float(total) for cat, total in rows}


def total_expense(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT SUM(amount)
        FROM transactions
        WHERE username=? AND type='expense'
    """, (username,))
    row = c.fetchone()
    conn.close()
    return float(row[0]) if row and row[0] else 0.0


def budget_status(username):
    """Returns how much of the budget is used and remaining."""
    budget = get_budget(username)
    spent = total_expense(username)
    remaining = max(0.0, budget - spent)
    percent_used = (spent / budget * 100) if budget > 0 else 0
    return {
        "budget": budget,
        "spent": spent,
        "remaining": remaining,
        "percent_used": percent_used
    }
