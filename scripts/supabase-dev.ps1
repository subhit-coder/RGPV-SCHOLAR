# Windows development only. Only the password is encrypted by Export-Clixml.
[CmdletBinding()]
param(
    [ValidateSet('Setup', 'Check', 'Serve', 'Inspect', 'Migrate', 'VerifySchema',
                 'AuthSetup', 'AuthCheck', 'VerifyAuth', 'TestEmail', 'TestLogin', 'RecoveryPage',
                 'ImportCatalog', 'VerifyCatalog', 'VerifyAdmin', 'StorageSetup',
                 'StorageBucket', 'VerifyStorage', 'WorkerCheck', 'Worker', 'ExtractOnce',
                 'VerifyExtraction', 'VerifyReview', 'IndexCheck', 'IndexOnce', 'IndexWorker',
                 'VerifyIndex', 'VerifyRetrieval', 'VerifyAnswers', 'VerifyPYQ', 'VerifyRouting',
                 'VerifyChat','VerifyVision')]
    [string]$Action = 'Check'
)

$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'Windows is required for DPAPI credential storage.'
}
if ($env:APP_ENV -and $env:APP_ENV -ne 'development') {
    throw 'Use a development terminal without a conflicting APP_ENV.'
}

$backend = Join-Path $PSScriptRoot '..\backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$directory = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'RGPV-Scholar-AI'
$file = Join-Path $directory 'development.clixml'
$apiFile = Join-Path $directory 'development-api.clixml'
$workerFile = Join-Path $directory 'development-worker.clixml'
$keyFile = Join-Path $directory 'development-publishable.clixml'
$storageFile = Join-Path $directory 'development-storage.clixml'
$runtime = $Action -in @('Serve','AuthCheck','TestEmail','TestLogin','Check','StorageBucket')
if ($runtime) { $file = $apiFile }
$workerMode = $Action -in @('Worker','ExtractOnce','WorkerCheck')
$indexMode = $Action -in @('IndexCheck','IndexOnce','IndexWorker')
if ($workerMode -or $indexMode) { $file = $workerFile }
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Install the backend dependencies as described in README.md.'
}

if ($Action -eq 'StorageSetup') {
    $Host.UI.RawUI.WindowTitle = 'RGPV Scholar AI - Development Storage Setup'
    $project = (Import-Clixml -LiteralPath $keyFile).Project
    $runtimeConfig = Import-Clixml -LiteralPath $apiFile
    if ($project -cnotmatch '^[a-z0-9]+$' -or
        ($runtimeConfig.UserName -ne "scholar_api.$project" -and
         $runtimeConfig.HostName -ne "db.$project.supabase.co")) {
        throw 'Project mismatch. Verify your local Auth and database settings.'
    }
    Write-Host 'Development project only. Settings > API Keys > Secret keys.'
    Write-Host 'Paste a dedicated server key here. Never share it in chat. Empty input cancels.'
    $secret = Read-Host 'Storage server key (masked)' -AsSecureString
    if (-not $secret.Length) { Write-Host 'Setup cancelled.'; return }
    try {
        $value = [PSCredential]::new('storage', $secret).GetNetworkCredential().Password
        if ($value -cnotmatch '^sb_secret_[A-Za-z0-9_-]{20,}$') {
            throw 'Expected a new Supabase secret key beginning with sb_secret_.'
        }
        try {
            $null = Invoke-WebRequest -UseBasicParsing -Uri "https://$project.supabase.co/storage/v1/bucket" -Headers @{apikey=$value} -TimeoutSec 12 -MaximumRedirection 0
        } catch { throw 'Storage key check failed. Check the project, key and connection.' }
        [pscustomobject]@{ Project=$project; Key=$secret } | Export-Clixml -LiteralPath $storageFile
        Write-Host 'Storage key verified and saved for this Windows account. You may close this window.'
    } finally {
        $value = $null
        $secret.Dispose()
    }
    return
}

if ($Action -eq 'RecoveryPage') {
    # This development helper needs only the public project configuration.
    $auth = Import-Clixml -LiteralPath $keyFile
    $savedKey = $env:SUPABASE_PUBLISHABLE_KEY
    $savedRef = $env:SUPABASE_PROJECT_REF
    Push-Location -LiteralPath $backend
    try {
        $env:SUPABASE_PROJECT_REF = $auth.Project
        $env:SUPABASE_PUBLISHABLE_KEY = [PSCredential]::new('publishable', $auth.Key).GetNetworkCredential().Password
        & $python -m app.auth.recovery_page
        if ($LASTEXITCODE -ne 0) { throw 'Local recovery page stopped. Check port 3000.' }
    } finally {
        [Environment]::SetEnvironmentVariable('SUPABASE_PUBLISHABLE_KEY', $savedKey, 'Process')
        [Environment]::SetEnvironmentVariable('SUPABASE_PROJECT_REF', $savedRef, 'Process')
        Pop-Location
    }
    return
}

if ($Action -eq 'AuthSetup') {
    $project = Import-Clixml -LiteralPath $file
    $ref = if ($project.HostName.EndsWith('.pooler.supabase.com')) {
        $project.UserName.Split('.')[-1]
    } else { $project.HostName.Split('.')[1] }
    if ($ref -notmatch '^[a-z0-9]+$') { throw 'Invalid project reference.' }
    Write-Host 'Supabase Dashboard > Project Settings > API Keys > Publishable key'
    Write-Host 'Use the sb_publishable_ key only. Do not enter a password or secret key.'
    $key = Read-Host 'Publishable key (hidden)' -AsSecureString
    $value = [PSCredential]::new('publishable', $key).GetNetworkCredential().Password
    if ($value -cnotmatch '^sb_publishable_[a-zA-Z0-9_-]+$') { throw 'Expected a publishable key.' }
    try {
        $settings = Invoke-RestMethod -Uri "https://$ref.supabase.co/auth/v1/settings" -Headers @{apikey=$value} -TimeoutSec 10
    } catch { throw 'Auth settings check failed. Verify the project, key and connection.' }
    if (-not $settings.external.email -or $settings.disable_signup -or $settings.mailer_autoconfirm) {
        throw 'Enable email signups and Confirm email in Supabase Auth before proceeding.'
    }
    [pscustomobject]@{ Project = $ref; Key = $key } | Export-Clixml -LiteralPath $keyFile
    Write-Host 'Auth configuration verified and saved locally. You can close this window.'
    return
}
if ($Action -eq 'Setup') {
    Write-Host 'Use only the development project. In Connect select Session pooler (5432).'
    $dbHost = (Read-Host 'Host only, without port or URI').Trim()
    $dbUser = (Read-Host 'User including project reference').Trim()
    $cert = (Read-Host 'Full path to the downloaded Supabase CA certificate').Trim().Trim('"')
    if (-not (Test-Path -LiteralPath $cert -PathType Leaf)) {
        throw 'Certificate not found. Download the CA certificate under Database Settings.'
    }
    $config = [pscustomobject]@{
        HostName = $dbHost
        UserName = $dbUser
        Certificate = (Resolve-Path -LiteralPath $cert).ProviderPath
        Password = Read-Host 'Database password (hidden)' -AsSecureString
    }
} else {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        if ($runtime -or $workerMode -or $indexMode) { throw 'Development login missing. Complete the approved migration first.' }
        throw 'No local development credentials. Run scripts\supabase-dev.ps1 -Action Setup first.'
    }
    $config = Import-Clixml -LiteralPath $file
}
if ($config.Password -isnot [SecureString] -or $config.Password.Length -eq 0) {
    throw 'A Windows-protected database password is required. Run Setup again.'
}

function Get-DevelopmentLogin([string]$Role, [string]$Path) {
    if ($config.UserName -cnotmatch '^postgres(\.|$)') { throw 'Expected development migration owner.' }
    $userName = $config.UserName -replace '^postgres(?=\.|$)', $Role
    if (-not (Test-Path -LiteralPath $Path)) {
        $bytes = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        $secret = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
        [pscustomobject]@{
            HostName = $config.HostName
            UserName = $userName
            Certificate = $config.Certificate
            Password = $secret
        } | Export-Clixml -LiteralPath $Path -NoClobber
    }
    $login = Import-Clixml -LiteralPath $Path
    if ($login.UserName -cne $userName -or $login.HostName -ne $config.HostName) {
        throw 'Saved login and migration targets differ. Verify the project first.'
    }
    return [PSCredential]::new($userName,$login.Password).GetNetworkCredential().Password
}

# Restore the calling terminal even when a probe fails or the server stops.
$keys = @('APP_ENV', 'SUPABASE_DB_HOST', 'SUPABASE_DB_USER', 'SUPABASE_DB_CA','SUPABASE_STORAGE_KEY',
          'SUPABASE_PUBLISHABLE_KEY', 'RGPV_NEW_API_PASSWORD', 'RGPV_NEW_WORKER_PASSWORD',
          'SUPABASE_DB_PASSWORD', 'RGPV_RUN_CLOUD_TESTS', 'RGPV_RUN_SCHEMA_TESTS')
$previous = @{}
foreach ($name in $keys) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
Push-Location -LiteralPath $backend
try {
    $env:APP_ENV = 'development'
    $env:SUPABASE_DB_HOST = $config.HostName
    $env:SUPABASE_DB_USER = $config.UserName
    $env:SUPABASE_DB_CA = $config.Certificate
    $env:SUPABASE_DB_PASSWORD = [PSCredential]::new(
        $config.UserName, $config.Password
    ).GetNetworkCredential().Password

    if ($runtime -and (Test-Path -LiteralPath $keyFile)) {
        $auth = Import-Clixml -LiteralPath $keyFile
        if ($config.UserName -ne "scholar_api.$($auth.Project)" -and
            $config.HostName -ne "db.$($auth.Project).supabase.co") {
            throw 'Auth key and database project mismatch. Run AuthSetup for the saved project.'
        }
        $env:SUPABASE_PUBLISHABLE_KEY = [PSCredential]::new('publishable', $auth.Key).GetNetworkCredential().Password
    }
    $env:SUPABASE_STORAGE_KEY = $null
    if (($workerMode -or $Action -in @('Serve','StorageBucket','VerifyStorage','VerifyExtraction')) -and (Test-Path -LiteralPath $storageFile)) {
        $stored = Import-Clixml -LiteralPath $storageFile
        if ($stored.Project -cnotmatch '^[a-z0-9]+$' -or
            ($config.UserName -notin @("scholar_api.$($stored.Project)", "postgres.$($stored.Project)", "scholar_worker.$($stored.Project)") -and
             $config.HostName -ne "db.$($stored.Project).supabase.co")) {
            throw 'Storage and database project mismatch.'
        }
        $env:SUPABASE_STORAGE_KEY = [PSCredential]::new('storage',$stored.Key).GetNetworkCredential().Password
    }
    if ($indexMode) {
        $options = @()
        if ($Action -eq 'IndexOnce') { $options = @('--once') }
        if ($Action -eq 'IndexCheck') { $options = @('--check') }
        & $python -m app.indexing.worker @options
        if ($LASTEXITCODE -ne 0) { throw 'Index worker failed. Check the safe status above.' }
    } elseif ($Action -eq 'VerifyVision') {
        & $python -m app.db.verify_retrieval --vision
        if ($LASTEXITCODE -ne 0) { throw 'Vision verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyChat') {
        & $python -m app.db.verify_retrieval --chat
        if ($LASTEXITCODE -ne 0) { throw 'Chat verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyRouting') {
        & $python -m app.db.verify_retrieval --routing
        if ($LASTEXITCODE -ne 0) { throw 'Routing verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyPYQ') {
        & $python -m app.db.verify_pyq
        if ($LASTEXITCODE -ne 0) { throw 'PYQ verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyAnswers') {
        & $python -m app.db.verify_retrieval --answers
        if ($LASTEXITCODE -ne 0) { throw 'Answer verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyRetrieval') {
        & $python -m app.db.verify_retrieval
        if ($LASTEXITCODE -ne 0) { throw 'Retrieval verification failed. Check safe status.' }
    } elseif ($Action -eq 'VerifyIndex') {
        & $python -m app.db.verify_index
        if ($LASTEXITCODE -ne 0) { throw 'Indexing verification failed. Check safe status.' }
    } elseif ($workerMode) {
        $options = @()
        if ($Action -eq 'ExtractOnce') { $options = @('--once') }
        if ($Action -eq 'WorkerCheck') { $options = @('--check') }
        & $python -m app.extraction.worker @options
        if ($LASTEXITCODE -ne 0) { throw 'Worker failed. Check the safe status above.' }
    } elseif ($Action -eq 'VerifyReview') {
        & $python -m app.db.verify_review
        if ($LASTEXITCODE -ne 0) { throw 'Academic review verification failed. See safe status.' }
    } elseif ($Action -eq 'VerifyExtraction') {
        & $python -m app.db.verify_extraction
        if ($LASTEXITCODE -ne 0) { throw 'Extraction verification failed. See safe status.' }
    } elseif ($Action -eq 'StorageBucket') {
        & $python -m app.storage.client
        if ($LASTEXITCODE -ne 0) { throw 'Storage bucket not verified. See safe status.' }
    } elseif ($Action -eq 'VerifyStorage') {
        & $python -m app.db.verify_storage
        if ($LASTEXITCODE -ne 0) { throw 'Storage verification failed. See safe status.' }
    } elseif ($Action -in @('AuthCheck','TestEmail','TestLogin')) {
        if ($Action -eq 'TestLogin') {
            $Host.UI.RawUI.WindowTitle = 'RGPV Scholar AI - Verified Email Login'
            & $python -m app.auth.smoke --login
        } elseif ($Action -eq 'TestEmail') {
            & $python -m app.auth.smoke --email
        } else {
            & $python -m app.auth.smoke
        }
        if ($LASTEXITCODE -ne 0) { throw 'Auth test incomplete. Check the safe status above.' }
    } elseif ($Action -eq 'ImportCatalog') {
        & $python -m app.catalog.drafts --apply
        if ($LASTEXITCODE -ne 0) { throw 'Catalog import failed. Check the safe status above.' }
    } elseif ($Action -eq 'VerifyCatalog') {
        & $python -m app.db.verify_catalog
        if ($LASTEXITCODE -ne 0) { throw 'Catalog verification failed.' }
    } elseif ($Action -eq 'VerifyAdmin') {
        & $python -m app.db.verify_admin
        if ($LASTEXITCODE -ne 0) { throw 'Admin verification failed.' }
    } elseif ($Action -eq 'VerifyAuth') {
        & $python -m app.db.verify_auth
        if ($LASTEXITCODE -ne 0) { throw 'Isolation verification failed.' }
    } elseif ($Action -eq 'VerifySchema') {
        $env:RGPV_RUN_SCHEMA_TESTS = '1'
        & $python -m pytest -q -s --tb=short tests/integration/test_schema_live.py
        if ($LASTEXITCODE -ne 0) { throw 'Live schema verification failed.' }
    } elseif ($Action -eq 'Migrate') {
        $env:RGPV_NEW_API_PASSWORD = Get-DevelopmentLogin -Role 'scholar_api' -Path $apiFile
        $env:RGPV_NEW_WORKER_PASSWORD = Get-DevelopmentLogin -Role 'scholar_worker' -Path $workerFile
        & $python -m app.db.migrate
        if ($LASTEXITCODE -ne 0) { throw 'Migration verification failed. Inspect before retrying.' }
    } elseif ($Action -eq 'Inspect') {
        & $python -m app.db.inspect_schema
        if ($LASTEXITCODE -ne 0) { throw 'Read-only schema inspection failed.' }
    } elseif ($Action -eq 'Serve') {
        & $python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
        if ($LASTEXITCODE -ne 0) { throw 'Uvicorn stopped with an error.' }
    } else {
        & $python -m app.db.check
        if ($LASTEXITCODE -ne 0) { throw 'Database check failed. See docs/SUPABASE.md.' }
        if ($Action -eq 'Check') {
            $env:RGPV_RUN_CLOUD_TESTS = '1'
            & $python -m pytest -q tests/integration/test_supabase.py
            if ($LASTEXITCODE -ne 0) { throw 'FastAPI readiness verification failed.' }
        }
        if ($Action -eq 'Setup') {
            [void][IO.Directory]::CreateDirectory($directory)
            $config | Export-Clixml -LiteralPath $file
            Write-Host 'Verified development settings saved for this Windows account.'
        }
    }
} finally {
    foreach ($name in $keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
    Pop-Location
}
