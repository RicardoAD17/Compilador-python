"""Integración del IDE y ventana modeless, sin abrir aplicaciones externas."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import sys,time
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'IDE'))
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtCore import QProcess, Qt, qInstallMessageHandler
from PyQt6.QtGui import QFontDatabase,QFont,QDesktopServices
from PyQt6.QtTest import QTest
from ide_window import IDE
from ventana_ejecucion import VentanaEjecucion
qInstallMessageHandler(lambda tipo,ctx,mensaje: None if ('propagateSizeHints' in mensaje or 'raise()' in mensaje) else print(mensaje,file=sys.stderr))
app=QApplication([])
for nombre in ('segoeui.ttf','segoeuib.ttf','consola.ttf','consolab.ttf'):
    fuente=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/nombre
    if fuente.is_file(): QFontDatabase.addApplicationFont(str(fuente))
app.setFont(QFont('Segoe UI',10))
mensajes=[]
QMessageBox.warning=lambda *args:mensajes.append(args[2])
QMessageBox.critical=lambda *args:mensajes.append(args[2])
w=IDE();w.resize(1250,850);w.show();app.processEvents()
v=w.ventana_ejecucion

def esperar(condicion,mensaje,segundos=8):
    limite=time.monotonic()+segundos
    while time.monotonic()<limite:
        app.processEvents()
        if condicion():return
        time.sleep(0.005)
    raise AssertionError(mensaje+'\nEstado: '+v.estado+'\n'+v.salida.toPlainText()+'\n'+v.debug.toPlainText())

def enviar(dato):
    v.entrada.setText(dato)
    QTest.keyClick(v.entrada,Qt.Key.Key_Return)
    app.processEvents()

def comenzar(fuente):
    w.get_current_editor().setPlainText(fuente)
    w.run_ejecucion()

def captura(nombre):
    app.processEvents();time.sleep(0.03);app.processEvents()
    base=os.environ.get('COMPILADOR_CAPTURA')
    if base:
        app.processEvents();v.repaint();v.salida.viewport().repaint();v.grab().save(str(Path(base).with_name(Path(base).stem+'_'+nombre+'.png')))

comenzar('main { float nota; cout << "Introduce tu calificación:\\n"; cin >> nota; if(nota>=8.0) then cout << "aprobado=1\\n"; else cout << "reprobado=0\\n"; end }')
esperar(lambda:v.estado=='esperando' and 'calificación' in v.salida.toPlainText(),'No pidió entrada real')
assert v.isVisible() and not v.isModal()
assert v.tipo_entrada=='float' and v.entrada.isEnabled() and v.boton_enviar.isEnabled()
assert 'INF instruction' not in v.salida.toPlainText()
assert 'INF instruction' in v.debug.toPlainText() and v.debug.isHidden()
captura('esperando')
enviar('abc');assert v.estado=='esperando' and 'Dato inválido' in v.ayuda.text()
enviar('1_000');assert v.estado=='esperando'
enviar('9')
esperar(lambda:v.estado=='finalizado','No finalizó la ejecución')
assert v.salida.toPlainText()=='Introduce tu calificación:\n> 9\naprobado=1\n', repr(v.salida.toPlainText())
assert 'HALT' not in v.salida.toPlainText() and 'Enter value' not in v.salida.toPlainText()
assert 'HALT: 0,0,0' in v.debug.toPlainText()
assert not v.entrada.isEnabled() and not v.boton_detener.isEnabled() and v.boton_reiniciar.isEnabled()
assert 'finalizada' in v.insignia.text()
captura('finalizado')
v.depuracion.setChecked(True);assert v.debug.isVisible()
captura('depuracion');v.depuracion.setChecked(False)
carpeta=v.carpeta
assert carpeta==w._archivos_compilados
for nombre in ('programa.tm','programa.ci','fuente.txt'):
    assert w.archivos_compilacion.botones[nombre].isEnabled()
    visor=v.archivos.ver(nombre)
    assert visor and visor.texto.isReadOnly()
    assert visor.texto.toPlainText()==(carpeta/nombre).read_text(encoding='utf-8')
    visor.close()
abiertas=[]
with patch.object(QDesktopServices,'openUrl',side_effect=lambda url:abiertas.append(url.toLocalFile()) or True):
    v.archivos.abrir_carpeta()
assert Path(abiertas[0])==carpeta
# Editar invalida los enlaces actuales, pero no cambia la fuente guardada de la ejecución anterior.
w.get_current_editor().setPlainText('main { cout << 12345; }')
assert not w.vista_tm.toPlainText() and w.archivos_compilacion.carpeta is None
assert not w.archivos_compilacion.botones['programa.tm'].isEnabled()
assert v.archivos.carpeta==carpeta
v.boton_reiniciar.click()
esperar(lambda:v.estado=='esperando','Reiniciar no utilizó la fuente guardada')
enviar('7.9');esperar(lambda:v.estado=='finalizado','No finalizó reinicio')
assert 'reprobado=0' in v.salida.toPlainText() and '12345' not in v.salida.toPlainText()
assert v.carpeta==carpeta
# Dos entradas de distinto tipo y resultado numérico sin prefijo técnico.
comenzar('main { int n; float x; cin >> n >> x; cout << "Total: " << n*x; }')
esperar(lambda:v.estado=='esperando' and v.tipo_entrada=='int','No pidió entero')
enviar('2.5');assert v.estado=='esperando' and 'Dato inválido' in v.ayuda.text()
enviar('2');esperar(lambda:v.estado=='esperando' and v.tipo_entrada=='float','No pidió segundo dato')
enviar('2.5');esperar(lambda:v.estado=='finalizado','No terminó entradas múltiples')
assert 'Total: 5' in v.salida.toPlainText(),v.salida.toPlainText()
assert 'instruction prints' not in v.salida.toPlainText()
# Error visible, estado rojo y depuración separada.
comenzar('main { int n; cin >> n; cout << 1/n; }')
esperar(lambda:v.estado=='esperando','No pidió divisor');enviar('0')
esperar(lambda:w.proceso_tm.state()==QProcess.ProcessState.NotRunning and v.estado=='error','No reportó división por cero')
assert 'División entre cero' in v.salida.toPlainText()
assert 'Division by 0' in v.debug.toPlainText() and not v.entrada.isEnabled()
captura('error')
# No se filtra texto del usuario que parezca un mensaje técnico.
comenzar('main { cout << "HALT: texto del usuario\\nEnter value for INF instruction: texto propio\\n"; }')
esperar(lambda:v.estado=='finalizado','No terminó salida literal')
assert 'HALT: texto del usuario' in v.salida.toPlainText()
assert 'Enter value for INF instruction: texto propio' in v.salida.toPlainText()
# Cerrar la ventana detiene el proceso; abrirla no crea otra instancia.
comenzar('main { while(true) { } }')
esperar(lambda:w.proceso_tm.state()==QProcess.ProcessState.Running,'No arrancó ciclo')
v.close()
esperar(lambda:w.proceso_tm.state()==QProcess.ProcessState.NotRunning and v.estado=='detenido','Cerrar no detuvo TM')
w._mostrar_ventana_ejecucion();assert v.isVisible()
assert len(w.findChildren(VentanaEjecucion))==1
# Fallo al iniciar: botones deshabilitados y mensaje visible, sin quedar esperando.
w._stop_requested=False;w._hubo_error_tm=False
v.preparar(carpeta,'Prueba de inicio fallido')
w.proceso_tm.start(str(ROOT/'Tiny'/'no_existe.exe'),['--ide','programa.tm'])
esperar(lambda:v.estado=='error','No mostró el fallo al iniciar')
assert not v.entrada.isEnabled() and not v.boton_detener.isEnabled()
v.establecer_estado('detenido')
# Eventos fragmentados: no se depende de los límites de cada lectura de tubería.
w._buffer_eventos_tm='';w._stop_requested=False;w._hubo_error_tm=False
w._procesar_eventos_tm('@TM {"event":"in')
assert v.estado=='detenido'
w._procesar_eventos_tm('put","type":"int"}\n')
assert v.estado=='esperando'
v.establecer_estado('detenido')
# Un fallo de análisis no abre ni ejecuta un archivo anterior.
w.get_current_editor().setPlainText('main { int x; x=true; }')
w.run_ejecucion()
assert mensajes and w.proceso_tm.state()==QProcess.ProcessState.NotRunning and w._archivos_compilados is None
assert not w.archivos_compilacion.botones['programa.tm'].isEnabled()
for i in range(w.tabs_editor.count()):w.tabs_editor.widget(i).document().setModified(False)
v.close();w.close();app.processEvents()
print('IDE OK: ventana independiente, estados, validación, salida limpia, depuración, archivos, reinicio, errores y cierre seguro.')
