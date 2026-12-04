#!/bin/bash
# Được LaunchAgent gọi mỗi 3 phút: tự cập nhật gói rồi chạy 1 lượt trình trực.
cd "$(dirname "$0")" || exit 1
git pull -q --ff-only >/dev/null 2>&1
exec python3 agent/watch.py >> "$HOME/.vna-agent/watch.out" 2>&1
