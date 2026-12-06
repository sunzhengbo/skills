param(
    [Parameter(Mandatory = $true)][string]$FileList,
    [Parameter(Mandatory = $true)][string]$SoftwareTitle,
    [string]$OutputDirectory = (Join-Path $HOME 'Desktop'),
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

function Get-DisplaySourcePath([string]$FullPath) {
    $full = [System.IO.Path]::GetFullPath($FullPath)
    $cwd = [System.IO.Path]::GetFullPath((Get-Location).Path).TrimEnd('\') + '\'
    if ($full.StartsWith($cwd, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $full.Substring($cwd.Length).Replace('\', '/')
    }

    $userProfilePath = [System.Environment]::GetFolderPath('UserProfile')
    if ($userProfilePath) {
        $profileRoot = [System.IO.Path]::GetFullPath($userProfilePath).TrimEnd('\') + '\'
        if ($full.StartsWith($profileRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            return $full.Substring($profileRoot.Length).Replace('\', '/')
        }
    }

    return [System.IO.Path]::GetFileName($full)
}

function Read-StrictUtf8([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $offset = 0
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        $offset = 3
    }
    $encoding = [System.Text.UTF8Encoding]::new($false, $true)
    try {
        return $encoding.GetString($bytes, $offset, $bytes.Length - $offset)
    }
    catch {
        throw "源文件不是有效 UTF-8 编码，未生成材料: $Path"
    }
}

function Parse-EntrySpec([string]$Entry) {
    $s = $Entry.Trim()
    if ($s -match '[#:](?:[Ll])?(\d+)\s*[-~,]+\s*(?:[Ll])?(\d+)$') {
        $startLine = [int]$Matches[1]
        $endLine = [int]$Matches[2]
        $filePath = $s.Substring(0, $s.Length - $Matches[0].Length).Trim()
        if ([string]::IsNullOrWhiteSpace($filePath) -or $filePath.Contains('#') -or ($filePath -match '(?<!^[A-Za-z]):')) {
            throw "无效的源文件片段行号语法 '$Entry'：请使用 path#L起始-L结束 或 path:起始-结束 格式。"
        }
        if ($startLine -lt 1 -or $endLine -lt 1 -or $startLine -gt $endLine) {
            throw "无效的源文件片段行号区间 '$Entry'：起始行 ($startLine) 必须 >= 1 且不大于结束行 ($endLine)。"
        }
        return [pscustomobject]@{ FilePath = $filePath; StartLine = $startLine; EndLine = $endLine }
    }
    if ($s -match '[#:](?:[Ll])?(\d+)$') {
        $startLine = [int]$Matches[1]
        $filePath = $s.Substring(0, $s.Length - $Matches[0].Length).Trim()
        if ([string]::IsNullOrWhiteSpace($filePath) -or $filePath.Contains('#') -or ($filePath -match '(?<!^[A-Za-z]):')) {
            throw "无效的源文件片段行号语法 '$Entry'：请使用 path#L起始-L结束 或 path:起始-结束 格式。"
        }
        if ($startLine -lt 1) {
            throw "无效的源文件片段起始行号 '$Entry'：行号 ($startLine) 必须 >= 1。"
        }
        return [pscustomobject]@{ FilePath = $filePath; StartLine = $startLine; EndLine = $null }
    }
    if (($s.Contains('#') -or ($s -match '(?<!^[A-Za-z]):[^\\/]*$')) -and -not (Test-Path -LiteralPath $s -PathType Leaf)) {
        throw "无效的源文件片段行号语法 '$Entry'：请使用 path#L起始-L结束 或 path:起始-结束 格式（行号必须为正整数）。"
    }
    return [pscustomobject]@{ FilePath = $s; StartLine = $null; EndLine = $null }
}

$writer = $null
try {
    if (-not (Test-Path -LiteralPath $FileList -PathType Leaf)) {
        throw "源码清单不存在: $FileList"
    }
    if ([string]::IsNullOrWhiteSpace($SoftwareTitle)) {
        throw '软件全称及版本号不能为空。'
    }

    $entries = @(
        Get-Content -LiteralPath $FileList -Encoding UTF8 |
            ForEach-Object { $_.Trim() } |
            Where-Object { $_ -and -not $_.StartsWith('#') }
    )
    if ($entries.Count -eq 0) {
        throw '源码清单为空。'
    }

    $sources = @()
    foreach ($entry in $entries) {
        $spec = Parse-EntrySpec $entry
        if (-not (Test-Path -LiteralPath $spec.FilePath -PathType Leaf)) {
            throw "源文件不存在: $($spec.FilePath)"
        }
        $fullPath = (Resolve-Path -LiteralPath $spec.FilePath).ProviderPath
        $content = Read-StrictUtf8 $fullPath
        $displayPath = Get-DisplaySourcePath $fullPath
        if ($null -ne $spec.StartLine -or $null -ne $spec.EndLine) {
            $trimmedContent = [System.Text.RegularExpressions.Regex]::Replace($content, '\r?\n$', '')
            $rawLines = if ($trimmedContent.Length -eq 0) { @() } else { $trimmedContent -split "\r?\n" }
            if ($null -ne $spec.StartLine -and $spec.StartLine -gt $rawLines.Count) {
                throw "源文件 $($spec.FilePath)（共 $($rawLines.Count) 行）的片段起始行号越界: L$($spec.StartLine)。"
            }
            if ($null -ne $spec.EndLine -and $spec.EndLine -gt $rawLines.Count) {
                throw "源文件 $($spec.FilePath)（共 $($rawLines.Count) 行）的片段结束行号越界: L$($spec.EndLine)。"
            }
            $sIdx = if ($spec.StartLine -and $spec.StartLine -gt 0) { $spec.StartLine - 1 } else { 0 }
            $eIdx = if ($spec.EndLine -and $spec.EndLine -gt 0 -and $spec.EndLine -le $rawLines.Count) { $spec.EndLine - 1 } else { $rawLines.Count - 1 }
            $content = ($rawLines[$sIdx..$eIdx] -join "`n")
            if ($null -ne $spec.StartLine -and $null -ne $spec.EndLine) {
                $displayPath = "$displayPath L$($spec.StartLine)-L$($spec.EndLine)"
            } elseif ($null -ne $spec.StartLine) {
                $displayPath = "$displayPath L$($spec.StartLine)-end"
            }
        }
        if ([string]::IsNullOrWhiteSpace($content)) {
            throw "源文件 $entry 提取出的有效代码内容为空（文件为空或所选区间全为空行）。"
        }
        $sources += [pscustomobject]@{
            Path = $fullPath
            DisplayPath = $displayPath
            Content = $content
        }
    }

    $cleanTitle = [System.Text.RegularExpressions.Regex]::Replace($SoftwareTitle.Trim(), '[\\/*?:"<>| ]', '_').Trim('._')
    if ([string]::IsNullOrWhiteSpace($cleanTitle)) {
        throw '软件全称及版本号不能仅由特殊字符、空白或点号组成。'
    }
    $normOut = [System.IO.Path]::GetFullPath($OutputDirectory)
    if ([System.IO.Path]::GetFileName($normOut) -ne $cleanTitle) {
        $targetDir = Join-Path $normOut $cleanTitle
    } else {
        $targetDir = $normOut
    }
    $fileBase = if ($cleanTitle.EndsWith('源程序') -or $cleanTitle.EndsWith('源程序鉴别材料')) { $cleanTitle } else { "${cleanTitle}源程序" }
    $outputPath = Join-Path $targetDir ("{0}.txt" -f $fileBase)
    if ((Test-Path -LiteralPath $outputPath) -and -not $Force) {
        throw "目标文件已存在；如需覆盖请添加 -Force: $outputPath"
    }
    if (-not (Test-Path -LiteralPath $targetDir -PathType Container)) {
        New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
    }

    function Get-VisualCharWidth([string]$Text) {
        $w = 0
        foreach ($ch in $Text.ToCharArray()) {
            $w += if ([int]$ch -gt 127) { 2 } else { 1 }
        }
        return $w
    }

    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    $writer = [System.IO.StreamWriter]::new($outputPath, $false, $utf8NoBom)
    for ($i = 0; $i -lt $sources.Count; $i++) {
        $source = $sources[$i]
        $coreBanner = "[源文件 {0:D3}: {1}]" -f ($i + 1), $source.DisplayPath
        $remaining = 104 - (Get-VisualCharWidth $coreBanner)
        $side = if ($remaining -ge 8) { [Math]::Min(20, [Math]::Floor(($remaining - 2) / 2)) } else { 0 }
        $bannerLine = if ($side -ge 3) {
            $bar = '=' * $side
            "$bar $coreBanner $bar"
        } else {
            $coreBanner
        }
        $writer.WriteLine($bannerLine)
        $content = $source.Content
        $writer.Write($content)
        if (-not $content.EndsWith("`n")) {
            $writer.WriteLine()
        }
        $writer.WriteLine()
    }
    $writer.Dispose()
    $writer = $null
    Write-Output "`n================================================================================"
    Write-Output "【软著源程序鉴别材料生成完成 (TXT备用模式)】"
    Write-Output "项目文件专属目录: $targetDir"
    Write-Output "  1. TXT 纯代码源文件: $outputPath"
    Write-Output "此备用模式不生成 DOCX/PDF，也不执行行数或页数核验。"
    Write-Output "================================================================================"
}
catch {
    if ($writer) {
        $writer.Dispose()
    }
    Write-Error $_
    exit 1
}
