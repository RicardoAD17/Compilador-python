import os
import codecs
import json
import tempfile
import subprocess
from pathlib import Path
from PyQt6.QtWidgets import (
    QMainWindow, QSplitter, QTabWidget, QTextEdit, QFileDialog,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QTreeWidget, QTreeWidgetItem, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel
)
from PyQt6.QtCore import Qt, QProcess
from PyQt6.QtGui import QColor, QBrush, QFont
from editor import CodeEditor
from status_bar import actualizar_posicion
from tool_bar import crear_toolbar
from menu_bar import crear_menu
from analizador_lexico.analizador import analizar
from analizador_sintactico import AnalizadorSintactico, NodoAST
from analizador_semantico import AnalizadorSemantico
from generador import GeneradorTM
from compilar import compilar, ErrorCompilacion
from ventana_ejecucion import VentanaEjecucion, ArchivosCompilacion
from tema import colores_estado, estilo_ide

class IDE(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IDE Python - Compilador")
        self.resize(1000, 700)

        self.contador_sin_nombre = 1
        self.is_dark_theme = True

        # Guardar últimos resultados para exportar
        self._ultimo_ast       = None
        self._ultimos_errores_sint = []
        self._ultimo_ast_semantico = None
        self._ultimos_errores_sem = []

        # ── Pestañas del Editor ───────────────────────────────────────
        self.tabs_editor = QTabWidget()
        self.tabs_editor.setTabsClosable(True)
        self.tabs_editor.tabCloseRequested.connect(self.cerrar_pestana)
        self.tabs_editor.currentChanged.connect(self.update_status)

        # ── Panel derecho ─────────────────────────────────────────────
        self.tabs_derechos = QTabWidget()

        # Pestaña Léxico
        self.tabla_lexico = QTableWidget()
        self.tabla_lexico.setColumnCount(4)
        self.tabla_lexico.setHorizontalHeaderLabels(["Tipo de Token", "Lexema", "Línea", "Columna"])
        header = self.tabla_lexico.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_lexico.verticalHeader().setVisible(False)

        # Pestaña Sintáctico: árbol + botón exportar
        self.arbol_sintactico = QTreeWidget()
        self.arbol_sintactico.setHeaderLabel("Árbol Sintáctico Abstracto (AST)")
        self.arbol_sintactico.setFont(QFont("Consolas", 10))

        btn_exportar_arbol = QPushButton("💾  Exportar árbol a archivo...")
        btn_exportar_arbol.setFixedHeight(32)
        btn_exportar_arbol.clicked.connect(self.exportar_arbol)

        panel_sint = QWidget()
        layout_sint = QVBoxLayout(panel_sint)
        layout_sint.setContentsMargins(0, 0, 0, 0)
        layout_sint.setSpacing(4)
        layout_sint.addWidget(btn_exportar_arbol)
        layout_sint.addWidget(self.arbol_sintactico)

        self.tabs_derechos.addTab(self.tabla_lexico, "Análisis Léxico")
        self.tabs_derechos.addTab(panel_sint,        "Análisis Sintáctico")
        self.arbol_semantico = QTreeWidget()
        self.arbol_semantico.setHeaderLabel("AST con anotaciones semánticas")
        self.arbol_semantico.setFont(QFont("Consolas", 10))
        self.tabs_derechos.addTab(self.arbol_semantico, "Análisis Semántico")
        self.vista_tm = QTextEdit()
        self.vista_tm.setReadOnly(True)
        self.vista_tm.setFont(QFont("Consolas", 10))
        self.tabs_editor.currentChanged.connect(
            lambda _: self._invalidar_generacion()
        )
        self.tabs_derechos.addTab(
            self.vista_tm,
            "Código Intermedio — TM",
        )
        self.vista_ci = QTextEdit()
        self.vista_ci.setReadOnly(True)
        self.vista_ci.setFont(QFont("Consolas", 10))
        self.tabs_derechos.addTab(self.vista_ci, "Tres direcciones — .ci")
        self._resultado = None
        self._archivos_compilados = None
        self.proceso_tm = QProcess(self)
        self.proceso_tm.started.connect(self._proceso_iniciado_tm)
        self.proceso_tm.readyReadStandardOutput.connect(self._leer_salida_tm)
        self.proceso_tm.readyReadStandardError.connect(self._leer_error_tm)
        self.proceso_tm.finished.connect(self._terminar_tm)
        self.proceso_tm.errorOccurred.connect(self._error_proceso_tm)
        self.tabla_simbolos = QTableWidget()
        self.tabla_simbolos.setColumnCount(4)
        self.tabla_simbolos.setHorizontalHeaderLabels(["Identificador", "Tipo", "Líneas", "Desplazamiento"])
        self.tabla_simbolos.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabs_derechos.addTab(self.tabla_simbolos, "Tabla de Símbolos")

        # ── Panel inferior ────────────────────────────────────────────
        self.tabs_inferiores = QTabWidget()
        self.ventana_ejecucion = VentanaEjecucion(self)
        self.ventana_ejecucion.enviar_dato.connect(self._escribir_dato_tm)
        self.ventana_ejecucion.detener.connect(self._detener_tm)
        self.ventana_ejecucion.reiniciar.connect(self._reiniciar_tm)
        self.ventana_ejecucion.cambio_estado.connect(self._actualizar_resumen_tm)
        self._ultima_ejecucion = None
        self._stop_requested = False
        # Alias para las acciones existentes: los controles viven en la ventana aparte.
        self.consola_tm = self.ventana_ejecucion.salida
        self.entrada_tm = self.ventana_ejecucion.entrada
        self.boton_enviar = self.ventana_ejecucion.boton_enviar
        self.boton_detener = self.ventana_ejecucion.boton_detener
        panel_ejecucion = QWidget()
        layout_ejecucion = QVBoxLayout(panel_ejecucion)
        self.resumen_ejecucion = QLabel("La entrada y salida se muestran en una ventana independiente.")
        self.resumen_ejecucion.setWordWrap(True)
        layout_ejecucion.addWidget(self.resumen_ejecucion)
        abrir_ejecucion = QPushButton("Abrir ventana de ejecución")
        abrir_ejecucion.clicked.connect(self._mostrar_ventana_ejecucion)
        layout_ejecucion.addWidget(abrir_ejecucion)
        self.consola_generacion = QTextEdit()
        self.consola_generacion.setReadOnly(True)
        self.consola_generacion.setPlaceholderText("Aquí se muestran errores de generación. La salida del programa está en la ventana de ejecución.")
        layout_ejecucion.addWidget(self.consola_generacion)
        self.tabs_inferiores.addTab(panel_ejecucion, "Ejecución / Generación")
        self.tabs_inferiores.addTab(QTextEdit(), "Errores Léxicos")

        # Errores sintácticos: consola + botón exportar
        consola_sint_widget = QWidget()
        layout_err_sint = QVBoxLayout(consola_sint_widget)
        layout_err_sint.setContentsMargins(0, 0, 0, 0)
        layout_err_sint.setSpacing(4)

        btn_exportar_errores = QPushButton("💾  Exportar errores a archivo...")
        btn_exportar_errores.setFixedHeight(32)
        btn_exportar_errores.clicked.connect(self.exportar_errores_sint)

        self.consola_errores_sint = QTextEdit()
        layout_err_sint.addWidget(btn_exportar_errores)
        layout_err_sint.addWidget(self.consola_errores_sint)

        self.tabs_inferiores.addTab(consola_sint_widget, "Errores Sintácticos")
        self.consola_errores_sem = QTextEdit()
        self.tabs_inferiores.addTab(self.consola_errores_sem, "Errores Semánticos")

        # ── Layout principal ──────────────────────────────────────────
        top_splitter = QSplitter(Qt.Orientation.Horizontal)
        top_splitter.addWidget(self.tabs_editor)
        panel_analisis = QWidget()
        layout_analisis = QVBoxLayout(panel_analisis)
        layout_analisis.setContentsMargins(0, 0, 0, 0)
        layout_analisis.addWidget(self.tabs_derechos, 1)
        self.archivos_compilacion = ArchivosCompilacion("Archivos de la última compilación")
        layout_analisis.addWidget(self.archivos_compilacion)
        top_splitter.addWidget(panel_analisis)
        top_splitter.setSizes([600, 400])

        main_splitter = QSplitter(Qt.Orientation.Vertical)
        main_splitter.addWidget(top_splitter)
        main_splitter.addWidget(self.tabs_inferiores)
        main_splitter.setSizes([500, 200])

        self.setCentralWidget(main_splitter)

        crear_toolbar(self)
        crear_menu(self)
        self.statusBar()
        self._aplicar_tema()
        self.nuevo_archivo()

    # ================================================================
    # UTILIDADES DE PESTAÑAS
    # ================================================================
    def get_current_editor(self):
        return self.tabs_editor.currentWidget()

    def update_status(self):
        editor = self.get_current_editor()
        if editor:
            actualizar_posicion(editor, self.statusBar())
        else:
            self.statusBar().clearMessage()

    # ================================================================
    # ANÁLISIS LÉXICO
    # ================================================================
    def run_lexico(self):
        editor = self.get_current_editor()
        if not editor:
            return

        codigo = editor.toPlainText()
        consola_errores = self.tabs_inferiores.widget(1)

        self.tabla_lexico.setRowCount(0)
        consola_errores.clear()

        tokens, errores = analizar(codigo)

        for row_index, t in enumerate(tokens):
            self.tabla_lexico.insertRow(row_index)
            item_tipo    = QTableWidgetItem(t['tipo'])
            item_lexema  = QTableWidgetItem(repr(t['lexema']))
            item_linea   = QTableWidgetItem(str(t['linea']))
            item_columna = QTableWidgetItem(str(t['columna']))
            item_linea.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_columna.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla_lexico.setItem(row_index, 0, item_tipo)
            self.tabla_lexico.setItem(row_index, 1, item_lexema)
            self.tabla_lexico.setItem(row_index, 2, item_linea)
            self.tabla_lexico.setItem(row_index, 3, item_columna)

        if errores:
            consola_errores.setTextColor(Qt.GlobalColor.red)
            consola_errores.append(f"Se encontraron {len(errores)} errores léxicos:\n")
            for e in errores:
                consola_errores.append(e['mensaje'])
            consola_errores.setTextColor(Qt.GlobalColor.white if self.is_dark_theme else Qt.GlobalColor.black)
        else:
            consola_errores.setTextColor(Qt.GlobalColor.green)
            consola_errores.append("Análisis Léxico completado sin errores. ✅")
            consola_errores.setTextColor(Qt.GlobalColor.white if self.is_dark_theme else Qt.GlobalColor.black)

        self.tabs_derechos.setCurrentIndex(0)
        self.tabs_inferiores.setCurrentIndex(1 if errores else 0)

    # ================================================================
    # ANÁLISIS SINTÁCTICO
    # ================================================================
    def run_sintactico(self):
        editor = self.get_current_editor()
        if not editor:
            return

        codigo = editor.toPlainText()

        # Paso 1: léxico
        tokens, _ = analizar(codigo)

        # Actualizar tabla léxica
        self.tabla_lexico.setRowCount(0)
        for row_index, t in enumerate(tokens):
            self.tabla_lexico.insertRow(row_index)
            li = QTableWidgetItem(str(t['linea']))
            co = QTableWidgetItem(str(t['columna']))
            li.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            co.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla_lexico.setItem(row_index, 0, QTableWidgetItem(t['tipo']))
            self.tabla_lexico.setItem(row_index, 1, QTableWidgetItem(repr(t['lexema'])))
            self.tabla_lexico.setItem(row_index, 2, li)
            self.tabla_lexico.setItem(row_index, 3, co)

        # Paso 2: sintáctico
        parser = AnalizadorSintactico(tokens)
        ast, errores_sint = parser.parsear()

        # Guardar resultados para exportar
        self._ultimo_ast            = ast
        self._ultimos_errores_sint  = errores_sint

        # Paso 3: mostrar árbol
        self.arbol_sintactico.clear()
        if ast:
            self.arbol_sintactico.addTopLevelItem(self._construir_item_arbol(ast))
            self.arbol_sintactico.expandAll()
        else:
            self.arbol_sintactico.addTopLevelItem(
                QTreeWidgetItem(["(sin árbol — revisa los errores)"])
            )

        # Paso 4: mostrar errores
        self.consola_errores_sint.clear()
        if errores_sint:
            self.consola_errores_sint.setTextColor(Qt.GlobalColor.red)
            self.consola_errores_sint.append(
                f"Se encontraron {len(errores_sint)} errores sintácticos:\n"
            )
            for e in errores_sint:
                self.consola_errores_sint.append(e['mensaje'])
        else:
            self.consola_errores_sint.setTextColor(Qt.GlobalColor.green)
            self.consola_errores_sint.append("Análisis Sintáctico completado sin errores. ✅")

        self.consola_errores_sint.setTextColor(
            Qt.GlobalColor.white if self.is_dark_theme else Qt.GlobalColor.black
        )

        self.tabs_derechos.setCurrentIndex(1)
        self.tabs_inferiores.setCurrentIndex(2 if errores_sint else 0)

    # ================================================================
    # EXPORTAR ÁRBOL
    # ================================================================
    def exportar_arbol(self):
        """Guarda el AST como archivo de texto con estructura de árbol visual."""
        if self._ultimo_ast is None:
            QMessageBox.warning(self, "Sin árbol",
                                "Primero ejecuta el Análisis Sintáctico.")
            return

        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar árbol sintáctico", "arbol_sintactico.txt",
            "Archivos de texto (*.txt);;Todos los archivos (*)"
        )
        if not ruta:
            return

        try:
            lineas = []
            lineas.append("=" * 60)
            lineas.append("  ÁRBOL SINTÁCTICO ABSTRACTO (AST)")
            lineas.append("=" * 60)
            lineas.append("")
            self._ast_a_texto(self._ultimo_ast, lineas, prefijo="", es_ultimo=True)
            lineas.append("")
            lineas.append("=" * 60)

            with open(ruta, 'w', encoding='utf-8') as f:
                f.write("\n".join(lineas))

            QMessageBox.information(self, "Exportado",
                                    f"Árbol guardado en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{str(e)}")

    def _ast_a_texto(self, nodo: NodoAST, lineas: list, prefijo: str, es_ultimo: bool):
        """
        Convierte el AST a texto con estilo de árbol de carpetas:
            programa  [L1]
            ├── main → main  [L1]
            └── lista_declaracion  [L2]
                ├── declaracion_variable  [L2]
                │   ├── tipo → int  [L2]
        """
        conector = "└── " if es_ultimo else "├── "

        # Etiqueta del nodo
        if nodo.valor:
            etiqueta = f"{nodo.tipo}  →  {nodo.valor}"
        else:
            etiqueta = nodo.tipo
        if nodo.linea is not None:
            etiqueta += f"   [L{nodo.linea}]"

        lineas.append(prefijo + conector + etiqueta)

        # Prefijo para los hijos
        extension = "    " if es_ultimo else "│   "
        nuevo_prefijo = prefijo + extension

        for idx, hijo in enumerate(nodo.hijos):
            ultimo_hijo = (idx == len(nodo.hijos) - 1)
            self._ast_a_texto(hijo, lineas, nuevo_prefijo, ultimo_hijo)

    # ================================================================
    # EXPORTAR ERRORES SINTÁCTICOS
    # ================================================================
    def exportar_errores_sint(self):
        """Guarda la lista de errores sintácticos en un archivo de texto."""
        if not self._ultimos_errores_sint and self._ultimo_ast is None:
            QMessageBox.warning(self, "Sin datos",
                                "Primero ejecuta el Análisis Sintáctico.")
            return

        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar errores sintácticos", "errores_sintacticos.txt",
            "Archivos de texto (*.txt);;Todos los archivos (*)"
        )
        if not ruta:
            return

        try:
            lineas = []
            lineas.append("=" * 60)
            lineas.append("  REPORTE DE ERRORES SINTÁCTICOS")
            lineas.append("=" * 60)
            lineas.append("")

            if self._ultimos_errores_sint:
                lineas.append(f"Total de errores encontrados: {len(self._ultimos_errores_sint)}")
                lineas.append("")
                for i, e in enumerate(self._ultimos_errores_sint, 1):
                    lineas.append(f"  [{i:02d}]  {e['mensaje']}")
            else:
                lineas.append("  ✅ Análisis Sintáctico completado sin errores.")

            lineas.append("")
            lineas.append("=" * 60)

            with open(ruta, 'w', encoding='utf-8') as f:
                f.write("\n".join(lineas))

            QMessageBox.information(self, "Exportado",
                                    f"Errores guardados en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{str(e)}")

    # ================================================================
    # ÁRBOL VISUAL (QTreeWidget)
    # ================================================================
    def _construir_item_arbol(self, nodo: NodoAST) -> QTreeWidgetItem:
        if nodo.valor:
            etiqueta = f"{nodo.tipo}  →  {nodo.valor}"
        else:
            etiqueta = nodo.tipo
        if nodo.linea is not None:
            etiqueta += f"   [L{nodo.linea}]"

        item = QTreeWidgetItem([etiqueta])
        item.setForeground(0, QBrush(QColor(self._color_nodo(nodo.tipo))))

        if nodo.tipo in ("programa", "lista_declaracion"):
            f = QFont()
            f.setBold(True)
            item.setFont(0, f)

        for hijo in nodo.hijos:
            item.addChild(self._construir_item_arbol(hijo))

        return item

    def _color_nodo(self, tipo: str) -> str:
        colores = {
            "programa":                  "#C678DD",
            "lista_declaracion":         "#C678DD",
            "declaracion_variable":      "#E5C07B",
            "identificadores":           "#E5C07B",
            "tipo":                      "#56B6C2",
            "id":                        "#ABB2BF",
            "asignacion":                "#61AFEF",
            "sent_expresion":            "#61AFEF",
            "sent_expresion_vacia":      "#61AFEF",
            "expresion_suelta":          "#61AFEF",
            "seleccion_if":              "#D19A66",
            "then":                      "#D19A66",
            "else":                      "#D19A66",
            "iteracion_while":           "#D19A66",
            "cuerpo_while":              "#D19A66",
            "repeticion_do_while":       "#D19A66",
            "cuerpo_do":                 "#D19A66",
            "sent_cin":                  "#98C379",
            "sent_cout":                 "#98C379",
            "salida":                    "#98C379",
            "expresion_relacional":      "#E06C75",
            "expresion_aditiva":         "#E06C75",
            "expresion_multiplicativa":  "#E06C75",
            "expresion_potencia":        "#E06C75",
            "op_logico":                 "#E06C75",
            "numero":                    "#D19A66",
            "cadena":                    "#98C379",
            "bool_literal":              "#56B6C2",
            "inc_dec":                   "#E5C07B",
            "inc_dec_postfijo":          "#E5C07B",
            "inc_dec_prefijo":           "#E5C07B",
            "error":                     "#FF0000",
        }
        return colores.get(tipo, "#FFFFFF")

    # ================================================================
    # FASES PENDIENTES
    # ================================================================
    def run_semantico(self):
        editor = self.get_current_editor()
        if not editor:
            return

        tokens, errores_lex = analizar(editor.toPlainText())
        parser = AnalizadorSintactico(tokens)
        ast, errores_sint = parser.parsear()
        self._ultimo_ast = ast
        self._ultimos_errores_sint = errores_sint
        self._ultimo_ast_semantico = None
        self._ultimos_errores_sem = []
        self.arbol_sintactico.clear()
        self.arbol_semantico.clear()
        self.tabla_simbolos.setRowCount(0)

        if ast:
            self.arbol_sintactico.addTopLevelItem(self._construir_item_arbol(ast))
            self.arbol_sintactico.expandAll()
        if errores_lex or errores_sint or ast is None:
            self._mostrar_errores_sem([{
                "mensaje": "Análisis semántico no ejecutado: corrige primero los errores mostrados en las pestañas Léxico y Sintáctico.",
                "linea": 0, "columna": 0,
            }])
            self.tabs_derechos.setCurrentIndex(1)
            self.tabs_inferiores.setCurrentIndex(3 if errores_sint else 1)
            return

        analizador = AnalizadorSemantico(ast)
        anotado, simbolos, errores = analizador.analizar()
        self._ultimo_ast_semantico = anotado
        self._ultimos_errores_sem = errores
        self.arbol_semantico.addTopLevelItem(self._construir_item_anotado(anotado))
        self.arbol_semantico.expandAll()
        for fila, simbolo in enumerate(simbolos):
            self.tabla_simbolos.insertRow(fila)
            valores = (simbolo["nombre"], simbolo["tipo"], ", ".join(str(x) for x in simbolo["lineas"]),
                       str(simbolo["desplazamiento"]))
            for columna, valor in enumerate(valores):
                self.tabla_simbolos.setItem(fila, columna, QTableWidgetItem(valor))
        self._mostrar_errores_sem(errores)
        self.tabs_derechos.setCurrentIndex(2)
        self.tabs_inferiores.setCurrentIndex(3)

    def _mostrar_errores_sem(self, errores):
        self.consola_errores_sem.clear()
        if errores:
            self.consola_errores_sem.setTextColor(Qt.GlobalColor.red)
            self.consola_errores_sem.append(f"Se encontraron {len(errores)} errores / incidencias:\n")
            for error in errores:
                self.consola_errores_sem.append(error["mensaje"])
        else:
            self.consola_errores_sem.setTextColor(Qt.GlobalColor.green)
            self.consola_errores_sem.append("Análisis Semántico completado sin errores. ✅")
        self.consola_errores_sem.setTextColor(Qt.GlobalColor.white if self.is_dark_theme else Qt.GlobalColor.black)

    def _construir_item_anotado(self, nodo):
        etiqueta = nodo.tipo
        if nodo.valor is not None:
            etiqueta += f" → {nodo.valor}"
        if nodo.linea is not None:
            etiqueta += f" [L{nodo.linea}]"
        if getattr(nodo, "tipo_dato", None):
            etiqueta += f" : {nodo.tipo_dato}"
        if getattr(nodo, "conversion", None):
            etiqueta += f" [conversión {nodo.conversion}]"
        if getattr(nodo, "valor_constante", None) is not None:
            etiqueta += f" [valor={nodo.valor_constante}]"
        item = QTreeWidgetItem([etiqueta])
        item.setForeground(0, QBrush(QColor(self._color_nodo(nodo.tipo))))
        for hijo in nodo.hijos:
            item.addChild(self._construir_item_anotado(hijo))
        return item

    def _invalidar_generacion(self):
        self.vista_tm.clear()
        self.vista_ci.clear()
        self._resultado = None
        self._archivos_compilados = None
        self.archivos_compilacion.establecer(None)
        self._ultimo_ast = None
        self._ultimo_ast_semantico = None
        self.arbol_sintactico.clear()
        self.arbol_semantico.clear()
        self.tabla_lexico.setRowCount(0)
        self.tabla_simbolos.setRowCount(0)

    def run_intermedio(self):
        self._invalidar_generacion()
        editor = self.get_current_editor()
        if editor is None:
            return None
        try:
            resultado = compilar(editor.toPlainText())
            carpeta = Path(tempfile.mkdtemp(prefix="compilacion_", dir=self._carpeta_salidas()))
            (carpeta / "programa.tm").write_text(resultado.tm, encoding="utf-8")
            (carpeta / "programa.ci").write_text(resultado.ci, encoding="utf-8")
            (carpeta / "fuente.txt").write_text(resultado.fuente, encoding="utf-8")
        except (ErrorCompilacion, ValueError, NotImplementedError, OSError, RecursionError) as error:
            fase = getattr(error, "fase", "generación")
            indice = {"léxico": 1, "sintáctico": 2, "semántico": 3}.get(fase, 0)
            consola = {1: self.tabs_inferiores.widget(1), 2: self.consola_errores_sint,
                       3: self.consola_errores_sem, 0: self.consola_generacion}[indice]
            consola.setPlainText(str(error))
            self.tabs_inferiores.setCurrentIndex(indice)
            QMessageBox.warning(self, "Error de " + fase, str(error))
            return None
        self._resultado = resultado
        self._archivos_compilados = carpeta
        self.archivos_compilacion.establecer(carpeta)
        self.consola_generacion.clear()
        self._ultimo_ast = resultado.ast
        self._ultimo_ast_semantico = resultado.anotado
        self._ultimos_errores_sint = []
        self._ultimos_errores_sem = []
        self.arbol_sintactico.clear()
        self.arbol_sintactico.addTopLevelItem(self._construir_item_arbol(resultado.ast))
        self.arbol_semantico.clear()
        self.arbol_semantico.addTopLevelItem(self._construir_item_anotado(resultado.anotado))
        self.arbol_sintactico.expandToDepth(2)
        self.arbol_semantico.expandToDepth(2)
        self.tabla_lexico.setRowCount(len(resultado.tokens))
        for fila, token in enumerate(resultado.tokens):
            for columna, clave in enumerate(("tipo", "lexema", "linea", "columna")):
                self.tabla_lexico.setItem(fila, columna, QTableWidgetItem(str(token[clave])))
        self.tabla_simbolos.setRowCount(len(resultado.simbolos))
        for fila, simbolo in enumerate(resultado.simbolos):
            valores = (simbolo["nombre"], simbolo["tipo"], ", ".join(map(str, simbolo["lineas"])), simbolo["desplazamiento"])
            for columna, valor in enumerate(valores):
                self.tabla_simbolos.setItem(fila, columna, QTableWidgetItem(str(valor)))
        self.tabs_inferiores.widget(1).clear()
        self.consola_errores_sint.clear()
        self.consola_errores_sem.clear()
        self.vista_tm.setPlainText(resultado.tm)
        self.vista_ci.setPlainText(resultado.ci)
        self.tabs_derechos.setCurrentWidget(self.vista_tm)
        self.statusBar().showMessage("TM y .ci guardados en: " + str(carpeta))
        return resultado.tm

    def _carpeta_salidas(self):
        carpeta = Path(__file__).resolve().parent / "salida_tm"
        carpeta.mkdir(exist_ok=True)
        return carpeta

    def run_ejecucion(self):
        if self.proceso_tm.state() != QProcess.ProcessState.NotRunning:
            self._mostrar_ventana_ejecucion()
            return
        if self.run_intermedio() is None:
            return
        indice = self.tabs_editor.currentIndex()
        nombre = self.tabs_editor.tabText(indice) if indice >= 0 else "Programa"
        self._iniciar_tm(self._archivos_compilados, nombre)

    def _mostrar_ventana_ejecucion(self):
        self.ventana_ejecucion.show()
        self.ventana_ejecucion.raise_()
        self.ventana_ejecucion.activateWindow()

    def _iniciar_tm(self, carpeta, nombre):
        simulador = Path(__file__).resolve().parent.parent / "Tiny" / "tm_reales.exe"
        if not simulador.is_file():
            QMessageBox.warning(self, "Simulador no encontrado", "Compila Tiny/TM.C con compilar_tm.ps1.")
            return
        carpeta = Path(carpeta)
        if not (carpeta / "programa.tm").is_file():
            QMessageBox.warning(self, "Compilación no disponible", "El archivo .tm ya no existe. Vuelve a compilar desde el editor.")
            return
        self._ultima_ejecucion = (carpeta, nombre)
        self._stop_requested = False
        self._hubo_error_tm = False
        self._stdout_finalizado = False
        self._decodificador_tm = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._decodificador_error_tm = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._buffer_eventos_tm = ""
        self.ventana_ejecucion.preparar(carpeta, nombre)
        self._mostrar_ventana_ejecucion()
        self.proceso_tm.setWorkingDirectory(str(carpeta))
        self.proceso_tm.start(str(simulador), ["--ide", "programa.tm"])

    def _reiniciar_tm(self):
        if self._ultima_ejecucion and self.proceso_tm.state() == QProcess.ProcessState.NotRunning:
            self._iniciar_tm(*self._ultima_ejecucion)

    def _proceso_iniciado_tm(self):
        self.ventana_ejecucion.establecer_estado("ejecutando")

    def _actualizar_resumen_tm(self, estado, texto):
        _, color, fondo = colores_estado(estado, self.is_dark_theme)
        self.resumen_ejecucion.setText(texto + " · Abre la ventana para ver los datos y resultados.")
        self.resumen_ejecucion.setStyleSheet(f"color: {color}; background: transparent; padding: 4px 0; border: none;")

    def _agregar_salida_tm(self, texto):
        self.ventana_ejecucion.agregar_salida(texto)

    def _leer_salida_tm(self):
        datos = bytes(self.proceso_tm.readAllStandardOutput())
        if datos:
            self._agregar_salida_tm(self._decodificador_tm.decode(datos))

    def _leer_error_tm(self):
        datos = bytes(self.proceso_tm.readAllStandardError())
        if datos:
            self._procesar_eventos_tm(self._decodificador_error_tm.decode(datos))

    def _procesar_eventos_tm(self, texto, final=False):
        self._buffer_eventos_tm += texto
        while "\n" in self._buffer_eventos_tm:
            linea, self._buffer_eventos_tm = self._buffer_eventos_tm.split("\n", 1)
            self._procesar_linea_tm(linea.rstrip("\r"))
        if final and self._buffer_eventos_tm:
            self._procesar_linea_tm(self._buffer_eventos_tm.rstrip("\r"))
            self._buffer_eventos_tm = ""

    def _procesar_linea_tm(self, linea):
        if not linea:
            return
        if not linea.startswith("@TM "):
            self._registrar_error_tm(linea)
            return
        try:
            evento = json.loads(linea[4:])
        except (ValueError, TypeError):
            self._registrar_error_tm("No se pudo interpretar un evento del simulador.")
            self.ventana_ejecucion.registrar_debug(linea)
            return
        tipo = evento.get("event")
        if tipo == "input":
            # Drenar el texto previo del programa antes de habilitar la entrada.
            self._leer_salida_tm()
            tipo_dato = evento.get("type", "int")
            instruccion = {"string": "INS", "float": "INF", "int": "IN"}.get(tipo_dato, "IN")
            self.ventana_ejecucion.registrar_debug("Enter value for " + instruccion + " instruction")
            if not self._stop_requested and not self._hubo_error_tm:
                self.ventana_ejecucion.esperar_dato(tipo_dato)
        elif tipo in ("started", "running"):
            self.ventana_ejecucion.registrar_debug("TM: " + tipo)
            if not self._stop_requested and not self._hubo_error_tm:
                self.ventana_ejecucion.establecer_estado("ejecutando")
        elif tipo == "output":
            self.ventana_ejecucion.registrar_debug(str(evento.get("opcode")) + " instruction prints: " + str(evento.get("value")))
        elif tipo == "halt":
            self.ventana_ejecucion.registrar_debug("HALT: 0,0,0")
        elif tipo == "error":
            self._registrar_error_tm(str(evento.get("message", "Error del simulador")))
        else:
            self.ventana_ejecucion.registrar_debug(linea)

    def _registrar_error_tm(self, mensaje):
        traducciones = {
            "String length limit exceeded": "La cadena supera el máximo de longitud permitido.",
            "String memory exhausted": "Se agotó la memoria disponible para cadenas.",
            "Division by 0": "División entre cero.",
            "Integer/real overflow": "El resultado excede el rango numérico.",
            "Input ended or invalid": "El dato no es válido o terminó la entrada.",
            "Invalid exponent": "El exponente no es válido para una base entera.",
            "Instruction limit exceeded": "Se alcanzó el límite de instrucciones. Revisa los ciclos.",
            "Data Memory Fault": "Acceso fuera de la memoria de datos.",
            "Instruction Memory Fault": "Dirección de instrucción inválida.",
        }
        self.ventana_ejecucion.registrar_debug("TM ERROR: " + mensaje)
        if not self._stop_requested:
            self._hubo_error_tm = True
            self.ventana_ejecucion.mostrar_error(traducciones.get(mensaje, mensaje))

    def _escribir_dato_tm(self, dato):
        if self.proceso_tm.state() == QProcess.ProcessState.Running:
            self.proceso_tm.write((dato + "\n").encode("utf-8"))

    def _enviar_entrada_tm(self):
        self.ventana_ejecucion._enviar()

    def _terminar_tm(self, codigo, estado):
        self._leer_salida_tm()
        self._leer_error_tm()
        if not self._stdout_finalizado:
            self._agregar_salida_tm(self._decodificador_tm.decode(b"", final=True))
            self._procesar_eventos_tm(self._decodificador_error_tm.decode(b"", final=True), final=True)
            self._stdout_finalizado = True
        if self._stop_requested:
            self.ventana_ejecucion.establecer_estado("detenido")
        elif codigo == 0 and not self._hubo_error_tm:
            self.ventana_ejecucion.establecer_estado("finalizado")
        elif not self._hubo_error_tm:
            self._registrar_error_tm("El simulador terminó de forma inesperada.")

    def _error_proceso_tm(self, error):
        mensaje = self.proceso_tm.errorString()
        self.ventana_ejecucion.registrar_debug("QProcess: " + mensaje)
        if not self._stop_requested:
            self._registrar_error_tm("No se pudo iniciar o continuar el simulador: " + mensaje)

    def _detener_tm(self):
        if self.proceso_tm.state() != QProcess.ProcessState.NotRunning:
            self._stop_requested = True
            self.proceso_tm.kill()
            self.ventana_ejecucion.establecer_estado("detenido")

    # ================================================================
    # GESTIÓN DE ARCHIVOS
    # ================================================================
    def nuevo_archivo(self):
        nuevo_editor = CodeEditor()
        nuevo_editor.textChanged.connect(self._invalidar_generacion)
        nuevo_editor.set_theme(self.is_dark_theme)
        nuevo_editor.file_path = None
        nuevo_editor.document().setModified(False)
        nuevo_editor.cursorPositionChanged.connect(self.update_status)
        titulo = f"Sin Nombre {self.contador_sin_nombre}"
        self.contador_sin_nombre += 1
        index = self.tabs_editor.addTab(nuevo_editor, titulo)
        self.tabs_editor.setCurrentIndex(index)

    def abrir_archivo(self):
        archivo_ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir Archivo", "",
            "Archivos de Texto (*.txt);;Todos los Archivos (*)"
        )
        if archivo_ruta:
            for i in range(self.tabs_editor.count()):
                if getattr(self.tabs_editor.widget(i), 'file_path', None) == archivo_ruta:
                    self.tabs_editor.setCurrentIndex(i)
                    return
            try:
                with open(archivo_ruta, 'r', encoding='utf-8') as archivo:
                    contenido = archivo.read()
                nuevo_editor = CodeEditor()
                nuevo_editor.textChanged.connect(self._invalidar_generacion)
                nuevo_editor.set_theme(self.is_dark_theme)
                nuevo_editor.file_path = archivo_ruta
                nuevo_editor.setPlainText(contenido)
                nuevo_editor.document().setModified(False)
                nuevo_editor.cursorPositionChanged.connect(self.update_status)
                index = self.tabs_editor.addTab(nuevo_editor, os.path.basename(archivo_ruta))
                self.tabs_editor.setCurrentIndex(index)
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No se pudo leer el archivo:\n{str(e)}")

    def guardar_archivo(self):
        editor = self.get_current_editor()
        if not editor:
            return False
        if getattr(editor, 'file_path', None):
            try:
                with open(editor.file_path, 'w', encoding='utf-8') as archivo:
                    archivo.write(editor.toPlainText())
                editor.document().setModified(False)
                index = self.tabs_editor.indexOf(editor)
                self.tabs_editor.setTabText(index, os.path.basename(editor.file_path))
                QMessageBox.information(self, "Éxito", "Archivo guardado.")
                return True
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{str(e)}")
                return False
        else:
            return self.guardar_como()

    def guardar_como(self):
        editor = self.get_current_editor()
        if not editor:
            return False
        archivo_ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar Como", "",
            "Archivos de Texto (*.txt);;Todos los Archivos (*)"
        )
        if archivo_ruta:
            try:
                with open(archivo_ruta, 'w', encoding='utf-8') as archivo:
                    archivo.write(editor.toPlainText())
                editor.file_path = archivo_ruta
                editor.document().setModified(False)
                index = self.tabs_editor.indexOf(editor)
                self.tabs_editor.setTabText(index, os.path.basename(archivo_ruta))
                QMessageBox.information(self, "Éxito", "Archivo guardado.")
                return True
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{str(e)}")
                return False
        return False

    def cerrar_archivo(self):
        index = self.tabs_editor.currentIndex()
        if index != -1:
            self.cerrar_pestana(index)

    def cerrar_pestana(self, index):
        editor = self.tabs_editor.widget(index)
        if editor.document().isModified():
            self.tabs_editor.setCurrentIndex(index)
            titulo = self.tabs_editor.tabText(index)
            respuesta = QMessageBox.warning(
                self, "Cambios sin guardar",
                f"El archivo '{titulo}' tiene cambios.\n¿Desea guardarlos?",
                QMessageBox.StandardButton.Save |
                QMessageBox.StandardButton.Discard |
                QMessageBox.StandardButton.Cancel
            )
            if respuesta == QMessageBox.StandardButton.Save:
                if not self.guardar_archivo():
                    return
            elif respuesta == QMessageBox.StandardButton.Cancel:
                return
        self.tabs_editor.removeTab(index)

    def closeEvent(self, event):
        self._detener_tm()
        while self.tabs_editor.count() > 0:
            index = self.tabs_editor.currentIndex()
            editor = self.tabs_editor.widget(index)
            if editor.document().isModified():
                self.tabs_editor.setCurrentIndex(index)
                titulo = self.tabs_editor.tabText(index)
                respuesta = QMessageBox.warning(
                    self, "Cambios sin guardar",
                    f"El archivo '{titulo}' tiene cambios.\n¿Desea guardarlos antes de salir?",
                    QMessageBox.StandardButton.Save |
                    QMessageBox.StandardButton.Discard |
                    QMessageBox.StandardButton.Cancel
                )
                if respuesta == QMessageBox.StandardButton.Save:
                    if not self.guardar_archivo():
                        event.ignore()
                        return
                elif respuesta == QMessageBox.StandardButton.Cancel:
                    event.ignore()
                    return
            self.tabs_editor.removeTab(index)
        event.accept()

    def _aplicar_tema(self):
        self.setStyleSheet(estilo_ide(self.is_dark_theme))
        self.ventana_ejecucion.aplicar_tema(self.is_dark_theme)
        self.archivos_compilacion.aplicar_tema(self.is_dark_theme)
        if self._ultima_ejecucion is not None:
            self._actualizar_resumen_tm(self.ventana_ejecucion.estado, self.ventana_ejecucion.insignia.text())
        for i in range(self.tabs_editor.count()):
            self.tabs_editor.widget(i).set_theme(self.is_dark_theme)

    def toggle_tema(self):
        self.is_dark_theme = not self.is_dark_theme
        self._aplicar_tema()
