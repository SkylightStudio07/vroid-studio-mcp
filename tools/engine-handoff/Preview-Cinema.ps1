[CmdletBinding()]
param(
    [ValidateSet('studio','dusk','night','toon','skin','hair','fabric','off','status')]
    [string] $Preset,
    [ValidateRange(0,1)]
    [double] $Strength = 1
)

$ErrorActionPreference = 'Stop'
function Invoke-VertexPreviewGrade([string] $Name, [double] $Amount) {
    $grade = @{ preset = $Name }
    if ($Name -notin 'off','status') { $grade.strength = $Amount }
    $body = @{
        jsonrpc = '2.0'
        id = 1
        method = 'tools/call'
        params = @{ name = 'shader_preview'; arguments = $grade }
    } | ConvertTo-Json -Depth 5 -Compress
    $reply = Invoke-RestMethod -Uri 'http://127.0.0.1:17891/mcp' -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 45
    if ($reply.error) { throw $reply.error.message }
    if ($reply.result.isError) { throw $reply.result.content[0].text }
    $reply.result.content[0].text | ConvertFrom-Json
}

if ($Preset) {
    Invoke-VertexPreviewGrade $Preset $Strength
    return
}

$prior = Invoke-VertexPreviewGrade 'status' 0
if (-not $prior.installed) { throw 'Install vertexcinema beside VroidStudioMcp.dll and reopen the app.' }
$changed = $false
try {
    while ($true) {
        $choice = Read-Host '1 Studio   2 Dusk   3 Night   4 Toon   5 Skin   6 Hair   7 Fabric   0 Off   Q Restore and quit'
        if ($choice -eq 'q') { break }
        if ($choice -notmatch '^[0-7]$') { continue }
        $name = @('off','studio','dusk','night','toon','skin','hair','fabric')[[int]$choice]
        $percent = 100
        if ($name -ne 'off') {
            $mix = Read-Host 'Strength 0-100 (Enter for 100)'
            if ($mix -ne '') {
                if ($mix -notmatch '^(100|[0-9]{1,2})$') { continue }
                $percent = [int]$mix
            }
        }
        $changed = $true
        Invoke-VertexPreviewGrade $name ($percent / 100) | Format-Table preset,strength,active
    }
} finally {
    if ($changed) {
        Invoke-VertexPreviewGrade $prior.preset $prior.strength | Out-Null
    }
}
