@echo off
setlocal
pushd "%~dp0" || exit /b 1

set "assistantPython=.venv\Scripts\python.exe"
if not exist "%assistantPython%" (
    set "assistantPython=..\..\..\..\.venv-northstar-20261124\Scripts\python.exe"
    if not defined ASSISTANT_EMBEDDINGS set "ASSISTANT_EMBEDDINGS=numpy"
)
if not exist "%assistantPython%" (
    echo Python virtual environment not found. Follow the setup instructions in README.md.
    popd
    exit /b 1
)

"%assistantPython%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
set "assistantExit=%ERRORLEVEL%"
popd
exit /b %assistantExit%
