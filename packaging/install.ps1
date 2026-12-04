param(
    [Parameter(Mandatory)] [string] $Root,
    [Parameter(Mandatory)] [string] $Payload,
    [Parameter(Mandatory)] [ValidateSet('setup', 'update')] [string] $Mode
)

$ErrorActionPreference = 'Stop'
$Root = [IO.Path]::GetFullPath($Root)
$tx = Join-Path $Root '.manbolize-transaction'
$new = Join-Path $tx 'new'
$old = Join-Path $tx 'old'
$journal = Join-Path $tx 'journal.json'
$committed = Join-Path $tx 'committed'
$utf8 = New-Object Text.UTF8Encoding($false)

function Safe-Path($base, $relative) {
    $cursor = $base
    foreach ($part in $relative.Split('/')) {
        if ($part -notmatch '^[a-z0-9_.() -]+$' -or $part -match '^[.]|[. ]$|^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])([.]|$)') {
            throw "Invalid distribution path: $relative"
        }
        $cursor = Join-Path $cursor $part
        $item = Get-Item -Force -LiteralPath $cursor -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "A distribution path redirects to another location: $cursor"
        }
    }
    return $cursor
}

function Read-Json($path) {
    return Get-Content -Raw -Encoding UTF8 -LiteralPath $path | ConvertFrom-Json
}

function Write-Json($path, $data) {
    [IO.File]::WriteAllText($path, ($data | ConvertTo-Json -Depth 8), $utf8)
}

function Read-Identity($path, $compatibilityProperty) {
    $id = Read-Json $path
    if ($id.schema_version -ne 1 -or $id.version -cnotmatch '^v[0-9]{4}(-[0-9]{2}){3}$' -or
        $id.commit -cnotmatch '^[a-f0-9]{40}$' -or
        $id.$compatibilityProperty -cnotmatch '^[a-f0-9]{64}$' -or
        !$id.files -or !$id.files.PSObject.Properties.Count) {
        throw "Missing or unidentified Manbolize metadata: $path. Use a complete distribution."
    }
    return $id
}

function Add-Files($into, $files, $prefix) {
    foreach ($row in $files.PSObject.Properties) {
        if (!$prefix -and ($row.Name -match '^voice(/|$)' -or $row.Name -in @('application.json', 'files.json', 'Uninstall.exe'))) {
            throw "Invalid application inventory entry: $($row.Name)"
        }
        if ($prefix -and $row.Name -eq 'release.json') { throw 'Invalid voice inventory' }
        if ($row.Value.Count -ne 2 -or $row.Value[0] -lt 0 -or $row.Value[1] -cnotmatch '^[a-f0-9]{64}$') {
            throw "Invalid inventory digest: $($row.Name)"
        }
        $into.Add("$prefix$($row.Name)", $row.Value)
    }
}

function File-Digest($path) {
    $stream = [IO.File]::OpenRead($path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
        $stream.Dispose()
    }
}

function File-Record($path) {
    return @((Get-Item -LiteralPath $path).Length, (File-Digest $path))
}

function Check-Files($base, $files) {
    foreach ($name in $files.Keys) {
        $path = Safe-Path $base $name
        if (![IO.File]::Exists($path) -or (Get-Item -LiteralPath $path).Length -ne $files[$name][0] -or
            (File-Digest $path) -cne $files[$name][1]) {
            throw "Missing or damaged file: $name. Use a complete distribution."
        }
    }
}

function Move-File($source, $target) {
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
    [IO.File]::Move($source, $target)
}

function Recover-Install {
    if (![IO.Directory]::Exists($tx)) { return }
    if ((Get-Item -Force -LiteralPath $tx).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Installation transaction directory redirects to another location: $tx"
    }
    if (![IO.File]::Exists((Join-Path $tx 'owner'))) {
        if (!@(Get-ChildItem -Force -LiteralPath $tx).Count) {
            [IO.Directory]::Delete($tx)
            return
        }
        throw "Unexpected directory in installation: $tx"
    }
    if ([IO.File]::Exists($journal) -and ![IO.File]::Exists($committed)) {
        $state = Read-Json $journal
        foreach ($name in $state.install) {
            $staged = Safe-Path $new $name
            if (![IO.File]::Exists($staged)) {
                Move-File (Safe-Path $Root $name) $staged
            }
        }
        foreach ($name in $state.backup) {
            $backup = Safe-Path $old $name
            if ([IO.File]::Exists($backup)) { Move-File $backup (Safe-Path $Root $name) }
        }
        [IO.File]::WriteAllText($committed, 'Rolled back')
    }
    # A failed cleanup can be retried. Keep the recovery markers until the data are gone.
    foreach ($dir in @($new, $old)) {
        if ([IO.Directory]::Exists($dir)) { Remove-Item -LiteralPath $dir -Recurse -Force }
    }
    foreach ($file in @($journal, "$journal.part", $committed, (Join-Path $tx 'owner'))) {
        [IO.File]::Delete($file)
    }
    [IO.Directory]::Delete($tx)
}

function Install-Payload {
    $previousApp = Safe-Path $Root 'application.json'
    $previousVoice = Safe-Path $Root 'voice/release.json'
    $prior = @{}
    $hasApp = [IO.File]::Exists($previousApp)
    $installed = [IO.File]::Exists((Safe-Path $Root 'Uninstall.exe'))
    if ($hasApp) {
        $app = Read-Identity $previousApp 'voice_compatibility_id'
        Add-Files $prior $app.files ''
        $prior['application.json'] = $null
        $prior['files.json'] = $null
        if ($installed) { $prior['Uninstall.exe'] = $null }
    } elseif ($Mode -eq 'update' -or (Test-Path -LiteralPath $Root) -and @(Get-ChildItem -Force -LiteralPath $Root).Count) {
        throw 'Choose an empty folder for Setup, or select an existing CalVer installation. For updates, install a complete release first.'
    }

    $app = Read-Identity (Safe-Path $Payload 'application.json') 'voice_compatibility_id'
    $files = @{}
    Add-Files $files $app.files ''
    $files['application.json'] = File-Record (Safe-Path $Payload 'application.json')
    Check-Files $Payload $files
    $voiceFiles = @{}
    if ($Mode -eq 'update') {
        $voice = Read-Identity $previousVoice 'compatibility_id'
        if ($voice.compatibility_id -cne $app.voice_compatibility_id) {
            throw 'Installed voice is incompatible with this update. Install the complete release.'
        }
        Add-Files $voiceFiles $voice.files 'voice/'
        Check-Files $Root $voiceFiles
        $voiceFiles['voice/release.json'] = File-Record $previousVoice
    } else {
        $nextVoice = Safe-Path $Payload 'voice/release.json'
        $voice = Read-Identity $nextVoice 'compatibility_id'
        if ($voice.compatibility_id -cne $app.voice_compatibility_id) { throw 'Setup has mismatched voice data' }
        Add-Files $voiceFiles $voice.files 'voice/'
        $voiceFiles['voice/release.json'] = File-Record $nextVoice
        Check-Files $Payload $voiceFiles
        if ($hasApp -and [IO.File]::Exists($previousVoice)) {
            Add-Files $prior (Read-Identity $previousVoice 'compatibility_id').files 'voice/'
            $prior['voice/release.json'] = $null
        } elseif ($hasApp -and [IO.File]::Exists((Safe-Path $Root 'files.json'))) {
            # Complete Setup can repair missing voice metadata using the existing profile inventory.
            foreach ($row in (Read-Json (Safe-Path $Root 'files.json')).PSObject.Properties) {
                if ($row.Name.StartsWith('voice/')) { $prior[$row.Name] = $null }
            }
        }
    }

    $profile = $files.Clone()
    foreach ($name in $voiceFiles.Keys) { $profile.Add($name, $voiceFiles[$name]) }
    if ($Mode -eq 'setup') { $files = $profile.Clone() }
    $files['files.json'] = $null
    if ($Mode -eq 'setup' -or $installed) { $files['Uninstall.exe'] = $null }

    foreach ($name in $files.Keys) {
        $path = Safe-Path $Root $name
        if ((Test-Path -LiteralPath $path) -and (!$prior.ContainsKey($name) -or [IO.Directory]::Exists($path))) {
            throw "An existing file or directory would be overwritten: $path"
        }
    }
    foreach ($name in $prior.Keys) {
        $path = Safe-Path $Root $name
        if ($name -match '[.](exe|dll)$' -and [IO.File]::Exists($path)) {
            try { [IO.File]::Open($path, 'Open', 'ReadWrite', 'None').Dispose() }
            catch { throw "Close both Manbolize applications and check write access. Cannot replace: $name" }
        }
    }
    foreach ($process in (Get-Process Manbolize,ManbolizeStudio -ErrorAction SilentlyContinue)) {
        if (!$process.Path -or [IO.Path]::GetDirectoryName($process.Path) -ieq $Root.TrimEnd('\')) {
            throw 'Close both Manbolize applications before continuing.'
        }
    }

    [IO.Directory]::CreateDirectory($tx) | Out-Null
    [IO.File]::WriteAllText((Join-Path $tx 'owner'), 'Manbolize')
    [IO.Directory]::CreateDirectory($new) | Out-Null
    foreach ($name in $files.Keys) {
        $target = Safe-Path $new $name
        if ($name -eq 'files.json') {
            Write-Json $target $profile
        } else {
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
            [IO.File]::Copy((Safe-Path $Payload $name), $target)
        }
    }
    # Disable both launch entry points first and publish them last.
    $launchers = @('Manbolize.exe', 'ManbolizeStudio.exe')
    $backup = @($launchers + @($prior.Keys | Where-Object { $_ -notin $launchers }) |
        Where-Object { $prior.ContainsKey($_) -and [IO.File]::Exists((Safe-Path $Root $_)) })
    $install = @(@($files.Keys | Where-Object { $_ -notin $launchers }) + $launchers |
        Where-Object { $files.ContainsKey($_) })
    Write-Json "$journal.part" @{ backup = $backup; install = $install }
    [IO.File]::Move("$journal.part", $journal)
    foreach ($name in $backup) { Move-File (Safe-Path $Root $name) (Safe-Path $old $name) }
    foreach ($name in $install) { Move-File (Safe-Path $new $name) (Safe-Path $Root $name) }
    [IO.File]::WriteAllText($committed, 'Manbolize')
}

$mutex = $null
$locked = $false
try {
    if ((Test-Path -LiteralPath $Root) -and ((Get-Item -Force -LiteralPath $Root).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Select a real installation directory.'
    }
    $hash = [Security.Cryptography.SHA256]::Create()
    $key = [BitConverter]::ToString($hash.ComputeHash($utf8.GetBytes($Root.TrimEnd('\').ToUpperInvariant())))
    $mutex = New-Object Threading.Mutex($false, "Local\Manbolize-$key")
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'Another Manbolize installation is in progress.' }
    Recover-Install
    try { Install-Payload } catch {
        $failure = $_
        Recover-Install
        throw $failure
    }
    try { Recover-Install } catch { Write-Output "Installed. Setup will retry temporary-file cleanup on the next run." }
    exit 0
} catch {
    Write-Output $_.Exception.Message
    exit 2
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
