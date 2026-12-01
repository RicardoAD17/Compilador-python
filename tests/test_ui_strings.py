"""String en la ventana y propagación de tema al IDE, visores y salida existente."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import sys,time
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'IDE'))
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtCore import QProcess,Qt,qInstallMessageHandler
from PyQt6.QtGui import QFontDatabase,QFont
from PyQt6.QtTest import QTest
from ide_window import IDE
from tema import paleta
qInstallMessageHandler(lambda t,c,m:None if ('propagateSizeHints' in m or 'raise()' in m or 'font directory' in m) else print(m,file=sys.stderr))
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf','consola.ttf','consolab.ttf'):
    ruta=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/f
    if ruta.is_file():QFontDatabase.addApplicationFont(str(ruta))
app.setFont(QFont('Segoe UI',10))
mensajes=[]
QMessageBox.warning=lambda *args:mensajes.append(args[2])
QMessageBox.critical=lambda *args:mensajes.append(args[2])
w=IDE();w.resize(1250,850);w.show();app.processEvents();v=w.ventana_ejecucion

def esperar(condicion,mensaje):
    limite=time.monotonic()+8
    while time.monotonic()<limite:
        app.processEvents()
        if condicion():return
        time.sleep(0.005)
    raise AssertionError(mensaje+'\n'+v.salida.toPlainText()+'\n'+v.debug.toPlainText())

def captura(nombre):
    base=os.environ.get('COMPILADOR_CAPTURA')
    if base:
        app.processEvents();time.sleep(0.03);v.salida.viewport().repaint();app.processEvents()
        v.grab().save(str(Path(base).with_name(Path(base).stem+'_'+nombre+'.png')))
        if nombre in ('oscuro_espera','claro_espera'):
            w.grab().save(str(Path(base).with_name(Path(base).stem+'_'+nombre+'_ide.png')))

fuente='''main {
    string nombre, saludo;
    cout << "¿Cómo te llamas?\\n";
    cin >> nombre;
    saludo = "Hola, " + nombre + "!\\n";
    cout << saludo;
    if (nombre == "") then cout << "Recibí una cadena vacía.\\n"; end
}'''
w.get_current_editor().setPlainText(fuente);w.run_ejecucion()
esperar(lambda:v.estado=='esperando' and v.tipo_entrada=='string','No solicitó string')
assert w.is_dark_theme and v.oscuro and w.archivos_compilacion.oscuro and v.archivos.oscuro
assert paleta(True)['fondo'] in v.styleSheet()
assert 'background: transparent' in v.insignia.styleSheet() and 'border: none' in v.insignia.styleSheet()
assert 'Texto completo' in v.entrada.placeholderText()
v.entrada.setText('Ana López')
visor=w.archivos_compilacion.ver('programa.tm')
assert visor.oscuro and 'LDCS' in visor.texto.toPlainText() and 'INS' in visor.texto.toPlainText()
captura('oscuro_espera')
texto_antes=v.salida.toPlainText()
w.toggle_tema();app.processEvents()
assert not w.is_dark_theme and not v.oscuro and not visor.oscuro
assert not w.archivos_compilacion.oscuro and not v.archivos.oscuro
assert v.entrada.text()=='Ana López' and v.estado=='esperando'
assert v.salida.toPlainText()==texto_antes
assert paleta(False)['fondo'] in v.styleSheet()
captura('claro_espera')
w.toggle_tema();app.processEvents();assert v.oscuro and visor.oscuro
visor.close()
QTest.keyClick(v.entrada,Qt.Key.Key_Return)
esperar(lambda:v.estado=='finalizado','No terminó lectura string')
assert v.salida.toPlainText()=='¿Cómo te llamas?\n> Ana López\nHola, Ana López!\n',repr(v.salida.toPlainText())
assert 'INS instruction' in v.debug.toPlainText()
assert 'INS instruction' not in v.salida.toPlainText()
captura('oscuro_resultado')
texto_antes=v.salida.toPlainText();w.toggle_tema();app.processEvents()
assert v.salida.toPlainText()==texto_antes
captura('claro_resultado')
# Reiniciar admite una cadena vacía; Enter no debe quedar ignorado.
v.boton_reiniciar.click();esperar(lambda:v.estado=='esperando','No reinició')
assert v.entrada.text()==''
QTest.keyClick(v.entrada,Qt.Key.Key_Return)
esperar(lambda:v.estado=='finalizado','No aceptó cadena vacía')
assert 'Hola, !' in v.salida.toPlainText() and 'cadena vacía' in v.salida.toPlainText()
# Los espacios iniciales y finales se conservan.
v.boton_reiniciar.click();esperar(lambda:v.estado=='esperando','No reinició segunda vez')
v.entrada.setText('  Ana  ');QTest.keyClick(v.entrada,Qt.Key.Key_Return)
esperar(lambda:v.estado=='finalizado','No terminó lectura con espacios')
assert 'Hola,   Ana  !' in v.salida.toPlainText()
# La UI impide enviar un texto excesivo pero mantiene la espera activa.
v.boton_reiniciar.click();esperar(lambda:v.estado=='esperando','No reinició límite')
v.entrada.setText('x'*4097);QTest.keyClick(v.entrada,Qt.Key.Key_Return)
assert v.estado=='esperando' and 'demasiado largo' in v.ayuda.text()
v.close();esperar(lambda:w.proceso_tm.state()==QProcess.ProcessState.NotRunning,'No detuvo proceso')
for i in range(w.tabs_editor.count()):w.tabs_editor.widget(i).document().setModified(False)
w.close();app.processEvents()
assert not mensajes,mensajes
print('UI string/tema OK: oscuro y claro sincronizados, estado discreto, lectura UTF-8/vacía/espacios, visores y conservación de salida.')
