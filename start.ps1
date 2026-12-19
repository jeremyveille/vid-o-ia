<#
.SYNOPSIS
    Script de lancement de l'environnement Vidéo IA (HyperFrames Studio, Flow Studio, Connexion Flow, Shell).
.PARAMETER Mode
    - Studio     : Lance HyperFrames Studio (prévisualisation et timeline interactive) dans un projet
    - FlowLogin  : Ouvre Chrome dédié pour se connecter une fois à votre compte Google Flow
    - FlowStudio : Lance le panneau de contrôle web local Flow Studio (http://127.0.0.1:8787)
    - Shell      : Active l'environnement Python (.venv) et affiche les commandes utiles
.PARAMETER ProjectDir
    Dossier du projet HyperFrames à prévisualiser (par défaut : .\demo-hyperframes).
#>
[CmdletBinding()]
param(
    [ValidateSet("Studio", "FlowLogin", "FlowStudio", "Shell")]
    [string]$Mode = "Shell",
    [string]$ProjectDir = ""
)

$ErrorActionPreference = "Stop"
$WorkspaceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FlowMcpDir   = Join-Path $env:USERPROFILE "flow-mcp"
$VenvActivate = Join-Path $WorkspaceDir ".venv\Scripts\Activate.ps1"

if ([string]::IsNullOrWhiteSpace($ProjectDir)) {
    $ProjectDir = Join-Path $WorkspaceDir "demo-hyperframes"
}

switch ($Mode) {
    "Studio" {
        if (-not (Test-Path $ProjectDir)) {
            Write-Host "Projet introuvable : $ProjectDir. Création d'un projet HyperFrames..." -ForegroundColor Yellow
            hyperframes init $ProjectDir
        }
        Write-Host "Lancement de HyperFrames Studio sur $ProjectDir ..." -ForegroundColor Cyan
        Push-Location $ProjectDir
        hyperframes preview
        Pop-Location
    }
    "FlowLogin" {
        if (-not (Test-Path $FlowMcpDir)) {
            throw "flow-mcp introuvable dans $FlowMcpDir. Exécutez .\install.ps1 d'abord."
        }
        Write-Host "Ouverture de Chrome dédié pour la connexion à Google Flow..." -ForegroundColor Cyan
        Write-Host "Connectez-vous manuellement à votre compte Google puis ouvrez ou créez un projet Flow." -ForegroundColor Yellow
        Push-Location $FlowMcpDir
        npm run login
        Pop-Location
    }
    "FlowStudio" {
        if (-not (Test-Path $FlowMcpDir)) {
            throw "flow-mcp introuvable dans $FlowMcpDir. Exécutez .\install.ps1 d'abord."
        }
        Write-Host "Lancement de Flow Studio sur http://127.0.0.1:8787 ..." -ForegroundColor Cyan
        Push-Location $FlowMcpDir
        npm run studio
        Pop-Location
    }
    "Shell" {
        if (Test-Path $VenvActivate) {
            & $VenvActivate
        }
        Write-Host "=== Environnement Vidéo IA (Google Antigravity) prêt ===" -ForegroundColor Green
        Write-Host "Dossier de travail : $WorkspaceDir"
        Write-Host "Commandes rapides :"
        Write-Host "  .\start.ps1 -Mode Studio       # Ouvrir HyperFrames Studio (timeline locale)"
        Write-Host "  .\start.ps1 -Mode FlowLogin    # Se connecter à Google Flow (une seule fois)"
        Write-Host "  .\start.ps1 -Mode FlowStudio   # Ouvrir Flow Studio (http://127.0.0.1:8787)"
        Write-Host "  .\test.ps1                     # Vérifier tous les composants"
        Write-Host "  hyperframes init mon-projet    # Créer un nouveau projet vidéo"
        Write-Host "  yt-dlp <URL>                   # Télécharger une vidéo de référence"
        Write-Host "  rea-video --help               # Rétro-ingénierie vidéo (VIDEO.md)"
    }
}
