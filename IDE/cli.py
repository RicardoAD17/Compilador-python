"""Compila un archivo del lenguaje; opcionalmente ejecuta su TM en consola."""
import argparse
from pathlib import Path
import subprocess
import sys
from compilar import compilar, ErrorCompilacion

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fuente',type=Path)
    parser.add_argument('--ejecutar',action='store_true')
    parser.add_argument('--entrada',type=Path,help='Datos numericos, uno por linea')
    parser.add_argument('--salida',type=Path,help='Carpeta para .tm y .ci')
    args=parser.parse_args()
    try:
        r=compilar(args.fuente.read_text(encoding='utf-8-sig'))
        carpeta=args.salida or args.fuente.resolve().parent/'salidas'/args.fuente.stem
        carpeta.mkdir(parents=True,exist_ok=True)
        tm=carpeta/'programa.tm';ci=carpeta/'programa.ci'
        tm.write_text(r.tm,encoding='utf-8');ci.write_text(r.ci,encoding='utf-8')
        print(f'TM: {tm.resolve()}\nCI: {ci.resolve()}',flush=True)
        if args.ejecutar:
            exe=Path(__file__).resolve().parent.parent/'Tiny'/'tm_reales.exe'
            if args.entrada:
                with args.entrada.open('r',encoding='utf-8-sig') as entrada:
                    return subprocess.run([str(exe),'--run',str(tm.resolve())],stdin=entrada).returncode
            return subprocess.run([str(exe),'--run',str(tm.resolve())]).returncode
        return 0
    except (ErrorCompilacion,ValueError,NotImplementedError,OSError) as error:
        print(str(error),file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
