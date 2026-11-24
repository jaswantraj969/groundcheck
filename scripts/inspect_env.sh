#!/usr/bin/env bash
# Captures the machine and tool state to docs/progress/logs/environment.txt.
set -u
cd "$(dirname "$0")/.." || exit 2
out=docs/progress/logs/environment.txt
mkdir -p "$(dirname "$out")"
{
  echo "captured_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "--- os"
  powershell -NoProfile -Command "(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version" 2>/dev/null
  echo "--- cpu"
  powershell -NoProfile -Command "(Get-CimInstance Win32_Processor).Name; (Get-CimInstance Win32_Processor).NumberOfCores; (Get-CimInstance Win32_Processor).NumberOfLogicalProcessors" 2>/dev/null
  echo "--- ram (KiB total / free)"
  powershell -NoProfile -Command "\$o=Get-CimInstance Win32_OperatingSystem; \$o.TotalVisibleMemorySize; \$o.FreePhysicalMemory" 2>/dev/null
  echo "--- power (PowerOnline from root/wmi BatteryStatus)"
  powershell -NoProfile -Command "(Get-CimInstance -ClassName BatteryStatus -Namespace root/wmi -ErrorAction SilentlyContinue).PowerOnline" 2>/dev/null
  echo "--- gpu"
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>&1 || echo "nvidia-smi not available"
  echo "--- disk C: free bytes"
  powershell -NoProfile -Command "(Get-PSDrive C).Free" 2>/dev/null
  echo "--- tools"
  git --version
  uv --version
  echo "node $(node --version)"
  echo "npm $(npm --version)"
  docker --version 2>&1
  docker compose version 2>&1
  ollama --version 2>&1 | grep -i version
  for t in make gitleaks psql; do command -v "$t" >/dev/null && echo "$t: present" || echo "$t: missing"; done
  echo "--- env"
  echo "OLLAMA_MAX_LOADED_MODELS=${OLLAMA_MAX_LOADED_MODELS:-unset}"
  echo "--- ollama models (name digest size)"
  curl -s --max-time 10 http://127.0.0.1:11434/api/tags |
    python -c "import json,sys; [print(m['name'], m['digest'], m['size']) for m in json.load(sys.stdin)['models']]" 2>&1
} > "$out" 2>&1
cat "$out"
