"""Coordinación reusable de las fases del compilador."""
from dataclasses import dataclass
from analizador_lexico.analizador import analizar
from analizador_sintactico import AnalizadorSintactico
from analizador_semantico import AnalizadorSemantico
from generador import GeneradorTM
from intermedio import GeneradorIntermedio

class ErrorCompilacion(ValueError):

    def __init__(self, fase, errores):
        self.fase, self.errores = (fase, errores)
        super().__init__('\n'.join((e['mensaje'] for e in errores)))

@dataclass
class Resultado:
    fuente: str
    tokens: list
    ast: object
    anotado: object
    simbolos: list
    tm: str
    ci: str

def compilar(fuente):
    tokens, e = analizar(fuente)
    if e:
        raise ErrorCompilacion('léxico', e)
    ast, e = AnalizadorSintactico(tokens).parsear()
    if e:
        raise ErrorCompilacion('sintáctico', e)
    anotado, simbolos, e = AnalizadorSemantico(ast).analizar()
    if e:
        raise ErrorCompilacion('semántico', e)
    tm = GeneradorTM().generar(anotado).obtener_codigo()
    return Resultado(fuente, tokens, ast, anotado, simbolos, tm, GeneradorIntermedio().generar(anotado))
