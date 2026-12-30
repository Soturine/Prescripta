# Atalho para scripts/prescripta.py. Exemplo: scripts/prescripta.ps1 setup
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "prescripta.py"
$versionCheck = "import sys; sys.exit(sys.version_info < (3, 12))"
foreach ($candidate in @(@("python"), @("py", "-3.14"), @("py", "-3.13"), @("py", "-3.12"), @("python3"))) {
  $command = Get-Command $candidate[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $command) { continue }
  $prefix = @($candidate | Select-Object -Skip 1)
  try { & $command.Source @prefix -c $versionCheck 2>$null } catch { continue }
  if ($LASTEXITCODE -ne 0) { continue }
  & $command.Source @prefix $script @args
  exit $LASTEXITCODE
}
Write-Host "Instale Python 3.12 ou mais novo, ou use Docker: docker compose up --build" -ForegroundColor Red
exit 1
