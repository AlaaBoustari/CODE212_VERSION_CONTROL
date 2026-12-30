param(
    [string]$BaseCommit = 'c7d747894ac37e52838ee0f8f7ee5e98aff93321',
    [int]$RegistryPort = 5050,
    [int]$RecipePort = 18080,
    [switch]$CommitRevisions
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
function Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$Command a echoue : $($Arguments -join ' ')" }
}
function Git-Sha {
    $sha = (& git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $sha -notmatch '^[0-9a-f]{40}$') { throw 'SHA Git invalide' }
    $sha
}
if (-not $CommitRevisions) { throw 'Relancer avec -CommitRevisions pour autoriser les trois commits Git locaux de configuration.' }
if ((& git branch --show-current).Trim() -notin @('chantier-quatre', 'feature/chantier-four')) {
    throw 'Se placer sur la branche chantier-quatre.'
}
if (@(& git status --porcelain).Count -ne 0) { throw 'Committer les modifications de code avant la demonstration.' }
$candidateCommit = Git-Sha
if ($candidateCommit -eq $BaseCommit) { throw 'La revision candidate doit differer de la revision de base.' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$run = Join-Path $root "work/chantier-four/$stamp"
New-Item -ItemType Directory -Path $run | Out-Null
Start-Transcript -Path (Join-Path $run 'demonstration.log') | Out-Null
try {
    Checked docker @('info','--format','{{.ServerVersion}}')
    $registry = 'code212-chantier4-registry'
    $existing = @(& docker ps -a --filter "name=^/$registry$" --format '{{.Names}}')
    if ($LASTEXITCODE -ne 0) { throw 'Docker indisponible' }
    if ($registry -in $existing) {
        $existingRegistry = (& docker inspect $registry | ConvertFrom-Json)[0]
        if ($existingRegistry.Config.Labels.'code212.chantier' -ne '4') { throw 'Registre non gere par cette demonstration' }
        if (-not $existingRegistry.State.Running) { Checked docker @('start',$registry) }
    } else {
        Checked docker @('run','-d','--name',$registry,'--label','code212.chantier=4','-p',"127.0.0.1:${RegistryPort}:5000",'registry:2')
    }
    $registryUrl = "http://127.0.0.1:$RegistryPort/v2/"
    $registryReady = $false
    for ($i=0; $i -lt 20; $i++) {
        try { if ((Invoke-WebRequest -UseBasicParsing -Uri $registryUrl -TimeoutSec 2).StatusCode -eq 200) { $registryReady=$true; break } } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $registryReady) { throw 'Registre OCI local inaccessible' }
    $image = "localhost:${RegistryPort}/code212/reservations"
    $base = Join-Path $run 'source-stable'
    New-Item -ItemType Directory -Path $base | Out-Null
    $zip = Join-Path $run 'source-stable.zip'
    Checked git @('archive','--format=zip',"--output=$zip",$BaseCommit)
    Expand-Archive -LiteralPath $zip -DestinationPath $base
    function Publish-Version([string]$Directory,[string]$Sha,[int]$Build,[string]$Name) {
        Push-Location $Directory
        try {
            Write-Host "`n=== $Name : tests Maven, SHA $Sha, build local $Build ===" -ForegroundColor Cyan
            Checked mvn @('-B','clean','verify')
            $report = Join-Path $run "$Name-resultat.json"
            @{commit=$Sha;buildNumber=$Build;passed=$true} | ConvertTo-Json -Compress | Set-Content $report -Encoding ASCII
            $meta = Join-Path $run "$Name-metadata.json"
            $tag = "${image}:$($Sha.Substring(0,12))-$stamp-$Build"
            Checked docker @('buildx','build','--push','--provenance=false','--sbom=false','--label',"org.opencontainers.image.revision=$Sha",'--label',"code212.build=$Build",'--tag',$tag,'--metadata-file',$meta,'.')
            $reference = "$image@$((Get-Content $meta -Raw | ConvertFrom-Json).'containerimage.digest')"
            $provenance = Join-Path $run "$Name-provenance.json"
            Checked java @('-cp','target/reservations-1.0.0.jar;target/lib/*','ma.uca.code212.projets.Projets','provenance',$Sha,"$Build",$image,$meta,$provenance)
            Checked java @('-cp','target/reservations-1.0.0.jar;target/lib/*','ma.uca.code212.projets.Projets','verifier',$provenance,$Sha,"$Build",$reference)
            @{Name=$Name;Sha=$Sha;Build=$Build;Result=$report;Provenance=$provenance;Reference=$reference}
        } finally { Pop-Location }
    }
    $stable = Publish-Version $base $BaseCommit 1 'stable'
    $candidate = Publish-Version $root $candidateCommit 2 'candidate'
    function Propose($Version) {
        $file = Join-Path $run "$($Version.Name)-reservations.yaml"
        Checked java @('-cp','target/reservations-1.0.0.jar;target/lib/*','ma.uca.code212.projets.Projets','preparer-recette',$Version.Result,$Version.Provenance,$Version.Sha,"$($Version.Build)",$Version.Reference,$file)
        $file
    }
    $stableFile = Propose $stable
    $candidateFile = Propose $candidate
    $manifest = Join-Path $root 'gitops/recette/reservations.yaml'
    function Integrate([string]$File,[string]$Message,[string]$Step) {
        Copy-Item -LiteralPath $File -Destination $manifest
        Checked git @('add','--','gitops/recette/reservations.yaml')
        & git diff --cached --quiet -- gitops/recette/reservations.yaml
        switch ($LASTEXITCODE) {
            0 { Write-Host 'Manifeste deja integre dans la revision courante.' }
            1 { Checked git @('commit','-m',$Message) }
            default { throw 'Impossible de comparer le manifeste GitOps.' }
        }
        $revision = Git-Sha
        Write-Host "`n=== RECETTE $Step | revision Git $revision ===" -ForegroundColor Cyan
        & (Join-Path $PSScriptRoot 'recette-locale.ps1') -Manifest $manifest -ConfigurationRevision $revision -Evidence (Join-Path $run "$Step-recette.json") -Port $RecipePort
        $revision
    }
    $revStable = Integrate $stableFile 'gitops(recette): integrer la version stable verifiee' '01-stable'
    $revCandidate = Integrate $candidateFile 'gitops(recette): promouvoir la candidate verifiee' '02-candidate'
    $revRollback = Integrate $stableFile 'gitops(recette): restaurer le digest stable' '03-rollback'
    & git diff $revStable $revCandidate -- gitops/recette/reservations.yaml | Set-Content (Join-Path $run 'promotion.diff') -Encoding UTF8
    & git diff $revCandidate $revRollback -- gitops/recette/reservations.yaml | Set-Content (Join-Path $run 'rollback.diff') -Encoding UTF8
    & git log -3 --oneline -- gitops/recette/reservations.yaml | Set-Content (Join-Path $run 'revisions.txt') -Encoding UTF8
    $p1 = Get-Content (Join-Path $run '01-stable-recette.json') -Raw | ConvertFrom-Json
    $p2 = Get-Content (Join-Path $run '02-candidate-recette.json') -Raw | ConvertFrom-Json
    $p3 = Get-Content (Join-Path $run '03-rollback-recette.json') -Raw | ConvertFrom-Json
    if ($p1.observedImage -eq $p2.observedImage -or $p1.observedImage -ne $p3.observedImage -or $p1.observedImageId -ne $p3.observedImageId) { throw 'Le rollback ne restaure pas exactement la version stable' }
    Write-Host "`n=== VALIDATION CHANTIER 4 : PROMOTION ET ROLLBACK ===" -ForegroundColor Green
    foreach ($p in @($p1,$p2,$p3)) { Write-Host "Revision config : $($p.configurationRevision)`nImage observee : $($p.observedImage)`n/health : HTTP $($p.httpStatus) $($p.response) | $($p.state)`n" }
    Write-Host "Preuves : $run" -ForegroundColor Green
} finally { Stop-Transcript | Out-Null }
