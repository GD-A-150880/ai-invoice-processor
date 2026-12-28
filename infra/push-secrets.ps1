# Copies the app's secrets into AWS SSM Parameter Store (encrypted, free standard tier).
# Run from the project folder:  .\infra\push-secrets.ps1
# Nothing secret is printed on screen.
$prefix = "/ai-invoice-processor"

function Put-Secret($name, $value) {
    aws ssm put-parameter --name "$prefix/$name" --type SecureString --value $value --overwrite | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Host "saved $name" } else { Write-Host "FAILED $name" -ForegroundColor Red }
}

# 1. Values that are already in .env
$envFile = @{}
Get-Content .env | Where-Object { $_ -match '^\s*[A-Z_]+\s*=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2
    $envFile[$k.Trim()] = $v.Trim().Trim('"').Trim("'")
}
foreach ($name in "OPENAI_API_KEY", "SUPABASE_URL", "SUPABASE_SERVICE_KEY", "GOOGLE_SHEET_ID") {
    if ($envFile[$name]) { Put-Secret $name $envFile[$name] } else { Write-Host "MISSING $name in .env" -ForegroundColor Red }
}

# 2. The Google key, read straight from the file
Put-Secret "GOOGLE_KEY_JSON" "file://google-key.json"

# 3. The two passwords (same as Railway, or new ones)
foreach ($name in "APP_PASSWORD", "INTAKE_API_KEY") {
    $secure = Read-Host -AsSecureString "Paste $name"
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    Put-Secret $name $plain
}

Write-Host "`nStored parameters:"
aws ssm get-parameters-by-path --path $prefix --query "Parameters[].Name" --output table
