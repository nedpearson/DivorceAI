"""
Database layer for Divorce Ledger AI.
Uses SQLite for local, portable storage of all financial data
related to divorce proceedings.
"""
import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'divorce_ledger.db')


def get_db():
    """Get a database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initialize all database tables."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_name TEXT NOT NULL,
        account_number TEXT,
        account_type TEXT NOT NULL,
        institution TEXT,
        owner TEXT,
        joint_or_separate TEXT DEFAULT 'unknown',
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT NOT NULL,
        original_path TEXT,
        file_type TEXT NOT NULL,
        doc_category TEXT,
        upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        statement_start_date TEXT,
        statement_end_date TEXT,
        account_id INTEGER,
        notes TEXT,
        FOREIGN KEY (account_id) REFERENCES accounts(id)
    );

    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        account_id INTEGER,
        trans_date TEXT,
        post_date TEXT,
        description TEXT NOT NULL,
        amount REAL NOT NULL,
        trans_type TEXT NOT NULL,
        category TEXT DEFAULT 'uncategorized',
        subcategory TEXT,
        owner TEXT,
        payment_method TEXT,
        check_number TEXT,
        is_transfer INTEGER DEFAULT 0,
        transfer_to_account TEXT,
        transfer_from_account TEXT,
        is_marital INTEGER DEFAULT 0,
        is_separate INTEGER DEFAULT 0,
        is_dissipation INTEGER DEFAULT 0,
        is_hidden INTEGER DEFAULT 0,
        is_flagged INTEGER DEFAULT 0,
        flag_reason TEXT,
        user_notes TEXT,
        auto_categorized INTEGER DEFAULT 1,
        manually_edited INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (document_id) REFERENCES documents(id),
        FOREIGN KEY (account_id) REFERENCES accounts(id)
    );

    CREATE TABLE IF NOT EXISTS assets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        asset_name TEXT NOT NULL,
        asset_type TEXT NOT NULL,
        estimated_value REAL DEFAULT 0,
        owner TEXT,
        marital_or_separate TEXT DEFAULT 'marital',
        acquisition_date TEXT,
        description TEXT,
        status TEXT DEFAULT 'active',
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        parent_category TEXT,
        category_type TEXT,
        color TEXT DEFAULT '#6c757d',
        icon TEXT
    );

    CREATE TABLE IF NOT EXISTS category_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pattern TEXT NOT NULL,
        category TEXT NOT NULL,
        subcategory TEXT,
        is_marital INTEGER DEFAULT 0,
        is_separate INTEGER DEFAULT 0,
        is_dissipation INTEGER DEFAULT 0,
        is_transfer INTEGER DEFAULT 0,
        priority INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id INTEGER,
        action TEXT NOT NULL,
        old_value TEXT,
        new_value TEXT,
        field_changed TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (transaction_id) REFERENCES transactions(id)
    );

    CREATE TABLE IF NOT EXISTS proof_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id INTEGER NOT NULL,
        document_id INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (transaction_id) REFERENCES transactions(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
        UNIQUE(transaction_id, document_id)
    );

    CREATE TABLE IF NOT EXISTS case_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        note_type TEXT DEFAULT 'general',
        severity TEXT DEFAULT 'info',
        linked_transaction_ids TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS saved_filters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        filters TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE INDEX IF NOT EXISTS idx_trans_date ON transactions(trans_date);
    CREATE INDEX IF NOT EXISTS idx_trans_category ON transactions(category);
    CREATE INDEX IF NOT EXISTS idx_trans_owner ON transactions(owner);
    CREATE INDEX IF NOT EXISTS idx_trans_type ON transactions(trans_type);
    CREATE INDEX IF NOT EXISTS idx_trans_flagged ON transactions(is_flagged);
    CREATE INDEX IF NOT EXISTS idx_trans_account ON transactions(account_id);
    CREATE INDEX IF NOT EXISTS idx_trans_marital ON transactions(is_marital);
    CREATE INDEX IF NOT EXISTS idx_trans_separate ON transactions(is_separate);
    CREATE INDEX IF NOT EXISTS idx_trans_dissipation ON transactions(is_dissipation);
    CREATE INDEX IF NOT EXISTS idx_trans_hidden ON transactions(is_hidden);
    CREATE INDEX IF NOT EXISTS idx_trans_amount ON transactions(amount);
    CREATE INDEX IF NOT EXISTS idx_proof_links_trans ON proof_links(transaction_id);
    CREATE INDEX IF NOT EXISTS idx_proof_links_doc ON proof_links(document_id);
    CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type);
    CREATE INDEX IF NOT EXISTS idx_assets_owner ON assets(owner);
    """)

    # Insert default categories for divorce context
    default_categories = [
        ('Income - Employment', 'Income', 'income', '#28a745', 'briefcase'),
        ('Income - Business', 'Income', 'income', '#20c997', 'building'),
        ('Income - Rental', 'Income', 'income', '#17a2b8', 'home'),
        ('Income - Investment', 'Income', 'income', '#0dcaf0', 'chart-line'),
        ('Income - Other', 'Income', 'income', '#6c757d', 'plus-circle'),
        ('Housing - Mortgage/Rent', 'Housing', 'expense', '#dc3545', 'home'),
        ('Housing - Utilities', 'Housing', 'expense', '#fd7e14', 'bolt'),
        ('Housing - Insurance', 'Housing', 'expense', '#ffc107', 'shield-alt'),
        ('Housing - Maintenance', 'Housing', 'expense', '#e83e8c', 'wrench'),
        ('Children - Education', 'Children', 'expense', '#6f42c1', 'graduation-cap'),
        ('Children - Medical', 'Children', 'expense', '#007bff', 'medkit'),
        ('Children - Activities', 'Children', 'expense', '#0056b3', 'futbol'),
        ('Children - Childcare', 'Children', 'expense', '#6610f2', 'child'),
        ('Vehicle - Payment', 'Vehicle', 'expense', '#795548', 'car'),
        ('Vehicle - Insurance', 'Vehicle', 'expense', '#8d6e63', 'shield-alt'),
        ('Vehicle - Fuel/Maintenance', 'Vehicle', 'expense', '#a1887f', 'gas-pump'),
        ('Transfers Out', None, 'transfer', '#dc3545', 'arrow-right'),
        ('Transfers In', None, 'transfer', '#17a2b8', 'arrow-left'),
        ('Dissipation - Gifts', 'Dissipation', 'dissipation', '#dc3545', 'gift'),
        ('Dissipation - Entertainment', 'Dissipation', 'dissipation', '#e83e8c', 'glass-cheers'),
        ('Dissipation - Travel', 'Dissipation', 'dissipation', '#fd7e14', 'plane'),
        ('Dissipation - Gambling', 'Dissipation', 'dissipation', '#dc3545', 'dice'),
        ('Dissipation - Other', 'Dissipation', 'dissipation', '#ffc107', 'exclamation-triangle'),
        ('Legal Fees', None, 'legal', '#6c757d', 'gavel'),
        ('Uncategorized', None, 'other', '#6c757d', 'question'),
    ]

    for cat in default_categories:
        cursor.execute(
            "INSERT OR IGNORE INTO categories (name, parent_category, category_type, color, icon) VALUES (?, ?, ?, ?, ?)",
            cat
        )

    # Insert default categorization rules
    default_rules = [
        # Transfers
        ('INTERNET TRANSFER TO%', 'Transfers Out', None, 0, 0, 0, 1, 100),
        ('INTERNET TRANSFER FROM%', 'Transfers In', None, 0, 0, 0, 1, 100),
        ('WIRE TRANSFER%', 'Transfers Out', None, 0, 0, 0, 1, 100),
        # Venmo/Zelle
        ('VENMO%', 'Transfers Out', None, 0, 0, 0, 1, 80),
        ('ZELLE%', 'Transfers Out', None, 0, 0, 0, 1, 80),
        ('CASHAPP%', 'Transfers Out', None, 0, 0, 0, 1, 80),
        # Income patterns
        ('DIRECT DEPOSIT%', 'Income - Employment', None, 1, 0, 0, 0, 95),
        ('PAYROLL%', 'Income - Employment', None, 1, 0, 0, 0, 95),
        ('DEPOSIT%', 'Income - Other', None, 1, 0, 0, 0, 70),
        # Housing
        ('MORTGAGE%', 'Housing - Mortgage/Rent', None, 1, 0, 0, 0, 90),
        ('%ELECTRIC%', 'Housing - Utilities', None, 1, 0, 0, 0, 70),
        ('%GAS COMPANY%', 'Housing - Utilities', None, 1, 0, 0, 0, 70),
        ('%WATER%SEWER%', 'Housing - Utilities', None, 1, 0, 0, 0, 70),
        ('%INSURANCE%', 'Housing - Insurance', None, 1, 0, 0, 0, 60),
        # Children
        ('%SCHOOL%', 'Children - Education', None, 1, 0, 0, 0, 60),
        ('%TUITION%', 'Children - Education', None, 1, 0, 0, 0, 70),
        ('%PEDIATRIC%', 'Children - Medical', None, 1, 0, 0, 0, 70),
        ('%DAYCARE%', 'Children - Childcare', None, 1, 0, 0, 0, 80),
        # Vehicle
        ('%AUTO LOAN%', 'Vehicle - Payment', None, 1, 0, 0, 0, 80),
        ('%CAR PAYMENT%', 'Vehicle - Payment', None, 1, 0, 0, 0, 80),
        # Dissipation flags
        ('%CASINO%', 'Dissipation - Gambling', None, 0, 0, 1, 0, 90),
        ('%LOTTERY%', 'Dissipation - Gambling', None, 0, 0, 1, 0, 85),
        ('%HOTEL%', 'Dissipation - Travel', None, 0, 0, 1, 0, 50),
        ('%AIRLINE%', 'Dissipation - Travel', None, 0, 0, 1, 0, 50),
        # Legal
        ('%LAW OFFICE%', 'Legal Fees', None, 1, 0, 0, 0, 80),
        ('%ATTORNEY%', 'Legal Fees', None, 1, 0, 0, 0, 80),
    ]

    for rule in default_rules:
        cursor.execute(
            "INSERT OR IGNORE INTO category_rules (pattern, category, subcategory, is_marital, is_separate, is_dissipation, is_transfer, priority) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rule
        )

    conn.commit()
    conn.close()


# --- Data Management ---

def clear_all_data():
    """Delete all financial data while keeping categories and rules."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.executescript("""
    DELETE FROM proof_links;
    DELETE FROM audit_log;
    DELETE FROM transactions;
    DELETE FROM documents;
    DELETE FROM accounts;
    DELETE FROM assets;
    DELETE FROM case_notes;
    DELETE FROM saved_filters;
    """)
    conn.commit()
    conn.close()


# --- Account CRUD ---

def add_account(account_name, account_number, account_type, institution, owner=None, joint_or_separate='unknown', notes=None):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO accounts (account_name, account_number, account_type, institution, owner, joint_or_separate, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (account_name, account_number, account_type, institution, owner, joint_or_separate, notes)
    )
    account_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return account_id


def get_or_create_account(account_name, account_number, account_type, institution, owner=None):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM accounts WHERE account_number = ? AND account_type = ?",
        (account_number, account_type)
    )
    row = cursor.fetchone()
    if row:
        conn.close()
        return row['id']
    conn.close()
    return add_account(account_name, account_number, account_type, institution, owner)


# --- Document CRUD ---

def add_document(filename, original_path, file_type, doc_category, account_id=None, statement_start=None, statement_end=None, notes=None):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO documents (filename, original_path, file_type, doc_category, account_id, statement_start_date, statement_end_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (filename, original_path, file_type, doc_category, account_id, statement_start, statement_end, notes)
    )
    doc_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return doc_id


# --- Transaction CRUD ---

def find_duplicate_transactions(transactions):
    """Check a list of parsed transactions against existing DB transactions."""
    conn = get_db()
    cursor = conn.cursor()
    duplicates = []
    for i, t in enumerate(transactions):
        cursor.execute("""
        SELECT id, trans_date, description, amount FROM transactions
        WHERE trans_date = ? AND ABS(amount - ?) < 0.01
        AND UPPER(description) = UPPER(?)
        """, (t.get('trans_date', ''), t.get('amount', 0), t.get('description', '')))
        existing = cursor.fetchone()
        if existing:
            duplicates.append({'index': i, 'existing': dict(existing)})
    conn.close()
    return duplicates


def add_transaction(doc_id, account_id, trans_date, post_date, description, amount, trans_type, category='uncategorized', **kwargs):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO transactions (document_id, account_id, trans_date, post_date, description, amount, trans_type, category,
    subcategory, owner, payment_method, check_number,
    is_transfer, transfer_to_account, transfer_from_account,
    is_marital, is_separate, is_dissipation, is_hidden,
    is_flagged, flag_reason, auto_categorized, manually_edited)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        doc_id, account_id, trans_date, post_date, description, amount, trans_type, category,
        kwargs.get('subcategory'), kwargs.get('owner'), kwargs.get('payment_method'),
        kwargs.get('check_number'),
        kwargs.get('is_transfer', 0), kwargs.get('transfer_to_account'), kwargs.get('transfer_from_account'),
        kwargs.get('is_marital', 0), kwargs.get('is_separate', 0),
        kwargs.get('is_dissipation', 0), kwargs.get('is_hidden', 0),
        kwargs.get('is_flagged', 0), kwargs.get('flag_reason'),
        kwargs.get('auto_categorized', 1), kwargs.get('manually_edited', 0)
    ))
    trans_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return trans_id


def update_transaction(trans_id, **fields):
    """Update a transaction and log the changes."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM transactions WHERE id = ?", (trans_id,))
    old = dict(cursor.fetchone())

    set_clauses = []
    values = []
    for field, value in fields.items():
        set_clauses.append(f"{field} = ?")
        values.append(value)
        if str(old.get(field)) != str(value):
            cursor.execute(
                "INSERT INTO audit_log (transaction_id, action, old_value, new_value, field_changed) VALUES (?, 'update', ?, ?, ?)",
                (trans_id, str(old.get(field)), str(value), field)
            )

    set_clauses.append("updated_at = ?")
    values.append(datetime.now().isoformat())
    set_clauses.append("manually_edited = 1")
    values.append(trans_id)

    cursor.execute(f"UPDATE transactions SET {', '.join(set_clauses)} WHERE id = ?", values)
    conn.commit()
    conn.close()


def delete_transaction(trans_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM transactions WHERE id = ?", (trans_id,))
    old = cursor.fetchone()
    if old:
        cursor.execute(
            "INSERT INTO audit_log (transaction_id, action, old_value, field_changed) VALUES (?, 'delete', ?, 'all')",
            (trans_id, str(dict(old)))
        )
        cursor.execute("DELETE FROM transactions WHERE id = ?", (trans_id,))
    conn.commit()
    conn.close()


def get_transactions(filters=None):
    """Get transactions with optional filters."""
    conn = get_db()
    cursor = conn.cursor()

    query = """
    SELECT t.*, d.filename as doc_filename, a.account_name, a.institution
    FROM transactions t
    LEFT JOIN documents d ON t.document_id = d.id
    LEFT JOIN accounts a ON t.account_id = a.id
    WHERE 1=1
    """
    params = []

    if filters:
        if filters.get('category'):
            query += " AND t.category = ?"
            params.append(filters['category'])
        if filters.get('owner'):
            query += " AND t.owner LIKE ?"
            params.append(f"%{filters['owner']}%")
        if filters.get('trans_type'):
            query += " AND t.trans_type = ?"
            params.append(filters['trans_type'])
        if filters.get('date_from'):
            query += " AND t.trans_date >= ?"
            params.append(filters['date_from'])
        if filters.get('date_to'):
            query += " AND t.trans_date <= ?"
            params.append(filters['date_to'])
        if filters.get('is_flagged'):
            query += " AND t.is_flagged = 1"
        if filters.get('is_marital'):
            query += " AND t.is_marital = 1"
        if filters.get('is_separate'):
            query += " AND t.is_separate = 1"
        if filters.get('is_dissipation'):
            query += " AND t.is_dissipation = 1"
        if filters.get('is_hidden'):
            query += " AND t.is_hidden = 1"
        if filters.get('is_transfer'):
            query += " AND t.is_transfer = 1"
        if filters.get('search'):
            query += " AND t.description LIKE ?"
            params.append(f"%{filters['search']}%")
        if filters.get('account_id'):
            query += " AND t.account_id = ?"
            params.append(filters['account_id'])
        if filters.get('min_amount'):
            query += " AND ABS(t.amount) >= ?"
            params.append(float(filters['min_amount']))
        if filters.get('max_amount'):
            query += " AND ABS(t.amount) <= ?"
            params.append(float(filters['max_amount']))
        if filters.get('view_mode') == 'marital':
            query += " AND t.is_marital = 1"
        elif filters.get('view_mode') == 'separate':
            query += " AND t.is_separate = 1"
        elif filters.get('view_mode') == 'dissipation':
            query += " AND t.is_dissipation = 1"

    query += " ORDER BY t.trans_date DESC, t.id DESC"

    cursor.execute(query, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


# --- Asset CRUD ---

def add_asset(asset_name, asset_type, estimated_value=0, owner=None, marital_or_separate='marital',
              acquisition_date=None, description=None, notes=None):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO assets (asset_name, asset_type, estimated_value, owner, marital_or_separate,
        acquisition_date, description, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (asset_name, asset_type, estimated_value, owner, marital_or_separate, acquisition_date, description, notes)
    )
    asset_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return asset_id


def get_assets(filters=None):
    conn = get_db()
    cursor = conn.cursor()
    query = "SELECT * FROM assets WHERE 1=1"
    params = []
    if filters:
        if filters.get('asset_type'):
            query += " AND asset_type = ?"
            params.append(filters['asset_type'])
        if filters.get('owner'):
            query += " AND owner LIKE ?"
            params.append(f"%{filters['owner']}%")
        if filters.get('marital_or_separate'):
            query += " AND marital_or_separate = ?"
            params.append(filters['marital_or_separate'])
    query += " ORDER BY estimated_value DESC"
    cursor.execute(query, params)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def update_asset(asset_id, **fields):
    conn = get_db()
    cursor = conn.cursor()
    set_clauses = []
    values = []
    for field, value in fields.items():
        set_clauses.append(f"{field} = ?")
        values.append(value)
    set_clauses.append("updated_at = CURRENT_TIMESTAMP")
    values.append(asset_id)
    cursor.execute(f"UPDATE assets SET {', '.join(set_clauses)} WHERE id = ?", values)
    conn.commit()
    conn.close()


def delete_asset(asset_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
    conn.commit()
    conn.close()


# --- Lookup helpers ---

def get_categories():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM categories ORDER BY name")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_accounts():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accounts ORDER BY account_name")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_documents():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT d.*, a.account_name FROM documents d LEFT JOIN accounts a ON d.account_id = a.id ORDER BY d.upload_date DESC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_summary_stats(filters=None):
    """Get summary statistics for dashboard."""
    conn = get_db()
    cursor = conn.cursor()

    where = "WHERE 1=1"
    params = []
    if filters:
        if filters.get('date_from'):
            where += " AND trans_date >= ?"
            params.append(filters['date_from'])
        if filters.get('date_to'):
            where += " AND trans_date <= ?"
            params.append(filters['date_to'])
        if filters.get('owner'):
            where += " AND owner LIKE ?"
            params.append(f"%{filters['owner']}%")
        if filters.get('view_mode') == 'marital':
            where += " AND is_marital = 1"
        elif filters.get('view_mode') == 'separate':
            where += " AND is_separate = 1"

    stats = {}

    cursor.execute(f"SELECT COALESCE(SUM(amount), 0) as total, COUNT(*) as cnt FROM transactions {where} AND amount > 0", params)
    row = cursor.fetchone()
    stats['total_income'] = row['total']
    stats['income_count'] = row['cnt']

    cursor.execute(f"SELECT COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt FROM transactions {where} AND amount < 0", params)
    row = cursor.fetchone()
    stats['total_expenses'] = row['total']
    stats['expense_count'] = row['cnt']

    cursor.execute(f"SELECT COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt FROM transactions {where} AND is_transfer = 1 AND amount < 0", params)
    row = cursor.fetchone()
    stats['transfers_out'] = row['total']
    stats['transfer_out_count'] = row['cnt']

    cursor.execute(f"SELECT COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt FROM transactions {where} AND is_marital = 1", params)
    row = cursor.fetchone()
    stats['marital_total'] = row['total']
    stats['marital_count'] = row['cnt']

    cursor.execute(f"SELECT COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt FROM transactions {where} AND is_separate = 1", params)
    row = cursor.fetchone()
    stats['separate_total'] = row['total']
    stats['separate_count'] = row['cnt']

    cursor.execute(f"SELECT COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt FROM transactions {where} AND is_dissipation = 1", params)
    row = cursor.fetchone()
    stats['dissipation_total'] = row['total']
    stats['dissipation_count'] = row['cnt']

    cursor.execute(f"SELECT COUNT(*) as cnt FROM transactions {where} AND is_flagged = 1", params)
    stats['flagged_count'] = cursor.fetchone()['cnt']

    cursor.execute(f"SELECT COUNT(*) as cnt FROM transactions {where} AND is_hidden = 1", params)
    stats['hidden_count'] = cursor.fetchone()['cnt']

    # By owner
    cursor.execute(f"""
    SELECT owner,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as total_spent,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as total_received,
    COUNT(*) as cnt
    FROM transactions {where} AND owner IS NOT NULL AND owner != ''
    GROUP BY owner ORDER BY total_spent DESC
    """, params)
    stats['by_owner'] = [dict(r) for r in cursor.fetchall()]

    # By category
    cursor.execute(f"""
    SELECT category,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as spent,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as received,
    COUNT(*) as cnt
    FROM transactions {where}
    GROUP BY category ORDER BY spent DESC
    """, params)
    stats['by_category'] = [dict(r) for r in cursor.fetchall()]

    # Monthly trend
    cursor.execute(f"""
    SELECT substr(trans_date, 1, 7) as month,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as income,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as expenses,
    COALESCE(SUM(CASE WHEN is_transfer = 1 AND amount < 0 THEN ABS(amount) ELSE 0 END), 0) as transfers_out
    FROM transactions {where}
    GROUP BY month ORDER BY month
    """, params)
    stats['monthly_trend'] = [dict(r) for r in cursor.fetchall()]

    # Asset summary
    cursor.execute("SELECT COALESCE(SUM(estimated_value), 0) as total, COUNT(*) as cnt FROM assets")
    asset_row = cursor.fetchone()
    stats['total_assets'] = asset_row['total']
    stats['asset_count'] = asset_row['cnt']

    conn.close()
    return stats


# --- Category Rules ---

def add_category_rule(pattern, category, subcategory=None, is_marital=0, is_separate=0, is_dissipation=0, is_transfer=0, priority=50):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO category_rules (pattern, category, subcategory, is_marital, is_separate, is_dissipation, is_transfer, priority) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (pattern, category, subcategory, is_marital, is_separate, is_dissipation, is_transfer, priority)
    )
    conn.commit()
    conn.close()


def get_category_rules():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM category_rules ORDER BY priority DESC, pattern")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


# --- Proof Document Links ---

def link_proof(transaction_id, document_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO proof_links (transaction_id, document_id) VALUES (?, ?)",
        (transaction_id, document_id)
    )
    conn.commit()
    conn.close()


def unlink_proof(transaction_id, document_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM proof_links WHERE transaction_id = ? AND document_id = ?",
        (transaction_id, document_id)
    )
    conn.commit()
    conn.close()


def get_proofs_for_transaction(transaction_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT d.* FROM documents d
    JOIN proof_links pl ON pl.document_id = d.id
    WHERE pl.transaction_id = ?
    ORDER BY d.upload_date DESC
    """, (transaction_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_transactions_for_proof(document_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT t.id, t.trans_date, t.description, t.amount
    FROM transactions t
    JOIN proof_links pl ON pl.transaction_id = t.id
    WHERE pl.document_id = ?
    ORDER BY t.trans_date DESC
    """, (document_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


# --- Case Notes ---

def get_case_notes():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM case_notes ORDER BY updated_at DESC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def add_case_note(title, content, note_type='general', severity='info', linked_transaction_ids=None):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO case_notes (title, content, note_type, severity, linked_transaction_ids) VALUES (?, ?, ?, ?, ?)",
        (title, content, note_type, severity, json.dumps(linked_transaction_ids or []))
    )
    note_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return note_id


def update_case_note(note_id, **fields):
    conn = get_db()
    cursor = conn.cursor()
    set_clauses = []
    values = []
    for field, value in fields.items():
        if field in ('title', 'content', 'note_type', 'severity', 'linked_transaction_ids'):
            set_clauses.append(f"{field} = ?")
            values.append(value if field != 'linked_transaction_ids' else json.dumps(value or []))
    set_clauses.append("updated_at = CURRENT_TIMESTAMP")
    values.append(note_id)
    cursor.execute(f"UPDATE case_notes SET {', '.join(set_clauses)} WHERE id = ?", values)
    conn.commit()
    conn.close()


def delete_case_note(note_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM case_notes WHERE id = ?", (note_id,))
    conn.commit()
    conn.close()


# --- Saved Filters ---

def get_saved_filters():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM saved_filters ORDER BY name")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def add_saved_filter(name, filters):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO saved_filters (name, filters) VALUES (?, ?)", (name, json.dumps(filters)))
    fid = cursor.lastrowid
    conn.commit()
    conn.close()
    return fid


def delete_saved_filter(filter_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM saved_filters WHERE id = ?", (filter_id,))
    conn.commit()
    conn.close()


# --- Running Balance ---

def get_account_running_balance(account_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, trans_date, description, amount, category,
    SUM(amount) OVER (ORDER BY trans_date, id) as running_balance
    FROM transactions
    WHERE account_id = ?
    ORDER BY trans_date, id
    """, (account_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


# --- Alerts ---

def get_alerts():
    conn = get_db()
    cursor = conn.cursor()
    alerts = []

    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE category = 'Uncategorized'")
    r = dict(cursor.fetchone())
    if r['cnt'] > 0:
        alerts.append({'type': 'uncategorized', 'severity': 'warning', 'count': r['cnt'],
                      'title': f"{r['cnt']} uncategorized transactions", 'detail': f"${r['total']:,.2f} needs review",
                      'action': 'transactions', 'filters': {'category': 'Uncategorized'}})

    cursor.execute("SELECT COUNT(*) as cnt FROM transactions WHERE is_flagged = 1 AND (user_notes IS NULL OR user_notes = '')")
    r = cursor.fetchone()
    if r['cnt'] > 0:
        alerts.append({'type': 'flagged_unreviewed', 'severity': 'danger', 'count': r['cnt'],
                      'title': f"{r['cnt']} flagged transactions without notes",
                      'detail': 'Flagged items should be reviewed and documented',
                      'action': 'transactions', 'filters': {'is_flagged': '1'}})

    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE is_dissipation = 1")
    r = dict(cursor.fetchone())
    if r['cnt'] > 0:
        alerts.append({'type': 'dissipation', 'severity': 'danger', 'count': r['cnt'],
                      'title': f"{r['cnt']} potential dissipation transactions",
                      'detail': f"${r['total']:,.2f} flagged as potential marital waste",
                      'action': 'transactions', 'filters': {'is_dissipation': '1'}})

    cursor.execute("SELECT COUNT(*) as cnt FROM transactions WHERE is_hidden = 1")
    r = cursor.fetchone()
    if r['cnt'] > 0:
        alerts.append({'type': 'hidden', 'severity': 'danger', 'count': r['cnt'],
                      'title': f"{r['cnt']} potentially hidden transactions",
                      'detail': 'Transactions flagged as potentially concealed activity',
                      'action': 'transactions', 'filters': {'is_hidden': '1'}})

    cursor.execute("SELECT COUNT(*) as cnt FROM transactions WHERE is_marital = 0 AND is_separate = 0 AND amount < 0")
    r = cursor.fetchone()
    if r['cnt'] > 0:
        alerts.append({'type': 'unclassified', 'severity': 'warning', 'count': r['cnt'],
                      'title': f"{r['cnt']} not marked marital or separate",
                      'detail': 'Classify spending as marital or separate property',
                      'action': 'transactions', 'filters': {}})

    cursor.execute("SELECT COUNT(*) as cnt FROM transactions WHERE ABS(amount) > 5000 AND (user_notes IS NULL OR user_notes = '')")
    r = cursor.fetchone()
    if r['cnt'] > 0:
        alerts.append({'type': 'large_unnoted', 'severity': 'info', 'count': r['cnt'],
                      'title': f"{r['cnt']} large transactions without notes",
                      'detail': 'Transactions over $5,000 should be documented for discovery',
                      'action': 'transactions', 'filters': {'min_amount': '5000'}})

    conn.close()
    return alerts
