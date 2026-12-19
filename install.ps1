<#
.SYNOPSIS
    Script d'installation idempotent de l'environnement Vidéo IA pour Google Antigravity.
.DESCRIPTION
    Reproduit intégralement l'installation du tutoriel YouTube d'Alejavi Rivera
    ("Google acaba de Cambiar los VÍDEOS GRATIS con Antigravity", https://youtu.be/whXvNH1cXv4) :
    - Vérification de Node.js, Git, FFmpeg, Chrome et Python 3.10+
    - Installation de yt-dlp (via WinGet)
    - Installation globale de HyperFrames CLI (npm)
    - Création d'un environnement virtuel Python (.venv) avec Playwright (+ Chromium) et rea-video
    - Installation des 7 dépôts de skills Antigravity (HyperFrames, Three.js, Cinematic Skills,
      Webapp-Testing, REA Video, Watch, Remotion)
    - Clonage et compilation de Flow MCP (GTAI-1/flow-mcp) dans C:\Users\<user>\flow-mcp
.PARAMETER Update
    Force la mise à jour des composants déjà installés (git pull / npm update / skills refresh).
#>
[CmdletBinding()]
param(
    [switch]$Update
)

$ErrorActionPreference = "Stop"
$WorkspaceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FlowMcpDir   = Join-Path $env:USERPROFILE "flow-mcp"
$VendorDir    = Join-Path $WorkspaceDir "vendor"
$VenvDir      = Join-Path $WorkspaceDir ".venv"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "  [WARN] $msg" -ForegroundColor Yellow }

function Find-RealPython {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return $p }
    }
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) {
        $resolved = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($resolved -and (Test-Path $resolved)) { return $resolved.Trim() }
    }
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd -and ($pythonCmd.Source -notlike "*WindowsApps*")) {
        return $pythonCmd.Source
    }
    return $null
}

Write-Step "1. Vérification des prérequis système (Git, Node.js, FFmpeg, Chrome)"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Warn "Git introuvable — installation via WinGet..."
    winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements --silent
} else {
    Write-Ok "Git présent : $(git --version)"
}

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Warn "Node.js introuvable — installation via WinGet..."
    winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements --silent
} else {
    Write-Ok "Node.js présent : $(node --version) / npm $(npm --version)"
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warn "FFmpeg introuvable — installation via WinGet..."
    winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements --silent
} else {
    Write-Ok "FFmpeg présent : $((ffmpeg -version | Select-Object -First 1))"
}

if (Test-Path "C:\Program Files\Google\Chrome\Application\chrome.exe") {
    Write-Ok "Google Chrome présent."
} else {
    Write-Warn "Google Chrome introuvable dans C:\Program Files\Google\Chrome. Installez Chrome pour HyperFrames et Flow MCP."
}

Write-Step "2. Installation de yt-dlp (téléchargement de vidéos de référence)"
if (-not (Get-Command yt-dlp -ErrorAction SilentlyContinue) -or $Update) {
    winget install -e --id yt-dlp.yt-dlp --accept-source-agreements --accept-package-agreements --silent
    Write-Ok "yt-dlp installé/mis à jour."
} else {
    Write-Ok "yt-dlp déjà installé : $(yt-dlp --version)"
}

Write-Step "3. Installation de HyperFrames CLI"
if (-not (Get-Command hyperframes -ErrorAction SilentlyContinue) -or $Update) {
    npm install -g hyperframes
    Write-Ok "HyperFrames installé : $(hyperframes --version)"
} else {
    Write-Ok "HyperFrames déjà installé : $(hyperframes --version)"
}

Write-Step "4. Environnement Python dédié (.venv) : Playwright + rea-video"
$PythonExe = Find-RealPython
if (-not $PythonExe) {
    Write-Warn "Python 3.10+ introuvable — installation de Python 3.12 via WinGet..."
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements --silent
    $PythonExe = Find-RealPython
}
if (-not $PythonExe) {
    throw "Impossible de localiser Python 3.10+. Installez Python 3.12 puis relancez install.ps1."
}
Write-Ok "Python détecté : $PythonExe ($(& $PythonExe --version))"

if (-not (Test-Path (Join-Path $VenvDir "Scripts\python.exe"))) {
    & $PythonExe -m venv $VenvDir
    Write-Ok "Environnement virtuel créé dans $VenvDir"
} else {
    Write-Ok "Environnement virtuel déjà présent : $VenvDir"
}

$VenvPip = Join-Path $VenvDir "Scripts\pip.exe"
$VenvPy  = Join-Path $VenvDir "Scripts\python.exe"
$VenvPw  = Join-Path $VenvDir "Scripts\playwright.exe"

$hasRea = & $VenvPy -c "import rea_video" 2>$null; $reaOk = ($LASTEXITCODE -eq 0)
$hasPw  = & $VenvPy -c "import playwright" 2>$null; $pwOk = ($LASTEXITCODE -eq 0)

if (-not $reaOk -or -not $pwOk -or $Update) {
    & $VenvPy -m pip install --upgrade pip | Out-Null
    & $VenvPip install playwright "git+https://github.com/JuneYaooo/rea-video.git"
    Write-Ok "Playwright et rea-video installés dans .venv"
} else {
    Write-Ok "Playwright et rea-video déjà installés dans .venv"
}

$pwBrowserCheck = Get-ChildItem "$env:LOCALAPPDATA\ms-playwright\chromium-*" -ErrorAction SilentlyContinue
if (-not $pwBrowserCheck -or $Update) {
    & $VenvPw install chromium
    Write-Ok "Chromium Playwright installé."
} else {
    Write-Ok "Chromium Playwright déjà présent : $($pwBrowserCheck[0].Name)"
}

Write-Step "5. Installation des 7 dépôts de Skills Antigravity"
$skillRepos = @(
    @{ Name = "HyperFrames";    Check = "hyperframes";          Args = @("-y", "skills", "add", "heygen-com/hyperframes", "-g", "-a", "antigravity", "-y") },
    @{ Name = "Three.js";       Check = "threejs-fundamentals"; Args = @("-y", "skills", "add", "cloudai-x/threejs-skills", "-g", "-a", "antigravity", "-y") },
    @{ Name = "Webapp Testing"; Check = "webapp-testing";       Args = @("-y", "skills", "add", "anthropics/skills", "--skill", "webapp-testing", "-g", "-a", "antigravity", "-y") },
    @{ Name = "REA Video";      Check = "rea-video";            Args = @("-y", "skills", "add", "JuneYaooo/rea-video", "-g", "-a", "antigravity", "-y") },
    @{ Name = "Watch";          Check = "watch";                Args = @("-y", "skills", "add", "bradautomates/claude-video", "--skill", "watch", "-g", "-a", "antigravity", "-y") },
    @{ Name = "Remotion";       Check = "remotion-best-practices"; Args = @("-y", "skills", "add", "remotion-dev/skills", "-g", "-a", "antigravity", "-y") }
)

foreach ($repo in $skillRepos) {
    $dest = Join-Path $env:USERPROFILE (".agents\skills\" + $repo.Check)
    if (-not (Test-Path $dest) -or $Update) {
        Write-Host "  Installation des skills $($repo.Name)..."
        & npx @($repo.Args)
    } else {
        Write-Ok "Skills $($repo.Name) déjà présents ($dest)"
    }
}

# Cinematic Skills (installation directe par git clone — recommandé par son README)
New-Item -ItemType Directory -Force $VendorDir | Out-Null
$CinematicDir = Join-Path $VendorDir "cinematic-skills"
if (-not (Test-Path $CinematicDir)) {
    git clone --depth 1 https://github.com/AustinZ21/cinematic-skills.git $CinematicDir
    Write-Ok "Cinematic Skills cloné dans $CinematicDir"
} elseif ($Update) {
    Push-Location $CinematicDir
    git pull --ff-only
    Pop-Location
    Write-Ok "Cinematic Skills mis à jour."
} else {
    Write-Ok "Cinematic Skills déjà cloné dans $CinematicDir"
}

Write-Step "6. Installation et compilation de Flow MCP (GTAI-1/flow-mcp)"
if (-not (Test-Path $FlowMcpDir)) {
    git clone https://github.com/GTAI-1/flow-mcp.git $FlowMcpDir
    Write-Ok "flow-mcp cloné dans $FlowMcpDir"
} elseif ($Update) {
    Push-Location $FlowMcpDir
    git pull --ff-only
    Pop-Location
    Write-Ok "flow-mcp mis à jour."
} else {
    Write-Ok "flow-mcp déjà présent dans $FlowMcpDir"
}

if (-not (Test-Path (Join-Path $FlowMcpDir "dist\index.js")) -or $Update) {
    Push-Location $FlowMcpDir
    npm install
    npm run build
    Pop-Location
    Write-Ok "flow-mcp compilé avec succès."
} else {
    Write-Ok "flow-mcp déjà compilé ($FlowMcpDir\dist\index.js)"
}

Write-Host "`nInstallation terminée. Exécutez maintenant .\configure.ps1 puis .\test.ps1." -ForegroundColor Green
