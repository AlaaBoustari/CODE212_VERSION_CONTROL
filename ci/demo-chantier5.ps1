param(
    [int]$RegistryPort = 5051,
    [int]$StablePort = 8081,
    [int]$CandidatePort = 8082,
    [int]$DelayMs = 400
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
function Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$Command a echoue : $($Arguments -join ' ')" }
}
function Remove-Demo([string]$Name) {
    $found = @(& docker ps -a --filter "name=^/$Name$" --format '{{.Names}}')
    if ($LASTEXITCODE -ne 0) { throw 'Docker indisponible' }
    if ($Name -notin $found) { return }
    $existing = (& docker inspect $Name | ConvertFrom-Json)[0]
    if ($existing.Config.Labels.'code212.chantier' -ne '5') { throw "Le conteneur $Name n'appartient pas a cette demonstration" }
    Checked docker @('rm','-f',$Name)
}
function Wait-Http([string]$Url) {
    for ($i = 0; $i -lt 30; $i++) {
        try { if ((Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2).StatusCode -eq 200) { return } } catch { }
        Start-Sleep -Seconds 1
    }
    throw "Service inaccessible : $Url"
}
if (@(& git status --porcelain).Count -ne 0) { throw 'Committer les modifications avant la demonstration.' }
$sha = (& git rev-parse HEAD).Trim()
$run = Join-Path $root "work/chantier-five/$(Get-Date -Format 'yyyyMMdd-HHmmss')"
New-Item -ItemType Directory -Path $run | Out-Null
$registry = 'code212-chantier5-registry'
$stable = 'code212-chantier5-stable'
$candidate = 'code212-chantier5-candidate'
Start-Transcript -Path (Join-Path $run 'demonstration.log') | Out-Null
try {
    # Meme chaine que les chantiers 3 et 4 : tests, image publiee, digest, provenance verifiee.
    Checked mvn @('-B','clean','verify')
    Remove-Demo $registry
    Checked docker @('run','-d','--name',$registry,'--label','code212.chantier=5','-p',"127.0.0.1:${RegistryPort}:5000",'registry:2')
    Wait-Http "http://127.0.0.1:$RegistryPort/v2/"
    $image = "localhost:${RegistryPort}/code212/reservations"
    $meta = Join-Path $run 'image-metadata.json'
    Checked docker @('buildx','build','--push','--provenance=false','--sbom=false','--label',"org.opencontainers.image.revision=$sha",'--tag',"${image}:$sha",'--metadata-file',$meta,'.')
    $reference = "$image@$((Get-Content $meta -Raw | ConvertFrom-Json).'containerimage.digest')"
    $provenance = Join-Path $run 'provenance.json'
    $projets = @('-cp','target/reservations-1.0.0.jar;target/lib/*','ma.uca.code212.projets.Projets')
    Checked java ($projets + @('provenance',$sha,'1',$image,$meta,$provenance))
    Checked java ($projets + @('verifier',$provenance,$sha,'1',$reference))

    # Chaque cas repart de deux conteneurs neufs. Seul DELAY_MS differe entre les candidates.
    foreach ($case in @(@{Name='candidate-saine';Delay=0;Exit=0}, @{Name='candidate-degradee';Delay=$DelayMs;Exit=1})) {
        Remove-Demo $stable
        Remove-Demo $candidate
        Checked docker @('run','-d','--name',$stable,'--label','code212.chantier=5','-p',"127.0.0.1:${StablePort}:8080",$reference)
        Checked docker @('run','-d','--name',$candidate,'--label','code212.chantier=5','-e',"DELAY_MS=$($case.Delay)",'-p',"127.0.0.1:${CandidatePort}:8080",$reference)
        Wait-Http "http://127.0.0.1:$StablePort/health"
        Wait-Http "http://127.0.0.1:$CandidatePort/health"
        & python ci/canary.py --cas "$($case.Name) (DELAY_MS=$($case.Delay))" --commit $sha --port-stable $StablePort --port-candidate $CandidatePort --conteneur-stable $stable --conteneur-candidate $candidate --sortie (Join-Path $run $case.Name) | Out-Host
        if ($LASTEXITCODE -ne $case.Exit) { throw "Decision inattendue pour $($case.Name) : code $LASTEXITCODE" }
    }
    Write-Host "Preuves : $run" -ForegroundColor Green
} finally { Stop-Transcript | Out-Null }
