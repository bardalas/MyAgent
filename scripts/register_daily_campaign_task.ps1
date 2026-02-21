param(
  [Parameter(Mandatory = $true)][string]$TaskName,
  [Parameter(Mandatory = $true)][string]$ProjectPath,
  [Parameter(Mandatory = $true)][string]$SiteUrl,
  [Parameter(Mandatory = $true)][string]$CustomerId,
  [string]$DailyTime = "09:00",
  [string]$PythonExe = "python",
  [string]$YamlPath = "google-ads.yaml",
  [string]$Model = "openai/gpt-4o-mini",
  [int]$DailyBudgetIls = 120,
  [int]$MaxPages = 6
)

$automationPath = Join-Path $ProjectPath "automation.py"
if (-not (Test-Path $automationPath)) {
  throw "automation.py was not found at: $automationPath"
}

$command = "`"$PythonExe`" `"$automationPath`" --site-url `"$SiteUrl`" --customer-id `"$CustomerId`" --yaml-path `"$YamlPath`" --daily-budget-ils $DailyBudgetIls --max-pages $MaxPages --model `"$Model`" --publish"
$tr = "powershell -NoProfile -ExecutionPolicy Bypass -Command `"Set-Location -Path '$ProjectPath'; $command`""

schtasks /Create /F /SC DAILY /ST $DailyTime /TN $TaskName /TR $tr | Out-Null

Write-Host "Scheduled task created:"
Write-Host "  TaskName: $TaskName"
Write-Host "  Time:     $DailyTime"
Write-Host "  Command:  $command"
