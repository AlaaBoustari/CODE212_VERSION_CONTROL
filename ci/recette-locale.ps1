param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$ConfigurationRevision,
    [Parameter(Mandatory=$true)][string]$Evidence,
    [int]$Port = 18080,
    [string]$Container = 'code212-chantier4-recette'
)
$ErrorActionPreference = 'Stop'
function Docker-Checked {
    param([string[]]$Arguments)
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker a echoue : $($Arguments -join ' ')" }
}
$yaml = Get-Content -LiteralPath $Manifest -Raw
function Read-Field([string]$Pattern) {
    $m = [regex]::Matches($yaml, $Pattern, [System.Text.RegularExpressions.RegexOptions]::Multiline)
    if ($m.Count -ne 1) { throw "Champ du manifeste absent ou ambigu : $Pattern" }
    $m[0].Groups[1].Value
}
$reference = Read-Field '^\s+image: "([a-zA-Z0-9][a-zA-Z0-9.\-:/_]*@sha256:[0-9a-f]{64})"\s*$'
$sha = Read-Field '^\s+code212.ma/source-commit: "([0-9a-f]{40})"\s*$'
$build = Read-Field '^\s+code212.ma/build-number: "([0-9]+)"\s*$'
$digest = Read-Field '^\s+code212.ma/expected-digest: "(sha256:[0-9a-f]{64})"\s*$'
if (-not $reference.EndsWith("@$digest") -or $yaml -notmatch 'path: /health') { throw 'Manifeste incoherent' }
if ($ConfigurationRevision -notmatch '^[0-9a-f]{40}$') { throw 'SHA de configuration Git requis' }
$health = $null; $body = $null; $actualId = $null; $actualReference = $null; $repoDigests = @(); $state = 'DEPLOY_FAILED'; $reason = $null
try {
    Docker-Checked @('pull',$reference) | Out-Host
    $image = (Docker-Checked @('image','inspect',$reference) | ConvertFrom-Json)[0]
    $repoDigests = @($image.RepoDigests)
    if ($reference -notin $repoDigests) { throw 'Le digest tire ne correspond pas au manifeste' }
    $existing = @(Docker-Checked @('ps','-a','--filter',"name=^/$Container$",'--format','{{.Names}}'))
    if ($Container -in $existing) {
        $previous = (Docker-Checked @('inspect',$Container) | ConvertFrom-Json)[0]
        if ($previous.Config.Labels.'code212.chantier' -ne '4') { throw 'Le conteneur existant ne nous appartient pas' }
        Docker-Checked @('rm','-f',$Container) | Out-Host
    }
    Docker-Checked @('run','-d','--name',$Container,'--label','code212.chantier=4','-p',"127.0.0.1:${Port}:8080",$reference) | Out-Host
    $running = (Docker-Checked @('inspect',$Container) | ConvertFrom-Json)[0]
    $actualId = $running.Image
    $actualReference = $running.Config.Image
    if ($actualReference -ne $reference -or $actualId -ne $image.Id) { throw 'Image executee non conforme' }
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
            $health = [int]$response.StatusCode
            $body = $response.Content.Trim()
            if ($health -eq 200 -and $body -eq 'ok') { break }
        } catch { Start-Sleep -Seconds 2 }
    }
    if ($health -ne 200 -or $body -ne 'ok') { throw 'La recette /health a echoue' }
    $state = 'READY'
} catch { $reason = $_.Exception.Message }
$proof = [ordered]@{
    mode = 'recette locale Docker (sans cluster)'; configurationRevision = $ConfigurationRevision
    sourceCommit = $sha; buildNumber = [int]$build; expectedImage = $reference
    observedImage = $actualReference; observedImageId = $actualId; repoDigests = $repoDigests
    healthEndpoint = "http://127.0.0.1:$Port/health"; httpStatus = $health; response = $body
    state = $state; observedAt = [DateTimeOffset]::Now.ToString('o'); error = $reason
}
$proof | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $Evidence -Encoding UTF8
$proof | ConvertTo-Json -Depth 5 | Write-Host
if ($state -ne 'READY') { throw "DEPLOY_FAILED : $reason" }
