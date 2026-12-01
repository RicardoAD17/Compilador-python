$ErrorActionPreference = 'Stop'
$raizProyecto = $PSScriptRoot
$candidatos = @('C:\msys64\ucrt64\bin\gcc.exe', 'C:\msys64\ucrt64\bin\cc.exe')
$compiladorC = $candidatos | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $compiladorC) {
    $comando = Get-Command gcc -ErrorAction SilentlyContinue
    if ($comando) { $compiladorC = $comando.Source }
}
if (-not $compiladorC) { throw 'Instala GCC en MSYS2 UCRT64: pacman -S mingw-w64-ucrt-x86_64-gcc' }
$env:Path = (Split-Path -Parent $compiladorC) + ';' + $env:Path
& $compiladorC -x c -std=gnu11 -O2 -Wall -Wextra -Werror (Join-Path $raizProyecto 'Tiny\TM.C') -o (Join-Path $raizProyecto 'Tiny\tm_reales.exe')
if ($LASTEXITCODE -ne 0) { throw 'No se pudo compilar TM. Cierra cualquier simulador abierto y revisa los errores.' }
Write-Output 'Simulador compilado correctamente.'
