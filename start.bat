@echo off
echo ============================================================
echo  DIVORCE LEDGER AI - Your Divorce Financial Analyst
echo ============================================================
echo.
echo Starting server...
if defined PORT (
    echo Open your browser to: http://localhost:%PORT%
) else (
    echo Open your browser to: http://localhost:3005
)
echo.
echo Press Ctrl+C to stop the server.
echo ============================================================
python app.py
pause
