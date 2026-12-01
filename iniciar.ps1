$ErrorActionPreference = 'Stop'
$raizProyecto = $PSScriptRoot
$pythonProyecto = Join-Path $raizProyecto 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonProyecto)) {
    py -3 -m venv (Join-Path $raizProyecto 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno. Instala Python 3.10 o posterior.' }
    & $pythonProyecto -m pip install -r (Join-Path $raizProyecto 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias.' }
}
& $pythonProyecto (Join-Path $raizProyecto 'IDE\main.py')
