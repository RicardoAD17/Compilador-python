"""Generador TM tipado. Cada expresión deja su resultado en reg[0] o fReg[0]."""
from emisor_tm import EmisorTM

class GeneradorTM:
    AC = 0
    AC1 = 1
    AUX = 2
    CONTADOR = 3
    GP = 5
    MP = 6
    PC = 7
    MEMORIA = 65536

    def generar(self, ast):
        self.emisor = EmisorTM()
        self.desplazamiento_temporal = 0
        self.max_temporales = 0
        self.max_variable = 0
        self.rm('LD', 6, 0, 0)
        self.rm('ST', 0, 0, 0)
        self.nodo(ast)
        self.ro('HALT', 0, 0, 0)
        if self.max_variable + self.max_temporales + 1 >= self.MEMORIA:
            raise ValueError('Variables y temporales exceden la memoria TM')
        if self.emisor.posicion_actual() > 65536:
            raise ValueError('Programa demasiado grande para TM')
        return self.emisor

    def ro(self, op, r=0, s=0, t=0):
        return self.emisor.emitir_ro(op, r, s, t)

    def rm(self, op, r, d, b):
        return self.emisor.emitir_rm(op, r, d, b)

    def reserva(self):
        return self.emisor.reservar()

    def pos(self):
        return self.emisor.posicion_actual()

    def salto(self, pendiente, op, reg, dest):
        self.emisor.completar_salto(pendiente, op, reg, dest)

    def guardar_temporal(self, real):
        self.rm('STS' if real == 'string' else 'STF' if real else 'ST', 0, self.desplazamiento_temporal, 6)
        self.desplazamiento_temporal -= 1
        self.max_temporales = max(self.max_temporales, -self.desplazamiento_temporal)

    def recuperar(self, real):
        self.desplazamiento_temporal += 1
        self.rm('LDS' if real == 'string' else 'LDF' if real else 'LD', 1, self.desplazamiento_temporal, 6)

    def como_real(self, n):
        self.nodo(n)
        if n.tipo_dato == 'int':
            self.ro('ITF', 0, 0, 0)

    def pareja(self, n, real):
        izq, der = n.hijos
        if real:
            self.como_real(izq)
        else:
            self.nodo(izq)
        self.guardar_temporal(real)
        if real:
            self.como_real(der)
        else:
            self.nodo(der)
        self.recuperar(real)

    def emitir_cadena(self, texto):
        datos = texto.encode('utf-8')
        if b'\x00' in datos or len(datos) > 4096:
            raise ValueError('Cadena no válida o mayor a 4096 bytes UTF-8')
        self.rm('LDCS', 0, datos.hex() or '-', 0)

    def pareja_cadenas(self, n):
        self.nodo(n.hijos[0])
        self.guardar_temporal('string')
        self.nodo(n.hijos[1])
        self.recuperar('string')

    def booleano_desde_salto(self, op):
        p = self.reserva()
        self.rm('LDC', 0, 0, 0)
        fin = self.reserva()
        self.salto(p, op, 0, self.pos())
        self.rm('LDC', 0, 1, 0)
        self.salto(fin, 'LDA', 7, self.pos())

    def nodo(self, n):
        k = n.tipo
        if k in ('programa', 'lista_declaracion', 'then', 'else', 'cuerpo_while', 'cuerpo_do', 'sent_cout', 'salida', 'sent_expresion', 'expresion_suelta'):
            for h in n.hijos:
                self.nodo(h)
                if k == 'salida':
                    self.ro('OUTS' if h.tipo_dato == 'string' else 'OUTF' if h.tipo_dato == 'float' else 'OUT')
        elif k == 'main':
            pass
        elif k == 'declaracion_variable':
            for ident in n.hijos[1].hijos:
                real = ident.tipo_dato == 'float'
                self.max_variable = max(self.max_variable, ident.desplazamiento + 1)
                if ident.tipo_dato == 'string':
                    self.emitir_cadena('')
                else:
                    self.rm('LDCF' if real else 'LDC', 0, 0, 0)
                self.rm('STS' if ident.tipo_dato == 'string' else 'STF' if real else 'ST', 0, ident.desplazamiento, 5)
        elif k == 'numero':
            if n.tipo_dato == 'float':
                self.rm('LDCF', 0, repr(float(n.valor)), 0)
            else:
                v = int(n.valor)
                if not -2147483648 <= v <= 2147483647:
                    raise ValueError('Constante int fuera de rango de 32 bits; use float')
                self.rm('LDC', 0, v, 0)
        elif k == 'bool_literal':
            self.rm('LDC', 0, int(n.valor == 'true'), 0)
        elif k == 'cadena':
            self.emitir_cadena(n.valor_constante)
        elif k == 'id':
            self.rm('LDS' if n.tipo_dato == 'string' else 'LDF' if n.tipo_dato == 'float' else 'LD', 0, n.desplazamiento, 5)
        elif k == 'asignacion':
            dest, expr = n.hijos
            if dest.tipo_dato == 'float':
                self.como_real(expr)
            else:
                self.nodo(expr)
            self.rm('STS' if dest.tipo_dato == 'string' else 'STF' if dest.tipo_dato == 'float' else 'ST', 0, dest.desplazamiento, 5)
        elif k == 'sent_cin':
            dest = n.hijos[0]
            real = dest.tipo_dato == 'float'
            self.ro('INS' if dest.tipo_dato == 'string' else 'INF' if real else 'IN')
            if dest.tipo_dato == 'bool':
                self.booleano_desde_salto('JNE')
            self.rm('STS' if dest.tipo_dato == 'string' else 'STF' if real else 'ST', 0, dest.desplazamiento, 5)
        elif k in ('expresion_aditiva', 'expresion_multiplicativa'):
            if n.tipo_dato == 'string':
                self.pareja_cadenas(n)
                self.ro('CATS', 0, 1, 0)
                return
            real = n.tipo_dato == 'float'
            self.pareja(n, real)
            op = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', '%': 'MOD'}[n.valor]
            self.ro(op + 'F' if real else op, 0, 1, 0)
        elif k == 'unario':
            hijo = n.hijos[0]
            if n.valor == '-' and hijo.tipo == 'numero' and hijo.tipo_dato == 'int' and int(hijo.valor) == 2147483648:
                self.rm('LDC', 0, -2147483648, 0)
                return
            self.nodo(hijo)
            if n.valor == '-':
                real = n.tipo_dato == 'float'
                self.rm('LDCF' if real else 'LDC', 1, 0, 0)
                self.ro('SUBF' if real else 'SUB', 0, 1, 0)
        elif k == 'expresion_relacional':
            real = any((h.tipo_dato == 'float' for h in n.hijos))
            if n.hijos[0].tipo_dato == 'string':
                self.pareja_cadenas(n)
                self.ro('CMPS', 0, 1, 0)
            else:
                self.pareja(n, real)
                self.ro('CMPF' if real else 'CMPI', 0, 1, 0)
            self.booleano_desde_salto({'<': 'JLT', '<=': 'JLE', '>': 'JGT', '>=': 'JGE', '==': 'JEQ', '!=': 'JNE'}[n.valor])
        elif k == 'op_logico':
            self.nodo(n.hijos[0])
            if n.valor == '!':
                self.booleano_desde_salto('JEQ')
            else:
                p = self.reserva()
                self.nodo(n.hijos[1])
                fin = self.reserva()
                self.salto(p, 'JEQ' if n.valor == '&&' else 'JNE', 0, self.pos())
                self.rm('LDC', 0, 0 if n.valor == '&&' else 1, 0)
                self.salto(fin, 'LDA', 7, self.pos())
        elif k in ('inc_dec', 'inc_dec_prefijo', 'inc_dec_postfijo'):
            dest = n.hijos[0]
            self.nodo(dest)
            real = dest.tipo_dato == 'float'
            self.rm('LDCF' if real else 'LDC', 1, 1, 0)
            op = 'ADD' if n.valor == '++' else 'SUB'
            self.ro(op + 'F' if real else op, 0, 0, 1)
            self.rm('STF' if real else 'ST', 0, dest.desplazamiento, 5)
            if k == 'inc_dec_postfijo':
                inversa = 'SUB' if n.valor == '++' else 'ADD'
                self.ro(inversa + 'F' if real else inversa, 0, 0, 1)
        elif k == 'expresion_potencia':
            base, exp = n.hijos
            real = n.tipo_dato == 'float'
            if real:
                self.como_real(base)
            else:
                self.nodo(base)
            self.guardar_temporal(real)
            self.nodo(exp)
            if real:
                self.rm('LDA', 3, 0, 0)
                self.rm('LDC', 4, 0, 0)
                positivo = self.reserva()
                self.rm('LDC', 4, 1, 0)
                self.rm('LDC', 2, 0, 0)
                self.ro('SUB', 3, 2, 3)
                self.salto(positivo, 'JGE', 0, self.pos())
            else:
                valido = self.reserva()
                self.ro('ERR', 1, 0, 0)
                self.salto(valido, 'JGE', 0, self.pos())
                self.rm('LDA', 3, 0, 0)
            self.recuperar(real)
            self.rm('LDCF' if real else 'LDC', 0, 1, 0)
            inicio = self.pos()
            fin = self.reserva()
            self.ro('MULF' if real else 'MUL', 0, 0, 1)
            self.rm('LDA', 3, -1, 3)
            volver = self.reserva()
            self.salto(volver, 'LDA', 7, inicio)
            self.salto(fin, 'JEQ', 3, self.pos())
            if real:
                no_invertir = self.reserva()
                self.rm('LDCF', 1, 1, 0)
                self.ro('DIVF', 0, 1, 0)
                self.salto(no_invertir, 'JEQ', 4, self.pos())
        elif k == 'seleccion_if':
            self.nodo(n.hijos[0])
            falso = self.reserva()
            self.nodo(n.hijos[1])
            if len(n.hijos) == 3:
                fin = self.reserva()
                self.salto(falso, 'JEQ', 0, self.pos())
                self.nodo(n.hijos[2])
                self.salto(fin, 'LDA', 7, self.pos())
            else:
                self.salto(falso, 'JEQ', 0, self.pos())
        elif k == 'iteracion_while':
            inicio = self.pos()
            self.nodo(n.hijos[0])
            fin = self.reserva()
            self.nodo(n.hijos[1])
            vuelta = self.reserva()
            self.salto(vuelta, 'LDA', 7, inicio)
            self.salto(fin, 'JEQ', 0, self.pos())
        elif k == 'repeticion_do_while':
            inicio = self.pos()
            self.nodo(n.hijos[0])
            self.nodo(n.hijos[1])
            vuelta = self.reserva()
            self.salto(vuelta, 'JNE' if n.valor == 'while' else 'JEQ', 0, inicio)
        else:
            raise NotImplementedError(f'Nodo no soportado: {k}')
