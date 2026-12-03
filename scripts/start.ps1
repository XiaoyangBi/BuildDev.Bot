Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $ProjectRoot 'backend'
$Desktop = Join-Path $ProjectRoot 'desktop'
$VirtualEnvironment = Join-Path $Backend '.venv'
$Python = Join-Path $VirtualEnvironment 'Scripts\python.exe'
$Pip = Join-Path $VirtualEnvironment 'Scripts\pip.exe'
$NodeModules = Join-Path $Desktop 'node_modules'
$EnvironmentFile = Join-Path $Backend '.env'
$EnvironmentExample = Join-Path $Backend '.env.example'

if (-not (Test-Path -LiteralPath $EnvironmentFile) -and (Test-Path -LiteralPath $EnvironmentExample)) {
  Copy-Item -LiteralPath $EnvironmentExample -Destination $EnvironmentFile
  Write-Host '[BuildDev.Bot] Created backend\.env from .env.example. You may configure the model in the app or edit this file.'
}

function Invoke-CheckedCommand {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(Mandatory = $true)][string[]]$Arguments,
    [Parameter(Mandatory = $true)][string]$FailureMessage
  )

  & $FilePath @Arguments
  if ($LASTEXITCODE -ne 0) {
    throw "$FailureMessage (exit code: $LASTEXITCODE)"
  }
}

function Resolve-PythonCommand {
  $PyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
  if ($PyLauncher) {
    foreach ($Minor in @('3.13', '3.12', '3.11')) {
      & $PyLauncher.Source "-$Minor" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) {
        return @{ FilePath = $PyLauncher.Source; PrefixArgs = @("-$Minor"); Label = "Python $Minor (py launcher)" }
      }
    }
  }
  foreach ($Candidate in @('python.exe', 'python3.exe')) {
    $Cmd = Get-Command $Candidate -ErrorAction SilentlyContinue
    if ($Cmd) {
      & $Cmd.Source -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) {
        $Ver = (& $Cmd.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')").Trim()
        return @{ FilePath = $Cmd.Source; PrefixArgs = @(); Label = "Python $Ver ($($Cmd.Source))" }
      }
    }
  }
  throw 'Python 3.11 or newer was not found. Install Python 3.11+ (with py launcher or PATH enabled) and try again.'
}

if (-not (Test-Path -LiteralPath $Python) -or -not (Test-Path -LiteralPath $Pip)) {
  $ResolvedPython = Resolve-PythonCommand
  if (Test-Path -LiteralPath $VirtualEnvironment) {
    Write-Host '[BuildDev.Bot] Removing the incomplete Python environment...'
    try {
      Remove-Item -LiteralPath $VirtualEnvironment -Recurse -Force
    } catch {
      throw "Cannot remove the incomplete Python environment. Close programs using this project and run this script again. Details: $($_.Exception.Message)"
    }
  }

  Write-Host "[BuildDev.Bot] Creating virtual environment with $($ResolvedPython.Label)..."
  Invoke-CheckedCommand -FilePath $ResolvedPython.FilePath `
    -Arguments ($ResolvedPython.PrefixArgs + @('-m', 'venv', $VirtualEnvironment)) `
    -FailureMessage 'Failed to create the Python virtual environment.'

  if (-not (Test-Path -LiteralPath $Python) -or -not (Test-Path -LiteralPath $Pip)) {
    throw 'Python reported success, but the virtual environment is incomplete. Repair or reinstall Python 3.11+ and try again.'
  }
}

# Check for dependencies without importing missing modules: Windows PowerShell 5
# treats a Python traceback on stderr as a terminating error under Stop.
& $Python -c "import importlib.util, sys; sys.exit(not all(importlib.util.find_spec(name) for name in ('fastapi', 'uvicorn')))"
$BackendDependenciesReady = $LASTEXITCODE -eq 0
if (-not $BackendDependenciesReady) {
  Write-Host '[BuildDev.Bot] Installing backend dependencies...'
  Invoke-CheckedCommand -FilePath $Python `
    -Arguments @('-m', 'pip', 'install', '-r', (Join-Path $Backend 'requirements.txt')) `
    -FailureMessage 'Failed to install backend dependencies.'
}

$NpmCommand = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
if (-not $NpmCommand) {
  throw 'npm.cmd was not found. Install Node.js 20 or newer and reopen PowerShell.'
}

$RequiredDesktopFiles = @(
  (Join-Path $NodeModules '.bin\concurrently.cmd'),
  (Join-Path $NodeModules '.bin\vite.cmd'),
  (Join-Path $NodeModules 'electron\dist\electron.exe')
)
$DesktopDependenciesReady = $true
foreach ($RequiredFile in $RequiredDesktopFiles) {
  if (-not (Test-Path -LiteralPath $RequiredFile)) {
    $DesktopDependenciesReady = $false
    break
  }
}

if (-not $DesktopDependenciesReady) {
  Write-Host '[BuildDev.Bot] Desktop dependencies are missing or incomplete.'
  if (Test-Path -LiteralPath $NodeModules) {
    Write-Host '[BuildDev.Bot] Removing the incomplete node_modules directory...'
    try {
      Remove-Item -LiteralPath $NodeModules -Recurse -Force
    } catch {
      throw "Cannot remove the incomplete node_modules directory. Close Electron, Node.js, editors, and terminals using this project, then run this script again. Details: $($_.Exception.Message)"
    }
  }

  $PreviousElectronMirror = $env:ELECTRON_MIRROR
  if ([string]::IsNullOrWhiteSpace($PreviousElectronMirror)) {
    $env:ELECTRON_MIRROR = 'https://npmmirror.com/mirrors/electron/'
    Write-Host '[BuildDev.Bot] Using the Electron download mirror for this installation.'
  }

  try {
    Invoke-CheckedCommand -FilePath $NpmCommand.Source `
      -Arguments @('--prefix', $Desktop, 'ci', '--no-audit', '--no-fund') `
      -FailureMessage 'Failed to install desktop dependencies. Check the network connection and run the script again.'
  } finally {
    if ([string]::IsNullOrWhiteSpace($PreviousElectronMirror)) {
      Remove-Item Env:\ELECTRON_MIRROR -ErrorAction SilentlyContinue
    } else {
      $env:ELECTRON_MIRROR = $PreviousElectronMirror
    }
  }

  foreach ($RequiredFile in $RequiredDesktopFiles) {
    if (-not (Test-Path -LiteralPath $RequiredFile)) {
      throw "Desktop dependency installation completed but a required file is still missing: $RequiredFile"
    }
  }
}

Write-Host '[BuildDev.Bot] Starting backend and desktop application...'
$HostProcess = Start-Process -FilePath $Python `
  -ArgumentList '-m', 'kore_next.server' `
  -WorkingDirectory $Backend `
  -WindowStyle Hidden `
  -PassThru

try {
  Invoke-CheckedCommand -FilePath $NpmCommand.Source `
    -Arguments @('--prefix', $Desktop, 'run', 'electron:dev') `
    -FailureMessage 'The desktop application exited with an error.'
} finally {
  if (-not $HostProcess.HasExited) {
    Stop-Process -Id $HostProcess.Id -ErrorAction SilentlyContinue
  }
}
