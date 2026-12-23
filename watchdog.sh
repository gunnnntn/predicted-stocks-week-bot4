#!/bin/bash
# Watchdog: restart bot if it dies, until race close 2026-12-30 22:13Z.
cd "$(dirname "$0")"
LOG="$HOME/.config/predicted/bot-predicted-stocks-week-01.log"
while [ "$(date -u +%s)" -lt "$(date -u -d '2026-12-30 22:13:00' +%s)" ]; do
  echo "[watchdog $(date -Is)] starting bot" >> "$LOG"
  python3 bot.py >> "$LOG" 2>&1
  echo "[watchdog $(date -Is)] bot exited rc=$?, restart in 30s" >> "$LOG"
  sleep 30
done
echo "[watchdog $(date -Is)] race closed, stop" >> "$LOG"
