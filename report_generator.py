"""
PDF Forensic Report Generator for Divorce Ledger AI.
Generates a formatted PDF report with executive summary, findings,
key transactions, asset inventory, and analysis data for divorce proceedings.
"""
import os
from datetime import datetime
from fpdf import FPDF
from database import get_db
from categorizer import get_executive_summary, get_money_flow, get_recurring_transactions


class DivorceReport(FPDF):
    """Custom PDF class for divorce financial reports."""

    def __init__(self):
        super().__init__()
        self.set_auto_page_break(auto=True, margin=20)

    def header(self):
        self.set_font('Helvetica', 'B', 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 6, 'DIVORCE LEDGER AI - Confidential Report', align='L')
        self.cell(0, 6, f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}', align='R', new_x='LMARGIN', new_y='NEXT')
        self.set_draw_color(200, 200, 200)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)

    def footer(self):
        self.set_y(-15)
        self.set_font('Helvetica', 'I', 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', align='C')

    def section_title(self, title, icon=''):
        self.set_font('Helvetica', 'B', 14)
        self.set_text_color(30, 30, 30)
        self.ln(4)
        self.cell(0, 10, f'{icon} {title}', new_x='LMARGIN', new_y='NEXT')
        self.set_draw_color(59, 130, 246)
        self.set_line_width(0.8)
        self.line(10, self.get_y(), 80, self.get_y())
        self.set_line_width(0.2)
        self.ln(4)

    def sub_title(self, title):
        self.set_font('Helvetica', 'B', 11)
        self.set_text_color(60, 60, 60)
        self.cell(0, 8, title, new_x='LMARGIN', new_y='NEXT')
        self.ln(1)

    def body_text(self, text):
        self.set_font('Helvetica', '', 10)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 5, text)
        self.ln(2)

    def stat_box(self, label, value, x, y, w=42, severity='info'):
        colors = {
            'danger': (248, 81, 73),
            'warning': (210, 153, 34),
            'success': (63, 185, 80),
            'info': (88, 166, 255),
        }
        r, g, b = colors.get(severity, colors['info'])
        self.set_fill_color(r, g, b)
        self.set_xy(x, y)
        self.set_font('Helvetica', 'B', 14)
        self.set_text_color(255, 255, 255)
        self.cell(w, 12, str(value), align='C', fill=True)
        self.set_xy(x, y + 12)
        self.set_font('Helvetica', '', 7)
        self.set_text_color(r, g, b)
        self.cell(w, 5, label, align='C')

    def data_table(self, headers, rows, col_widths=None, max_rows=50):
        if not col_widths:
            total = 190
            col_widths = [total / len(headers)] * len(headers)

        self.set_font('Helvetica', 'B', 8)
        self.set_fill_color(40, 40, 50)
        self.set_text_color(255, 255, 255)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 7, str(h), border=1, fill=True, align='C')
        self.ln()

        self.set_font('Helvetica', '', 8)
        self.set_text_color(40, 40, 40)
        for row_idx, row in enumerate(rows[:max_rows]):
            if self.get_y() > 265:
                self.add_page()
                self.set_font('Helvetica', 'B', 8)
                self.set_fill_color(40, 40, 50)
                self.set_text_color(255, 255, 255)
                for i, h in enumerate(headers):
                    self.cell(col_widths[i], 7, str(h), border=1, fill=True, align='C')
                self.ln()
                self.set_font('Helvetica', '', 8)
                self.set_text_color(40, 40, 40)

            if row_idx % 2 == 0:
                self.set_fill_color(245, 245, 250)
            else:
                self.set_fill_color(255, 255, 255)

            for i, val in enumerate(row):
                text = str(val)[:40]
                align = 'R' if i > 0 and isinstance(val, (int, float)) else 'L'
                self.cell(col_widths[i], 6, text, border=1, fill=True, align=align)
            self.ln()

        if len(rows) > max_rows:
            self.set_font('Helvetica', 'I', 8)
            self.set_text_color(150, 150, 150)
            self.cell(0, 6, f'... and {len(rows) - max_rows} more rows', new_x='LMARGIN', new_y='NEXT')


def generate_divorce_report():
    """Generate the full divorce financial PDF report and return the file path."""
    pdf = DivorceReport()
    pdf.alias_nb_pages()

    conn = get_db()
    cursor = conn.cursor()

    # ===== PAGE 1: COVER PAGE =====
    pdf.add_page()
    pdf.ln(30)
    pdf.set_font('Helvetica', 'B', 28)
    pdf.set_text_color(30, 30, 30)
    pdf.cell(0, 15, 'DIVORCE FINANCIAL', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 15, 'ANALYSIS REPORT', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(5)
    pdf.set_draw_color(59, 130, 246)
    pdf.set_line_width(1.5)
    pdf.line(60, pdf.get_y(), 150, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(10)

    pdf.set_font('Helvetica', '', 12)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 8, 'Divorce Ledger AI - Financial Analysis', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(5)

    cursor.execute("SELECT MIN(trans_date) as first_date, MAX(trans_date) as last_date, COUNT(*) as cnt FROM transactions")
    date_info = dict(cursor.fetchone())
    pdf.set_font('Helvetica', '', 11)
    pdf.cell(0, 8, f'Period: {date_info["first_date"] or "N/A"} to {date_info["last_date"] or "N/A"}', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 8, f'{date_info["cnt"]} Transactions Analyzed', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.ln(10)

    pdf.set_font('Helvetica', '', 10)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(0, 8, f'Report Generated: {datetime.now().strftime("%B %d, %Y at %I:%M %p")}', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 8, 'CONFIDENTIAL - FOR AUTHORIZED USE ONLY', align='C', new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 8, 'ATTORNEY-CLIENT PRIVILEGED', align='C', new_x='LMARGIN', new_y='NEXT')

    # ===== PAGE 2: EXECUTIVE SUMMARY =====
    pdf.add_page()
    pdf.section_title('EXECUTIVE SUMMARY')

    summary = get_executive_summary()

    risk = summary.get('risk_score', 0)
    risk_label = 'HIGH RISK' if risk >= 60 else 'MEDIUM RISK' if risk >= 30 else 'LOW RISK'
    pdf.sub_title(f'Overall Risk Assessment: {risk_label} ({risk}/100)')
    pdf.body_text(f'Analysis covers {summary.get("total_analyzed", 0)} transactions from {summary.get("date_range", "N/A")}.')

    cursor.execute("""
    SELECT
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as income,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as expenses,
    COALESCE(SUM(CASE WHEN is_transfer = 1 AND amount < 0 THEN ABS(amount) ELSE 0 END), 0) as transfers,
    COALESCE(SUM(CASE WHEN is_dissipation = 1 THEN ABS(amount) ELSE 0 END), 0) as dissipation,
    COUNT(CASE WHEN is_flagged = 1 THEN 1 END) as flagged_count,
    COUNT(CASE WHEN is_hidden = 1 THEN 1 END) as hidden_count
    FROM transactions
    """)
    stats = dict(cursor.fetchone())

    y = pdf.get_y() + 2
    pdf.stat_box('Total Income', f'${stats["income"]:,.0f}', 10, y, 30, 'success')
    pdf.stat_box('Total Expenses', f'${stats["expenses"]:,.0f}', 42, y, 30, 'danger')
    pdf.stat_box('Transfers Out', f'${stats["transfers"]:,.0f}', 74, y, 30, 'warning')
    pdf.stat_box('Dissipation', f'${stats["dissipation"]:,.0f}', 106, y, 30, 'danger')
    pdf.stat_box('Flagged', str(stats['flagged_count']), 138, y, 30, 'danger' if stats['flagged_count'] > 0 else 'info')
    pdf.stat_box('Hidden', str(stats['hidden_count']), 170, y, 30, 'danger' if stats['hidden_count'] > 0 else 'info')
    pdf.set_y(y + 22)
    pdf.ln(5)

    pdf.sub_title('Key Findings')
    for f in summary.get('findings', []):
        sev = f.get('severity', 'info')
        marker = '[!]' if sev == 'danger' else '[*]' if sev == 'warning' else '[i]'
        pdf.set_font('Helvetica', 'B', 10)
        pdf.set_text_color(
            248 if sev == 'danger' else 210 if sev == 'warning' else 88,
            81 if sev == 'danger' else 153 if sev == 'warning' else 166,
            73 if sev == 'danger' else 34 if sev == 'warning' else 255
        )
        pdf.cell(8, 6, marker)
        pdf.set_font('Helvetica', 'B', 10)
        pdf.set_text_color(40, 40, 40)
        pdf.cell(0, 6, f['title'], new_x='LMARGIN', new_y='NEXT')
        pdf.set_font('Helvetica', '', 9)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(15)
        pdf.cell(0, 5, f['detail'], new_x='LMARGIN', new_y='NEXT')
        pdf.ln(2)

    # ===== PAGE 3: FLAGGED TRANSACTIONS =====
    cursor.execute("""
    SELECT trans_date, description, amount, owner, category, flag_reason
    FROM transactions WHERE is_flagged = 1
    ORDER BY ABS(amount) DESC
    """)
    flagged = [dict(r) for r in cursor.fetchall()]

    if flagged:
        pdf.add_page()
        pdf.section_title('FLAGGED TRANSACTIONS')
        pdf.body_text(f'{len(flagged)} transactions have been flagged for review including suspicious activity, potential dissipation, and concealed transactions.')

        rows = []
        for f in flagged:
            rows.append([
                f['trans_date'] or '',
                (f['description'] or '')[:35],
                f'${abs(f["amount"]):,.2f}',
                f['owner'] or '',
                (f['flag_reason'] or '')[:30],
            ])
        pdf.data_table(
            ['Date', 'Description', 'Amount', 'Owner', 'Reason'],
            rows,
            [22, 60, 25, 35, 48]
        )

    # ===== PAGE 4: DISSIPATION =====
    cursor.execute("""
    SELECT trans_date, description, amount, owner, category
    FROM transactions WHERE is_dissipation = 1
    ORDER BY ABS(amount) DESC
    """)
    dissipation = [dict(r) for r in cursor.fetchall()]

    if dissipation:
        pdf.add_page()
        pdf.section_title('MARITAL WASTE / DISSIPATION')
        total_dissipation = sum(abs(d['amount']) for d in dissipation)
        pdf.body_text(f'{len(dissipation)} transactions totaling ${total_dissipation:,.2f} were classified as potential marital waste or dissipation of assets.')

        rows = []
        for d in dissipation:
            rows.append([
                d['trans_date'] or '',
                (d['description'] or '')[:40],
                f'${abs(d["amount"]):,.2f}',
                d['owner'] or '',
                d['category'] or '',
            ])
        pdf.data_table(
            ['Date', 'Description', 'Amount', 'Owner', 'Category'],
            rows,
            [22, 65, 25, 35, 43]
        )

    # ===== PAGE 5: ASSET INVENTORY =====
    cursor.execute("SELECT * FROM assets ORDER BY estimated_value DESC")
    assets = [dict(r) for r in cursor.fetchall()]

    if assets:
        pdf.add_page()
        pdf.section_title('ASSET INVENTORY')
        total_value = sum(a['estimated_value'] for a in assets)
        pdf.body_text(f'{len(assets)} assets tracked with total estimated value of ${total_value:,.2f}.')

        rows = []
        for a in assets:
            rows.append([
                a['asset_name'][:30],
                a['asset_type'],
                f'${a["estimated_value"]:,.2f}',
                a['owner'] or 'Unknown',
                a['marital_or_separate'],
            ])
        pdf.data_table(
            ['Asset', 'Type', 'Est. Value', 'Owner', 'Classification'],
            rows,
            [50, 30, 30, 35, 35]
        )

    # ===== PAGE 6: SPOUSE COMPARISON =====
    cursor.execute("""
    SELECT owner,
    COUNT(*) as cnt,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as spent,
    COALESCE(SUM(CASE WHEN is_marital = 1 THEN ABS(amount) ELSE 0 END), 0) as marital,
    COALESCE(SUM(CASE WHEN is_dissipation = 1 THEN ABS(amount) ELSE 0 END), 0) as dissipation,
    COALESCE(SUM(CASE WHEN is_transfer = 1 AND amount < 0 THEN ABS(amount) ELSE 0 END), 0) as transfers,
    COUNT(CASE WHEN is_flagged = 1 THEN 1 END) as flagged
    FROM transactions
    WHERE owner IS NOT NULL AND owner != ''
    GROUP BY owner
    ORDER BY spent DESC
    """)
    owners = [dict(r) for r in cursor.fetchall()]

    if owners:
        pdf.add_page()
        pdf.section_title('SPOUSE COMPARISON')
        pdf.body_text('Side-by-side comparison of spending by spouse, including marital expenses, dissipation, and flagged transactions.')

        rows = []
        for o in owners:
            rows.append([
                o['owner'],
                str(o['cnt']),
                f'${o["spent"]:,.2f}',
                f'${o["marital"]:,.2f}',
                f'${o["dissipation"]:,.2f}',
                str(o['flagged']),
            ])
        pdf.data_table(
            ['Spouse', 'Transactions', 'Total Spent', 'Marital', 'Dissipation', 'Flagged'],
            rows,
            [35, 25, 30, 30, 30, 20]
        )

    # ===== PAGE 7: MONEY FLOW =====
    flow = get_money_flow()
    if flow['accounts'] or flow['flows']:
        pdf.add_page()
        pdf.section_title('MONEY FLOW ANALYSIS')

        if flow['accounts']:
            pdf.sub_title('Account Flow Summary')
            rows = []
            for a in flow['accounts']:
                net = a['inflow'] - a['outflow']
                rows.append([
                    a['account_name'] or 'Unknown',
                    a['owner'] or '',
                    f'${a["inflow"]:,.2f}',
                    f'${a["outflow"]:,.2f}',
                    f'${abs(net):,.2f}',
                ])
            pdf.data_table(
                ['Account', 'Owner', 'Inflow', 'Outflow', 'Net'],
                rows,
                [45, 30, 35, 35, 35]
            )
            pdf.ln(5)

        if flow['flows']:
            pdf.sub_title('Transfer Destinations')
            rows = []
            for f in flow['flows']:
                rows.append([
                    f['destination'],
                    f'${f["total"]:,.2f}',
                    str(f['count']),
                    f.get('first_date', ''),
                    f.get('last_date', ''),
                ])
            pdf.data_table(
                ['Destination', 'Total', 'Count', 'First', 'Last'],
                rows,
                [50, 35, 20, 40, 40]
            )

    # ===== PAGE 8: RECURRING TRANSACTIONS =====
    recurring = get_recurring_transactions()
    if recurring:
        pdf.add_page()
        pdf.section_title('RECURRING TRANSACTIONS')
        pdf.body_text(f'{len(recurring)} recurring payment patterns detected. Review for ongoing obligations, hidden subscriptions, or unauthorized payments.')

        rows = []
        for r in recurring:
            rows.append([
                (r['description'] or '')[:35],
                r['frequency'],
                str(r['count']),
                f'${r["avg_amount"]:,.2f}',
                f'${r["total_amount"]:,.2f}',
                r['first_date'],
            ])
        pdf.data_table(
            ['Description', 'Frequency', 'Count', 'Avg Amt', 'Total', 'Since'],
            rows,
            [55, 25, 15, 25, 30, 25]
        )

    # ===== PAGE 9: LARGEST TRANSACTIONS =====
    cursor.execute("""
    SELECT trans_date, description, amount, owner, category, is_flagged
    FROM transactions
    ORDER BY ABS(amount) DESC
    LIMIT 50
    """)
    top_trans = [dict(r) for r in cursor.fetchall()]

    if top_trans:
        pdf.add_page()
        pdf.section_title('LARGEST TRANSACTIONS')
        pdf.body_text('Top 50 transactions by absolute dollar amount.')

        rows = []
        for t in top_trans:
            flag = '*' if t['is_flagged'] else ''
            rows.append([
                t['trans_date'] or '',
                (t['description'] or '')[:35],
                f'${t["amount"]:,.2f}',
                t['owner'] or '',
                t['category'] or '',
                flag,
            ])
        pdf.data_table(
            ['Date', 'Description', 'Amount', 'Owner', 'Category', 'F'],
            rows,
            [22, 55, 28, 35, 35, 10]
        )

    # ===== PAGE 10: CATEGORY BREAKDOWN =====
    cursor.execute("""
    SELECT category,
    COUNT(*) as cnt,
    COALESCE(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 0) as spent,
    COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) as received
    FROM transactions
    GROUP BY category
    ORDER BY spent DESC
    """)
    categories = [dict(r) for r in cursor.fetchall()]

    if categories:
        pdf.add_page()
        pdf.section_title('SPENDING BY CATEGORY')
        rows = []
        for c in categories:
            rows.append([
                c['category'],
                str(c['cnt']),
                f'${c["spent"]:,.2f}',
                f'${c["received"]:,.2f}',
            ])
        pdf.data_table(
            ['Category', 'Count', 'Spent', 'Received'],
            rows,
            [60, 25, 50, 50]
        )

    # ===== CASE NOTES =====
    cursor.execute("SELECT * FROM case_notes ORDER BY created_at DESC")
    notes = [dict(r) for r in cursor.fetchall()]

    if notes:
        pdf.add_page()
        pdf.section_title('INVESTIGATION NOTES')
        for n in notes:
            sev = n.get('severity', 'info')
            marker = '[!]' if sev == 'danger' else '[*]' if sev == 'warning' else '[i]'
            pdf.set_font('Helvetica', 'B', 10)
            pdf.set_text_color(40, 40, 40)
            pdf.cell(0, 6, f'{marker} {n["title"]} ({n.get("note_type", "general")})', new_x='LMARGIN', new_y='NEXT')
            pdf.set_font('Helvetica', '', 9)
            pdf.set_text_color(60, 60, 60)
            pdf.multi_cell(0, 5, n['content'])
            pdf.set_font('Helvetica', 'I', 7)
            pdf.set_text_color(150, 150, 150)
            pdf.cell(0, 4, f'Created: {n.get("created_at", "")}', new_x='LMARGIN', new_y='NEXT')
            pdf.ln(4)

    conn.close()

    reports_dir = os.path.join(os.path.dirname(__file__), 'reports')
    os.makedirs(reports_dir, exist_ok=True)
    filename = f'divorce_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
    filepath = os.path.join(reports_dir, filename)
    pdf.output(filepath)

    return filepath, filename
