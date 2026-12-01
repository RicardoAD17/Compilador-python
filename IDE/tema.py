"""Paleta compartida del IDE, ejecución y visores. Conserva el estilo original."""
ESTADOS = {
    'listo': ('Lista para ejecutar', '#475569', '#e8e8e8'),
    'iniciando': ('Iniciando', '#005a9e', '#e1effa'),
    'ejecutando': ('Ejecutando', '#005a9e', '#e1effa'),
    'esperando': ('Esperando un dato', '#805400', '#fff1cf'),
    'finalizado': ('Ejecución finalizada', '#25602d', '#e3f0e3'),
    'detenido': ('Ejecución detenida', '#475569', '#e8e8e8'),
    'error': ('Error de ejecución', '#a52330', '#f8e4e7'),
}
OSCURO_ESTADOS = {
    'listo': ('#abb2bf', '#33363d'), 'detenido': ('#abb2bf', '#33363d'),
    'iniciando': ('#8baec9', '#203449'), 'ejecutando': ('#8baec9', '#203449'),
    'esperando': ('#c7b58d', '#3b3324'), 'finalizado': ('#a3b99a', '#283628'),
    'error': ('#ef9198', '#3b2629'),
}

def paleta(oscuro):
    if oscuro:
        return dict(fondo='#2b2b2b',editor='#1e1e1e',texto='#eeeeee',secundario='#b0b0b0',borde='#444444',boton='#3a3a3a',inactivo='#777777',tab='#333333',acento='#007acc',entrada='#61afef',error='#ef9198')
    return dict(fondo='#f0f0f0',editor='#ffffff',texto='#202020',secundario='#606060',borde='#cccccc',boton='#e0e0e0',inactivo='#888888',tab='#e0e0e0',acento='#007acc',entrada='#005a9e',error='#a52330')

def colores_estado(estado,oscuro):
    texto,color,fondo=ESTADOS[estado]
    if oscuro: color,fondo=OSCURO_ESTADOS[estado]
    return texto,color,fondo

def controles(p):
    return f'''
QTextEdit, QPlainTextEdit, QLineEdit {{ background: {p['editor']}; color: {p['texto']}; border: 1px solid {p['borde']}; selection-background-color: {p['acento']}; }}
QLineEdit {{ padding: 6px 8px; border-radius: 3px; }}
QLineEdit:focus {{ border: 1px solid {p['borde']}; }}
QLineEdit:disabled {{ background: {p['editor']}; color: {p['inactivo']}; }}
QPushButton {{ background: {p['boton']}; color: {p['texto']}; border: 1px solid {p['borde']}; padding: 5px 10px; border-radius: 3px; min-height: 18px; }}
QPushButton:hover {{ background: {p['acento']}; color: white; }}
QPushButton:disabled {{ background: {p['fondo']}; color: {p['inactivo']}; border-color: {p['borde']}; }}
QPushButton#enviar {{ background: {p['boton']}; color: {p['texto']}; }}
QPushButton#enviar:disabled {{ background: {p['boton']}; color: {p['inactivo']}; }}
QPushButton#detener {{ color: {p['error']}; }}
QPushButton#detener:disabled {{ color: {p['inactivo']}; }}
QCheckBox {{ background: transparent; color: {p['texto']}; spacing: 6px; }}
QCheckBox::indicator {{ width: 13px; height: 13px; border: 1px solid {p['secundario']}; border-radius: 2px; background: {p['editor']}; }}
QCheckBox::indicator:checked {{ background: {p['acento']}; border-color: {p['acento']}; }}
'''

def estilo_dialogo(oscuro):
    p=paleta(oscuro)
    return f'''QDialog {{ background: {p['fondo']}; color: {p['texto']}; }}
QDialog QWidget {{ color: {p['texto']}; }}
QLabel {{ background: transparent; }}
''' + controles(p)

def estilo_archivos(oscuro):
    p=paleta(oscuro)
    return f'''QFrame#archivos {{ background: {p['fondo']}; border: 1px solid {p['borde']}; border-radius: 3px; }}
QFrame#archivos QLabel {{ background: transparent; color: {p['texto']}; }}
''' + controles(p)

def estilo_ide(oscuro):
    p=paleta(oscuro)
    return f'''
QMainWindow, QWidget {{ background: {p['fondo']}; color: {p['texto']}; }}
QTabBar::tab {{ background: {p['tab']}; color: {p['texto']}; padding: 6px; }}
QTabBar::tab:selected {{ background: {p['editor']}; border-top: 2px solid {p['acento']}; font-weight: bold; }}
QTreeWidget {{ background: {p['editor']}; color: {p['texto']}; border: 1px solid {p['borde']}; }}
QHeaderView::section {{ background: {p['tab']}; color: {p['texto']}; }}
''' + controles(p)


def colores_lexicos(oscuro):
    if oscuro:
        numero,ident,comentario,reservada,arit,rel,cadena,simbolo = '#D19A66','#E06C75','#98C379','#C678DD','#56B6C2','#E5C07B','#ABB2BF','#ABB2BF'
    else:
        numero,ident,comentario,reservada,arit,rel,cadena,simbolo = '#986000','#9f2b38','#49752a','#7a3198','#006b80','#805f00','#3c5f78','#303030'
    return dict(ENTERO=numero,FLOTANTE=numero,IDENTIFICADORES=ident,COMENTARIO_LINEA=comentario,
                PALABRAS_RESERVADAS=reservada,OP_ARIT=arit,OP_RELACIONAL=rel,OP_LOG=rel,
                OP_IO=rel,STRING=cadena,CHAR=cadena,SIMBOLOS=simbolo,ASIGNACION=simbolo)
