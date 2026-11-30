<#
.SYNOPSIS
  AC 逐条复跑脚本（Windows PowerShell 5.1 / pwsh 7 均可）。金额单位：分；样例全部虚构。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1 -Quick   # 只跑试算与一致性比对
#>
param([switch]$Quick)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$py = if ($env:PYTHON_EXE) { $env:PYTHON_EXE } else { 'python' }
$checks = $PSScriptRoot
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location $root

$summary = @()
function Run-Step {
  param([string]$Name, [string]$Log, [string]$Cmd)
  $out = Invoke-Expression $Cmd 2>&1
  $code = $LASTEXITCODE
  # 原始输出落盘（UTF-8 无 BOM，换行统一为 CRLF），不做任何裁剪
  $text = ($out | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.ToString() } else { [string]$_ } }) -join "`r`n"
  [System.IO.File]::WriteAllText((Join-Path $checks $Log), $text + "`r`n[exit code: $code]`r`n", (New-Object System.Text.UTF8Encoding($false)))
  $out | Select-Object -Last 3 | ForEach-Object { Write-Host "    $_" }
  $script:summary += [pscustomobject]@{ Step = $Name; ExitCode = $code; Log = "docs/checks/$Log" }
  if ($code -ne 0) { throw "step failed: $Name (exit $code)" }
  Write-Host "[exit $code] $Name -> docs/checks/$Log"
}

$runAll = -not $Quick

# AC1 文档：Markdown 与 PDF 由同一源 docsrc.py 重建
if ($runAll) { Run-Step 'AC1 build-docs' 'build-docs.log' "& '$py' tools/build_docs.py" }

# AC2 试算器实跑：逐步计算 / JSON / 版本 / 接口 / 逐字段比对 / 单测
Run-Step 'AC2 cli-steps' 'samples-steps.log' "& '$py' -m commission.cli calc --all --steps"
Run-Step 'AC2 cli-json' 'samples.json' "& '$py' -m commission.cli calc --all --json"
Run-Step 'AC2 cli-versions' 'versions.log' "& '$py' -m commission.cli versions"
Run-Step 'AC2 api-preview' 'api-preview.log' "& '$py' tools/api_preview.py"
Run-Step 'AC2 compare' 'compare-cli-vs-api.log' "& '$py' tools/compare_cli_api.py"
Run-Step 'AC2 pytest' 'pytest.log' "& '$py' -m pytest -q -p no:cacheprovider"

if ($runAll) {
  Run-Step 'AC1 render-samples' 'render-samples.log' "& '$py' tools/render_shots.py"
  Run-Step 'AC3 render-flows' 'render-flows.log' "& '$py' tools/render_mock_pages.py"
  Run-Step 'AC-states' 'ac-states.log' "& '$py' tools/dump_ac_states.py"
  Run-Step 'AC1 pdf-size' 'pdf-size.log' "& '$py' tools/pdf_size.py"
}

$summary | Format-Table -AutoSize | Tee-Object -FilePath (Join-Path $checks 'repro-summary.log')
Write-Host "repro done: $($summary.Count) steps, all exit 0"
exit 0
