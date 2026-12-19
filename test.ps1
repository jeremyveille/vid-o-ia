<#
.SYNOPSIS
    Script de vérification complète de l'environnement Vidéo IA pour Google Antigravity.
.DESCRIPTION
    Contrôle automatiquement :
    1. Les outils CLI (Git, Node.js, npm, FFmpeg, FFprobe, yt-dlp, HyperFrames, Chrome)
    2. L'environnement Python (.venv), Playwright (+ lancement Chromium headless) et rea-video
    3. Les 7 familles de skills Antigravity (dans ~\.gemini\config\skills et .\.agents\skills)
    4. La configuration et la réponse protocole MCP (initialize + tools/list) de flow-mcp
    5. Optionnellement (-RunRenderTest) : création, lint et rendu MP4 réel d'un projet HyperFrames
#>
[CmdletBinding()]
param(
    [switch]$RunRenderTest
)

$ErrorActionPreference = "Continue"
$WorkspaceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPy       = Join-Path $WorkspaceDir ".venv\Scripts\python.exe"
$VenvRea      = Join-Path $WorkspaceDir ".venv\Scripts\rea-video.exe"
$FlowEntry    = Join-Path $env:USERPROFILE "flow-mcp\dist\index.js"
$Passed       = 0
$Failed       = 0

function Check-Item {
    param([string]$Name, [scriptblock]$Test)
    try {
        $result = & $Test
        if ($result -eq $false) {
            Write-Host "  [FAIL] $Name" -ForegroundColor Red
            $script:Failed++
        } else {
            Write-Host "  [PASS] $Name — $result" -ForegroundColor Green
            $script:Passed++
        }
    } catch {
        Write-Host "  [FAIL] $Name — $($_.Exception.Message)" -ForegroundColor Red
        $script:Failed++
    }
}

Write-Host "`n=== 1. Outils CLI de base ===" -ForegroundColor Cyan
Check-Item "Git"         { (git --version) }
Check-Item "Node.js"     { (node --version) }
Check-Item "npm"         { (npm --version) }
Check-Item "FFmpeg"      { (ffmpeg -version | Select-Object -First 1) }
Check-Item "FFprobe"     { (ffprobe -version | Select-Object -First 1) }
Check-Item "yt-dlp"      { (yt-dlp --version) }
Check-Item "HyperFrames" { (hyperframes --version) }
Check-Item "Google Chrome" {
    if (Test-Path "C:\Program Files\Google\Chrome\Application\chrome.exe") { "C:\Program Files\Google\Chrome\Application\chrome.exe" } else { $false }
}

Write-Host "`n=== 2. Environnement Python (.venv), Playwright & REA Video ===" -ForegroundColor Cyan
Check-Item "Python .venv" {
    if (Test-Path $VenvPy) { & $VenvPy --version } else { $false }
}
Check-Item "rea-video CLI" {
    if (Test-Path $VenvRea) {
        $allOut = & $VenvRea --help 2>&1
        $code = $LASTEXITCODE
        $first = ($allOut | Select-Object -First 1)
        if ($code -eq 0 -and "$first" -match "usage: rea-video") { "CLI fonctionnel ($first)" } else { $false }
    } else { $false }
}
Check-Item "Playwright Chromium headless" {
    $res = & $VenvPy -c "from playwright.sync_api import sync_playwright; p = sync_playwright().start(); b = p.chromium.launch(headless=True); pg = b.new_page(); pg.set_content('<h1>OK</h1>'); t = pg.locator('h1').inner_text(); b.close(); p.stop(); print(t)" 2>&1
    if ($LASTEXITCODE -eq 0 -and "$res".Trim() -eq "OK") { "Chromium headless OK" } else { throw "$res" }
}

Write-Host "`n=== 3. Skills Antigravity (global + workspace) ===" -ForegroundColor Cyan
$requiredSkills = @(
    "hyperframes",
    "hyperframes-cli",
    "reverse-any-video",
    "threejs-fundamentals",
    "threejs-animation",
    "shot-director",
    "still-to-film",
    "webapp-testing",
    "rea-video",
    "watch",
    "remotion-best-practices"
)

foreach ($sk in $requiredSkills) {
    Check-Item "Skill '$sk'" {
        $g = Join-Path $env:USERPROFILE ".gemini\config\skills\$sk\SKILL.md"
        $l = Join-Path $WorkspaceDir ".agents\skills\$sk\SKILL.md"
        if ((Test-Path $g) -and (Test-Path $l)) { "Global + Projet OK" } else { $false }
    }
}

Write-Host "`n=== 4. Serveur MCP Google Flow (flow-mcp) ===" -ForegroundColor Cyan
Check-Item "flow-mcp build" {
    if (Test-Path $FlowEntry) { $FlowEntry } else { $false }
}
Check-Item "mcp_config.json (Antigravity)" {
    $c1 = Get-Content (Join-Path $env:USERPROFILE ".gemini\config\mcp_config.json") -Raw | ConvertFrom-Json
    $c2 = Get-Content (Join-Path $env:USERPROFILE ".gemini\antigravity\mcp_config.json") -Raw | ConvertFrom-Json
    if ($c1.mcpServers.flow -and $c2.mcpServers.flow) { "Configuré dans config + antigravity" } else { $false }
}
Check-Item "flow-mcp handshake MCP (initialize + tools/list)" {
    $tmpProbe = Join-Path $env:TEMP "flow-mcp-probe-$PID.cjs"
    $nodeScript = @'
const { spawn } = require("child_process");
const child = spawn(process.execPath, [process.argv[2]], { stdio: ["pipe", "pipe", "pipe"] });
let buf = "";
const timer = setTimeout(() => { child.kill(); console.error("TIMEOUT"); process.exit(2); }, 10000);
child.stdout.on("data", (d) => {
  buf += d.toString();
  const lines = buf.split("\n");
  buf = lines.pop();
  for (const line of lines) {
    if (!line.trim()) continue;
    try {
      const msg = JSON.parse(line);
      if (msg.id === 1) {
        child.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
        child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }) + "\n");
      } else if (msg.id === 2 && msg.result && Array.isArray(msg.result.tools)) {
        console.log("TOOLS_COUNT=" + msg.result.tools.length);
        clearTimeout(timer);
        child.kill();
        process.exit(0);
      }
    } catch {}
  }
});
child.stdin.write(JSON.stringify({
  jsonrpc: "2.0",
  id: 1,
  method: "initialize",
  params: { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "test", version: "1.0" } }
}) + "\n");
'@
    try {
        [System.IO.File]::WriteAllText($tmpProbe, $nodeScript, (New-Object System.Text.UTF8Encoding $false))
        $out = & node $tmpProbe $FlowEntry 2>&1
        $code = $LASTEXITCODE
    } finally {
        Remove-Item -Force -ErrorAction SilentlyContinue $tmpProbe
    }
    if ($code -eq 0 -and "$out" -match "TOOLS_COUNT=(\d+)") {
        "MCP opérationnel ($($Matches[1]) outils exposés)"
    } else {
        throw "Échec handshake MCP (code $code) : $out"
    }
}

if ($RunRenderTest) {
    Write-Host "`n=== 5. Test de rendu vidéo réel (HyperFrames -> MP4) ===" -ForegroundColor Cyan
    $demoDir = Join-Path $WorkspaceDir "demo-hyperframes"
    $outMp4  = Join-Path $demoDir "demo-output.mp4"
    Check-Item "HyperFrames init + lint + render MP4" {
        if (-not (Test-Path (Join-Path $demoDir "index.html"))) {
            hyperframes init $demoDir | Out-Null
        }
        Push-Location $demoDir
        hyperframes lint | Out-Null
        hyperframes render -o $outMp4 | Out-Null
        Pop-Location
        if (Test-Path $outMp4) {
            $sizeKB = [math]::Round((Get-Item $outMp4).Length / 1KB, 1)
            $probe = ffprobe -v error -select_streams v:0 -show_entries stream=width,height,codec_name -of csv=p=0 $outMp4
            "MP4 généré ($sizeKB Ko, stream: $probe)"
        } else { $false }
    }
}

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "Résultat : $Passed réussis, $Failed échoués" -ForegroundColor $(if ($Failed -eq 0) { "Green" } else { "Red" })
if ($Failed -gt 0) { exit 1 } else { exit 0 }
