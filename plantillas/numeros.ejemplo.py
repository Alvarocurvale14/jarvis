#!/usr/bin/env python3
"""Ejemplo de «números en vivo» para JARVIS.

JARVIS corre el comando de mi/config.json → numeros.comando, por ejemplo:
    "comando": "python3 mi/numeros.py {periodo}"
con {periodo} = hoy | ayer | 7 | 30, y lee lo que imprime. Tiene que imprimir TEXTO corto con los números del período
(ventas, cobrado, gasto, ganancia, lo que falta para la meta) y salir rápido (menos de 30 s).

Las claves se leen de variables de entorno o del .env, nunca se imprimen.
Este ejemplo lee una planilla CSV exportada (fecha,ventas,cobrado,gasto).
"""
import csv
import datetime
import sys
from pathlib import Path

ARCHIVO = Path.home() / "ventas.csv"   # cambialo por tu fuente
periodo = sys.argv[1] if len(sys.argv) > 1 else "hoy"
hoy = datetime.date.today()
if periodo == "hoy":
    d1 = d2 = hoy
elif periodo == "ayer":
    d1 = d2 = hoy - datetime.timedelta(days=1)
else:
    d2 = hoy - datetime.timedelta(days=1)
    d1 = d2 - datetime.timedelta(days=int(periodo) - 1)
v = c = g = 0.0
with open(ARCHIVO, encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        f = datetime.date.fromisoformat(row["fecha"])
        if d1 <= f <= d2:
            v += float(row["ventas"]); c += float(row["cobrado"]); g += float(row["gasto"])
print("Período %s a %s: %d ventas · cobrado %.0f · gasto %.0f · ganancia %.0f · ROAS %s" % (
    d1, d2, v, c, g, c - g, round(c / g, 2) if g else "sin gasto"))
