# apply.ps1 - put downloaded files where they belong, once and for all.
#
#     cd C:\dev\vitalue
#     .\apply.ps1
#
# Looks in Downloads for anything named vitalue-*.zip, plus any loose .tsx, .ts,
# .py, .sql or .ps1 file downloaded in the last day, and places each one into this
# project at the correct path. Then tells you exactly what it did.
#
# Why this exists: every file arrives in Downloads and has to be hand-placed, and a
# file put one folder too deep looks identical to a file that did not work. That has
# cost two evenings. The computer can do the placing, and it does not get tired.
#
# Nothing is guessed. A file whose destination is ambiguous is reported and skipped,
# never dropped somewhere plausible.
#
# ASCII only, deliberately. Windows PowerShell 5.1 reads a .ps1 as ANSI unless the
# file carries a BOM, so a stray em-dash in a comment is enough to break the parser
# with an error that points at the wrong line.

param(
    [string]$Downloads = "$env:USERPROFILE\Downloads",
    [int]$WithinHours = 24,
    [switch]$WhatIf
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

if (-not (Test-Path (Join-Path $root "mobile")) -or
    -not (Test-Path (Join-Path $root "backend"))) {
    Write-Host "  Run this from the vitalue folder (the one holding mobile\ and backend\)." -ForegroundColor Red
    exit 1
}

$applied = @()
$skipped = @()
$since = (Get-Date).AddHours(-$WithinHours)

# ---------------------------------------------------------------- helpers ----

function Place([string]$source, [string]$relative, [string]$why) {
    $target = Join-Path $root $relative
    $dir = Split-Path $target -Parent
    if (-not (Test-Path $dir)) {
        if ($WhatIf) { Write-Host "    would create $dir" -ForegroundColor DarkGray }
        else { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    }
    if ($WhatIf) {
        Write-Host "    would copy -> $relative" -ForegroundColor DarkGray
    } else {
        Copy-Item $source $target -Force
    }
    $script:applied += [pscustomobject]@{ File = $relative; Why = $why }
}

# Find the single existing file in the project with this name. node_modules, the
# virtual environment and git objects are excluded; a match inside those is never
# what was meant.
function FindUnique([string]$name) {
    $hits = Get-ChildItem $root -Recurse -File -Filter $name -ErrorAction SilentlyContinue |
            Where-Object {
                $_.FullName -notmatch '\\node_modules\\' -and
                $_.FullName -notmatch '\\\.venv\\' -and
                $_.FullName -notmatch '\\\.git\\' -and
                $_.FullName -notmatch '\\__pycache__\\'
            }
    return @($hits)
}

# Work out where an extracted tree belongs by what is inside it.
function RelativeFor([string]$pathInsideZip) {
    $p = $pathInsideZip -replace '\\', '/'
    if ($p -match '^(mobile|backend)/') { return $p -replace '/', '\' }
    if ($p -match '^(app|src)/.*\.(tsx|ts)$') { return "mobile\" + ($p -replace '/', '\') }
    if ($p -match '^(app|tools|tests|migrations)/') { return "backend\" + ($p -replace '/', '\') }
    if ($p -match '^[^/]+\.(ps1|md)$') { return ($p -replace '/', '\') }
    return $null
}

# ------------------------------------------------------------------- zips ----

Write-Host ""
Write-Host "  Looking in $Downloads" -ForegroundColor Cyan

$zips = @(Get-ChildItem $Downloads -Filter "vitalue-*.zip" -ErrorAction SilentlyContinue |
          Where-Object { $_.LastWriteTime -gt $since })

foreach ($zip in $zips) {
    Write-Host ""
    Write-Host "  [zip] $($zip.Name)" -ForegroundColor Yellow
    $tmp = Join-Path $env:TEMP ("vitalue-apply-" + [guid]::NewGuid().ToString("N"))
    Expand-Archive -Path $zip.FullName -DestinationPath $tmp -Force

    foreach ($item in (Get-ChildItem $tmp -Recurse -File)) {
        $inside = $item.FullName.Substring($tmp.Length + 1)
        $rel = RelativeFor $inside
        if ($rel) {
            Place $item.FullName $rel "from $($zip.Name)"
            Write-Host "    -> $rel" -ForegroundColor Green
        } else {
            $skipped += "$inside (inside $($zip.Name)) : could not tell where it belongs"
        }
    }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

# ------------------------------------------------------------ loose files ----

$loose = @(Get-ChildItem $Downloads -File -ErrorAction SilentlyContinue |
           Where-Object {
               $_.LastWriteTime -gt $since -and
               $_.Extension -in ".tsx", ".ts", ".py", ".sql", ".ps1"
           })

foreach ($file in $loose) {
    if ($file.Name -eq "apply.ps1") { continue }
    $hits = FindUnique $file.Name
    if ($hits.Count -eq 1) {
        $rel = $hits[0].FullName.Substring($root.Length + 1)
        Place $file.FullName $rel "replaces the existing file"
        Write-Host ""
        Write-Host "  [file] $($file.Name) -> $rel" -ForegroundColor Green
    }
    elseif ($hits.Count -eq 0) {
        $skipped += "$($file.Name) : no file of that name exists in the project yet, so its destination is unknown"
    }
    else {
        $where = ($hits | ForEach-Object { $_.FullName.Substring($root.Length + 1) }) -join ", "
        $skipped += "$($file.Name) : more than one match ($where)"
    }
}

# ---------------------------------------------------------------- report -----

Write-Host ""
Write-Host "  ----------------------------------------------------------" -ForegroundColor DarkGray
if ($applied.Count -eq 0) {
    Write-Host "  Nothing applied." -ForegroundColor Yellow
} else {
    Write-Host "  Applied $($applied.Count) file(s):" -ForegroundColor Green
    foreach ($a in $applied) { Write-Host "    $($a.File)" }
}

if ($skipped.Count -gt 0) {
    Write-Host ""
    Write-Host "  Skipped. Report these rather than moving them by hand:" -ForegroundColor Yellow
    foreach ($s in $skipped) { Write-Host "    $s" -ForegroundColor Yellow }
}

# A second copy of the project is the thing that caused all of this. Say so loudly.
$stale = @(
    "$env:USERPROFILE\OneDrive\Capstone-project\vitalue",
    "$env:USERPROFILE\OneDrive\Capstone-project\vitalue-OLD-do-not-use"
) | Where-Object { Test-Path $_ }

if ($stale) {
    Write-Host ""
    Write-Host "  WARNING: another copy of the project still exists:" -ForegroundColor Red
    foreach ($s in $stale) { Write-Host "    $s" -ForegroundColor Red }
    Write-Host "  Delete it once git is pushed. Two copies is what caused the confusion." -ForegroundColor Red
}

Write-Host ""
Write-Host "  Reload the app: shake the phone and choose Reload, or press r in the Expo window." -ForegroundColor Gray
Write-Host ""
