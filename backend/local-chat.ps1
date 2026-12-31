# Run in one PowerShell terminal for the model and another for the API.
param([ValidateSet('model','api','evaluate','browser')][string]$Mode='api')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$models=Join-Path $env:LOCALAPPDATA 'DocuMind-AI/models'
$weights=Join-Path $models 'qwen11.gguf'
$server=Join-Path $models 'llama-b8500/llama-server.exe'
$py=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$env:DOCUMIND_LLM_MODEL='Qwen2.5-1.5B-Instruct'
if($Mode -eq 'model'){
    if((Get-FileHash -LiteralPath $weights).Hash -ne '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'){
        throw 'Invalid Qwen file. See PHASE11.md.'
    }
    & $server -m $weights --host 127.0.0.1 --port 18411 -c 8192 -np 1 -t 4 -a $env:DOCUMIND_LLM_MODEL --no-webui --no-slots --log-disable
    exit $LASTEXITCODE
}
$env:DOCUMIND_LLM_LOCAL='true'
$env:DOCUMIND_LLM_BASE_URL='http://127.0.0.1:18411/v1'
$env:DOCUMIND_LLM_TEMPERATURE='0'
if($Mode -eq 'api'){
    & $py -m app
    exit $LASTEXITCODE
}
$env:DOCUMIND_TEST_LLM='1'
if($Mode -eq 'evaluate'){
    & $py -m pytest tests/evaluate_chat.py -qs --tb=short
}else{
    & $py -m tests.browser
}
exit $LASTEXITCODE
