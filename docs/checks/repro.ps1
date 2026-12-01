<#
.SYNOPSIS
  AC 逐条复跑脚本（Windows PowerShell 5.1 / pwsh 7 均可）。金额单位：分；样例全部虚构。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File docs/checks/repro.ps1 -Quick   # 跳过截图与文档重建，只跑试算/比对/单测
#>
param([switch]$Quick)
$ErrorActionPreference = 'Stop'
# 本脚本以 UTF-8(带 BOM) + CRLF 保存：Windows PowerShell 5.1 对无 BOM 的 UTF-8 脚本按 ANSI(GBK) 解码，
# 中文注释会吞掉紧随其后的整行（曾导致 AC1 build-docs 一行被整行跳过），且日志中文变乱码。
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$py = if ($env:PYTHON_EXE) { $env:PYTHON_EXE } else { 'python' }
$checks = $PSScriptRoot
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location $root

$summary = @()
function Run-Step {
  param([string]$Name, [string]$Log, [string[]]$ArgList, [switch]$Soft)
  # 用 Start-Process 把子进程输出直接落到临时文件：字节级搬运，不经过 PowerShell 的字符串解码，
  # 避免中文在 GBK/UTF-8 之间来回转码失真（5.1 按 [Console]::OutputEncoding 解码原生命令输出）。
  $stamp = [guid]::NewGuid().ToString('N')
  $outFile = Join-Path $env:TEMP "runstep_${stamp}_out.txt"
  $errFile = Join-Path $env:TEMP "runstep_${stamp}_err.txt"
  $proc = Start-Process -FilePath $py -ArgumentList $ArgList -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput $outFile -RedirectStandardError $errFile
  $code = $proc.ExitCode
  $outBytes = [System.IO.File]::ReadAllBytes($outFile)
  $errBytes = [System.IO.File]::ReadAllBytes($errFile)
  $tailBytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes("`r`n[exit code: $code]`r`n")
  $all = New-Object System.Collections.Generic.List[byte]
  $all.AddRange($outBytes)
  if ($errBytes.Length -gt 0) { $all.AddRange($errBytes) }
  $all.AddRange($tailBytes)
  [System.IO.File]::WriteAllBytes((Join-Path $checks $Log), $all.ToArray())
  Remove-Item $outFile, $errFile -ErrorAction SilentlyContinue
  # 回显末 3 行（按 UTF-8 解码，仅供控制台查看，完整输出以日志文件为准）
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  $text = $utf8.GetString($outBytes)
  ($text -split "`r?`n" | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 3) | ForEach-Object { Write-Host "    $_" }
  $script:summary += [pscustomobject]@{ Step = $Name; ExitCode = $code; Log = "docs/checks/$Log" }
  if ($code -ne 0 -and $Soft) { Write-Warning "soft step failed: $Name (exit $code), 见 docs/checks/$Log"; return }
  if ($code -ne 0) { throw "step failed: $Name (exit $code)" }
  Write-Host "[exit $code] $Name -> docs/checks/$Log"
}

$runAll = -not $Quick

# AC1 文档：Markdown 与 PDF 由同一源 docsrc.py 重建，重建过程本身即验证两者一致
if ($runAll) { Run-Step 'AC1 build-docs' 'build-docs.log' @('tools/build_docs.py') }

# AC2 试算器实跑：逐步计算 / JSON / 版本 / 接口 / 逐字段比对 / 单测
Run-Step 'AC2 cli-steps' 'samples-steps.log' @('-m','commission.cli','calc','--all','--steps')
Run-Step 'AC2 cli-json' 'samples.json' @('-m','commission.cli','calc','--all','--json')
Run-Step 'AC2 cli-versions' 'versions.log' @('-m','commission.cli','versions')
Run-Step 'AC2 api-preview' 'api-preview.log' @('tools/api_preview.py')
Run-Step 'AC2 compare' 'compare-cli-vs-api.log' @('tools/compare_cli_api.py')
# -p no:asyncio -W ignore：环境里安装的 pytest-asyncio 插件会发弃用告警，不属于本仓库；关闭后输出干净
Run-Step 'AC2 pytest' 'pytest.log' @('-m','pytest','-q','-p','no:cacheprovider','-p','no:asyncio','-W','ignore','--junitxml=docs/checks/pytest-junit.xml')

if ($runAll) {
  Run-Step 'AC1 render-samples' 'render-samples.log' @('tools/render_shots.py')
  Run-Step 'AC3 render-flows' 'render-flows.log' @('tools/render_mock_pages.py')
  Run-Step 'AC1 render-pdf-pages' 'render-pdf-pages.log' @('tools/render_pdf_pages.py')
  Run-Step 'AC-states' 'ac-states.log' @('tools/dump_ac_states.py')
  Run-Step 'AC1 pdf-size' 'pdf-size.log' @('tools/pdf_size.py')
}

# 软步骤：匿名可读复核依赖本机到 github.com 的网络，失败只记录不中断；结果看 anon-read.log 的 RESULT 行
Run-Step 'AC2 anon-read (soft)' 'anon-read.log' @('tools/anon_read.py') -Soft

# 汇总表按 UTF-8 落盘（Tee-Object 在 5.1 下写 UTF-16，与其他日志编码不一致）
$table = ($summary | Format-Table -AutoSize | Out-String)
Write-Host $table
[System.IO.File]::WriteAllText((Join-Path $checks 'repro-summary.log'), $table, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "repro done: $($summary.Count) steps, hard steps all exit 0"
exit 0