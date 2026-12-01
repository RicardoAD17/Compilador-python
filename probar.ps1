$ErrorActionPreference = 'Stop'
$pythonProyecto = Join-Path $PSScriptRoot 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonProyecto)) { throw 'Ejecuta primero iniciar.ps1 para crear el entorno.' }
& $pythonProyecto -B (Join-Path $PSScriptRoot 'tests\test_final.py')
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas del compilador o simulador.' }
& $pythonProyecto -B (Join-Path $PSScriptRoot 'tests\test_ui.py')
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas de la interfaz.' }

& $pythonProyecto -B (Join-Path $PSScriptRoot 'tests\test_protocolo.py')
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas del protocolo del simulador.' }

& $pythonProyecto -B (Join-Path $PSScriptRoot 'tests\test_strings.py')
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas de string.' }
& $pythonProyecto -B (Join-Path $PSScriptRoot 'tests\test_ui_strings.py')
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas de tema y entrada string.' }
