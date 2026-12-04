#!/bin/bash
PL="$HOME/Library/LaunchAgents/com.vna-agent.watch.plist"; launchctl unload "$PL" 2>/dev/null; rm -f "$PL"; echo "Đã gỡ trình trực VNA Agent."
