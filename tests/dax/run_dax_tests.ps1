# Run tests/dax/dax_tests.dax against the model open in Power BI Desktop and save
# the values to tests/dax/dax_results.json.
# Usage (with the project open and refreshed in Power BI Desktop):
#   powershell -ExecutionPolicy Bypass -File tests\dax\run_dax_tests.ps1
#   python src\verify.py
param([string]$AdomdDll, [int]$Port)
$ErrorActionPreference = "Stop"

if (-not $AdomdDll) {
    $pbi = (Get-AppxPackage Microsoft.MicrosoftPowerBIDesktop).InstallLocation
    if (-not $pbi) { $pbi = "C:\Program Files\Microsoft Power BI Desktop" }
    $AdomdDll = Get-ChildItem "$pbi\bin" -Filter "*AdomdClient.dll" | Select-Object -First 1 -ExpandProperty FullName
}
$assembly = [System.Reflection.Assembly]::LoadFrom($AdomdDll)   # Add-Type fails on optional dependencies
$typeName = "Microsoft.AnalysisServices.AdomdClient.AdomdConnection", "Microsoft.PowerBI.AdomdClient.AdomdConnection" |
    Where-Object { $assembly.GetType($_) } | Select-Object -First 1
if (-not $typeName) { throw "No AdomdConnection type in $AdomdDll. Pass -AdomdDll with another client library." }

if (-not $Port) {
    $server = Get-Process msmdsrv -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $server) { throw "Open the .pbip in Power BI Desktop first (no model engine is running)." }
    $Port = (Get-NetTCPConnection -OwningProcess $server.Id -State Listen | Select-Object -First 1).LocalPort
}

$connection = [Activator]::CreateInstance($assembly.GetType($typeName), [object[]]@("Data Source=localhost:$Port"))
$connection.Open()
$command = $connection.CreateCommand()
$command.CommandText = Get-Content "$PSScriptRoot\dax_tests.dax" -Raw
$reader = $command.ExecuteReader()
$results = [ordered]@{}
if ($reader.Read()) {
    for ($i = 0; $i -lt $reader.FieldCount; $i++) {
        $name = $reader.GetName($i).Trim('[', ']')
        $results[$name] = if ($reader.IsDBNull($i)) { $null } else { [double]$reader.GetValue($i) }
    }
}
$connection.Close()
$results | ConvertTo-Json | Set-Content "$PSScriptRoot\dax_results.json" -Encoding UTF8
"Saved $($results.Count) DAX results to tests\dax\dax_results.json"
