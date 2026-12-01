"""Pruebas funcionales: compilan fuente y ejecutan el .tm en el simulador C real."""
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'IDE'))
from compilar import compilar, ErrorCompilacion

class FinalTests(unittest.TestCase):
    def ejecutar(self,fuente,entradas=(),codigo=0):
        r=compilar(fuente)
        self.assertIn('HALT',r.tm)
        self.assertIn('tres direcciones',r.ci)
        with tempfile.TemporaryDirectory(prefix='tm_test_') as d:
            p=Path(d)/'programa.tm';p.write_text(r.tm,encoding='utf-8')
            x=subprocess.run([str(ROOT/'Tiny/tm_reales.exe'),'--run',str(p)],input='\n'.join(map(str,entradas))+ ('\n' if entradas else ''),text=True,encoding='utf-8',capture_output=True,timeout=10)
        self.assertEqual(x.returncode,codigo,x.stdout+x.stderr)
        vals=[float(v) for v in re.findall(r'OUTF? instruction prints:\s*([-+\d.eE]+)',x.stdout)]
        return vals,x.stdout+x.stderr
    def verificar(self,fuente,esperado,entradas=()):
        actual,_=self.ejecutar(fuente,entradas)
        self.assertEqual(len(actual),len(esperado),(actual,esperado))
        for a,b in zip(actual,esperado): self.assertTrue(math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8),(actual,esperado))
    def test_60_ejercicios(self):
        casos=json.loads((ROOT/'ejercicios/casos.json').read_text(encoding='utf-8'))
        self.assertEqual(len(casos),60)
        for c in casos:
            with self.subTest(grupo=c['grupo'],ejercicio=c['ejercicio']):
                self.verificar((ROOT/c['archivo']).read_text(encoding='utf-8'),c['esperado'],c['entradas'])
    def test_expresiones(self):
        casos=[
         ('-2147483648',-2147483648), ('2147483647> -2147483648',1), ('2+3*4',14), ('(2+3)*4',20), ('2^3^2',512), ('-2^2',-4), ('(-2)^2',4),
         ('2.0^(-3)',0.125), ('0^0',1), ('7/2',3), ('7.0/2',3.5), ('7/2.0',3.5),
         ('-7/2',-3), ('-7%2',-1), ('7%-2',1), ('-7%-2',-1),
         ('(2.5+3)*(4.0-1)/2',8.25), ('1.5e2+2e1',170),
         ('true || false && false',1), ('false || true && false',0), ('!!true',1),
         ('false && (1/0>0)',0), ('true || (1/0>0)',1), ('!(2.5>=3)',1),
         ('2.0==2',1), ('2.1!=2',1), ('2.1>2',1), ('2.0<=2',1),
         ('(2^3)+(3^2)',17), ('2^(1+2)',8), ('(2.0^2)+(3.0^2)',13)]
        for expr,esperado in casos:
            with self.subTest(expr=expr): self.verificar('main { cout << '+expr+'; }',[esperado])
    def test_efectos_y_ambitos(self):
        self.verificar('main { int x=2; cout << x++ << ++x << x-- << --x << x; }',[2,4,4,2,2])
        self.verificar('main { float x=2.5; cout << x++ << ++x << x-- << --x << x; }',[2.5,4.5,4.5,2.5,2.5])
        self.verificar('main { int x=7; if(true) then int x=3; cout << x; end cout << x; }',[3,7])
        self.verificar('main { int x=0; cout << false && (++x>0) << true || (++x>0) << x; }',[0,1,0])
        self.verificar('main { float x=3; int y=2; cout << x << x+y << y; }',[3,5,2])
    def test_ciclos_anidados(self):
        self.verificar('main { int i=0,j; while(i<3) { j=0; while(j<2) { cout << i*10+j; j++; } i++; } }',[0,1,10,11,20,21])
        self.verificar('main { int i=0,j; do { j=0; while(j<2) { cout << i*10+j; j++; } i++; } while(i<2); }',[0,1,10,11])
        self.verificar('main { int i=5; do i++; until(i>=3); cout << i; }',[6])
        self.verificar('main { float x=0.0; while(x<1.0) { x=x+0.25; } cout << x; }',[1])
        self.verificar('main { int i=0; while(i>0) { cout << 99; } cout << 1; }',[1])
    def test_entradas_y_texto(self):
        vals,out=self.ejecutar('main { float x; int n; cin >> x >> n; cout << "Resultado: " << x+n << "Fin\\n"; }',[1.25,2])
        self.assertEqual(vals,[3.25]);self.assertIn('Resultado:',out);self.assertIn('Fin',out)
        self.verificar('main { bool b; cin >> b; cout << !b; }',[0],[2])
        self.verificar('main { int x; cin >> x; cout << x; }',[-2147483648],[-2147483648])
        _,out=self.ejecutar('main { cout << "Árbol, año y \\"comillas\\"\\n"; }')
        self.assertIn('Árbol, año y "comillas"',out)
    def test_errores_compilacion(self):
        malos=['main { int x; x=true; }','main { int x; float y; x=y; }',
         'main { cout << x; }','main { int x; int x; }','main { if(1) then cout << 1; end }',
         'main { cout << 2.0%1; }','main { cout << 2^0.5; }','main { cout << 1+; }',
         'main { cout << (1+2; }','main { int x }','main { @ }','main { /* sin cierre',
         'main { cout << ++2; }','main { cout << true+1; }']
        for fuente in malos:
            with self.subTest(fuente=fuente):
                with self.assertRaises((ErrorCompilacion,ValueError)):compilar(fuente)
    def test_errores_runtime(self):
        for expr,error in [('1/0','Division by 0'),('1.0/0.0','Division by 0'),('1%0','Division by 0'),('2^(-1)','Invalid exponent'),('2147483647+1','overflow'),('50000*50000','overflow'),('1e308*1e308','overflow')]:
            with self.subTest(expr=expr):
                _,out=self.ejecutar('main { cout << '+expr+'; }',codigo=2);self.assertIn(error,out)
        for entradas in [[],['abc'],['2.5']]:
            _,out=self.ejecutar('main { int x; cin >> x; cout << x; }',entradas,codigo=2);self.assertIn('Input',out)
        _,out=self.ejecutar('main { float x; cin >> x; }',['nan'],codigo=2);self.assertIn('Input',out)
    def test_limites_ejercicios(self):
        casos=json.loads((ROOT/'ejercicios/casos.json').read_text(encoding='utf-8'))
        fuentes={c['clave']:(ROOT/c['archivo']).read_text(encoding='utf-8') for c in casos}
        limites={
         'fibonacci':[([1],[0]),([2],[1]),([0],[-1])],
         'signo':[([0],[2]),([5],[0])],
         'creciente':[([1,1,2],[0]),([3,2,1],[0])],
         'impuesto':[([20],[20]),([40],[46]),([500],[690]),([501],[737.5])],
         'descuento':[([499],[499]),([500],[475]),([7000],[6230]),([15000],[12300]),([16000],[12000])],
         'votos':[([0],[0,0,0,0,0,0,0,0])],
         'ceros':[([-1],[0])], 'primos':[([2],[0])], 'perfectos':[([5],[])],
         'facultad':[([10,2,6,9],[0]),([10,2,7,8.5],[0]),([10,2,7,8.6],[10,2,1])],
         'funcion':[([2,-2],[0.0001]),([0,2],[0])],
         'boletos':[([1,2,3,4,5,-1,-1],[0,0,0,0,0,0])],
         'hospital':[([1,13,2],[50]),([1,22,2],[55]),([1,23,2],[50])],
         'extremos':[([1,-5],[-5,-5])],
         'llamadas':[([51]+[v for _ in range(51) for v in (3,1)],[0.6])],
        }
        for clave,pruebas in limites.items():
            for entradas,esperado in pruebas:
                with self.subTest(clave=clave,entradas=entradas[:5]):self.verificar(fuentes[clave],esperado,entradas)
    def test_tiny_original(self):
        p=subprocess.run([str(ROOT/'Tiny/tm_reales.exe'),'--run',str(ROOT/'Tiny/SAMPLE.TM')],input='5\n',text=True,capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertIn('prints: 120',p.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
