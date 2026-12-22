# Run only with synthetic test programs on a fresh Windows runner.
$ErrorActionPreference = 'Stop'
$check = Join-Path $PSScriptRoot 'Check-Templot.ps1'
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if ($env:RUNNER_OS -ne 'Windows' -or (Get-Process -Name templot_5 -ErrorAction SilentlyContinue)) {
  throw 'Expected a Windows runner without Templot.'
}
Write-Host "PowerShell $($PSVersionTable.PSVersion), $env:PROCESSOR_ARCHITECTURE"
$single = 'Please run one copy of templot_5.exe.'
if ((& $check) -ne $single) { throw 'Did not stop with zero copies.' }
$expected = [ordered]@{
  absent  = 'NULL (no input handle)'
  nul     = 'NUL device'
  invalid = 'INVALID_HANDLE_VALUE'
  disk    = 'disk file'
  pipe    = 'pipe'
  # Some console handles cannot be identified from another process.
  console = @('console', 'console device', 'character device (exact type unknown)', 'present (type unknown)')
}
$failures = 0
$passed = 0
foreach ($arch in 'x64', 'x86') {
  $folder = Join-Path $env:RUNNER_TEMP ("input-$arch-" + [guid]::NewGuid())
  [void](New-Item -ItemType Directory -Path $folder)
  $exe = Join-Path $folder 'templot_5.exe'
  & $compiler /nologo /target:winexe "/platform:$arch" "/out:$exe" "$PSScriptRoot\test_input.cs"
  if ($LASTEXITCODE -ne 0) { throw "Fixture build failed for $arch" }
  $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
  foreach ($kind in $expected.Keys) {
    $child = Start-Process -FilePath $exe -ArgumentList $kind -WorkingDirectory $folder -PassThru
    try {
      $marker = Join-Path $folder "input-$kind.ready"
      $clock = [Diagnostics.Stopwatch]::StartNew()
      while (!(Test-Path -LiteralPath $marker)) {
        if ($child.HasExited) { throw "Fixture exited with $($child.ExitCode)" }
        if ($clock.Elapsed.TotalSeconds -gt 8) { throw 'Fixture did not signal readiness.' }
        Start-Sleep -Milliseconds 100
      }
      # Exercise the whole block twice in the same shell, including the timed sample.
      if ($kind -eq 'absent' -or $kind -eq 'nul') {
        $lines = @(& $check)
        $lines | ForEach-Object { Write-Host $_ }
        if ($lines.Count -ne 6 -or $lines[2] -ne "EXE SHA256  $hash" -or
            $lines[3] -notlike 'Parent program  *' -or $lines[4] -notlike 'Standard input  *' -or
            $lines[5] -notmatch '^Templot idle CPU  [0-9]+([.,][0-9]+)?%$') {
          throw 'Missing or invalid summary.'
        }
        $observed = $lines[4].Substring('Standard input  '.Length)
      } else {
        $observed = [TemplotInputV1]::Describe($child)
      }
      if ($child.HasExited -or $expected[$kind] -notcontains $observed) {
        throw "Unexpected result '$observed'."
      }
      Write-Host "PASS $arch $kind = $observed"
      $passed++
    } catch {
      Write-Host "FAIL $arch $kind - $($_.Exception.Message)"
      $failures++
    } finally {
      if (!$child.HasExited) { $child.Kill() }
      $child.WaitForExit()
      $child.Dispose()
    }
  }
}
if ($failures -or $passed -ne 12) { throw "$failures failures, $passed passes" }
