"""
Document parsing module for Divorce Ledger AI.
Extracts transaction data from various financial document formats
including PDFs, CSV files, Excel spreadsheets, and Word documents.
"""
import re
import os
import csv
import io
import hashlib
from datetime import datetime

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import pandas as pd
except ImportError:
    pd = None

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None

try:
    from docx import Document as DocxDocument
except ImportError:
    DocxDocument = None

try:
    import pytesseract
    from pdf2image import convert_from_path
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False


def compute_transaction_hash(trans_date, description, amount):
    """Create MD5 hash for duplicate detection."""
    raw = f"{trans_date}|{description.upper().strip()}|{float(amount):.2f}"
    return hashlib.md5(raw.encode()).hexdigest()


def _normalize_date(date_str, year=None):
    """Convert various date formats to YYYY-MM-DD."""
    if not date_str:
        return None
    date_str = date_str.strip()

    formats = [
        '%Y-%m-%d', '%m/%d/%Y', '%m/%d/%y', '%m-%d-%Y',
        '%d/%m/%Y', '%Y/%m/%d', '%b %d, %Y', '%B %d, %Y',
        '%m/%d', '%b %d',
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            if dt.year < 100:
                dt = dt.replace(year=dt.year + 2000)
            if year and dt.year == 1900:
                dt = dt.replace(year=year)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue

    # Try month day without year
    month_day = re.match(r'(\w+)\s+(\d{1,2})', date_str)
    if month_day and year:
        try:
            dt = datetime.strptime(f"{month_day.group(1)} {month_day.group(2)} {year}", '%B %d %Y')
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            try:
                dt = datetime.strptime(f"{month_day.group(1)} {month_day.group(2)} {year}", '%b %d %Y')
                return dt.strftime('%Y-%m-%d')
            except ValueError:
                pass

    return date_str


# --- PDF Parsing ---

def parse_pdf_text(filepath):
    """Extract text from PDF page by page."""
    if not pdfplumber:
        return []
    pages = []
    with pdfplumber.open(filepath) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages.append(text)
            elif OCR_AVAILABLE:
                pages.append(_ocr_pdf_page(filepath, page.page_number))
    return pages


def parse_pdf_tables(filepath):
    """Extract tabular data from PDF pages."""
    if not pdfplumber:
        return []
    tables = []
    with pdfplumber.open(filepath) as pdf:
        for page in pdf.pages:
            page_tables = page.extract_tables()
            if page_tables:
                tables.extend(page_tables)
    return tables


def _ocr_pdf_page(filepath, page_num):
    """OCR a single PDF page using Tesseract."""
    if not OCR_AVAILABLE:
        return ''
    try:
        images = convert_from_path(filepath, first_page=page_num, last_page=page_num)
        if images:
            return pytesseract.image_to_string(images[0])
    except Exception:
        pass
    return ''


def parse_bank_statement(filepath):
    """Parse a generic bank statement PDF."""
    pages = parse_pdf_text(filepath)
    if not pages:
        return [], {}

    full_text = '\n'.join(pages)
    transactions = []
    account_info = {
        'account_type': 'checking',
        'institution': 'Unknown Bank',
    }

    # Try to detect institution from text
    text_upper = full_text.upper()
    if 'BANK OF' in text_upper:
        match = re.search(r'(BANK OF\s+\w+(?:\s+\w+)?)', text_upper)
        if match:
            account_info['institution'] = match.group(1).title()
    elif 'CHASE' in text_upper:
        account_info['institution'] = 'Chase'
    elif 'WELLS FARGO' in text_upper:
        account_info['institution'] = 'Wells Fargo'
    elif 'BANK OF AMERICA' in text_upper:
        account_info['institution'] = 'Bank of America'
    elif 'CAPITAL ONE' in text_upper:
        account_info['institution'] = 'Capital One'
    elif 'CITIBANK' in text_upper or 'CITI ' in text_upper:
        account_info['institution'] = 'Citibank'

    # Detect account number
    acct_match = re.search(r'(?:Account|Acct)[:\s#]*(\d{4,})', full_text, re.IGNORECASE)
    if acct_match:
        account_info['account_number'] = acct_match.group(1)

    # Try to detect statement year
    year_match = re.search(r'20\d{2}', full_text)
    year = int(year_match.group()) if year_match else datetime.now().year

    # Generic transaction pattern: Date Description Amount [Balance]
    for line in full_text.split('\n'):
        line = line.strip()
        if not line:
            continue

        # Pattern: MM/DD or MM/DD/YYYY description amount
        match = re.match(
            r'(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+(.+?)\s+(-?\$?[\d,]+\.\d{2})\s*(?:(-?\$?[\d,]+\.\d{2}))?$',
            line
        )
        if match:
            date_str = match.group(1)
            desc = match.group(2).strip()
            amount_str = match.group(3).replace('$', '').replace(',', '')

            trans_date = _normalize_date(date_str, year)
            amount = float(amount_str)

            trans_type = 'deposit' if amount > 0 else 'withdrawal'

            transactions.append({
                'trans_date': trans_date,
                'post_date': trans_date,
                'description': desc,
                'amount': amount,
                'trans_type': trans_type,
                'payment_method': '',
            })

    return transactions, account_info


def parse_credit_card_statement(filepath):
    """Parse a credit card statement PDF."""
    pages = parse_pdf_text(filepath)
    if not pages:
        return [], {}

    full_text = '\n'.join(pages)
    transactions = []
    account_info = {
        'account_type': 'credit_card',
        'institution': 'Unknown',
    }

    text_upper = full_text.upper()
    if 'CAPITAL ONE' in text_upper:
        account_info['institution'] = 'Capital One'
    elif 'CHASE' in text_upper:
        account_info['institution'] = 'Chase'
    elif 'AMEX' in text_upper or 'AMERICAN EXPRESS' in text_upper:
        account_info['institution'] = 'American Express'
    elif 'DISCOVER' in text_upper:
        account_info['institution'] = 'Discover'

    year_match = re.search(r'20\d{2}', full_text)
    year = int(year_match.group()) if year_match else datetime.now().year

    for line in full_text.split('\n'):
        line = line.strip()
        if not line:
            continue

        match = re.match(
            r'(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+(?:(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+)?(.+?)\s+(-?\$?[\d,]+\.\d{2})$',
            line
        )
        if match:
            trans_date = _normalize_date(match.group(1), year)
            post_date = _normalize_date(match.group(2), year) if match.group(2) else trans_date
            desc = match.group(3).strip()
            amount_str = match.group(4).replace('$', '').replace(',', '')
            amount = -abs(float(amount_str))  # Credit card charges are negative

            if 'PAYMENT' in desc.upper() or 'CREDIT' in desc.upper():
                amount = abs(amount)

            transactions.append({
                'trans_date': trans_date,
                'post_date': post_date,
                'description': desc,
                'amount': amount,
                'trans_type': 'charge' if amount < 0 else 'payment',
                'payment_method': 'credit_card',
            })

    return transactions, account_info


# --- CSV Parsing ---

def parse_csv_transactions(filepath):
    """Parse a CSV file of transactions with auto-detection."""
    if not pd:
        return _parse_csv_basic(filepath)

    try:
        df = pd.read_csv(filepath)
    except Exception:
        return _parse_csv_basic(filepath)

    transactions = []
    account_info = {'account_type': 'unknown', 'institution': 'CSV Import'}

    # Auto-detect columns
    cols = [c.upper() for c in df.columns]
    date_col = next((c for c in df.columns if c.upper() in ['DATE', 'TRANS_DATE', 'TRANSACTION DATE', 'POSTING DATE', 'POST DATE']), None)
    desc_col = next((c for c in df.columns if c.upper() in ['DESCRIPTION', 'MEMO', 'NARRATIVE', 'DETAILS', 'TRANSACTION DESCRIPTION']), None)
    amount_col = next((c for c in df.columns if c.upper() in ['AMOUNT', 'TRANSACTION AMOUNT']), None)
    debit_col = next((c for c in df.columns if c.upper() in ['DEBIT', 'WITHDRAWAL', 'WITHDRAWALS']), None)
    credit_col = next((c for c in df.columns if c.upper() in ['CREDIT', 'DEPOSIT', 'DEPOSITS']), None)

    if not date_col or not desc_col:
        return _parse_csv_basic(filepath)

    # Detect bank format
    if any('CHASE' in c.upper() for c in df.columns):
        account_info['institution'] = 'Chase'
    elif any('WELLS FARGO' in str(v).upper() for v in df.iloc[0] if pd.notna(v)):
        account_info['institution'] = 'Wells Fargo'

    for _, row in df.iterrows():
        trans_date = _normalize_date(str(row[date_col]) if pd.notna(row[date_col]) else '')
        desc = str(row[desc_col]) if pd.notna(row[desc_col]) else ''

        if not trans_date or not desc:
            continue

        if amount_col and pd.notna(row.get(amount_col)):
            amount = float(str(row[amount_col]).replace('$', '').replace(',', ''))
        elif debit_col and credit_col:
            debit = float(str(row[debit_col]).replace('$', '').replace(',', '')) if pd.notna(row.get(debit_col)) and str(row[debit_col]).strip() else 0
            credit = float(str(row[credit_col]).replace('$', '').replace(',', '')) if pd.notna(row.get(credit_col)) and str(row[credit_col]).strip() else 0
            amount = credit - debit
        else:
            continue

        trans_type = 'deposit' if amount > 0 else 'withdrawal'
        transactions.append({
            'trans_date': trans_date,
            'post_date': trans_date,
            'description': desc.strip(),
            'amount': amount,
            'trans_type': trans_type,
            'payment_method': '',
        })

    return transactions, account_info


def _parse_csv_basic(filepath):
    """Fallback CSV parser without pandas."""
    transactions = []
    account_info = {'account_type': 'unknown', 'institution': 'CSV Import'}

    with open(filepath, 'r', newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            date_val = row.get('Date') or row.get('date') or row.get('Transaction Date') or ''
            desc_val = row.get('Description') or row.get('description') or row.get('Memo') or ''
            amount_val = row.get('Amount') or row.get('amount') or ''

            if not date_val or not desc_val:
                continue

            trans_date = _normalize_date(date_val.strip())
            try:
                amount = float(amount_val.replace('$', '').replace(',', ''))
            except (ValueError, AttributeError):
                continue

            transactions.append({
                'trans_date': trans_date,
                'post_date': trans_date,
                'description': desc_val.strip(),
                'amount': amount,
                'trans_type': 'deposit' if amount > 0 else 'withdrawal',
                'payment_method': '',
            })

    return transactions, account_info


# --- Excel Parsing ---

def parse_excel_transactions(filepath):
    """Parse an Excel file of transactions with auto-detection."""
    if not pd:
        return [], {'account_type': 'unknown', 'institution': 'Excel Import'}

    try:
        df = pd.read_excel(filepath)
    except Exception:
        return [], {'account_type': 'unknown', 'institution': 'Excel Import'}

    transactions = []
    account_info = {'account_type': 'unknown', 'institution': 'Excel Import'}

    date_col = next((c for c in df.columns if 'date' in str(c).lower()), None)
    desc_col = next((c for c in df.columns if any(kw in str(c).lower() for kw in ['description', 'memo', 'narrative', 'details'])), None)
    amount_col = next((c for c in df.columns if 'amount' in str(c).lower()), None)
    debit_col = next((c for c in df.columns if any(kw in str(c).lower() for kw in ['debit', 'withdrawal'])), None)
    credit_col = next((c for c in df.columns if any(kw in str(c).lower() for kw in ['credit', 'deposit'])), None)

    if not date_col or not desc_col:
        return [], account_info

    for _, row in df.iterrows():
        trans_date = _normalize_date(str(row[date_col]) if pd.notna(row[date_col]) else '')
        desc = str(row[desc_col]) if pd.notna(row[desc_col]) else ''

        if not trans_date or not desc:
            continue

        if amount_col and pd.notna(row.get(amount_col)):
            amount = float(str(row[amount_col]).replace('$', '').replace(',', ''))
        elif debit_col and credit_col:
            debit = float(str(row[debit_col]).replace('$', '').replace(',', '')) if pd.notna(row.get(debit_col)) and str(row[debit_col]).strip() else 0
            credit = float(str(row[credit_col]).replace('$', '').replace(',', '')) if pd.notna(row.get(credit_col)) and str(row[credit_col]).strip() else 0
            amount = credit - debit
        else:
            continue

        transactions.append({
            'trans_date': trans_date,
            'post_date': trans_date,
            'description': desc.strip(),
            'amount': amount,
            'trans_type': 'deposit' if amount > 0 else 'withdrawal',
            'payment_method': '',
        })

    return transactions, account_info


# --- Word Document Parsing ---

def parse_word_document(filepath):
    """Extract text and tables from a Word document."""
    if not DocxDocument:
        return [], {'account_type': 'unknown'}

    doc = DocxDocument(filepath)
    text_content = []

    for para in doc.paragraphs:
        if para.text.strip():
            text_content.append(para.text.strip())

    transactions = []
    for table in doc.tables:
        headers = [cell.text.strip().lower() for cell in table.rows[0].cells]
        for row in table.rows[1:]:
            cells = [cell.text.strip() for cell in row.cells]
            row_dict = dict(zip(headers, cells))

            date_val = row_dict.get('date') or row_dict.get('trans date') or ''
            desc_val = row_dict.get('description') or row_dict.get('memo') or ''
            amount_val = row_dict.get('amount') or ''

            if date_val and desc_val and amount_val:
                try:
                    amount = float(amount_val.replace('$', '').replace(',', ''))
                    transactions.append({
                        'trans_date': _normalize_date(date_val),
                        'post_date': _normalize_date(date_val),
                        'description': desc_val,
                        'amount': amount,
                        'trans_type': 'deposit' if amount > 0 else 'withdrawal',
                        'payment_method': '',
                    })
                except ValueError:
                    pass

    account_info = {'account_type': 'document', 'institution': 'Word Import'}
    return transactions, account_info


# --- Venmo Parsing ---

def parse_venmo_csv(filepath):
    """Parse Venmo CSV export."""
    transactions = []
    account_info = {'account_type': 'venmo', 'institution': 'Venmo'}

    with open(filepath, 'r', newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            date_val = row.get('Datetime') or row.get('Date') or ''
            desc = row.get('Note') or row.get('Description') or ''
            amount_str = row.get('Amount (total)') or row.get('Amount') or ''
            from_user = row.get('From') or ''
            to_user = row.get('To') or ''
            txn_type = row.get('Type') or ''

            if not date_val or not amount_str:
                continue

            trans_date = _normalize_date(date_val.split('T')[0] if 'T' in date_val else date_val)
            try:
                amount = float(amount_str.replace('$', '').replace(',', '').replace('+', '').replace(' ', ''))
            except ValueError:
                continue

            if 'charge' in txn_type.lower() or 'payment' in txn_type.lower():
                full_desc = f"VENMO {txn_type.upper()} - {to_user or from_user}: {desc}"
            else:
                full_desc = f"VENMO {txn_type.upper()}: {desc}"

            transactions.append({
                'trans_date': trans_date,
                'post_date': trans_date,
                'description': full_desc[:200],
                'amount': amount,
                'trans_type': 'deposit' if amount > 0 else 'withdrawal',
                'payment_method': 'venmo',
            })

    return transactions, account_info


# --- Master Parser ---

def parse_document(filepath, doc_type=None):
    """
    Master document parser with auto-detection.
    Returns (transactions, account_info) tuple.
    """
    ext = os.path.splitext(filepath)[1].lower()
    filename = os.path.basename(filepath).upper()

    # Auto-detect document type from extension and filename
    if not doc_type:
        if ext == '.csv':
            if 'VENMO' in filename:
                doc_type = 'venmo_csv'
            else:
                doc_type = 'csv'
        elif ext in ('.xlsx', '.xls'):
            if 'VENMO' in filename:
                doc_type = 'venmo_excel'
            else:
                doc_type = 'excel'
        elif ext == '.pdf':
            # Try to detect from content
            pages = parse_pdf_text(filepath)
            text = ' '.join(pages).upper() if pages else ''
            if 'CREDIT CARD' in text or 'STATEMENT OF ACCOUNT' in text:
                doc_type = 'credit_card'
            elif 'VENMO' in text:
                doc_type = 'venmo_pdf'
            else:
                doc_type = 'bank_statement'
        elif ext in ('.docx', '.doc'):
            doc_type = 'word'
        else:
            return [], {'account_type': 'unknown'}

    # Route to appropriate parser
    if doc_type == 'bank_statement':
        return parse_bank_statement(filepath)
    elif doc_type == 'credit_card':
        return parse_credit_card_statement(filepath)
    elif doc_type in ('csv', 'venmo_csv'):
        if 'venmo' in doc_type:
            return parse_venmo_csv(filepath)
        return parse_csv_transactions(filepath)
    elif doc_type in ('excel', 'venmo_excel'):
        return parse_excel_transactions(filepath)
    elif doc_type == 'word':
        return parse_word_document(filepath)
    else:
        return [], {'account_type': 'unknown'}
