"""Ventana de ejecución y acceso a los archivos de una compilación guardada."""
from pathlib import Path
import math
import re

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from tema import ESTADOS, paleta, colores_estado, estilo_dialogo, estilo_archivos


def etiqueta(texto, parent=None):
    label = QLabel(texto, parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class VisorArchivo(QDialog):
    """Abre el archivo real guardado, incluso si Windows no asocia .tm o .ci."""
    def __init__(self, ruta, parent=None, oscuro=True):
        super().__init__(parent)
        self.ruta = Path(ruta)
        self.setWindowTitle('Archivo compilado — ' + self.ruta.name)
        self.setModal(False)
        self.resize(820, 600)
        self.oscuro = oscuro
        layout = QVBoxLayout(self)
        path_label = etiqueta(str(self.ruta))
        path_label.setWordWrap(True)
        path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(path_label)
        self.texto = QTextEdit()
        self.texto.setReadOnly(True)
        self.texto.setFont(QFont('Consolas', 10))
        self.texto.setPlainText(self.ruta.read_text(encoding='utf-8-sig'))
        layout.addWidget(self.texto)
        fila = QHBoxLayout()
        externo = QPushButton('Abrir con aplicación del sistema')
        externo.setToolTip('Usa la aplicación asociada a este tipo de archivo en Windows.')
        externo.clicked.connect(self.abrir_externo)
        cerrar = QPushButton('Cerrar')
        cerrar.clicked.connect(self.close)
        fila.addWidget(externo)
        fila.addStretch()
        fila.addWidget(cerrar)
        layout.addLayout(fila)
        self.aplicar_tema(oscuro)

    def aplicar_tema(self, oscuro):
        self.oscuro = oscuro
        self.setStyleSheet(estilo_dialogo(oscuro))

    def abrir_externo(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ruta))):
            QMessageBox.information(self, 'Archivo abierto aquí', 'Windows no tiene una aplicación asociada. Puedes revisar el archivo en esta ventana.')


class ArchivosCompilacion(QFrame):
    def __init__(self, titulo='Archivos de la compilación', parent=None):
        super().__init__(parent)
        self.setObjectName('archivos')
        self.oscuro = True
        self.carpeta = None
        self.visores = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.addWidget(etiqueta(titulo))
        fila = QHBoxLayout()
        self.botones = {}
        for nombre, texto in [('programa.tm', 'Ver .tm'), ('programa.ci', 'Ver .ci'), ('fuente.txt', 'Ver fuente')]:
            boton = QPushButton(texto)
            boton.clicked.connect(lambda checked=False, archivo=nombre: self.ver(archivo))
            self.botones[nombre] = boton
            fila.addWidget(boton)
        self.boton_carpeta = QPushButton('Abrir carpeta')
        self.boton_carpeta.clicked.connect(self.abrir_carpeta)
        fila.addWidget(self.boton_carpeta)
        fila.addStretch()
        layout.addLayout(fila)
        self.ruta_label = etiqueta('Genera código para habilitar estos archivos.')
        self.ruta_label.setWordWrap(True)
        self.ruta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ruta_label.setStyleSheet('color: #64748b; font-size: 11px;')
        layout.addWidget(self.ruta_label)
        self.establecer(None)
        self.aplicar_tema(True)

    def aplicar_tema(self, oscuro):
        self.oscuro = oscuro
        self.setStyleSheet(estilo_archivos(oscuro))
        self.ruta_label.setStyleSheet(f"color: {paleta(oscuro)['secundario']}; font-size: 11px;")
        for visor in self.visores:
            visor.aplicar_tema(oscuro)

    def establecer(self, carpeta):
        self.carpeta = Path(carpeta).resolve() if carpeta else None
        for nombre, boton in self.botones.items():
            valido = bool(self.carpeta and (self.carpeta / nombre).is_file())
            boton.setEnabled(valido)
            boton.setToolTip(str(self.carpeta / nombre) if self.carpeta else 'Compila el programa actual primero.')
        self.boton_carpeta.setEnabled(bool(self.carpeta and self.carpeta.is_dir()))
        self.ruta_label.setText(str(self.carpeta) if self.carpeta else 'Genera código para habilitar estos archivos.')

    def ver(self, nombre):
        if not self.carpeta or nombre not in self.botones:
            return None
        try:
            visor = VisorArchivo(self.carpeta / nombre, self.window(), self.oscuro)
        except (OSError, UnicodeError) as error:
            QMessageBox.warning(self, 'No se pudo abrir el archivo', str(error))
            return None
        self.visores = [v for v in self.visores if v.isVisible()]
        self.visores.append(visor)
        visor.show()
        return visor

    def abrir_carpeta(self):
        if self.carpeta and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.carpeta))):
            QMessageBox.warning(self, 'No se pudo abrir la carpeta', str(self.carpeta))


class VentanaEjecucion(QDialog):
    enviar_dato = pyqtSignal(str)
    detener = pyqtSignal()
    reiniciar = pyqtSignal()
    cambio_estado = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Ejecución del programa')
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setModal(False)
        self.resize(760, 640)
        self.setMinimumSize(620, 500)
        self.oscuro = getattr(parent, "is_dark_theme", True)
        self._fragmentos_salida = []
        self._entrada_invalida = False
        self.estado = 'listo'
        self.tipo_entrada = None
        self.carpeta = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        cabecera = QHBoxLayout()
        titulo = etiqueta('Ejecución')
        titulo.setStyleSheet('font-size: 18px; font-weight: 600;')
        cabecera.addWidget(titulo)
        cabecera.addStretch()
        self.insignia = etiqueta('')
        cabecera.addWidget(self.insignia)
        layout.addLayout(cabecera)
        self.programa = etiqueta('No hay una ejecución cargada.')
        self.programa.setWordWrap(True)
        self.programa.setStyleSheet('color: #64748b;')
        layout.addWidget(self.programa)
        self.salida = QTextEdit()
        self.salida.setReadOnly(True)
        self.salida.setFont(QFont('Consolas', 11))
        self.salida.setPlaceholderText('Aquí aparecerán los mensajes y resultados de tu programa.')
        layout.addWidget(self.salida, 1)
        entrada_fila = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText('La entrada se habilita cuando el programa solicita un dato.')
        self.entrada.returnPressed.connect(self._enviar)
        entrada_fila.addWidget(self.entrada, 1)
        self.boton_enviar = QPushButton('Enviar')
        self.boton_enviar.setObjectName('enviar')
        self.boton_enviar.clicked.connect(self._enviar)
        entrada_fila.addWidget(self.boton_enviar)
        layout.addLayout(entrada_fila)
        self.ayuda = etiqueta('')
        self.ayuda.setWordWrap(True)
        self.ayuda.setStyleSheet('color: #64748b;')
        layout.addWidget(self.ayuda)
        controles = QHBoxLayout()
        self.boton_detener = QPushButton('Detener')
        self.boton_detener.setObjectName('detener')
        self.boton_detener.clicked.connect(self.detener.emit)
        self.boton_reiniciar = QPushButton('Reiniciar esta compilación')
        self.boton_reiniciar.setToolTip('Vuelve a ejecutar la fuente guardada que aparece en esta ventana.')
        self.boton_reiniciar.clicked.connect(self.reiniciar.emit)
        controles.addWidget(self.boton_detener)
        controles.addWidget(self.boton_reiniciar)
        controles.addStretch()
        self.depuracion = QCheckBox('Mostrar depuración de TM')
        controles.addWidget(self.depuracion)
        layout.addLayout(controles)
        self.debug = QTextEdit()
        self.debug.setReadOnly(True)
        self.debug.setFont(QFont('Consolas', 9))
        self.debug.setMaximumHeight(155)
        self.debug.setPlaceholderText('Eventos técnicos del simulador, separados de la salida del programa.')
        self.debug.document().setMaximumBlockCount(3000)
        self.debug.hide()
        self.depuracion.toggled.connect(self.debug.setVisible)
        layout.addWidget(self.debug)
        self.archivos = ArchivosCompilacion('Archivos de esta ejecución')
        layout.addWidget(self.archivos)
        for boton in self.findChildren(QPushButton):
            boton.setAutoDefault(False)
        self.establecer_estado('listo')
        self.aplicar_tema(self.oscuro)

    @property
    def activa(self):
        return self.estado in ('iniciando', 'ejecutando', 'esperando')

    def preparar(self, carpeta, nombre):
        self.carpeta = Path(carpeta)
        self.salida.clear()
        self._fragmentos_salida.clear()
        self.debug.clear()
        self.entrada.clear()
        self.tipo_entrada = None
        self.programa.setText(nombre + ' · Se ejecuta la fuente guardada de esta compilación.')
        self.archivos.establecer(carpeta)
        self.establecer_estado('iniciando')

    def establecer_estado(self, estado, detalle=''):
        self.estado = estado
        self._entrada_invalida = False
        texto, color, fondo = colores_estado(estado, self.oscuro)
        self.insignia.setText(texto)
        self.insignia.setStyleSheet(f'color: {color}; background: transparent; border: none; padding: 0; font-weight: normal;')
        esperando = estado == 'esperando'
        self.entrada.setEnabled(esperando)
        self.boton_enviar.setEnabled(esperando)
        self.boton_detener.setEnabled(self.activa)
        self.boton_reiniciar.setEnabled(not self.activa and self.carpeta is not None)
        self.ayuda.setStyleSheet(f"color: {paleta(self.oscuro)['secundario']};")
        textos = {
            'listo': 'Presiona Ejecutar en el IDE para comenzar.',
            'iniciando': 'Preparando el programa…',
            'ejecutando': 'El programa está trabajando. Puedes detenerlo en cualquier momento.',
            'esperando': 'Escribe un dato y pulsa Enter o Enviar.',
            'finalizado': 'El programa terminó correctamente.',
            'detenido': 'La ejecución fue detenida.',
            'error': 'Revisa el error mostrado en la salida.',
        }
        self.ayuda.setText(detalle or textos[estado])
        self.cambio_estado.emit(estado, texto)

    def aplicar_tema(self, oscuro):
        self.oscuro = oscuro
        p = paleta(oscuro)
        self.setStyleSheet(estilo_dialogo(oscuro))
        self.programa.setStyleSheet(f"color: {p['secundario']};")
        _, color, fondo = colores_estado(self.estado, oscuro)
        self.insignia.setStyleSheet(f'color: {color}; background: transparent; border: none; padding: 0; font-weight: normal;')
        self.ayuda.setStyleSheet(f"color: {p['error'] if self._entrada_invalida else p['secundario']};")
        self.archivos.aplicar_tema(oscuro)
        # Los formatos de texto ya insertados también deben cambiar de tema.
        desplazamiento = self.salida.verticalScrollBar().value()
        self.salida.clear()
        for texto, clase in self._fragmentos_salida:
            self._insertar_salida(texto, clase)
        self.salida.verticalScrollBar().setValue(desplazamiento)

    def esperar_dato(self, tipo):
        self.tipo_entrada = tipo
        if tipo == 'string':
            placeholder = 'Texto completo, por ejemplo Ana López'
            detalle = 'Escribe una línea de texto; también puedes enviar una línea vacía.'
        elif tipo == 'float':
            placeholder = 'Número real, por ejemplo 7.5'
            detalle = 'Se solicita un número real; usa punto decimal.'
        else:
            placeholder = 'Número entero, por ejemplo 9'
            detalle = 'Se solicita un número entero.'
        self.entrada.setPlaceholderText(placeholder)
        self.establecer_estado('esperando', detalle)
        self.entrada.setFocus()

    def agregar_salida(self, texto, clase='salida'):
        if texto:
            self._fragmentos_salida.append((texto, clase))
            self._insertar_salida(texto, clase)

    def _insertar_salida(self, texto, clase):
        p = paleta(self.oscuro)
        cursor = self.salida.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        formato = QTextCharFormat()
        formato.setForeground(QColor({'salida': p['texto'], 'entrada': p['entrada'], 'error': p['error']}[clase]))
        cursor.insertText(texto, formato)
        self.salida.setTextCursor(cursor)
        self.salida.ensureCursorVisible()

    def registrar_debug(self, texto):
        cursor = self.debug.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(texto.rstrip('\n') + '\n')
        self.debug.setTextCursor(cursor)
        self.debug.ensureCursorVisible()

    def mostrar_error(self, texto):
        if self.salida.toPlainText() and not self.salida.toPlainText().endswith('\n'):
            self.agregar_salida('\n')
        self.agregar_salida('Error de ejecución: ' + texto + '\n', 'error')
        self.establecer_estado('error', texto)

    def _enviar(self):
        if self.estado != 'esperando':
            return
        dato = self.entrada.text() if self.tipo_entrada == 'string' else self.entrada.text().strip()
        if not dato and self.tipo_entrada != 'string':
            return
        try:
            if self.tipo_entrada == 'string':
                if any(c in dato for c in ('\x00', '\n', '\r')) or len(dato.encode('utf-8')) > 4096:
                    raise ValueError()
            elif self.tipo_entrada == 'float':
                if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', dato) or not math.isfinite(float(dato)):
                    raise ValueError()
            elif not re.fullmatch(r'[+-]?[0-9]+', dato) or not -2147483648 <= int(dato) <= 2147483647:
                raise ValueError()
        except (ValueError, UnicodeError):
            self._entrada_invalida = True
            self.ayuda.setStyleSheet(f"color: {paleta(self.oscuro)['error']};")
            mensajes = {'string': 'Texto inválido o demasiado largo. Envía una sola línea más corta.',
                        'float': 'Dato inválido. Introduce un número real con punto decimal.',
                        'int': 'Dato inválido. Introduce un entero de 32 bits.'}
            self.ayuda.setText(mensajes[self.tipo_entrada])
            return
        if self.salida.toPlainText() and not self.salida.toPlainText().endswith('\n'):
            self.agregar_salida('\n')
        self.agregar_salida('> ' + dato + '\n', 'entrada')
        self.registrar_debug('Entrada enviada: ' + dato)
        self.entrada.clear()
        self.establecer_estado('ejecutando')
        self.enviar_dato.emit(dato)

    def closeEvent(self, event):
        if self.activa:
            self.detener.emit()
        event.accept()

    def reject(self):
        # Escape debe tener la misma semántica que cerrar la ventana.
        self.close()
