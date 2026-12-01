"""String pasa por el compilador y se ejecuta en el simulador C, no en Python."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'IDE'))
from compilar import compilar, ErrorCompilacion

def literal(texto):return json.dumps(texto,ensure_ascii=False)

class StringTests(unittest.TestCase):
    def ejecutar(self,fuente,entrada='',codigo=0,modo='--ide'):
        r=compilar(fuente)
        with tempfile.TemporaryDirectory(prefix='string_tm_') as d:
            p=Path(d)/'programa.tm';p.write_text(r.tm,encoding='utf-8')
            x=subprocess.run(([str(ROOT/'Tiny/tm_reales.exe'),str(p)] if modo=='interactivo' else [str(ROOT/'Tiny/tm_reales.exe'),modo,str(p)]),input=entrada,text=True,encoding='utf-8',capture_output=True,timeout=15)
        self.assertEqual(x.returncode,codigo,x.stdout+x.stderr)
        if modo=='--ide':
            for linea in x.stderr.splitlines():
                self.assertTrue(linea.startswith('@TM '));json.loads(linea[4:])
        return x,r
    def test_declaracion_asignacion_y_vacia(self):
        x,r=self.ejecutar('main { string a,b="Hola"; cout << "["+a+"]|"+b; }')
        self.assertEqual(x.stdout,'[]|Hola')
        self.assertEqual([s['tipo'] for s in r.simbolos],['string','string'])
        self.assertIn('LDCS',r.tm);self.assertIn('STS',r.tm);self.assertIn('OUTS',r.tm)
        self.assertIn('declare string a@0 = ""',r.ci)
    def test_copias_tienen_valor(self):
        x,_=self.ejecutar('main { string a="A",b; b=a; a=a+"B"; cout << b+"|"+a; }')
        self.assertEqual(x.stdout,'A|AB')
    def test_concatenacion_y_parentesis(self):
        x,r=self.ejecutar('main { string a="a",b="b",c="c"; cout << (a+b)+(c+"d"); }')
        self.assertEqual(x.stdout,'abcd');self.assertIn('CATS',r.tm);self.assertIn('concat',r.ci)
    def test_lectura_linea_completa(self):
        for dato in ['Ana López','  dos espacios  ','','   ','\\ruta\\archivo','"comillas"','niño 😊']:
            with self.subTest(dato=dato):
                x,_=self.ejecutar('main { string s; cin >> s; cout << "["+s+"]"; }',dato+'\n')
                self.assertEqual(x.stdout,'['+dato+']')
                eventos=[json.loads(l[4:]) for l in x.stderr.splitlines()]
                self.assertEqual([e['type'] for e in eventos if e['event']=='input'],['string'])
    def test_entradas_intercaladas(self):
        x,_=self.ejecutar('main { string a,b; int n; float x; cin >> a >> n >> b >> x; cout << a+"|"+b+"|"; cout << n+x; }','Ana María\n2\nLópez\n1.5\n')
        self.assertEqual(x.stdout,'Ana María|López|3.5\n')
    def test_comparaciones(self):
        for a,b in [('a','b'),('igual','igual'),('','a'),('Z','a'),('niño','niña'),('á','z')]:
            for op,esperado in [('==',a==b),('!=',a!=b),('<',a<b),('<=',a<=b),('>',a>b),('>=',a>=b)]:
                with self.subTest(a=a,b=b,op=op):
                    x,_=self.ejecutar('main { cout << ('+literal(a)+op+literal(b)+'); }')
                    self.assertEqual(x.stdout,str(int(esperado))+'\n')
    def test_ciclos_condiciones_y_ambitos(self):
        fuente='''main { string s="A"; int i=0;
        while(i<3) { s=s+"b"; i++; }
        if(s=="Abbb" && s!="") then string s="interior"; cout << s+"|"; end
        cout << s; }'''
        x,_=self.ejecutar(fuente);self.assertEqual(x.stdout,'interior|Abbb')
    def test_escapes_y_utf8(self):
        for texto in ['línea\nsegunda\tcolumna','"hola"\\carpeta','Español 😊','a\rb','\b\f']:
            with self.subTest(texto=texto):
                x,_=self.ejecutar('main { string s='+literal(texto)+'; cout << s; }')
                # subprocess convierte CR a LF en modo texto; se compara con esa normalización.
                self.assertEqual(x.stdout,texto.replace('\r\n','\n').replace('\r','\n'))
                eventos=[json.loads(l[4:]) for l in x.stderr.splitlines()]
                self.assertEqual([e['value'] for e in eventos if e['event']=='output'],[texto])
    def test_limites(self):
        for texto in ['x'*4096,'á'*2048,'😊'*1024]:
            with self.subTest(bytes=len(texto.encode('utf-8'))):
                x,_=self.ejecutar('main { string s='+literal(texto)+'; cout << s; }')
                self.assertEqual(x.stdout,texto)
        x,_=self.ejecutar('main { string a='+literal('x'*2048)+'; cout << a+a+"!"; }',codigo=2)
        self.assertIn('String length limit exceeded',x.stderr)
        x,_=self.ejecutar('main { string s; cin >> s; }','x'*4097+'\n',codigo=2)
        self.assertIn('String length limit exceeded',x.stderr)
    def test_errores_de_tipos_y_constantes(self):
        malos=['string s; s=1;','int n; n="a";','float x; x="a";','bool b; b="a";',
               'cout << "a"+1;','cout << "a"-"b";','cout << "a"*2;',
               'string s; s++;','cout << -"a";','cout << +"a";',
               'if("a") then cout << 1; end','cout << ("a"==1);',
               'cout << '+literal('x'*4097)+';','cout << "\\0";']
        for cuerpo in malos:
            with self.subTest(cuerpo=cuerpo[:70]):
                with self.assertRaises((ErrorCompilacion,ValueError)):compilar('main {'+cuerpo+'}')
    def test_recoleccion_de_memoria_en_ciclo(self):
        fuente='''main { string s; int n=0,j,v; while(n<1500) {
        s=""; v=n; j=0; while(j<13) { if(v%2==0) then s=s+"a"; else s=s+"b"; end v=v/2; j++; } n++; }
        cout << s; }'''
        x,_=self.ejecutar(fuente)
        self.assertEqual(x.stdout,''.join('b' if 1499&(1<<i) else 'a' for i in range(13)))
    def test_entrada_sin_nulo_y_sin_nueva_linea_final(self):
        x,_=self.ejecutar('main { string s; cin >> s; cout << s; }','texto sin salto final')
        self.assertEqual(x.stdout,'texto sin salto final')
        self.ejecutar('main { string s; cin >> s; }','a\x00b\n',codigo=2)
        self.ejecutar('main { string s; cin >> s; }','',codigo=2)

    def test_limite_de_valores_vivos(self):
        nombres=[f's{i}' for i in range(4096)]
        fuente='main { string '+','.join(nombres)+';'+''.join(f'{n}="valor{i}";' for i,n in enumerate(nombres))+'}'
        x,_=self.ejecutar(fuente,codigo=2)
        self.assertIn('String memory exhausted',x.stderr)

    def test_reset_interactivo(self):
        x,_=self.ejecutar('main { string s; cin >> s; cout << "["+s+"]\\n"; }','g\nprimera\nc\ng\nsegunda\nq\n',modo='interactivo')
        self.assertIn('[primera]',x.stdout);self.assertIn('[segunda]',x.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
