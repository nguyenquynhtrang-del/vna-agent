# Cài VNA Agent trên Windows (chạy 1 lần trong PowerShell): powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path; $Cfg = Join-Path $env:USERPROFILE ".vna-agent"; New-Item -ItemType Directory -Force $Cfg | Out-Null
$py = (Get-Command py -ErrorAction SilentlyContinue) ; if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { Write-Host "Thiếu Python: cài từ https://www.python.org/downloads/ (tick Add to PATH) rồi chạy lại."; exit 1 }
$claude = (Get-Command claude -ErrorAction SilentlyContinue).Source; if (-not $claude) { Write-Host "Không thấy Claude Code (lệnh claude)."; exit 1 }
& $py.Source -m pip install -q --user -r "$Dir\requirements.txt"
$pic = Read-Host "Tên PIC đúng như cột PIC trong sheet (vd: Châu Anh)"; $ho = Read-Host "Nhận 'Chạy hộ' bài của người khác? (c/k) [c]"; if (-not $ho) { $ho = "c" }; $key = Read-Host "Mã cổng (quản lý dự án gửi riêng)"
@{pic=$pic.Trim(); chay_ho=$ho.ToLower().StartsWith("c"); claude_path=$claude; gateway_key=$key.Trim(); may=$env:COMPUTERNAME; max_per_tick=3} | ConvertTo-Json | Out-File -Encoding utf8 (Join-Path $Cfg "config.json")
$run = Join-Path $Dir "run.ps1"
@"
Set-Location "$Dir"; git pull -q --ff-only 2>`$null
& "$($py.Source)" agent\watch.py *>> "$Cfg\watch.out"
"@ | Out-File -Encoding utf8 $run
schtasks /Create /F /SC MINUTE /MO 3 /TN "VNA-Agent" /TR "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$run`"" | Out-Null
& $py.Source "$Dir\agent\watch.py" --dry
Write-Host "XONG. Agent tự chạy mỗi 3 phút khi máy mở. Nhật ký: $Cfg\agent.log"
