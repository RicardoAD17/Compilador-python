"""Contrato del simulador: salida del programa y eventos técnicos en canales separados."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'IDE'))
from compilar import compilar

class ProtocoloTests(unittest.TestCase):
    def ejecutar(self,fuente,entradas=(),modo='--ide'):
        resultado=compilar(fuente)
        with tempfile.TemporaryDirectory(prefix='tm_protocolo_') as carpeta:
            archivo=Path(carpeta)/'programa.tm';archivo.write_text(resultado.tm,encoding='utf-8')
            proceso=subprocess.run([str(ROOT/'Tiny/tm_reales.exe'),modo,str(archivo)],input='\n'.join(map(str,entradas))+ ('\n' if entradas else ''),capture_output=True,text=True,encoding='utf-8',timeout=10)
        eventos=[]
        if modo=='--ide':
            for linea in proceso.stderr.splitlines():
                self.assertTrue(linea.startswith('@TM '),linea)
                eventos.append(json.loads(linea[4:]))
        return proceso,eventos

    def test_60_ejercicios_salida_limpia(self):
        casos=json.loads((ROOT/'ejercicios/casos.json').read_text(encoding='utf-8'))
        for caso in casos:
            with self.subTest(grupo=caso['grupo'],ejercicio=caso['ejercicio']):
                fuente=(ROOT/caso['archivo']).read_text(encoding='utf-8')
                proceso,eventos=self.ejecutar(fuente,caso['entradas'])
                self.assertEqual(proceso.returncode,0,proceso.stdout+proceso.stderr)
                valores=[float(v) for v in re.findall(r'(?m)^([-+]?[0-9]+(?:\.[0-9]*)?(?:[eE][-+]?[0-9]+)?)\s*$',proceso.stdout)]
                self.assertEqual(len(valores),len(caso['esperado']),(valores,caso['esperado']))
                for actual,esperado in zip(valores,caso['esperado']):self.assertTrue(math.isclose(actual,esperado,rel_tol=1e-8,abs_tol=1e-8))
                self.assertNotIn('Enter value',proceso.stdout)
                self.assertNotIn('HALT:',proceso.stdout)
                self.assertNotIn('instruction prints',proceso.stdout)
                self.assertEqual(eventos[-1]['event'],'halt')

    def test_tipos_de_entrada_y_eventos(self):
        proceso,eventos=self.ejecutar('main { int n; float x; cin >> n >> x; cout << n+x; }',[2,1.5])
        self.assertEqual(proceso.stdout,'3.5\n')
        self.assertEqual([e['type'] for e in eventos if e['event']=='input'],['int','float'])
        self.assertEqual([e['event'] for e in eventos],['started','input','running','input','running','output','halt'])

    def test_texto_literal_no_se_filtra(self):
        mensaje='HALT: texto propio\nEnter value for INF instruction: ejemplo\nOUT instruction prints: mensaje\n'
        fuente='main { cout << '+json.dumps(mensaje,ensure_ascii=False)+'; }'
        proceso,eventos=self.ejecutar(fuente)
        self.assertEqual(proceso.stdout,mensaje)
        self.assertEqual([e['event'] for e in eventos],['started','output','halt'])

    def test_errores_no_se_ocultan(self):
        proceso,eventos=self.ejecutar('main { cout << "Antes del error\\n"; cout << 1/0; }')
        self.assertEqual(proceso.returncode,2)
        self.assertEqual(proceso.stdout,'Antes del error\n')
        self.assertEqual(eventos[-1],{'event':'error','message':'Division by 0'})

    def test_modo_consola_conserva_diagnosticos(self):
        proceso,_=self.ejecutar('main { int x; cin >> x; cout << x; }',[9],modo='--run')
        self.assertEqual(proceso.returncode,0)
        self.assertIn('Enter value for IN instruction',proceso.stdout)
        self.assertIn('OUT instruction prints: 9',proceso.stdout)
        self.assertIn('HALT:',proceso.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
