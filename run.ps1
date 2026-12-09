# Script de lancement de la plateforme Collège Catts Pressoir
Set-Location $PSScriptRoot

$pythonExe = $null
if ($env:VIRTUAL_ENV -and (Test-Path "$env:VIRTUAL_ENV\Scripts\python.exe")) {
    $pythonExe = "$env:VIRTUAL_ENV\Scripts\python.exe"
} elseif (Test-Path "C:\Users\khysh\AppData\Local\Python\bin\python.exe") {
    $pythonExe = "C:\Users\khysh\AppData\Local\Python\bin\python.exe"
} else {
    $pythonExe = "python"
}

& $pythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
