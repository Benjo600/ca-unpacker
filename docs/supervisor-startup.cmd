@echo off
cd /d "C:\Ca unpacker main"
:loop
"C:\Ca unpacker main\.venv\Scripts\pythonw.exe" "C:\Ca unpacker main\scripts\supervisor.py" --queue "C:\Ca unpacker main\docs\TASK-QUEUE.json" --repo "C:\Ca unpacker main" --state "C:\Ca unpacker main\docs\TASK-QUEUE.state.json" --agent-cmd "C:\Users\darsh\AppData\Roaming\npm\opencode.cmd run --auto"
timeout /t 60 /nobreak >nul
goto loop
