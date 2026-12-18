#!/usr/bin/env bash
# One-command installer/uninstaller for Antigravity Quota Radar (macOS / Linux).
# Backs up any existing installation before copying, then runs doctor.py.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_DEST="${HOME}/.gemini/config/plugins/antigravity-quota-radar"
SKILL_DEST="${HOME}/.gemini/config/skills/antigravity-quota-radar"
BACKUP_ROOT="${HOME}/.cache/antigravity-quota-radar/backups"

if [[ "${1:-}" == "--uninstall" ]]; then
  echo "[antigravity-quota-radar] Uninstalling..."
  rm -rf "${PLUGIN_DEST}" "${SKILL_DEST}"
  LATEST_PLUGIN_BAK="$(ls -dt "${BACKUP_ROOT}"/plugin_* 2>/dev/null | head -n 1 || true)"
  if [[ -n "${LATEST_PLUGIN_BAK}" ]]; then
    cp -R "${LATEST_PLUGIN_BAK}" "${PLUGIN_DEST}"
    echo "Restored previous plugin backup from ${LATEST_PLUGIN_BAK}"
  fi
  LATEST_SKILL_BAK="$(ls -dt "${BACKUP_ROOT}"/skill_* 2>/dev/null | head -n 1 || true)"
  if [[ -n "${LATEST_SKILL_BAK}" ]]; then
    cp -R "${LATEST_SKILL_BAK}" "${SKILL_DEST}"
    echo "Restored previous skill backup from ${LATEST_SKILL_BAK}"
  fi
  echo "Uninstall complete."
  exit 0
fi

STAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_ROOT}" "$(dirname "${PLUGIN_DEST}")" "$(dirname "${SKILL_DEST}")"

if [[ -d "${PLUGIN_DEST}" ]]; then
  cp -R "${PLUGIN_DEST}" "${BACKUP_ROOT}/plugin_${STAMP}"
  echo "Backed up existing plugin to ${BACKUP_ROOT}/plugin_${STAMP}"
  rm -rf "${PLUGIN_DEST}"
fi
if [[ -d "${SKILL_DEST}" ]]; then
  cp -R "${SKILL_DEST}" "${BACKUP_ROOT}/skill_${STAMP}"
  echo "Backed up existing skill to ${BACKUP_ROOT}/skill_${STAMP}"
  rm -rf "${SKILL_DEST}"
fi

cp -R "${REPO_ROOT}/plugin" "${PLUGIN_DEST}"
cp -R "${REPO_ROOT}/skills/antigravity-quota-radar" "${SKILL_DEST}"
echo "Installed plugin to ${PLUGIN_DEST}"
echo "Installed skill  to ${SKILL_DEST}"

echo ""
echo "Running doctor check..."
python3 "${SKILL_DEST}/scripts/doctor.py"
