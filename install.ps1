# qa-lens installer and updater (Windows PowerShell 5.1+ / PowerShell 7)
#
# First install and every later update use the same command:
#   irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1 | iex
# or, from an existing install:
#   & "$HOME\.claude\skills\qa-lens\install.ps1"
# With options from the web:
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1))) -Force
#
# Options:
#   -Force     keep going when you edited files in the skill: they are stashed first
#              (get them back with: git -C <dir> stash pop)
#   -SkipDeps  do not run pip install
#   -Dir       install somewhere else (default: $HOME\.claude\skills\qa-lens)
param(
  [switch]$Force,
  [switch]$SkipDeps,
  [string]$Dir = (Join-Path $HOME ".claude\skills\qa-lens"),
  [string]$Repo = "https://github.com/wittawin-cop/qa-lens.git",
  [string]$Branch = "main",
  [string]$BackupDir = (Join-Path $HOME ".claude\skill-backups"),
  # internal: set when an older installer hands the post-install steps to this one
  [switch]$PostInstall,
  [string]$FromVersion = "none"
)
# Note: this script uses `return`, never `exit`, because `irm ... | iex` runs it inside
# the user's own shell and `exit` would close their window.
$ErrorActionPreference = "Stop"

function Write-QaLens($msg, $color = "Gray") { Write-Host "[qa-lens] $msg" -ForegroundColor $color }
function Get-QaLensVersion($path) {
  $v = Join-Path $path "VERSION"
  if (Test-Path $v) { (Get-Content $v -Raw).Trim() } else { "unknown" }
}
# Not named "Git": PowerShell names are case-insensitive, so a function called Git
# would shadow git.exe and call itself.
function Invoke-QaLensGit {
  & git.exe @args
  if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
  Write-QaLens "git is not installed. Install it from https://git-scm.com/download/win and run this again." Red
  return
}

if (-not $PostInstall) {
$isRepo = Test-Path (Join-Path $Dir ".git")

if ((Test-Path $Dir) -and -not $isRepo) {
  # An older copy made by hand: keep it as a backup OUTSIDE the skills folder,
  # otherwise Claude Code would load two skills named qa-lens.
  New-Item -ItemType Directory -Force $BackupDir | Out-Null
  $backup = Join-Path $BackupDir ("qa-lens-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
  Move-Item $Dir $backup
  Write-QaLens "Found a copy that is not a git clone; moved it to $backup" Yellow
}

if (-not (Test-Path $Dir)) {
  Write-QaLens "Installing into $Dir"
  New-Item -ItemType Directory -Force (Split-Path $Dir) | Out-Null
  Invoke-QaLensGit clone --quiet --branch $Branch $Repo $Dir
  $from = "none"
} else {
  $from = Get-QaLensVersion $Dir
  $fromCommit = (& git.exe -C $Dir rev-parse --short HEAD).Trim()
  $dirty = & git.exe -C $Dir status --porcelain
  if ($dirty) {
    if (-not $Force) {
      Write-QaLens "You changed these files in the skill, so it was not updated:" Yellow
      $dirty | ForEach-Object { Write-Host "    $_" }
      Write-QaLens "Run again with -Force to stash them first (restore with: git -C `"$Dir`" stash pop)." Yellow
      return
    }
    Invoke-QaLensGit -C $Dir stash push --include-untracked --quiet -m ("qa-lens update " + (Get-Date -Format s))
    Write-QaLens "Stashed your local changes (git -C `"$Dir`" stash pop to restore)." Yellow
  }
  Invoke-QaLensGit -C $Dir fetch --quiet origin $Branch
  $behind = (& git.exe -C $Dir rev-list --count "HEAD..origin/$Branch").Trim()
  if ($behind -eq "0") {
    Write-QaLens "Already up to date: v$from ($fromCommit)" Green
  } else {
    Write-QaLens "Updating: $behind new commit(s)"
    & git.exe -C $Dir --no-pager log --oneline "HEAD..origin/$Branch" | ForEach-Object { Write-Host "    $_" }
    Invoke-QaLensGit -C $Dir merge --ff-only --quiet "origin/$Branch"
  }
}

# Hand the rest to the installer we just pulled. PowerShell has already loaded THIS
# (possibly older) script into memory, so steps added in the new version would otherwise
# only run on the next update. Run as a script block: no execution-policy prompt.
$newInstaller = Join-Path $Dir "install.ps1"
& ([scriptblock]::Create((Get-Content $newInstaller -Raw -Encoding UTF8))) -PostInstall -FromVersion $from `
  -Dir $Dir -Repo $Repo -Branch $Branch -BackupDir $BackupDir -SkipDeps:$SkipDeps
return
}

# ---------------------------------------------------------------- post-install
$from = $FromVersion

# The /qa-lens-update command is its own skill and must sit at the top level of the
# skills folder (next to qa-lens), so it is written there on every install/update.
$cmdSrc = Join-Path $Dir "extras\qa-lens-update.md"
if (Test-Path $cmdSrc) {
  $cmdDir = Join-Path (Split-Path $Dir) "qa-lens-update"
  New-Item -ItemType Directory -Force $cmdDir | Out-Null
  Copy-Item $cmdSrc (Join-Path $cmdDir "SKILL.md") -Force
  Write-QaLens "Command /qa-lens-update is installed ($cmdDir)"
}

if (-not $SkipDeps) {
  $py = Get-Command python -ErrorAction SilentlyContinue
  if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
  if ($py) {
    Write-QaLens "Installing Python packages (playwright, python-pptx)"
    & $py.Source -m pip install --quiet --disable-pip-version-check -r (Join-Path $Dir "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Write-QaLens "pip install failed; run it by hand: python -m pip install -r `"$Dir\requirements.txt`"" Red }
  } else {
    Write-QaLens "Python not found. Install Python 3.10+ and run: python -m pip install -r `"$Dir\requirements.txt`"" Yellow
  }
}

$to = Get-QaLensVersion $Dir
$toCommit = (& git.exe -C $Dir rev-parse --short HEAD).Trim()
Write-QaLens "qa-lens v$to ($toCommit) is ready in $Dir" Green
if ($from -ne "none" -and $from -ne $to) { Write-QaLens "Updated from v$from. See CHANGELOG.md for what changed." Green }
Write-QaLens "Start a new Claude Code session so it loads this version."
