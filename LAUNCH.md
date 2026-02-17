# Divorce Ledger AI - Launch Configuration Guide

## Overview
This document describes how to launch the Divorce Ledger AI application on different platforms and with various configuration options.

## Quick Start

### Windows
```
start.bat
```

### Linux/Mac
```
./start.sh
```

### Python Direct
```
python app.py
```

## Port Configuration

### Default Port
The application runs on **port 3005** by default.

### Custom Port Options

#### Option 1: Environment Variable
```
# Linux/Mac
export PORT=3005
python app.py

# Windows
set PORT=3005
python app.py
```

#### Option 2: Command Line Argument
```
# Using --port flag
python app.py --port=3005
./start.sh --port=3005

# Or direct port number
python app.py 3005
./start.sh 3005
```

## Port Conflict Resolution
If port 3005 is already in use, you can use alternative ports:
- Primary: 3005
- Alternative 1: 3006
- Alternative 2: 3007
- Alternative 3: 3008

### Check if Port is in Use

#### Linux/Mac
```
lsof -i :3005
netstat -an | grep 3005
```

#### Windows
```
netstat -ano | findstr :3005
```

## Integration with Local Nexus Controller
The application is configured to work with Local Nexus Controller (LNC) and similar service management tools.

### Configuration File
The `launch.json` file contains all the metadata needed for service managers:
- Application name and description
- Server configuration (host, port, protocol)
- Environment variables
- Dependencies
- Health check endpoint

### Import Bundle
The `import_bundle.json` file provides the full service registration bundle for the Local Nexus Controller:
- Service metadata (name, description, tags, tech stack)
- Port configuration and health check URL
- Start command and working directory
- Database connection information

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| PORT | 3005 | Server port |
| HOST | 0.0.0.0 | Server host |
| FLASK_ENV | production | Flask environment |
| FLASK_DEBUG | 0 | Debug mode (0=off, 1=on) |

## Dependencies

### System Requirements
- Python 3.11 or higher
- pip package manager

### Installing Dependencies
```
pip install -r requirements.txt
```

### Required Packages
- Flask 3.1.0
- pdfplumber 0.11.4
- pandas 2.2.3
- openpyxl 3.1.5
- python-docx 1.1.2
- werkzeug >= 3.1.5
- pytesseract >= 0.3.10
- pdf2image >= 1.17.0
- Pillow >= 12.1.1
- fpdf2 >= 2.7.0

## Health Check
The application provides a health check endpoint:
- Endpoint: `http://localhost:3005/health`
- Timeout: 5000ms
- Expected: HTTP 200 response with JSON status

## Troubleshooting

### Port Already in Use
If you see "Address already in use" error:
1. Stop the existing service on that port
2. Use a different port with `PORT=3006 python app.py`
3. Check for orphaned processes: `ps aux | grep python`

### Dependencies Not Found
If you see import errors:
```
pip install -r requirements.txt
```

### Permission Denied (Linux/Mac)
If `./start.sh` fails:
```
chmod +x start.sh
```

## Directory Structure
```
Divorce_Ledger_AI/
├── app.py               # Main application
├── database.py          # Database operations
├── categorizer.py       # Transaction categorization
├── parsers.py           # File parsing utilities
├── report_generator.py  # Report creation
├── start.sh             # Unix/Linux launcher
├── start.bat            # Windows launcher
├── launch.json          # Service configuration
├── import_bundle.json   # LNC import bundle
├── requirements.txt     # Python dependencies
├── uploads/             # Uploaded files
├── data/                # Database files
├── reports/             # Generated reports
└── templates/           # HTML templates
```

## Known Port Assignments
When running multiple services, ensure these ports are not conflicting:
- Forensic_CPA_AI: 3004
- Divorce_Ledger_AI: 3005 (this application)
- ai-financial-advisor: 3009
- pearson-nexus-ai-monorepo: 3030
- rest-express: 3012
- retail-commission-tracker: 3050
- prototype: 3003
