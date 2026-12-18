<#
  PeerLearn - Windows diagnostic for the two failing tests:
    tests/test_ai_providers.py::test_offline_quiz_and_flashcards_are_deterministic_and_valid
    tests/test_phases_4_8.py::test_ai_provider_status_safe

  HOW TO RUN (PowerShell, from the project folder):
      powershell -ExecutionPolicy Bypass -File scripts\diagnose_tests.ps1

  SAFE TO SHARE: it prints variable NAMES only (never values) and masks anything that looks like a key or password.
  It NEVER modifies or uploads your .env: the "clean room" run uses a temporary COPY without .env.
  The report is also saved to diagnose_report.txt (paste that file's text into the chat).
  NOTE: written without access to Windows; if anything errors, paste the red error text (it contains no secrets).
#>
$ErrorActionPreference = "Continue"
$report = New-Object System.Collections.Generic.List[string]

function Say([string]$text) { Write-Host $text; $report.Add($text) }
function Mask([string]$text) {
    $text = $text -replace '(gsk_|sk-|AIza|xai-|hf_)[A-Za-z0-9_\-]{6,}', '$1***'
    $text = $text -replace '(?i)(password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S+', '$1=***'
    $text = $text -replace '(?i)(postgres(ql)?://[^:\s]+:)[^@\s]+@', '$1***@'
    return $text
}

$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
$tests = @(
    "tests/test_ai_providers.py::test_offline_quiz_and_flashcards_are_deterministic_and_valid",
    "tests/test_phases_4_8.py::test_ai_provider_status_safe"
)
$aiPattern = '^(AI_|OLLAMA_|GROQ|GEMINI|OPENROUTER|OPENAI|ANTHROPIC|DATABASE_URL|PEERLEARN_)'

Say "=== 1. Environment ==="
Say (Mask ((& $py -c "import sys, locale; print('Python', sys.version.split()[0], '| default file encoding:', locale.getpreferredencoding())") -join ' '))
$pkgs = & $py -m pip list 2>$null | Select-String -Pattern '^(pytest|streamlit|bcrypt|requests|psycopg|python-dotenv)\s'
foreach ($p in $pkgs) { Say ("  " + $p.Line) }

Say ""
Say "=== 2. Configuration that can change the tests (names only, values hidden) ==="
if (Test-Path ".env") {
    Say "  .env file: FOUND in the project folder. Keys inside it:"
    foreach ($line in Get-Content ".env" -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#") -or -not $t.Contains("=")) { continue }
        $key, $value = $t.Split("=", 2)
        $state = if ($value.Trim() -eq "") { "empty" } else { "SET (value hidden)" }
        Say ("    {0} = {1}" -f $key.Trim(), $state)
    }
} else {
    Say "  .env file: not found"
}
$envNames = Get-ChildItem Env: | Where-Object { $_.Name -match $aiPattern } | ForEach-Object { $_.Name }
if ($envNames) { Say ("  Windows environment variables set: " + ($envNames -join ", ")) } else { Say "  Windows environment variables set: none of the relevant ones" }

Say ""
Say "=== 3. Is Ollama (a local AI) answering on this PC? ==="
try {
    $r = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 2
    $count = @($r.models).Count
    Say "  YES: something answers on localhost:11434 ($count model(s) installed). The tests assume no AI backend."
} catch {
    Say "  No: nothing answers on localhost:11434."
}

Say ""
Say "=== 4. The two tests, run in your real project folder (your .env and environment active) ==="
$out1 = (& $py -m pytest -q --tb=short -p no:cacheprovider @tests 2>&1 | Out-String)
Say (Mask $out1)
$inPlaceOk = $out1 -match '2 passed'

Say ""
Say "=== 5. The same tests in a CLEAN ROOM (temporary copy WITHOUT .env, AI variables removed, Ollama blocked) ==="
$clean = Join-Path $env:TEMP "peerlearn_cleanroom"
if (Test-Path $clean) { Remove-Item $clean -Recurse -Force }
robocopy . $clean /E /XD .git data backups __pycache__ .venv venv .pytest_cache /XF .env *.db *.zip /NFL /NDL /NJH /NJS /NP | Out-Null
$saved = @{}
Get-ChildItem Env: | Where-Object { $_.Name -match $aiPattern } | ForEach-Object { $saved[$_.Name] = $_.Value; Remove-Item ("Env:\" + $_.Name) }
$env:OLLAMA_BASE_URL = "http://127.0.0.1:9"
Push-Location $clean
$out2 = (& $py -m pytest -q --tb=short -p no:cacheprovider @tests 2>&1 | Out-String)
Pop-Location
Remove-Item "Env:\OLLAMA_BASE_URL" -ErrorAction SilentlyContinue
foreach ($k in $saved.Keys) { Set-Item -Path ("Env:\" + $k) -Value $saved[$k] }     # restore this window's variables
Remove-Item $clean -Recurse -Force -ErrorAction SilentlyContinue
Say (Mask $out2)
$cleanOk = $out2 -match '2 passed'

Say ""
Say "=== 6. Verdict ==="
if ($inPlaceOk) {
    Say "  Both tests PASS in your project folder. Nothing to fix (or you already have the updated tests/conftest.py)."
} elseif ($cleanOk) {
    Say "  FAIL in your folder, PASS in the clean room => the cause is YOUR ENVIRONMENT (see sections 2 and 3):"
    Say "  a key in .env / Windows variables, or Ollama running. The code is fine; the updated tests/conftest.py isolates the tests."
} else {
    Say "  FAIL in BOTH => not caused by your .env or Ollama. Paste sections 1 and 4-5 (above) in the chat."
}
$report | Set-Content -Path "diagnose_report.txt" -Encoding UTF8
Say ""
Say "Report saved to diagnose_report.txt (secrets masked). Paste its contents into the chat; do NOT paste your .env."
