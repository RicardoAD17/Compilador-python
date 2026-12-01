"""Análisis léxico: tokens atómicos, cadenas escapadas y errores localizados."""
import re
TOKEN_ESPECIFICATION = [
 ('COMENTARIO_MULTI',r'/\*[\s\S]*?\*/'), ('COMENTARIO_LINEA',r'//[^\n]*'),
 ('STRING',r'"(?:\\[^\n]|[^"\\\n])*"'),
 ('FLOTANTE',r'(?:\d+\.\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)'),
 ('NUMERO_MALFORMADO',r'\d+\.(?!\d)'), ('ENTERO',r'\d+'),
 ('PALABRAS_RESERVADAS',r'\b(?:if|else|while|do|end|int|float|bool|string|main|cin|cout|then|until|true|false)\b'),
 ('IDENTIFICADORES',r'[a-zA-Z_][a-zA-Z0-9_]*'),
 ('OP_IO',r'<<|>>'), ('OP_RELACIONAL',r'==|!=|<=|>=|<|>'),
 ('OP_LOG',r'&&|\|\||!'), ('OP_ARIT',r'\+\+|--|\+|-|\*|/|%|\^'),
 ('ASIGNACION',r'='), ('SIMBOLOS',r'[(){},;]'), ('ESPACIO',r'\s+'), ('EXCEPCION',r'.')]
GET_TOKEN=re.compile('|'.join(f'(?P<{k}>{v})' for k,v in TOKEN_ESPECIFICATION))
def analizar(codigo_fuente):
    tokens=[]; errores=[]; linea=1; inicio=0
    for m in GET_TOKEN.finditer(codigo_fuente):
        tipo=m.lastgroup; valor=m.group(); columna=m.start()-inicio+1
        if tipo not in ('ESPACIO','COMENTARIO_MULTI','COMENTARIO_LINEA'):
            if tipo in ('EXCEPCION','NUMERO_MALFORMADO'):
                errores.append(dict(mensaje=f"ERROR LÉXICO: Token inválido {valor!r} — Línea {linea}, Col. {columna}",caracter=valor,linea=linea,columna=columna))
            else: tokens.append(dict(tipo=tipo,lexema=valor,linea=linea,columna=columna))
        if '\n' in valor: linea+=valor.count('\n'); inicio=m.start()+valor.rfind('\n')+1
    # Un comentario abierto no debe convertirse silenciosamente en división y producto.
    for i,t in enumerate(tokens[:-1]):
        if t['lexema']=='/' and tokens[i+1]['lexema']=='*' and t['linea']==tokens[i+1]['linea'] and tokens[i+1]['columna']==t['columna']+1:
            errores.append(dict(mensaje=f"ERROR LÉXICO: Comentario sin cierre — Línea {t['linea']}",linea=t['linea'],columna=t['columna']))
    return tokens,errores
