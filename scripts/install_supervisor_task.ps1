# Registers the durable supervisor with Windows Task Scheduler.
# NOT run by the agent. Run manually after reviewing docs/AUTONOMY-SUPERVISOR.md.
# The supervisor refuses the real queue until the acceptance run is reviewed.
$ErrorActionPreference = "Stop"
$repo = "C:\Ca unpacker main"
$pythonw = Join-Path $repo ".venv\Scripts\pythonw.exe"
$supervisor = Join-Path $repo "scripts\supervisor.py"
$action = "`"$pythonw`" `"$supervisor`" --queue `"$repo\docs\TASK-QUEUE.json`" --repo `"$repo`""
schtasks /Create /TN "CAUnpackerSecuritySupervisor" /SC MINUTE /MO 5 /RL LIMITED /F /TR $action
schtasks /Create /TN "CAUnpackerSecuritySupervisorLogon" /SC ONLOGON /RL LIMITED /F /TR $action
Write-Host "Registered. Remove with: schtasks /Delete /TN CAUnpackerSecuritySupervisor /F"
