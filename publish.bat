@echo off
setlocal
cd /d "%~dp0"

where blender >nul 2>nul
if errorlevel 1 (
  echo [warn] blender not found in PATH - skipping listing / agent cards regeneration, syncing with existing files.
) else (
  if not "%1"=="--no-list" (
    echo [1/4] regenerating asset listing with Blender...
    blender -b -c asset_listing generate .\
    if errorlevel 1 (
      echo [FAIL] asset_listing generate failed. Nothing was committed or pushed.
      exit /b 1
    )
  )
  echo [2/4] regenerating agent cards from asset .blend files...
  blender -b --factory-startup --python build_agent_cards.py
  if errorlevel 1 (
    echo [FAIL] build_agent_cards.py failed - see message above. Nothing was committed or pushed.
    exit /b 1
  )
)

echo [3/4] building agent index / usage pages / facts...
python build_agent_index.py
if errorlevel 1 (
  echo [FAIL] build_agent_index.py failed - see message above. Nothing was committed or pushed.
  exit /b 1
)

echo [4/4] syncing metadata and pushing...
python sync_meta.py --push
if errorlevel 1 (
  echo [FAIL] sync_meta.py failed - see message above.
  exit /b 1
)
echo Done.
