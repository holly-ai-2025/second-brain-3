$ErrorActionPreference = "Stop"

Write-Host "Installing Python dependencies..."
pip install -r requirements.txt

Write-Host ""
Write-Host "Next steps:"
Write-Host "1. Copy .env.example to .env and fill it in"
Write-Host "2. Run the migration SQL in Supabase"
Write-Host "3. Start the server with: uvicorn main:app --reload"
