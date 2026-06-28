# Start Backend
Write-Host "Starting Local Whisper Flow Backend..." -ForegroundColor Cyan
Start-Process -NoNewWindow -FilePath "backend\venv\Scripts\python.exe" -ArgumentList "backend\engine.py"

# Start Frontend
Write-Host "Starting Local Whisper Flow Frontend..." -ForegroundColor Cyan
Set-Location frontend
npm run dev

Write-Host "Local Whisper Flow is running!" -ForegroundColor Green
