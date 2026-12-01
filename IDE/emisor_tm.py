"""Emisión de instrucciones TM y backpatch de saltos relativos a PC."""

class EmisorTM:

    def __init__(self):
        self.instrucciones = []

    def posicion_actual(self):
        return len(self.instrucciones)

    def emitir_ro(self, operacion, r, s, t):
        d = self.posicion_actual()
        self.instrucciones.append(f'{d}: {operacion} {r},{s},{t}')
        return d

    def emitir_rm(self, operacion, r, desplazamiento, base):
        d = self.posicion_actual()
        self.instrucciones.append(f'{d}: {operacion} {r},{desplazamiento}({base})')
        return d

    def reservar(self):
        d = self.posicion_actual()
        self.instrucciones.append(None)
        return d

    def completar_salto(self, direccion, operacion, registro, destino):
        if not 0 <= direccion < len(self.instrucciones) or self.instrucciones[direccion] is not None:
            raise ValueError('Posición no reservada')
        self.instrucciones[direccion] = f'{direccion}: {operacion} {registro},{destino - (direccion + 1)}(7)'

    def obtener_codigo(self):
        if any((i is None for i in self.instrucciones)):
            raise ValueError('Hay saltos sin completar')
        return '\n'.join(self.instrucciones) + '\n'

    def guardar(self, ruta):
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(self.obtener_codigo())
