@echo off
setlocal
cd /d "%~dp0"

if not "%1"=="--no-list" (
  echo [1/2] regenerating asset listing with Blender...
  where blender >nul 2>nul
  if errorlevel 1 (
    echo [warn] blender not found in PATH - skipping listing generation, syncing with existing _v1 listing.
  ) else (
    blender -b -c asset_listing generate .\
    if errorlevel 1 (
      echo [FAIL] asset_listing generate failed. Nothing was committed or pushed.
      exit /b 1
    )
  )
)

echo [2/2] syncing metadata and pushing...
python sync_meta.py --push
if errorlevel 1 (
  echo [FAIL] sync_meta.py failed - see message above.
  exit /b 1
)
echo Done.
