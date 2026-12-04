#!/bin/bash
# Cài VNA Agent trên Mac (chạy 1 lần): bash install.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"; CFG="$HOME/.vna-agent"; mkdir -p "$CFG"
echo "== VNA Agent – cài đặt =="
command -v python3 >/dev/null || { echo "Thiếu python3: cài từ https://www.python.org/downloads/ rồi chạy lại."; exit 1; }
CLAUDE="$(command -v claude || true)"; [ -z "$CLAUDE" ] && [ -x "$HOME/.local/bin/claude" ] && CLAUDE="$HOME/.local/bin/claude"
[ -z "$CLAUDE" ] && { echo "Không thấy Claude Code (lệnh claude). Cài Claude Code rồi chạy lại."; exit 1; }
python3 -m pip install -q --user -r "$DIR/requirements.txt" || python3 -m pip install -q --user --break-system-packages -r "$DIR/requirements.txt"
read -r -p "Tên PIC của bạn đúng như cột PIC trong sheet (vd: Châu Anh): " PIC
read -r -p "Nhận 'Chạy hộ' bài của người khác? (c/k) [c]: " HO; HO=${HO:-c}
read -r -p "Mã cổng (quản lý dự án gửi riêng): " KEY
python3 - "$CFG/config.json" "$PIC" "$HO" "$CLAUDE" "$(scutil --get ComputerName 2>/dev/null || hostname)" "$KEY" <<'PY'
import json,sys; p,pic,ho,cl,may,key=sys.argv[1:]
json.dump({"pic":pic.strip(),"chay_ho":ho.lower().startswith("c"),"claude_path":cl,"may":may,"gateway_key":key.strip(),"max_per_tick":3},open(p,"w"),ensure_ascii=False,indent=1)
PY
PL="$HOME/Library/LaunchAgents/com.vna-agent.watch.plist"
cat > "$PL" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.vna-agent.watch</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/run.sh</string></array>
<key>StartInterval</key><integer>180</integer><key>RunAtLoad</key><true/>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>$(dirname "$CLAUDE"):/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
<key>StandardErrorPath</key><string>$CFG/watch.err</string>
</dict></plist>
PL
launchctl unload "$PL" 2>/dev/null || true; launchctl load "$PL"
echo "Kiểm tra kết nối..."; python3 "$DIR/agent/watch.py" --dry || true
echo "XONG. Agent tự chạy mỗi 3 phút khi máy mở. Nhật ký: $CFG/agent.log"
