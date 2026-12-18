<#
.SYNOPSIS
  One-command installer/uninstaller for Antigravity Quota Radar (Windows PowerShell).
  Backs up any existing installation before copying, then runs doctor.py.

.EXAMPLE
  .\install.ps1
  .\install.ps1 -Uninstall
#>
param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PluginDest = Join-Path $env:USERPROFILE ".gemini\config\plugins\antigravity-quota-radar"
$SkillDest = Join-Path $env:USERPROFILE ".gemini\config\skills\antigravity-quota-radar"
$BackupRoot = Join-Path $env:USERPROFILE ".cache\antigravity-quota-radar\backups"

if ($Uninstall) {
    Write-Host "[antigravity-quota-radar] Uninstalling..." -ForegroundColor Cyan
    if (Test-Path $PluginDest) { Remove-Item -Recurse -Force $PluginDest }
    if (Test-Path $SkillDest) { Remove-Item -Recurse -Force $SkillDest }

    $LatestPluginBak = Get-ChildItem -Path $BackupRoot -Directory -Filter "plugin_*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if ($LatestPluginBak) {
        Copy-Item -Recurse -Force $LatestPluginBak.FullName $PluginDest
        Write-Host "Restored previous plugin backup from $($LatestPluginBak.FullName)" -ForegroundColor Green
    }
    $LatestSkillBak = Get-ChildItem -Path $BackupRoot -Directory -Filter "skill_*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if ($LatestSkillBak) {
        Copy-Item -Recurse -Force $LatestSkillBak.FullName $SkillDest
        Write-Host "Restored previous skill backup from $($LatestSkillBak.FullName)" -ForegroundColor Green
    }
    Write-Host "Uninstall complete." -ForegroundColor Green
    exit 0
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $PluginDest) | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $SkillDest) | Out-Null

if (Test-Path $PluginDest) {
    $Bak = Join-Path $BackupRoot "plugin_$Stamp"
    Copy-Item -Recurse -Force $PluginDest $Bak
    Write-Host "Backed up existing plugin to $Bak" -ForegroundColor Yellow
    Remove-Item -Recurse -Force $PluginDest
}
if (Test-Path $SkillDest) {
    $Bak = Join-Path $BackupRoot "skill_$Stamp"
    Copy-Item -Recurse -Force $SkillDest $Bak
    Write-Host "Backed up existing skill to $Bak" -ForegroundColor Yellow
    Remove-Item -Recurse -Force $SkillDest
}

Copy-Item -Recurse -Force (Join-Path $RepoRoot "plugin") $PluginDest
Copy-Item -Recurse -Force (Join-Path $RepoRoot "skills\antigravity-quota-radar") $SkillDest
Write-Host "Installed plugin to $PluginDest" -ForegroundColor Green
Write-Host "Installed skill  to $SkillDest" -ForegroundColor Green

Write-Host "`nRunning doctor check..." -ForegroundColor Cyan
python (Join-Path $SkillDest "scripts\doctor.py")
