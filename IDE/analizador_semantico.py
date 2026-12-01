"""Tipos y ámbitos del AST. Los valores de variables se determinan en ejecución.
int/int conserva división entera; usar un operando float para cocientes reales.
"""
from copy import deepcopy
import ast
import math

class AnalizadorSemantico:
    TAMANOS = {'bool': 1, 'int': 4, 'float': 8, 'string': 1}

    def __init__(self, ast):
        self.ast = ast
        self.errores = []
        self.tabla_simbolos = []
        self._ambitos = [{}]
        self._desplazamiento = 0

    def analizar(self):
        anotado = deepcopy(self.ast)
        if anotado is not None:
            self._visitar(anotado)
        else:
            self.errores.append(dict(mensaje='No hay árbol válido', linea=1, columna=1))
        return (anotado, self.tabla_simbolos, self.errores)

    def _error(self, n, m):
        l = n.linea or 1
        c = n.columna or 1
        self.errores.append(dict(mensaje=f'ERROR SEMÁNTICO: {m} — Línea {l}, Col. {c}', linea=l, columna=c))

    def _lookup(self, nombre):
        for ambito in reversed(self._ambitos):
            if nombre in ambito:
                return ambito[nombre]

    def _bloque(self, n):
        self._ambitos.append({})
        for h in n.hijos:
            self._visitar(h)
        self._ambitos.pop()

    def _visitar(self, n):
        n.tipo_dato = None
        n.valor_constante = None
        n.conversion = None
        k = n.tipo
        if k == 'declaracion_variable':
            tipo = n.hijos[0].valor
            n.hijos[0].tipo_dato = tipo
            for ident in n.hijos[1].hijos:
                if ident.valor in self._ambitos[-1]:
                    self._error(ident, f"'{ident.valor}' ya fue declarado en este ámbito")
                    continue
                s = dict(nombre=ident.valor, tipo=tipo, lineas=[ident.linea], desplazamiento=self._desplazamiento, ambito=len(self._ambitos) - 1, valor=None)
                self._desplazamiento += self.TAMANOS[tipo]
                self._ambitos[-1][ident.valor] = s
                self.tabla_simbolos.append(s)
                ident.tipo_dato = tipo
                ident.desplazamiento = s['desplazamiento']
            return None
        if k == 'id':
            s = self._lookup(n.valor)
            if s is None:
                self._error(n, f"'{n.valor}' no está declarado")
                return None
            if n.linea not in s['lineas']:
                s['lineas'].append(n.linea)
            n.tipo_dato = s['tipo']
            n.desplazamiento = s['desplazamiento']
            return n.tipo_dato
        if k == 'numero':
            n.tipo_dato = 'float' if any((c in str(n.valor).lower() for c in '.e')) else 'int'
            try:
                n.valor_constante = float(n.valor) if n.tipo_dato == 'float' else int(n.valor)
                if n.tipo_dato == 'float' and (not math.isfinite(n.valor_constante)):
                    self._error(n, 'Constante real fuera de rango')
            except (ValueError, OverflowError):
                self._error(n, 'Constante inválida')
            return n.tipo_dato
        if k == 'bool_literal':
            n.tipo_dato = 'bool'
            n.valor_constante = n.valor == 'true'
            return 'bool'
        if k == 'cadena':
            n.tipo_dato = 'string'
            try:
                n.valor_constante = ast.literal_eval(n.valor)
                if '\x00' in n.valor_constante:
                    self._error(n, 'Las cadenas no admiten el carácter nulo')
                if len(n.valor_constante.encode('utf-8')) > 4096:
                    self._error(n, 'La cadena supera el máximo de 4096 bytes UTF-8')
            except (ValueError, SyntaxError, UnicodeError):
                self._error(n, 'Cadena o escape inválido')
            return 'string'
        if k in ('then', 'else', 'cuerpo_while', 'cuerpo_do'):
            self._bloque(n)
            return None
        if k in ('seleccion_if', 'iteracion_while', 'repeticion_do_while'):
            if k == 'repeticion_do_while':
                self._visitar(n.hijos[0])
                cond = n.hijos[1]
            else:
                cond = n.hijos[0]
            t = self._visitar(cond)
            if t and t != 'bool':
                self._error(cond, 'La condición debe ser bool')
            if k != 'repeticion_do_while':
                for h in n.hijos[1:]:
                    self._visitar(h)
            n.tipo_dato = 'bool'
            return None
        if k == 'asignacion':
            dest, expr = n.hijos
            td = self._visitar(dest)
            te = self._visitar(expr)
            if td and te and (td != te):
                if td == 'float' and te == 'int':
                    n.conversion = 'int→float'
                else:
                    self._error(n, f'No se puede asignar {te} a {td}')
            n.tipo_dato = td
            return td
        if k == 'sent_cin':
            t = self._visitar(n.hijos[0])
            if t and t not in ('int', 'float', 'bool', 'string'):
                self._error(n, 'Tipo no admitido para entrada')
            return None
        if k in ('inc_dec', 'inc_dec_prefijo', 'inc_dec_postfijo'):
            h = n.hijos[0]
            t = self._visitar(h)
            if h.tipo != 'id':
                self._error(n, 'Incremento/decremento requiere una variable')
            if t and t not in ('int', 'float'):
                self._error(n, 'Incremento/decremento requiere tipo numérico')
            n.tipo_dato = t
            return t
        if k == 'unario':
            t = self._visitar(n.hijos[0])
            if t and t not in ('int', 'float'):
                self._error(n, 'El signo requiere un número')
            n.tipo_dato = t
            v = n.hijos[0].valor_constante
            if v is not None and t in ('int', 'float'):
                n.valor_constante = v if n.valor == '+' else -v
            return t
        if k in ('expresion_aditiva', 'expresion_multiplicativa', 'expresion_potencia', 'expresion_relacional', 'op_logico'):
            tipos = [self._visitar(h) for h in n.hijos]
            if any((t is None for t in tipos)):
                return None
            if k == 'op_logico':
                if any((t != 'bool' for t in tipos)):
                    self._error(n, 'Los operadores lógicos requieren bool')
                n.tipo_dato = 'bool'
                return 'bool'
            if k == 'expresion_relacional':
                if not (all((t in ('int', 'float') for t in tipos)) or (n.valor in ('==', '!=') and tipos == ['bool', 'bool']) or tipos == ['string', 'string']):
                    self._error(n, 'Comparación entre tipos incompatibles')
                n.tipo_dato = 'bool'
                return 'bool'
            if k == 'expresion_aditiva' and n.valor == '+' and tipos == ['string', 'string']:
                n.tipo_dato = 'string'
                return 'string'
            if 'string' in tipos:
                self._error(n, 'La concatenación requiere dos string y el operador +; para mezclar números usa cout << texto << numero')
                return None
            if any((t not in ('int', 'float') for t in tipos)):
                self._error(n, 'La operación requiere números')
                return None
            if n.valor == '%' and tipos != ['int', 'int']:
                self._error(n, 'El residuo requiere enteros')
            if n.valor == '^' and tipos[1] != 'int':
                self._error(n, 'El exponente debe ser entero')
            n.tipo_dato = 'float' if 'float' in tipos else 'int'
            if 'float' in tipos and 'int' in tipos:
                n.conversion = 'int→float'
            return n.tipo_dato
        resultados = [self._visitar(h) for h in n.hijos]
        if k in ('sent_expresion', 'expresion_suelta') and resultados:
            n.tipo_dato = resultados[0]
            n.valor_constante = n.hijos[0].valor_constante
            return n.tipo_dato
        return None
