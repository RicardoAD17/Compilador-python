"""Parser del lenguaje del proyecto, con precedencia y recuperación de errores."""

class NodoAST:

    def __init__(self, tipo, valor=None, linea=None, columna=None):
        self.tipo, self.valor, self.linea, self.columna = (tipo, valor, linea, columna)
        self.hijos = []

    def agregar_hijo(self, hijo):
        if hijo is not None:
            self.hijos.append(hijo)

    def __repr__(self):
        return f'NodoAST({self.tipo}: {self.valor})'

class ErrorSintactico(Exception):
    pass

class AnalizadorSintactico:

    def __init__(self, tokens):
        self.tokens, self.pos, self.errores = (tokens, 0, [])

    def token_actual(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        t = self.tokens[-1] if self.tokens else dict(linea=1, columna=1)
        return dict(tipo='EOF', lexema='', linea=t['linea'], columna=t['columna'] + 1)

    def avanzar(self):
        t = self.token_actual()
        if self.pos < len(self.tokens):
            self.pos += 1
        return t

    def es(self, tipo=None, lexema=None):
        t = self.token_actual()
        return (tipo is None or t['tipo'] == tipo) and (lexema is None or t['lexema'] == lexema)

    def registrar_error(self, mensaje, linea, columna):
        self.errores.append(dict(mensaje=f'ERROR SINTÁCTICO: {mensaje} — Línea {linea}, Col. {columna}', linea=linea, columna=columna))

    def fallar(self, mensaje):
        t = self.token_actual()
        self.registrar_error(mensaje, t['linea'], t['columna'])
        raise ErrorSintactico()

    def consumir(self, tipo=None, lexema=None):
        if not self.es(tipo, lexema):
            self.fallar(f"Se esperaba '{lexema or tipo}', se encontró '{self.token_actual()['lexema'] or 'EOF'}'")
        return self.avanzar()

    def tomar(self, lexema):
        if self.es(lexema=lexema):
            return self.avanzar()

    def nodo(self, tipo, valor=None, hijos=(), token=None):
        t = token or self.token_actual()
        n = NodoAST(tipo, valor, t['linea'], t['columna'])
        n.hijos.extend(hijos)
        return n

    def parsear(self):
        try:
            t = self.consumir(lexema='main')
            self.consumir(lexema='{')
            lista = self.lista({'}'})
            self.consumir(lexema='}')
            if not self.es('EOF'):
                self.fallar('Hay tokens después de main')
            return (self.nodo('programa', hijos=[self.nodo('main', 'main', token=t), lista], token=t), self.errores)
        except ErrorSintactico:
            return (None, self.errores)
        except RecursionError:
            t = self.token_actual()
            self.registrar_error('Anidamiento excesivo', t['linea'], t['columna'])
            return (None, self.errores)

    def lista(self, finales):
        n = self.nodo('lista_declaracion')
        while not self.es('EOF') and self.token_actual()['lexema'] not in finales:
            inicio = self.pos
            try:
                n.agregar_hijo(self.sentencia())
            except ErrorSintactico:
                while not self.es('EOF') and self.token_actual()['lexema'] not in finales | {';', '}'}:
                    self.avanzar()
                self.tomar(';')
            if self.pos == inicio:
                self.avanzar()
        return n

    def bloque(self, tipo, finales):
        if self.tomar('{'):
            lista = self.lista({'}'})
            self.consumir(lexema='}')
            return (self.nodo(tipo, hijos=[lista]), True)
        return (self.nodo(tipo, hijos=[self.lista(finales)]), False)

    def sentencia(self):
        t = self.token_actual()
        lex = t['lexema']
        if lex in ('int', 'float', 'bool', 'string'):
            self.avanzar()
            ids = []
            asignaciones = []
            while True:
                ident = self.consumir('IDENTIFICADORES')
                ids.append(self.nodo('id', ident['lexema'], token=ident))
                if self.tomar('='):
                    expr = self.parse_expresion()
                    asignaciones.append(self.nodo('asignacion', hijos=[self.nodo('id', ident['lexema'], token=ident), self.nodo('sent_expresion', hijos=[expr])], token=ident))
                if not self.tomar(','):
                    break
            self.consumir(lexema=';')
            decl = self.nodo('declaracion_variable', hijos=[self.nodo('tipo', lex, token=t), self.nodo('identificadores', hijos=ids)], token=t)
            return self.nodo('lista_declaracion', hijos=[decl] + asignaciones, token=t) if asignaciones else decl
        if lex == 'if':
            self.avanzar()
            cond = self.parse_expresion()
            self.tomar('then')
            then, llaves = self.bloque('then', {'else', 'end'})
            hijos = [cond, then]
            if self.tomar('else'):
                rama, otras = self.bloque('else', {'end'})
                hijos.append(rama)
                llaves = llaves and otras
            if not self.tomar('end') and (not llaves):
                self.fallar("Falta 'end' al cerrar if")
            self.tomar(';')
            return self.nodo('seleccion_if', hijos=hijos, token=t)
        if lex == 'while':
            self.avanzar()
            cond = self.parse_expresion()
            cuerpo, llaves = self.bloque('cuerpo_while', {'end'})
            if not llaves:
                self.consumir(lexema='end')
            self.tomar(';')
            return self.nodo('iteracion_while', hijos=[cond, cuerpo], token=t)
        if lex == 'do':
            self.avanzar()
            cuerpo, _ = self.bloque('cuerpo_do', {'while', 'until'})
            cierre = self.token_actual()['lexema']
            if cierre not in ('while', 'until'):
                self.fallar('Se esperaba while o until al cerrar do')
            self.avanzar()
            cond = self.parse_expresion()
            self.consumir(lexema=';')
            return self.nodo('repeticion_do_while', cierre, [cuerpo, cond], t)
        if lex == 'cin':
            self.avanzar()
            nodos = []
            while True:
                self.consumir(lexema='>>')
                ident = self.consumir('IDENTIFICADORES')
                nodos.append(self.nodo('sent_cin', hijos=[self.nodo('id', ident['lexema'], token=ident)], token=t))
                if not self.es(lexema='>>'):
                    break
            self.consumir(lexema=';')
            return nodos[0] if len(nodos) == 1 else self.nodo('lista_declaracion', hijos=nodos, token=t)
        if lex == 'cout':
            self.avanzar()
            partes = []
            while True:
                self.consumir(lexema='<<')
                partes.append(self.parse_expresion())
                if not self.es(lexema='<<'):
                    break
            self.consumir(lexema=';')
            return self.nodo('sent_cout', hijos=[self.nodo('salida', hijos=partes)], token=t)
        if lex == ';':
            self.avanzar()
            return self.nodo('lista_declaracion', token=t)
        if t['tipo'] == 'IDENTIFICADORES' and self.pos + 1 < len(self.tokens) and (self.tokens[self.pos + 1]['lexema'] == '='):
            self.avanzar()
            self.avanzar()
            expr = self.parse_expresion()
            self.consumir(lexema=';')
            return self.nodo('asignacion', hijos=[self.nodo('id', lex, token=t), self.nodo('sent_expresion', hijos=[expr])], token=t)
        expr = self.parse_expresion()
        self.consumir(lexema=';')
        return self.nodo('expresion_suelta', hijos=[expr], token=t)

    def binarios(self, siguiente, ops, tipo):
        n = siguiente()
        while self.token_actual()['lexema'] in ops:
            t = self.avanzar()
            n = self.nodo(tipo, t['lexema'], [n, siguiente()], t)
        return n

    def parse_expresion(self):
        return self.binarios(self.log_and, {'||'}, 'op_logico')

    def log_and(self):
        return self.binarios(self.relacion, {'&&'}, 'op_logico')

    def relacion(self):
        return self.binarios(self.parse_expresion_simple, {'<', '<=', '>', '>=', '==', '!='}, 'expresion_relacional')

    def parse_expresion_simple(self):
        return self.binarios(self.parse_termino, {'+', '-'}, 'expresion_aditiva')

    def parse_termino(self):
        return self.binarios(self.unario, {'*', '/', '%'}, 'expresion_multiplicativa')

    def unario(self):
        if self.token_actual()['lexema'] in ('!', '+', '-', '++', '--'):
            t = self.avanzar()
            tipo = 'op_logico' if t['lexema'] == '!' else 'inc_dec_prefijo' if t['lexema'] in ('++', '--') else 'unario'
            return self.nodo(tipo, t['lexema'], [self.unario()], t)
        return self.parse_factor()

    def parse_factor(self):
        n = self.parse_componente()
        if self.es(lexema='^'):
            t = self.avanzar()
            n = self.nodo('expresion_potencia', '^', [n, self.unario()], t)
        return n

    def parse_componente(self):
        t = self.avanzar()
        if t['lexema'] == '(':
            n = self.parse_expresion()
            self.consumir(lexema=')')
        elif t['tipo'] in ('ENTERO', 'FLOTANTE'):
            n = self.nodo('numero', t['lexema'], token=t)
        elif t['tipo'] == 'IDENTIFICADORES':
            n = self.nodo('id', t['lexema'], token=t)
        elif t['tipo'] == 'STRING':
            n = self.nodo('cadena', t['lexema'], token=t)
        elif t['lexema'] in ('true', 'false'):
            n = self.nodo('bool_literal', t['lexema'], token=t)
        else:
            self.registrar_error(f"Se esperaba expresión, se encontró '{t['lexema'] or 'EOF'}'", t['linea'], t['columna'])
            raise ErrorSintactico()
        if self.token_actual()['lexema'] in ('++', '--'):
            op = self.avanzar()
            n = self.nodo('inc_dec_postfijo', op['lexema'], [n], op)
        return n
