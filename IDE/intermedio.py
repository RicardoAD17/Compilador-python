"""Código de tres direcciones desde el AST validado; no es entrada de TM."""

class GeneradorIntermedio:

    def generar(self, ast):
        self.lineas = ['// Código intermedio de tres direcciones (.ci)']
        self.t = 0
        self.l = 0
        self.visitar(ast)
        return '\n'.join(self.lineas) + '\n'

    def emitir(self, s):
        self.lineas.append(s)

    def temp(self):
        self.t += 1
        return f't{self.t}'

    def etiqueta(self):
        self.l += 1
        return f'L{self.l}'

    def nombre(self, n):
        return f'{n.valor}@{n.desplazamiento}'

    def real(self, n):
        r = self.visitar(n)
        if n.tipo_dato == 'int':
            t = self.temp()
            self.emitir(f'{t} = int_to_float {r}')
            return t
        return r

    def visitar(self, n):
        k = n.tipo
        if k == 'numero':
            return str(n.valor)
        if k == 'bool_literal':
            return '1' if n.valor == 'true' else '0'
        if k == 'cadena':
            return n.valor
        if k == 'id':
            return self.nombre(n)
        if k == 'declaracion_variable':
            for h in n.hijos[1].hijos:
                inicial = '""' if h.tipo_dato == 'string' else '0'
                self.emitir(f'declare {h.tipo_dato} {self.nombre(h)} = {inicial}')
        elif k == 'asignacion':
            d, e = n.hijos
            v = self.real(e) if d.tipo_dato == 'float' else self.visitar(e)
            self.emitir(f'{self.nombre(d)} = {v}')
        elif k == 'sent_cin':
            self.emitir(f'read.{n.hijos[0].tipo_dato} {self.nombre(n.hijos[0])}')
        elif k == 'salida':
            for h in n.hijos:
                self.emitir(f'write.{h.tipo_dato} {self.visitar(h)}')
        elif k in ('expresion_aditiva', 'expresion_multiplicativa', 'expresion_relacional', 'expresion_potencia'):
            real = any((h.tipo_dato == 'float' for h in n.hijos))
            a = self.real(n.hijos[0]) if real else self.visitar(n.hijos[0])
            b = self.real(n.hijos[1]) if real and k != 'expresion_potencia' else self.visitar(n.hijos[1])
            t = self.temp()
            self.emitir(f'{t} = concat {a}, {b}' if n.tipo_dato == 'string' else f'{t} = {a} {n.valor} {b}')
            return t
        elif k == 'unario':
            v = self.visitar(n.hijos[0])
            t = self.temp()
            self.emitir(f'{t} = {n.valor}{v}')
            return t
        elif k == 'op_logico':
            a = self.visitar(n.hijos[0])
            t = self.temp()
            if n.valor == '!':
                self.emitir(f'{t} = !{a}')
            else:
                corto = self.etiqueta()
                fin = self.etiqueta()
                op = 'if_false' if n.valor == '&&' else 'if_true'
                self.emitir(f'{op} {a} goto {corto}')
                b = self.visitar(n.hijos[1])
                self.emitir(f'{t} = {b}')
                self.emitir(f'goto {fin}')
                self.emitir(corto + ':')
                self.emitir(f"{t} = {(0 if n.valor == '&&' else 1)}")
                self.emitir(fin + ':')
            return t
        elif k in ('inc_dec', 'inc_dec_prefijo', 'inc_dec_postfijo'):
            var = self.nombre(n.hijos[0])
            viejo = self.temp()
            self.emitir(f'{viejo} = {var}')
            nuevo = self.temp()
            self.emitir(f"{nuevo} = {var} {('+' if n.valor == '++' else '-')} 1")
            self.emitir(f'{var} = {nuevo}')
            return viejo if k == 'inc_dec_postfijo' else nuevo
        elif k == 'seleccion_if':
            c = self.visitar(n.hijos[0])
            falso = self.etiqueta()
            fin = self.etiqueta()
            self.emitir(f'if_false {c} goto {falso}')
            self.visitar(n.hijos[1])
            self.emitir(f'goto {fin}')
            self.emitir(falso + ':')
            if len(n.hijos) == 3:
                self.visitar(n.hijos[2])
            self.emitir(fin + ':')
        elif k == 'iteracion_while':
            inicio = self.etiqueta()
            fin = self.etiqueta()
            self.emitir(inicio + ':')
            c = self.visitar(n.hijos[0])
            self.emitir(f'if_false {c} goto {fin}')
            self.visitar(n.hijos[1])
            self.emitir(f'goto {inicio}')
            self.emitir(fin + ':')
        elif k == 'repeticion_do_while':
            inicio = self.etiqueta()
            self.emitir(inicio + ':')
            self.visitar(n.hijos[0])
            c = self.visitar(n.hijos[1])
            self.emitir(f"{('if_true' if n.valor == 'while' else 'if_false')} {c} goto {inicio}")
        else:
            result = None
            for h in n.hijos:
                result = self.visitar(h)
            return result
