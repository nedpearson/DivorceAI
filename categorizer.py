"""
Auto-categorization engine for Divorce Ledger AI.
Applies rule-based matching to classify transactions in the
context of divorce proceedings - marital vs separate property,
dissipation detection, and hidden asset flagging.
"""
import re
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from database import get_db, get_category_rules


def categorize_transaction(description, amount, trans_type='', payment_method=''):
    """
    Apply categorization rules to a transaction.
    Returns dict with category, subcategory, is_marital, is_separate, is_dissipation, is_transfer, is_flagged, flag_reason.
    """
    rules = get_category_rules()
    desc_upper = description.upper()
    result = {
        'category': 'Uncategorized',
        'subcategory': None,
        'is_marital': 0,
        'is_separate': 0,
        'is_dissipation': 0,
        'is_hidden': 0,
        'is_transfer': 0,
        'is_flagged': 0,
        'flag_reason': None,
        'payment_method': payment_method,
    }

    best_match = None
    best_priority = -1

    for rule in rules:
        pattern = rule['pattern'].upper()
        if '%' in pattern or '_' in pattern:
            regex_pattern = pattern.replace('%', '.*').replace('_', '.')
            if re.search(regex_pattern, desc_upper):
                if rule['priority'] > best_priority:
                    best_priority = rule['priority']
                    best_match = rule
        elif pattern in desc_upper:
            if rule['priority'] > best_priority:
                best_priority = rule['priority']
                best_match = rule

    if best_match:
        result['category'] = best_match['category']
        result['subcategory'] = best_match['subcategory']
        result['is_marital'] = best_match['is_marital']
        result['is_separate'] = best_match['is_separate']
        result['is_dissipation'] = best_match['is_dissipation']
        result['is_transfer'] = best_match['is_transfer']

    # Detect transfers
    transfer_keywords = [
        'TRANSFER', 'WIRE', 'VENMO', 'ZELLE', 'CASHAPP',
        'ACH', 'MOBILE PMT'
    ]
    if any(kw in desc_upper for kw in transfer_keywords):
        result['is_transfer'] = 1

    acct_match = re.search(r'(?:TO|FROM)\s+(\d{4})', desc_upper)
    if acct_match:
        result['is_transfer'] = 1

    # Detect checks
    check_match = re.search(r'CHECK\s*#?\s*(\d+)', desc_upper)
    if check_match:
        result['payment_method'] = 'check'

    # Detect Venmo/Zelle
    if 'VENMO' in desc_upper:
        result['payment_method'] = 'venmo'
    elif 'ZELLE' in desc_upper:
        result['payment_method'] = 'zelle'

    # Detect POS purchases
    if 'POS PURCHASE' in desc_upper:
        result['payment_method'] = result['payment_method'] or 'debit'

    # Flag suspicious patterns for divorce context
    flags = []

    # Large round-number transfers (potential asset hiding)
    if result['is_transfer'] and abs(amount) >= 1000 and abs(amount) % 500 == 0:
        flags.append(f"Round-number transfer: ${abs(amount):,.2f}")

    # Large cash withdrawals (potential concealment)
    if abs(amount) > 5000 and ('CASH' in desc_upper or 'ATM' in desc_upper):
        flags.append(f"Large cash withdrawal: ${abs(amount):,.2f}")
        result['is_hidden'] = 1

    # Large transfers to unknown accounts
    if 'TRANSFER TO' in desc_upper and abs(amount) > 2000:
        flags.append(f"Large transfer out: ${abs(amount):,.2f}")

    # Gambling/casino activity (dissipation)
    if any(kw in desc_upper for kw in ['CASINO', 'GAMBLING', 'LOTTERY', 'POKER', 'SLOT']):
        result['is_dissipation'] = 1
        flags.append("Gambling activity detected")

    # Luxury/entertainment during proceedings (potential dissipation)
    if any(kw in desc_upper for kw in ['JEWELRY', 'LUXURY', 'SPA', 'RESORT']):
        if abs(amount) > 500:
            flags.append(f"Luxury spending: ${abs(amount):,.2f}")

    # Dating apps/services (dissipation indicator)
    if any(kw in desc_upper for kw in ['MATCH.COM', 'TINDER', 'BUMBLE', 'HINGE']):
        result['is_dissipation'] = 1
        flags.append("Dating service detected")

    if flags:
        result['is_flagged'] = 1
        result['flag_reason'] = '; '.join(flags)

    return result


def recategorize_all():
    """Re-run categorization on all auto-categorized (not manually edited) transactions."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id, description, amount, trans_type, payment_method FROM transactions WHERE manually_edited = 0")
    rows = cursor.fetchall()

    updated = 0
    for row in rows:
        result = categorize_transaction(
            row['description'], row['amount'],
            row['trans_type'], row['payment_method']
        )
        cursor.execute("""
        UPDATE transactions SET
        category = ?, subcategory = ?,
        is_marital = ?, is_separate = ?, is_dissipation = ?, is_hidden = ?,
        is_transfer = ?,
        is_flagged = ?, flag_reason = ?,
        payment_method = COALESCE(?, payment_method),
        auto_categorized = 1
        WHERE id = ?
        """, (
            result['category'], result['subcategory'],
            result['is_marital'], result['is_separate'], result['is_dissipation'], result['is_hidden'],
            result['is_transfer'],
            result['is_flagged'], result['flag_reason'],
            result['payment_method'],
            row['id']
        ))
        updated += 1

    conn.commit()
    conn.close()
    return updated


def detect_income_hiding_patterns():
    """
    Forensic analysis: Detect patterns that suggest income is being hidden
    or diverted before deposit.
    """
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT * FROM transactions
    WHERE (trans_type = 'deposit' OR amount > 0)
    ORDER BY trans_date
    """)
    deposits = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT * FROM transactions
    WHERE is_transfer = 1 AND amount < 0
    ORDER BY trans_date
    """)
    transfers = [dict(r) for r in cursor.fetchall()]

    patterns = []
    for dep in deposits:
        dep_date = dep['trans_date']
        related_transfers = []
        transfer_total = 0

        for xfer in transfers:
            if xfer['trans_date'] >= dep_date and xfer['trans_date'] <= _add_days(dep_date, 7):
                related_transfers.append(xfer)
                transfer_total += abs(xfer['amount'])

        if related_transfers and transfer_total > 0:
            pct_transferred = (transfer_total / dep['amount'] * 100) if dep['amount'] > 0 else 0
            patterns.append({
                'deposit': dep,
                'transfers': related_transfers,
                'deposit_amount': dep['amount'],
                'transfer_total': transfer_total,
                'pct_transferred': round(pct_transferred, 1),
                'days_span': len(set(t['trans_date'] for t in related_transfers)),
            })

    conn.close()
    return patterns


def _add_days(date_str, days):
    """Simple date addition for YYYY-MM-DD format strings."""
    try:
        dt = datetime.strptime(date_str[:10], '%Y-%m-%d')
        return (dt + timedelta(days=days)).strftime('%Y-%m-%d')
    except (ValueError, TypeError):
        return date_str


def _days_between(date1, date2):
    """Calculate days between two YYYY-MM-DD date strings."""
    try:
        d1 = datetime.strptime(date1[:10], '%Y-%m-%d')
        d2 = datetime.strptime(date2[:10], '%Y-%m-%d')
        return abs((d2 - d1).days)
    except (ValueError, TypeError):
        return 999


def get_spending_by_spouse():
    """Get detailed spending breakdown by spouse/owner."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT
    owner,
    category,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as spent,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as received,
    COUNT(*) as transaction_count
    FROM transactions
    WHERE owner IS NOT NULL AND owner != ''
    GROUP BY owner, category
    ORDER BY owner, spent DESC
    """)
    rows = [dict(r) for r in cursor.fetchall()]

    summary = {}
    for row in rows:
        name = row['owner']
        if name not in summary:
            summary[name] = {'categories': [], 'total_spent': 0, 'total_received': 0, 'total_transactions': 0}
        summary[name]['categories'].append(row)
        summary[name]['total_spent'] += row['spent']
        summary[name]['total_received'] += row['received']
        summary[name]['total_transactions'] += row['transaction_count']

    conn.close()
    return summary


def get_recipient_analysis():
    """Analyze money recipients - who gets the money, how much, how often."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT description, amount, trans_date, owner, category,
    is_marital, is_separate, is_dissipation, is_transfer, payment_method
    FROM transactions WHERE amount < 0
    ORDER BY trans_date
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    recipients = defaultdict(lambda: {
        'total': 0, 'count': 0, 'amounts': [], 'dates': [],
        'categories': set(), 'owners': set(), 'methods': set(),
        'first_date': '', 'last_date': '', 'suspicion_score': 0
    })

    for row in rows:
        name = _extract_recipient(row['description'])
        if not name:
            continue

        r = recipients[name]
        amt = abs(row['amount'])
        r['total'] += amt
        r['count'] += 1
        r['amounts'].append(amt)
        r['dates'].append(row['trans_date'])
        r['categories'].add(row['category'] or 'Uncategorized')
        if row['owner']:
            r['owners'].add(row['owner'])
        if row['payment_method']:
            r['methods'].add(row['payment_method'])
        if not r['first_date'] or row['trans_date'] < r['first_date']:
            r['first_date'] = row['trans_date']
        if not r['last_date'] or row['trans_date'] > r['last_date']:
            r['last_date'] = row['trans_date']

    result = []
    grand_total = sum(r['total'] for r in recipients.values())

    for name, r in recipients.items():
        score = 0
        flags = []

        # Round-number pattern
        round_count = sum(1 for a in r['amounts'] if a % 500 == 0 and a >= 500)
        if round_count > 0:
            round_pct = round_count / r['count']
            score += int(round_pct * 20)
            if round_pct > 0.5:
                flags.append(f"{round_count}/{r['count']} round-number payments")

        # Same exact amount repeatedly
        amt_counts = Counter(r['amounts'])
        most_common_amt, most_common_cnt = amt_counts.most_common(1)[0]
        if most_common_cnt >= 3:
            score += 15
            flags.append(f"Same amount ${most_common_amt:,.2f} x{most_common_cnt}")

        # Regular intervals
        if len(r['dates']) >= 3:
            intervals = []
            sorted_dates = sorted(r['dates'])
            for i in range(len(sorted_dates) - 1):
                intervals.append(_days_between(sorted_dates[i], sorted_dates[i+1]))
            if intervals:
                avg_interval = sum(intervals) / len(intervals)
                variance = sum((x - avg_interval) ** 2 for x in intervals) / len(intervals)
                if variance < 4 and avg_interval < 35:
                    score += 15
                    flags.append(f"Regular pattern: every ~{avg_interval:.0f} days")

        # High concentration
        concentration = (r['total'] / grand_total * 100) if grand_total > 0 else 0
        if concentration > 10:
            score += 10
            flags.append(f"Receives {concentration:.1f}% of all outflows")

        # New recipient with large payment
        if r['count'] <= 2 and r['total'] > 5000:
            score += 10
            flags.append(f"New recipient with ${r['total']:,.2f}")

        r['suspicion_score'] = min(score, 100)
        r['flags'] = flags
        r['concentration_pct'] = round(concentration, 1)
        r['avg_amount'] = r['total'] / r['count'] if r['count'] > 0 else 0
        r['categories'] = list(r['categories'])
        r['owners'] = list(r['owners'])
        r['methods'] = list(r['methods'])
        del r['amounts']
        del r['dates']

        result.append({'name': name, **r})

    result.sort(key=lambda x: x['total'], reverse=True)
    return result


def _extract_recipient(description):
    """Extract a meaningful recipient name from a transaction description."""
    desc = description.upper().strip()

    venmo_match = re.search(r'VENMO\s*\*?\s*(\w+(?:\s+\w+)?)', desc)
    if venmo_match:
        return 'VENMO - ' + venmo_match.group(1).strip()

    transfer_match = re.search(r'(?:TRANSFER|WIRE)\s+(?:TO|FROM)\s+(\w+)', desc)
    if transfer_match:
        return 'TRANSFER - ' + transfer_match.group(1).strip()

    pos_match = re.search(r'POS\s+PURCHASE\s+(?:NON-PIN|WITH PIN)\s+(.+?)(?:\s+\d{2}/\d{2}|\s*$)', desc)
    if pos_match:
        merchant = pos_match.group(1).strip()
        merchant = re.sub(r'\s+\d{5,}\s*', ' ', merchant)
        merchant = re.sub(r'\s+\*{3,5}\d{4}', '', merchant)
        merchant = re.sub(r'\s+[A-Z]{2}\s+\d+$', '', merchant)
        return merchant.strip()[:40]

    check_match = re.search(r'CHECK\s*#?\s*\d+\s*(.*)', desc)
    if check_match and check_match.group(1):
        return 'CHECK - ' + check_match.group(1).strip()[:30]

    clean = re.sub(r'POS\s+PURCHASE\s+(?:NON-PIN|WITH PIN)\s+', '', desc)
    clean = re.sub(r'\s+\d{5,}', '', clean)
    clean = re.sub(r'\s+[A-Z]{2}\s+\d+$', '', clean)
    words = clean.split()[:4]
    if words:
        return ' '.join(words)[:35]

    return None


def get_deposit_aging():
    """Analyze how quickly deposits are followed by withdrawals/transfers."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, trans_date, description, amount, owner
    FROM transactions WHERE amount > 0 ORDER BY trans_date
    """)
    deposits = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT id, trans_date, description, amount, owner, is_transfer
    FROM transactions WHERE amount < 0 ORDER BY trans_date
    """)
    withdrawals = [dict(r) for r in cursor.fetchall()]
    conn.close()

    results = []
    for dep in deposits:
        dep_date = dep['trans_date']
        dep_amt = dep['amount']

        fast_out = [w for w in withdrawals
            if w['trans_date'] >= dep_date
            and _days_between(dep_date, w['trans_date']) <= 3]
        fast_total = sum(abs(w['amount']) for w in fast_out)

        week_out = [w for w in withdrawals
            if w['trans_date'] >= dep_date
            and _days_between(dep_date, w['trans_date']) <= 7]
        week_total = sum(abs(w['amount']) for w in week_out)

        pct_3day = (fast_total / dep_amt * 100) if dep_amt > 0 else 0
        pct_7day = (week_total / dep_amt * 100) if dep_amt > 0 else 0

        risk = 'low'
        if pct_3day > 80:
            risk = 'high'
        elif pct_3day > 50 or pct_7day > 80:
            risk = 'medium'

        results.append({
            'deposit': dep,
            'amount': dep_amt,
            'out_3day': round(fast_total, 2),
            'out_7day': round(week_total, 2),
            'pct_3day': round(pct_3day, 1),
            'pct_7day': round(pct_7day, 1),
            'risk': risk,
            'fast_withdrawals': len(fast_out),
        })

    return results


def get_spouse_comparison():
    """Side-by-side comparison of all spouses/owners."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT
    owner,
    COUNT(*) as total_transactions,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as total_spent,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as total_received,
    COALESCE(SUM(CASE WHEN is_transfer = 1 AND amount < 0 THEN ABS(amount) ELSE 0 END), 0) as transfers_out,
    COALESCE(SUM(CASE WHEN is_flagged = 1 THEN 1 ELSE 0 END), 0) as flagged_count,
    COALESCE(SUM(CASE WHEN is_marital = 1 THEN ABS(amount) ELSE 0 END), 0) as marital_total,
    COALESCE(SUM(CASE WHEN is_separate = 1 THEN ABS(amount) ELSE 0 END), 0) as separate_total,
    COALESCE(SUM(CASE WHEN is_dissipation = 1 THEN ABS(amount) ELSE 0 END), 0) as dissipation_total,
    MIN(trans_date) as first_transaction,
    MAX(trans_date) as last_transaction,
    COALESCE(AVG(CASE WHEN amount < 0 THEN ABS(amount) ELSE NULL END), 0) as avg_purchase
    FROM transactions
    WHERE owner IS NOT NULL AND owner != ''
    GROUP BY owner
    ORDER BY total_spent DESC
    """)
    rows = [dict(r) for r in cursor.fetchall()]

    for row in rows:
        cursor.execute("""
        SELECT category, COALESCE(SUM(ABS(amount)), 0) as total, COUNT(*) as cnt
        FROM transactions
        WHERE owner = ? AND amount < 0
        GROUP BY category ORDER BY total DESC LIMIT 5
        """, (row['owner'],))
        row['top_categories'] = [dict(r) for r in cursor.fetchall()]

    conn.close()
    return rows


def get_executive_summary():
    """Generate an executive summary of key divorce financial findings."""
    conn = get_db()
    cursor = conn.cursor()

    summary = {'findings': [], 'risk_score': 0, 'total_analyzed': 0}

    cursor.execute("SELECT COUNT(*) as cnt, MIN(trans_date) as first_date, MAX(trans_date) as last_date FROM transactions")
    row = dict(cursor.fetchone())
    summary['total_analyzed'] = row['cnt']
    summary['date_range'] = f"{row['first_date'] or 'N/A'} to {row['last_date'] or 'N/A'}"

    if row['cnt'] == 0:
        conn.close()
        summary['findings'].append({'severity': 'info', 'title': 'No Data', 'detail': 'Upload financial statements to begin analysis.'})
        return summary

    cursor.execute("SELECT COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END),0) as total_in, COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END),0) as total_out FROM transactions")
    flow = dict(cursor.fetchone())
    summary['total_in'] = flow['total_in']
    summary['total_out'] = flow['total_out']
    summary['net_flow'] = flow['total_in'] - flow['total_out']

    if summary['net_flow'] < -1000:
        summary['findings'].append({
            'severity': 'warning', 'title': 'Net Cash Outflow',
            'detail': f"${abs(summary['net_flow']):,.2f} more went out than came in."
        })
        summary['risk_score'] += 10

    # Flagged transactions
    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE is_flagged = 1")
    flagged = dict(cursor.fetchone())
    if flagged['cnt'] > 0:
        summary['findings'].append({
            'severity': 'danger', 'title': f"{flagged['cnt']} Flagged Transactions",
            'detail': f"${flagged['total']:,.2f} in flagged activity detected."
        })
        summary['risk_score'] += min(30, flagged['cnt'] * 3)

    # Dissipation
    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE is_dissipation = 1")
    dissipation = dict(cursor.fetchone())
    if dissipation['cnt'] > 0:
        summary['findings'].append({
            'severity': 'danger', 'title': f"Dissipation: ${dissipation['total']:,.2f}",
            'detail': f"{dissipation['cnt']} transactions classified as marital waste/dissipation."
        })
        summary['risk_score'] += min(25, dissipation['cnt'] * 5)

    # Hidden transactions
    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE is_hidden = 1")
    hidden = dict(cursor.fetchone())
    if hidden['cnt'] > 0:
        summary['findings'].append({
            'severity': 'danger', 'title': f"{hidden['cnt']} Potentially Hidden Transactions",
            'detail': f"${hidden['total']:,.2f} in potentially concealed financial activity."
        })
        summary['risk_score'] += min(20, hidden['cnt'] * 5)

    # Transfer concentration
    cursor.execute("SELECT COALESCE(SUM(ABS(amount)),0) as total, COUNT(*) as cnt FROM transactions WHERE is_transfer = 1 AND amount < 0")
    transfers = dict(cursor.fetchone())
    if transfers['cnt'] > 0:
        xfer_pct = (transfers['total'] / flow['total_out'] * 100) if flow['total_out'] > 0 else 0
        if xfer_pct > 30:
            summary['findings'].append({
                'severity': 'danger', 'title': f"High Transfer Activity: {xfer_pct:.0f}%",
                'detail': f"${transfers['total']:,.2f} moved via transfers ({transfers['cnt']} transactions)."
            })
            summary['risk_score'] += 15

    # Rapid deposit drain
    cursor.execute("""
    SELECT COUNT(*) as cnt FROM (
    SELECT d.id, d.amount as dep_amt,
    COALESCE(SUM(CASE WHEN w.trans_date BETWEEN d.trans_date AND date(d.trans_date, '+3 days')
    THEN ABS(w.amount) ELSE 0 END), 0) as out_3day
    FROM transactions d
    LEFT JOIN transactions w ON w.amount < 0 AND w.trans_date >= d.trans_date
    WHERE d.amount > 0
    GROUP BY d.id
    HAVING out_3day > dep_amt * 0.8
    )
    """)
    rapid = cursor.fetchone()['cnt']
    if rapid > 0:
        summary['findings'].append({
            'severity': 'danger', 'title': f"{rapid} Rapid Deposit Drains",
            'detail': "Deposits with 80%+ withdrawn within 3 days."
        })
        summary['risk_score'] += min(20, rapid * 5)

    # Round-number structuring
    cursor.execute("SELECT COUNT(*) as cnt FROM transactions WHERE amount < 0 AND ABS(amount) >= 500 AND CAST(ABS(amount) AS INTEGER) % 500 = 0")
    round_nums = cursor.fetchone()['cnt']
    if round_nums >= 5:
        summary['findings'].append({
            'severity': 'warning', 'title': f"{round_nums} Round-Number Payments",
            'detail': "Multiple payments in exact $500 increments - potential structuring."
        })
        summary['risk_score'] += 10

    # Uncategorized
    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(ABS(amount)),0) as total FROM transactions WHERE category = 'Uncategorized'")
    uncat = dict(cursor.fetchone())
    if uncat['cnt'] > 10:
        summary['findings'].append({
            'severity': 'info', 'title': f"{uncat['cnt']} Uncategorized",
            'detail': f"${uncat['total']:,.2f} in transactions need categorization."
        })

    # Asset summary
    cursor.execute("SELECT COUNT(*) as cnt, COALESCE(SUM(estimated_value),0) as total FROM assets")
    assets = dict(cursor.fetchone())
    if assets['cnt'] > 0:
        summary['findings'].append({
            'severity': 'info', 'title': f"{assets['cnt']} Assets Tracked",
            'detail': f"Total estimated value: ${assets['total']:,.2f}"
        })

    summary['risk_score'] = min(100, summary['risk_score'])
    conn.close()
    return summary


def get_money_flow():
    """Track money flow between accounts."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT a.account_name, a.account_type, a.institution, a.owner, a.joint_or_separate,
    COALESCE(SUM(CASE WHEN t.amount > 0 THEN t.amount ELSE 0 END), 0) as inflow,
    COALESCE(SUM(CASE WHEN t.amount < 0 THEN ABS(t.amount) ELSE 0 END), 0) as outflow,
    COUNT(*) as trans_count
    FROM transactions t
    LEFT JOIN accounts a ON t.account_id = a.id
    GROUP BY t.account_id
    ORDER BY outflow DESC
    """)
    accounts = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT description, amount, trans_date, owner, account_id
    FROM transactions
    WHERE is_transfer = 1
    ORDER BY trans_date
    """)
    transfers = [dict(r) for r in cursor.fetchall()]

    flows = []
    desc_upper_map = {}
    for t in transfers:
        desc = t['description'].upper()
        acct_ref = None
        if 'VENMO' in desc:
            acct_ref = 'Venmo'
        elif 'ZELLE' in desc:
            acct_ref = 'Zelle'
        elif 'CASHAPP' in desc:
            acct_ref = 'CashApp'
        elif re.search(r'TO\s+\d{4}', desc):
            match = re.search(r'TO\s+(\d{4})', desc)
            acct_ref = f'Account #{match.group(1)}'
        elif re.search(r'FROM\s+\d{4}', desc):
            match = re.search(r'FROM\s+(\d{4})', desc)
            acct_ref = f'Account #{match.group(1)}'

        if acct_ref:
            key = acct_ref
            if key not in desc_upper_map:
                desc_upper_map[key] = {'destination': acct_ref, 'total': 0, 'count': 0, 'dates': []}
            desc_upper_map[key]['total'] += abs(t['amount'])
            desc_upper_map[key]['count'] += 1
            desc_upper_map[key]['dates'].append(t['trans_date'])

    for key, data in desc_upper_map.items():
        data['first_date'] = min(data['dates']) if data['dates'] else ''
        data['last_date'] = max(data['dates']) if data['dates'] else ''
        del data['dates']
        flows.append(data)

    flows.sort(key=lambda x: x['total'], reverse=True)

    cursor.execute("""
    SELECT payment_method,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as total,
    COUNT(*) as cnt
    FROM transactions
    WHERE payment_method IS NOT NULL AND payment_method != ''
    GROUP BY payment_method
    ORDER BY total DESC
    """)
    methods = [dict(r) for r in cursor.fetchall()]

    conn.close()
    return {'accounts': accounts, 'flows': flows, 'methods': methods}


def get_timeline_data():
    """Get transaction data organized for timeline visualization."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT trans_date,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as day_in,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as day_out,
    COUNT(*) as day_count,
    COALESCE(SUM(CASE WHEN is_flagged = 1 THEN 1 ELSE 0 END), 0) as day_flagged,
    COALESCE(SUM(CASE WHEN is_transfer = 1 AND amount < 0 THEN ABS(amount) ELSE 0 END), 0) as day_transfers,
    GROUP_CONCAT(
    CASE WHEN ABS(amount) > 1000 THEN
    SUBSTR(description, 1, 30) || ' $' || CAST(ROUND(ABS(amount),2) AS TEXT)
    ELSE NULL END,
    ' | '
    ) as notable
    FROM transactions
    GROUP BY trans_date
    ORDER BY trans_date
    """)
    days = [dict(r) for r in cursor.fetchall()]

    running = 0
    for d in days:
        running += d['day_in'] - d['day_out']
        d['running_balance'] = round(running, 2)

    conn.close()
    return days


def get_recurring_transactions():
    """Detect transactions that recur at regular intervals."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, trans_date, description, amount, owner, is_marital, is_separate, category
    FROM transactions
    WHERE amount < 0
    ORDER BY description, trans_date
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    groups = defaultdict(list)
    for r in rows:
        key = re.sub(r'\d{2}/\d{2}', '', r['description'].upper()[:25])
        key = re.sub(r'\s+', ' ', key).strip()
        if len(key) >= 4:
            groups[key].append(r)

    recurring = []
    for key, txns in groups.items():
        if len(txns) < 3:
            continue

        txns.sort(key=lambda x: x['trans_date'])

        dates = []
        for t in txns:
            try:
                dates.append(datetime.strptime(t['trans_date'], '%Y-%m-%d'))
            except (ValueError, TypeError):
                pass

        if len(dates) < 3:
            continue

        intervals = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
        avg_interval = sum(intervals) / len(intervals)
        std_dev = (sum((x - avg_interval)**2 for x in intervals) / len(intervals)) ** 0.5

        if std_dev > avg_interval * 0.5:
            continue

        if 5 <= avg_interval <= 9:
            frequency = 'Weekly'
        elif 12 <= avg_interval <= 16:
            frequency = 'Biweekly'
        elif 25 <= avg_interval <= 35:
            frequency = 'Monthly'
        elif 55 <= avg_interval <= 65:
            frequency = 'Bimonthly'
        elif 85 <= avg_interval <= 100:
            frequency = 'Quarterly'
        else:
            frequency = f'Every ~{int(avg_interval)} days'

        amounts = [abs(t['amount']) for t in txns]
        avg_amount = sum(amounts) / len(amounts)
        amount_consistent = max(amounts) - min(amounts) < avg_amount * 0.15

        flags = []
        if not any(t['is_marital'] or t['is_separate'] for t in txns):
            flags.append('Unclassified - not marked marital or separate')
        if any(t['category'] == 'Uncategorized' for t in txns):
            flags.append('Uncategorized transactions')
        if amount_consistent and avg_amount > 200:
            flags.append(f'Consistent amount ~${avg_amount:,.2f}')
        owners = list(set(t['owner'] for t in txns if t['owner']))
        if len(owners) > 1:
            flags.append(f'Multiple owners: {", ".join(owners)}')

        recurring.append({
            'description': txns[0]['description'],
            'normalized': key,
            'frequency': frequency,
            'avg_interval_days': round(avg_interval, 1),
            'std_dev_days': round(std_dev, 1),
            'count': len(txns),
            'avg_amount': round(avg_amount, 2),
            'total_amount': round(sum(amounts), 2),
            'amount_consistent': amount_consistent,
            'first_date': txns[0]['trans_date'],
            'last_date': txns[-1]['trans_date'],
            'owners': owners,
            'category': txns[0]['category'],
            'flags': flags,
            'transaction_ids': [t['id'] for t in txns],
        })

    recurring.sort(key=lambda x: x['total_amount'], reverse=True)
    return recurring


def get_audit_trail(limit=200):
    """Get recent audit log entries."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT a.*, t.description as trans_description, t.amount as trans_amount
    FROM audit_log a
    LEFT JOIN transactions t ON a.transaction_id = t.id
    ORDER BY a.timestamp DESC
    LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows
