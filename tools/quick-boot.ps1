# Developer tool: start the offline client straight in a map with bots, without menus or server.
#   .\tools\quick-boot.ps1 -Map Watts -Mode CTF -Bots 7 -Difficulty 2
# Run the launcher once first; it creates the offline exe and the list of maps and modes.
# The game ignores a map on its command line, so this writes it to the PWND user config.
# The launcher removes those settings again the next time it starts.
param(
    [string]$Map = 'NeoNY',              # a full /Game/ path, or part of the asset name: NeoNY, Holtz, WoodforkPrime, OldSchool, Oregon, Watts...
    [string]$Mode = 'Deathmatch',        # Deathmatch, TeamDeathmatch, Pwn, TeamPwn, CTF, KOTH, PwnBall...
    [int]$Bots = 6,
    [int]$Difficulty = 1,                # 0 Easy, 1 Medium, 2 Hard, 3 Dynamic, 4 Random, 5 Random per spawn
    [switch]$Fullscreen,
    [string]$ExtraOptions = ''           # for example '?MatchDurationSeconds=120?Name=Someone'
)
$ErrorActionPreference = 'Stop'
$data = if ($env:PWND_REVIVAL_DATA) { $env:PWND_REVIVAL_DATA } else { Join-Path $env:LOCALAPPDATA 'PWNDRevival' }
$known = Get-Content (Join-Path $data 'cache\gamedata.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$mapPath = if ($Map -like '/Game/*') { $Map } else { $known.maps.PSObject.Properties.Value | Where-Object { $_ -match "/PM_$Map(_Master)?$" } | Select-Object -First 1 }
$modePath = $known.modes.PSObject.Properties.Value | Where-Object { $_ -match "\.GameMode_(PwnZone_)?${Mode}_C$" } | Select-Object -First 1
if (!$mapPath) { throw "Unknown map $Map" }
if (!$modePath) { throw "Unknown mode $Mode" }

$cfg = Join-Path $env:LOCALAPPDATA 'PWND\Saved\Config\WindowsClient'
New-Item -ItemType Directory -Force $cfg | Out-Null
function Set-IniSection($path, $section, [string[]]$lines) {
    $text = if (Test-Path $path) { [string](Get-Content $path -Raw) } else { '' }
    $text = [regex]::Replace($text, '(?ms)^\[' + [regex]::Escape($section) + '\]\r?\n.*?(?=^\[|\z)', '').TrimEnd()
    Set-Content $path ($text + "`r`n`r`n[$section]`r`n" + ($lines -join "`r`n")) -Encoding ASCII
}
Set-IniSection (Join-Path $cfg 'Engine.ini') '/Script/EngineSettings.GameMapsSettings' @(
    "GameDefaultMap=$mapPath"
    "LocalMapOptions=?game=${modePath}?bAllowReplacementPlayerBots=true?PlayerBotAutoFillSize=${Bots}?PlayerBotDifficulty=${Difficulty}$ExtraOptions"
    "GlobalDefaultGameMode=$modePath")
$botLines = "PlayerBotAutoFillSize=$Bots", "PlayerBotDifficulty=$Difficulty", 'bAllowReplacementPlayerBots=True'
Set-IniSection (Join-Path $cfg 'Game.ini') '/Script/PWND.PwndGameMode' $botLines
Set-IniSection (Join-Path $cfg 'Game.ini') $modePath $botLines

# the launcher's setup knows where the game is
$game = (& python (Join-Path $PSScriptRoot '..\backend\pwnd_backend.py') where) -replace '^GAME ', ''
Write-Host "Starting $mapPath / $Mode with $Bots bots"
Start-Process (Join-Path $game 'PWND\Binaries\Win64\PWNDClient-Offline.exe') -ArgumentList $(if ($Fullscreen) { '-fullscreen' } else { '-windowed -ResX=1280 -ResY=720' })
