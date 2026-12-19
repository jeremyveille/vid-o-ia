<#
.SYNOPSIS
    Script de configuration idempotent de Google Antigravity pour la création vidéo IA.
.DESCRIPTION
    - Copie Cinematic Skills (shot-director et still-to-film) dans ~\.agents\skills
    - Synchronise l'ensemble des skills vers :
        * ~\.gemini\config\skills (découverte globale Antigravity)
        * <workspace>\.agents\skills (découverte projet)
    - Sauvegarde les fichiers mcp_config.json existants avant modification
    - Enregistre le serveur MCP "flow" (C:\Users\<user>\flow-mcp\dist\index.js)
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$WorkspaceDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$FlowEntry      = Join-Path $env:USERPROFILE "flow-mcp\dist\index.js"
$CinematicSrc   = Join-Path $WorkspaceDir "vendor\cinematic-skills\skills"
$CanonicalSkills = Join-Path $env:USERPROFILE ".agents\skills"
$GlobalAgySkills = Join-Path $env:USERPROFILE ".gemini\config\skills"
$LocalSkills     = Join-Path $WorkspaceDir ".agents\skills"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "  [WARN] $msg" -ForegroundColor Yellow }

Write-Step "1. Synchronisation des skills (Cinematic Skills + tous les dépôts)"
New-Item -ItemType Directory -Force $CanonicalSkills | Out-Null
New-Item -ItemType Directory -Force $GlobalAgySkills | Out-Null
New-Item -ItemType Directory -Force $LocalSkills | Out-Null

if (Test-Path $CinematicSrc) {
    foreach ($sub in @("shot-director", "still-to-film")) {
        $src = Join-Path $CinematicSrc $sub
        if (Test-Path $src) {
            Copy-Item -Recurse -Force $src (Join-Path $CanonicalSkills $sub)
            Write-Ok "Skill $sub copié dans $CanonicalSkills"
        }
    }
} else {
    Write-Warn "Dossier $CinematicSrc introuvable. Lancez d'abord .\install.ps1."
}

$skillDirs = Get-ChildItem $CanonicalSkills -Directory -ErrorAction SilentlyContinue
foreach ($dir in $skillDirs) {
    Copy-Item -Recurse -Force $dir.FullName (Join-Path $GlobalAgySkills $dir.Name)
    Copy-Item -Recurse -Force $dir.FullName (Join-Path $LocalSkills $dir.Name)
}
Write-Ok "$($skillDirs.Count) skills synchronisés vers $GlobalAgySkills et $LocalSkills"

Write-Step "2. Enregistrement du serveur MCP 'flow' dans Antigravity (avec sauvegarde)"
if (-not (Test-Path $FlowEntry)) {
    Write-Warn "Serveur Flow MCP introuvable ($FlowEntry). Lancez .\install.ps1 d'abord."
} else {
    $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $mcpConfigs = @(
        (Join-Path $env:USERPROFILE ".gemini\config\mcp_config.json"),
        (Join-Path $env:USERPROFILE ".gemini\antigravity\mcp_config.json")
    )

    foreach ($cfgPath in $mcpConfigs) {
        $cfgDir = Split-Path -Parent $cfgPath
        if (-not (Test-Path $cfgDir)) {
            New-Item -ItemType Directory -Force $cfgDir | Out-Null
        }

        if (Test-Path $cfgPath) {
            $existingRaw = Get-Content $cfgPath -Raw -Encoding UTF8
            $json = $existingRaw | ConvertFrom-Json
            if (-not $json.mcpServers) {
                $json | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{})
            }

            $alreadyConfigured = $false
            if ($json.mcpServers.PSObject.Properties.Name -contains "flow") {
                $existingFlow = $json.mcpServers.flow
                if ($existingFlow.command -eq "node" -and ($existingFlow.args -contains $FlowEntry) -and ($existingFlow.disabled -eq $false)) {
                    $alreadyConfigured = $true
                }
            }

            if ($alreadyConfigured) {
                Write-Ok "MCP 'flow' déjà configuré dans $cfgPath (aucune modification nécessaire)."
                continue
            }

            $backup = "$cfgPath.bak-$timestamp"
            Copy-Item -Force $cfgPath $backup
            Write-Ok "Sauvegarde créée : $backup"
        } else {
            $json = [pscustomobject]@{ mcpServers = [pscustomobject]@{} }
        }

        $flowObj = [pscustomobject]@{
            command  = "node"
            args     = @($FlowEntry)
            disabled = $false
        }
        if ($json.mcpServers.PSObject.Properties.Name -contains "flow") {
            $json.mcpServers.flow = $flowObj
        } else {
            $json.mcpServers | Add-Member -NotePropertyName "flow" -NotePropertyValue $flowObj
        }

        $outText = $json | ConvertTo-Json -Depth 10
        [System.IO.File]::WriteAllText($cfgPath, $outText, (New-Object System.Text.UTF8Encoding $false))
        Write-Ok "MCP 'flow' configuré dans $cfgPath"
    }
}

Write-Host "`nConfiguration terminée. Redémarrez Antigravity pour activer le serveur MCP 'flow', puis lancez .\start.ps1 -Mode FlowLogin pour vous connecter à Google Flow." -ForegroundColor Green
