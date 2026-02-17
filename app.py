"""
Divorce Ledger AI - Your Divorce Financial Analyst
Flask web application for tracking assets, income, expenses,
spousal spending, and hidden funds during divorce proceedings.
"""
import os
import sys
import json
import threading
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename

from database import (
    init_db, get_db, clear_all_data,
    add_account, get_or_create_account, get_accounts,
    add_document, get_documents,
    find_duplicate_transactions, add_transaction, update_transaction, delete_transaction, get_transactions,
    add_asset, get_assets, update_asset, delete_asset,
    get_categories, get_summary_stats,
    add_category_rule, get_category_rules,
    link_proof, unlink_proof, get_proofs_for_transaction, get_transactions_for_proof,
    get_case_notes, add_case_note, update_case_note, delete_case_note,
    get_saved_filters, add_saved_filter, delete_saved_filter,
    get_account_running_balance, get_alerts,
)
from categorizer import (
    categorize_transaction, recategorize_all,
    detect_income_hiding_patterns, get_spending_by_spouse,
    get_recipient_analysis, get_deposit_aging, get_spouse_comparison,
    get_executive_summary, get_money_flow, get_timeline_data,
    get_recurring_transactions, get_audit_trail,
)
from parsers import parse_document
from report_generator import generate_divorce_report

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max upload

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {'pdf', 'xlsx', 'xls', 'csv', 'docx', 'doc'}

# In-memory preview storage (thread-safe)
preview_lock = threading.Lock()
upload_previews = {}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# Initialize database
init_db()


# ==================== PAGE ROUTES ====================

@app.route('/')
def dashboard():
    return render_template('dashboard.html')


@app.route('/transactions')
def transactions_page():
    return render_template('transactions.html')


@app.route('/upload')
def upload_page():
    return render_template('upload.html')


@app.route('/analysis')
def analysis_page():
    return render_template('analysis.html')


@app.route('/assets')
def assets_page():
    return render_template('assets.html')


@app.route('/categories')
def categories_page():
    return render_template('categories.html')


@app.route('/documents')
def documents_page():
    return render_template('documents.html')


# ==================== API: STATS ====================

@app.route('/api/stats')
def api_stats():
    filters = {}
    if request.args.get('date_from'):
        filters['date_from'] = request.args['date_from']
    if request.args.get('date_to'):
        filters['date_to'] = request.args['date_to']
    if request.args.get('owner'):
        filters['owner'] = request.args['owner']
    if request.args.get('view_mode'):
        filters['view_mode'] = request.args['view_mode']
    stats = get_summary_stats(filters if filters else None)
    return jsonify(stats)


# ==================== API: TRANSACTIONS ====================

@app.route('/api/transactions')
def api_transactions():
    filters = {}
    for key in ['category', 'owner', 'trans_type', 'date_from', 'date_to',
                'search', 'account_id', 'min_amount', 'max_amount', 'view_mode']:
        if request.args.get(key):
            filters[key] = request.args[key]
    for flag in ['is_flagged', 'is_marital', 'is_separate', 'is_dissipation', 'is_hidden', 'is_transfer']:
        if request.args.get(flag):
            filters[flag] = True

    transactions = get_transactions(filters if filters else None)

    # Pagination
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 100))
    total = len(transactions)
    start = (page - 1) * per_page
    end = start + per_page

    return jsonify({
        'transactions': transactions[start:end],
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': (total + per_page - 1) // per_page
    })


@app.route('/api/transactions/<int:trans_id>', methods=['PUT'])
def api_update_transaction(trans_id):
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    update_transaction(trans_id, **data)
    return jsonify({'success': True})


@app.route('/api/transactions/<int:trans_id>', methods=['DELETE'])
def api_delete_transaction(trans_id):
    delete_transaction(trans_id)
    return jsonify({'success': True})


@app.route('/api/transactions/bulk-update', methods=['POST'])
def api_bulk_update():
    data = request.get_json()
    ids = data.get('ids', [])
    fields = data.get('fields', {})
    for tid in ids:
        update_transaction(tid, **fields)
    return jsonify({'success': True, 'updated': len(ids)})


# ==================== API: UPLOAD ====================

@app.route('/api/upload', methods=['POST'])
def api_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not allowed_file(file.filename):
        return jsonify({'error': f'File type not supported. Allowed: {", ".join(ALLOWED_EXTENSIONS)}'}), 400

    filename = secure_filename(file.filename)
    # Handle duplicate filenames
    base, ext = os.path.splitext(filename)
    counter = 1
    while os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], filename)):
        filename = f"{base}_{counter}{ext}"
        counter += 1

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    doc_type = request.form.get('doc_type')
    owner = request.form.get('owner', '')
    mode = request.form.get('mode', 'preview')  # preview or commit

    try:
        transactions, account_info = parse_document(filepath, doc_type)
    except Exception as e:
        return jsonify({'error': f'Failed to parse document: {str(e)}'}), 400

    if not transactions:
        return jsonify({'error': 'No transactions found in document', 'account_info': account_info}), 400

    # Auto-categorize
    for t in transactions:
        cat_result = categorize_transaction(t['description'], t['amount'], t.get('trans_type', ''), t.get('payment_method', ''))
        t.update(cat_result)
        if owner:
            t['owner'] = owner

    # Check duplicates
    duplicates = find_duplicate_transactions(transactions)
    dup_indices = set(d['index'] for d in duplicates)

    if mode == 'preview':
        preview_id = f"preview_{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
        with preview_lock:
            upload_previews[preview_id] = {
                'transactions': transactions,
                'account_info': account_info,
                'filename': filename,
                'filepath': filepath,
                'owner': owner,
                'doc_type': doc_type,
            }
        return jsonify({
            'preview_id': preview_id,
            'transactions': transactions,
            'account_info': account_info,
            'total': len(transactions),
            'duplicates': duplicates,
            'duplicate_count': len(duplicates),
        })
    else:
        return _commit_upload(transactions, account_info, filename, filepath, owner, dup_indices)


@app.route('/api/upload/commit', methods=['POST'])
def api_commit_upload():
    data = request.get_json()
    preview_id = data.get('preview_id')
    skip_duplicates = data.get('skip_duplicates', True)

    with preview_lock:
        preview = upload_previews.pop(preview_id, None)

    if not preview:
        return jsonify({'error': 'Preview not found or expired'}), 404

    dup_indices = set()
    if skip_duplicates:
        duplicates = find_duplicate_transactions(preview['transactions'])
        dup_indices = set(d['index'] for d in duplicates)

    return _commit_upload(
        preview['transactions'], preview['account_info'],
        preview['filename'], preview['filepath'],
        preview['owner'], dup_indices
    )


def _commit_upload(transactions, account_info, filename, filepath, owner, dup_indices):
    # Create/get account
    account_id = get_or_create_account(
        account_info.get('account_name', account_info.get('institution', 'Unknown')),
        account_info.get('account_number', ''),
        account_info.get('account_type', 'unknown'),
        account_info.get('institution', 'Unknown'),
        owner=owner
    )

    # Create document record
    ext = os.path.splitext(filename)[1].lower().lstrip('.')
    doc_id = add_document(filename, filepath, ext, account_info.get('account_type', 'unknown'), account_id)

    # Insert transactions
    imported = 0
    skipped = 0
    for i, t in enumerate(transactions):
        if i in dup_indices:
            skipped += 1
            continue

        add_transaction(
            doc_id, account_id,
            t.get('trans_date'), t.get('post_date'),
            t['description'], t['amount'], t.get('trans_type', 'unknown'),
            category=t.get('category', 'Uncategorized'),
            subcategory=t.get('subcategory'),
            owner=t.get('owner', owner),
            payment_method=t.get('payment_method'),
            is_transfer=t.get('is_transfer', 0),
            is_marital=t.get('is_marital', 0),
            is_separate=t.get('is_separate', 0),
            is_dissipation=t.get('is_dissipation', 0),
            is_hidden=t.get('is_hidden', 0),
            is_flagged=t.get('is_flagged', 0),
            flag_reason=t.get('flag_reason'),
        )
        imported += 1

    return jsonify({
        'success': True,
        'imported': imported,
        'skipped': skipped,
        'document_id': doc_id,
        'account_id': account_id,
    })


# ==================== API: ASSETS ====================

@app.route('/api/assets', methods=['GET'])
def api_get_assets():
    filters = {}
    if request.args.get('asset_type'):
        filters['asset_type'] = request.args['asset_type']
    if request.args.get('owner'):
        filters['owner'] = request.args['owner']
    if request.args.get('marital_or_separate'):
        filters['marital_or_separate'] = request.args['marital_or_separate']
    assets = get_assets(filters if filters else None)
    return jsonify(assets)


@app.route('/api/assets', methods=['POST'])
def api_add_asset():
    data = request.get_json()
    if not data or not data.get('asset_name') or not data.get('asset_type'):
        return jsonify({'error': 'asset_name and asset_type are required'}), 400
    asset_id = add_asset(
        data['asset_name'], data['asset_type'],
        data.get('estimated_value', 0), data.get('owner'),
        data.get('marital_or_separate', 'marital'),
        data.get('acquisition_date'), data.get('description'),
        data.get('notes')
    )
    return jsonify({'success': True, 'id': asset_id})


@app.route('/api/assets/<int:asset_id>', methods=['PUT'])
def api_update_asset(asset_id):
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    update_asset(asset_id, **data)
    return jsonify({'success': True})


@app.route('/api/assets/<int:asset_id>', methods=['DELETE'])
def api_delete_asset(asset_id):
    delete_asset(asset_id)
    return jsonify({'success': True})


# ==================== API: ACCOUNTS ====================

@app.route('/api/accounts')
def api_accounts():
    return jsonify(get_accounts())


# ==================== API: CATEGORIES ====================

@app.route('/api/categories')
def api_categories():
    return jsonify(get_categories())


@app.route('/api/categories/rules', methods=['GET'])
def api_get_rules():
    return jsonify(get_category_rules())


@app.route('/api/categories/rules', methods=['POST'])
def api_add_rule():
    data = request.get_json()
    add_category_rule(
        data['pattern'], data['category'],
        data.get('subcategory'), data.get('is_marital', 0),
        data.get('is_separate', 0), data.get('is_dissipation', 0),
        data.get('is_transfer', 0), data.get('priority', 50)
    )
    return jsonify({'success': True})


@app.route('/api/categories/recategorize', methods=['POST'])
def api_recategorize():
    updated = recategorize_all()
    return jsonify({'success': True, 'updated': updated})


# ==================== API: ANALYSIS ====================

@app.route('/api/analysis/summary')
def api_executive_summary():
    return jsonify(get_executive_summary())


@app.route('/api/analysis/income-hiding')
def api_income_hiding():
    return jsonify(detect_income_hiding_patterns())


@app.route('/api/analysis/spouse-spending')
def api_spouse_spending():
    return jsonify(get_spending_by_spouse())


@app.route('/api/analysis/recipients')
def api_recipients():
    return jsonify(get_recipient_analysis())


@app.route('/api/analysis/deposit-aging')
def api_deposit_aging():
    return jsonify(get_deposit_aging())


@app.route('/api/analysis/spouse-comparison')
def api_spouse_comparison():
    return jsonify(get_spouse_comparison())


@app.route('/api/analysis/money-flow')
def api_money_flow():
    return jsonify(get_money_flow())


@app.route('/api/analysis/timeline')
def api_timeline():
    return jsonify(get_timeline_data())


@app.route('/api/analysis/recurring')
def api_recurring():
    return jsonify(get_recurring_transactions())


@app.route('/api/analysis/audit-trail')
def api_audit_trail():
    limit = int(request.args.get('limit', 200))
    return jsonify(get_audit_trail(limit))


# ==================== API: PROOF DOCUMENTS ====================

@app.route('/api/proof/upload', methods=['POST'])
def api_upload_proof():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file'}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'proofs', filename)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    file.save(filepath)

    ext = os.path.splitext(filename)[1].lower().lstrip('.')
    doc_id = add_document(filename, filepath, ext, 'proof')
    return jsonify({'success': True, 'document_id': doc_id})


@app.route('/api/proof/link', methods=['POST'])
def api_link_proof():
    data = request.get_json()
    link_proof(data['transaction_id'], data['document_id'])
    return jsonify({'success': True})


@app.route('/api/proof/unlink', methods=['POST'])
def api_unlink_proof():
    data = request.get_json()
    unlink_proof(data['transaction_id'], data['document_id'])
    return jsonify({'success': True})


@app.route('/api/proof/transaction/<int:trans_id>')
def api_proofs_for_transaction(trans_id):
    return jsonify(get_proofs_for_transaction(trans_id))


@app.route('/api/proof/document/<int:doc_id>')
def api_transactions_for_proof(doc_id):
    return jsonify(get_transactions_for_proof(doc_id))


# ==================== API: CASE NOTES ====================

@app.route('/api/notes', methods=['GET'])
def api_get_notes():
    return jsonify(get_case_notes())


@app.route('/api/notes', methods=['POST'])
def api_add_note():
    data = request.get_json()
    note_id = add_case_note(
        data['title'], data['content'],
        data.get('note_type', 'general'), data.get('severity', 'info'),
        data.get('linked_transaction_ids')
    )
    return jsonify({'success': True, 'id': note_id})


@app.route('/api/notes/<int:note_id>', methods=['PUT'])
def api_update_note(note_id):
    data = request.get_json()
    update_case_note(note_id, **data)
    return jsonify({'success': True})


@app.route('/api/notes/<int:note_id>', methods=['DELETE'])
def api_delete_note(note_id):
    delete_case_note(note_id)
    return jsonify({'success': True})


# ==================== API: DOCUMENTS ====================

@app.route('/api/documents')
def api_documents():
    return jsonify(get_documents())


# ==================== API: SAVED FILTERS ====================

@app.route('/api/filters', methods=['GET'])
def api_get_filters():
    return jsonify(get_saved_filters())


@app.route('/api/filters', methods=['POST'])
def api_add_filter():
    data = request.get_json()
    fid = add_saved_filter(data['name'], data['filters'])
    return jsonify({'success': True, 'id': fid})


@app.route('/api/filters/<int:filter_id>', methods=['DELETE'])
def api_delete_filter(filter_id):
    delete_saved_filter(filter_id)
    return jsonify({'success': True})


# ==================== API: EXPORT ====================

@app.route('/api/export/csv')
def api_export_csv():
    import csv
    import io

    filters = {}
    for key in ['category', 'owner', 'date_from', 'date_to', 'view_mode']:
        if request.args.get(key):
            filters[key] = request.args[key]

    transactions = get_transactions(filters if filters else None)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Description', 'Amount', 'Category', 'Owner', 'Type',
                     'Marital', 'Separate', 'Dissipation', 'Flagged', 'Notes'])
    for t in transactions:
        writer.writerow([
            t['trans_date'], t['description'], t['amount'], t['category'],
            t.get('owner', ''), t['trans_type'],
            'Yes' if t.get('is_marital') else 'No',
            'Yes' if t.get('is_separate') else 'No',
            'Yes' if t.get('is_dissipation') else 'No',
            'Yes' if t.get('is_flagged') else 'No',
            t.get('user_notes', ''),
        ])

    output.seek(0)
    return output.getvalue(), 200, {
        'Content-Type': 'text/csv',
        'Content-Disposition': f'attachment; filename=divorce_ledger_export_{datetime.now().strftime("%Y%m%d")}.csv'
    }


@app.route('/api/export/report')
def api_export_report():
    try:
        filepath, filename = generate_divorce_report()
        return send_file(filepath, as_attachment=True, download_name=filename)
    except Exception as e:
        return jsonify({'error': f'Report generation failed: {str(e)}'}), 500


# ==================== API: ACCOUNT BALANCE ====================

@app.route('/api/accounts/<int:account_id>/balance')
def api_account_balance(account_id):
    return jsonify(get_account_running_balance(account_id))


# ==================== API: ALERTS ====================

@app.route('/api/alerts')
def api_alerts():
    return jsonify(get_alerts())


# ==================== API: GLOBAL SEARCH ====================

@app.route('/api/search')
def api_search():
    q = request.args.get('q', '').strip()
    if not q or len(q) < 2:
        return jsonify({'transactions': [], 'notes': [], 'assets': [], 'documents': []})

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, trans_date, description, amount, category, owner
    FROM transactions WHERE description LIKE ? OR user_notes LIKE ?
    ORDER BY trans_date DESC LIMIT 50
    """, (f'%{q}%', f'%{q}%'))
    transactions = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT id, title, content, note_type FROM case_notes
    WHERE title LIKE ? OR content LIKE ?
    ORDER BY updated_at DESC LIMIT 20
    """, (f'%{q}%', f'%{q}%'))
    notes = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT id, asset_name, asset_type, estimated_value, owner FROM assets
    WHERE asset_name LIKE ? OR description LIKE ?
    ORDER BY estimated_value DESC LIMIT 20
    """, (f'%{q}%', f'%{q}%'))
    assets = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT id, filename, doc_category FROM documents
    WHERE filename LIKE ? OR notes LIKE ?
    ORDER BY upload_date DESC LIMIT 20
    """, (f'%{q}%', f'%{q}%'))
    documents = [dict(r) for r in cursor.fetchall()]

    conn.close()
    return jsonify({
        'transactions': transactions,
        'notes': notes,
        'assets': assets,
        'documents': documents,
    })


# ==================== API: DATA MANAGEMENT ====================

@app.route('/api/clear-data', methods=['POST'])
def api_clear_data():
    clear_all_data()
    return jsonify({'success': True})


# ==================== HEALTH CHECK ====================

@app.route('/health')
def health_check():
    return jsonify({'status': 'healthy', 'service': 'Divorce Ledger AI', 'version': '1.0.0'})


# ==================== MAIN ====================

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 3005))
    host = os.environ.get('HOST', '0.0.0.0')

    # Allow --port=XXXX argument
    for arg in sys.argv[1:]:
        if arg.startswith('--port='):
            try:
                port = int(arg.split('=')[1])
            except ValueError:
                pass
        elif arg.isdigit():
            port = int(arg)

    print(f"\n{'='*60}")
    print(f"  DIVORCE LEDGER AI - Your Divorce Financial Analyst")
    print(f"{'='*60}")
    print(f"  Server: http://localhost:{port}")
    print(f"  Health: http://localhost:{port}/health")
    print(f"{'='*60}\n")

    app.run(host=host, port=port, debug=False)
