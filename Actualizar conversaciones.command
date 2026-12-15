#!/bin/bash
cd "$(dirname "$0")" || exit 1
/usr/bin/python3 -I copiar_conversaciones.py
echo
read -r -p "Presiona Enter para cerrar esta ventana. "
