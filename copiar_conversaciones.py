#!/usr/bin/env python3
"""Copia a texto SOLO las conversaciones de lista.txt desde la base local de WhatsApp.

La base se abre en modo de solo lectura. No usa internet ni envia nada.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(os.environ.get("WHATSAPP_BASE") or Path.home() /
            "Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite")
SALIDA = AQUI / "conversaciones"
MEDIA = BASE.parent / "Message"
CACHE = AQUI / "transcripciones" / "transcripciones.json"
ARCHIVOS = AQUI / "archivos"
RESPALDABLES = {1, 2, 3, 8, 11}  # imagen, video, audio, documento, GIF (no stickers)
EPOCA_APPLE = 978307200  # segundos entre 1970 y 2001
ADJUNTOS = {1: "imagen", 2: "video", 3: "audio", 4: "contacto", 5: "ubicación",
            8: "documento", 11: "GIF", 15: "sticker"}
OMITIR = {6, 10, 14}  # avisos del grupo, avisos del sistema, mensajes eliminados


def normalizar(texto):
    """Compara nombres sin tildes, mayusculas ni emojis."""
    sin_tildes = unicodedata.normalize("NFKD", texto or "")
    limpio = "".join(c if c.isalnum() else " " for c in sin_tildes
                     if not unicodedata.combining(c))
    return " ".join(limpio.casefold().split())


def leer_lista():
    dias, nombres, transcribir_en, archivos_en = 90, [], set(), set()
    for linea in (AQUI / "lista.txt").read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        if linea.upper().startswith("DIAS") and "=" in linea:
            dias = int(linea.split("=", 1)[1])
        elif linea.upper().startswith("ARCHIVOS") and "=" in linea:
            archivos_en |= {normalizar(n) for n in linea.split("=", 1)[1].split(",") if n.strip()}
        elif linea.upper().startswith("TRANSCRIBIR") and "=" in linea:
            transcribir_en |= {normalizar(n) for n in linea.split("=", 1)[1].split(",") if n.strip()}
        else:
            nombres.append(linea)
    return dias, nombres, transcribir_en, archivos_en


def nombre_seguro(texto):
    limpio = "".join(c if c.isalnum() or c in " ._-" else " " for c in texto or "")
    return " ".join(limpio.split())[:80].strip(" .")


class Respaldo:
    """Copia los archivos de una conversacion. Nunca borra lo ya respaldado."""

    def __init__(self):
        self.copiados = self.existentes = self.sin_descargar = 0

    def copiar(self, carpeta, fecha, tipo, titulo, ruta_relativa):
        if not ruta_relativa:
            self.sin_descargar += 1
            return None
        origen = (MEDIA / ruta_relativa).resolve()
        if MEDIA.resolve() not in origen.parents or not origen.is_file():
            self.sin_descargar += 1
            return None
        extension = origen.suffix.lower()
        base = nombre_seguro(titulo) if tipo in (1, 2, 8) and titulo else ""
        if base.lower().endswith(extension):
            base = base[:-len(extension)].strip(" .")
        cuando = datetime.fromtimestamp(fecha + EPOCA_APPLE).strftime("%Y-%m-%d %H%M")
        nombre = " ".join(x for x in (cuando, ADJUNTOS[tipo], base or origen.stem[:8]) if x) + extension
        destino_carpeta = ARCHIVOS / carpeta
        destino_carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        destino = destino_carpeta / nombre
        if destino.exists() and destino.stat().st_size != origen.stat().st_size:
            destino = destino_carpeta / (destino.stem + " " + origen.stem[:8] + extension)
        if destino.exists():
            self.existentes += 1
        else:
            shutil.copy2(origen, destino)
            destino.chmod(0o600)
            self.copiados += 1
        return "archivos/%s/%s" % (carpeta, destino.name)


class Transcriptor:
    """Transcribe audios en este Mac con whisper.cpp. Guarda cada resultado para no repetirlo."""

    def __init__(self):
        self.ffmpeg = self.buscar("FFMPEG_BIN", "ffmpeg")
        self.whisper = self.buscar("WHISPER_BIN", "whisper-cli")
        modelos = sorted((AQUI / "modelos").glob("*.bin"))
        self.modelo = modelos[0] if modelos else None
        self.listo = bool(self.ffmpeg and self.whisper and self.modelo)
        self.cache = {}
        if CACHE.exists():
            self.cache = json.loads(CACHE.read_text(encoding="utf-8"))
        self.nuevos = self.fallidos = 0

    @staticmethod
    def buscar(variable, nombre):
        candidatos = [os.environ.get(variable), "/opt/homebrew/bin/" + nombre,
                      "/usr/local/bin/" + nombre, shutil.which(nombre)]
        return next((c for c in candidatos if c and os.access(c, os.X_OK)), None)

    def guardar(self):
        CACHE.parent.mkdir(mode=0o700, exist_ok=True)
        CACHE.write_text(json.dumps(self.cache, ensure_ascii=False, indent=0), encoding="utf-8")
        CACHE.chmod(0o600)

    def texto(self, clave, ruta_relativa):
        if clave in self.cache:
            return self.cache[clave]
        if not self.listo or not ruta_relativa:
            return None
        audio = (MEDIA / ruta_relativa).resolve()
        if MEDIA.resolve() not in audio.parents or not audio.is_file():
            return None
        print("Transcribiendo audio %d..." % (self.nuevos + self.fallidos + 1), flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "audio.wav")
            try:
                subprocess.run([self.ffmpeg, "-nostdin", "-loglevel", "error", "-i", str(audio),
                                "-ar", "16000", "-ac", "1", wav], check=True, timeout=120)
                salida = subprocess.run([self.whisper, "-m", str(self.modelo), "-f", wav, "-l", "es",
                                         "-nt", "-np"], check=True, timeout=600,
                                        capture_output=True, text=True).stdout
            except (subprocess.SubprocessError, OSError):
                self.fallidos += 1
                return None
        texto = " ".join(salida.split())
        self.cache[clave] = texto
        self.nuevos += 1
        self.guardar()
        return texto


def columnas(db, tabla):
    return {fila[1] for fila in db.execute("PRAGMA table_info(%s)" % tabla)}


def mensajes(db, chat_id, desde):
    con_miembros = "ZGROUPMEMBER" in columnas(db, "ZWAMESSAGE") and columnas(db, "ZWAGROUPMEMBER")
    con_apodos = con_miembros and columnas(db, "ZWAPROFILEPUSHNAME")
    con_adjuntos = "ZMEDIAITEM" in columnas(db, "ZWAMESSAGE") and columnas(db, "ZWAMEDIAITEM")
    campos = ["m.ZMESSAGEDATE", "m.ZISFROMME", "m.ZTEXT", "m.ZMESSAGETYPE"]
    uniones = []
    if con_miembros:
        disponibles = columnas(db, "ZWAGROUPMEMBER")
        campos += ["g.%s" % c if c in disponibles else "NULL"
                   for c in ("ZCONTACTNAME", "ZFIRSTNAME")]
        campos.append("m.ZGROUPMEMBER")
        uniones.append("LEFT JOIN ZWAGROUPMEMBER g ON g.Z_PK = m.ZGROUPMEMBER")
    else:
        campos += ["NULL", "NULL", "NULL"]
    if con_apodos:
        campos.append("(SELECT p.ZPUSHNAME FROM ZWAPROFILEPUSHNAME p WHERE p.ZJID = g.ZMEMBERJID LIMIT 1)")
    else:
        campos.append("NULL")
    campos.append("m.ZSTANZAID" if "ZSTANZAID" in columnas(db, "ZWAMESSAGE") else "m.Z_PK")
    if con_adjuntos and "ZMEDIALOCALPATH" in columnas(db, "ZWAMEDIAITEM"):
        campos.append("a.ZMEDIALOCALPATH")
    else:
        campos.append("NULL")
    if con_adjuntos:
        campos.append("a.ZTITLE")
        uniones.append("LEFT JOIN ZWAMEDIAITEM a ON a.Z_PK = m.ZMEDIAITEM")
    else:
        campos.append("NULL")
    consulta = ("SELECT %s FROM ZWAMESSAGE m %s WHERE m.ZCHATSESSION = ? AND m.ZMESSAGEDATE >= ? "
                "ORDER BY m.ZMESSAGEDATE" % (", ".join(campos), " ".join(uniones)))
    return db.execute(consulta, (chat_id, desde))


def transcribir(db, chat_id, nombre_chat, es_grupo, desde, voz=None, respaldo=None, carpeta=""):
    lineas, anonimos = [], {}
    for (fecha, mio, texto, tipo, contacto, primero, miembro, apodo,
         clave, ruta, titulo) in mensajes(db, chat_id, desde):
        if tipo in OMITIR:
            continue
        partes = []
        if tipo in ADJUNTOS:
            partes.append("[%s]" % ADJUNTOS[tipo])
            if tipo in (1, 2, 8) and titulo:
                partes.append(titulo)
            if tipo == 3 and voz:
                dicho = voz.texto(str(clave), ruta)
                partes[-1] = "[audio, transcripción automática]" if dicho else "[audio sin transcribir]"
                if dicho:
                    partes.append(dicho)
            if respaldo and tipo in RESPALDABLES:
                copia = respaldo.copiar(carpeta, fecha, tipo, titulo, ruta)
                partes.append("(archivo: %s)" % copia if copia else "(archivo no descargado en el Mac)")
        if texto and tipo not in (4, 5):
            partes.append(texto)
        if not partes:
            continue
        if mio:
            autor = "Yo"
        elif not es_grupo:
            autor = nombre_chat
        else:
            autor = contacto or apodo or primero
            if not autor:  # no se copian numeros de telefono
                autor = anonimos.setdefault(miembro, "Participante %d" % (len(anonimos) + 1))
        cuando = datetime.fromtimestamp(fecha + EPOCA_APPLE).strftime("%Y-%m-%d %H:%M")
        # La sangria impide que un mensaje de varias lineas imite a otro autor.
        cuerpo = "\n    ".join(" ".join(partes).splitlines())
        lineas.append("[%s] %s: %s" % (cuando, autor, cuerpo))
    return lineas


def main():
    dias, nombres, transcribir_en, archivos_en = leer_lista()
    voz = Transcriptor() if transcribir_en else None
    respaldo = Respaldo() if archivos_en else None
    db = sqlite3.connect(BASE.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    db.execute("PRAGMA query_only = ON")
    chats = db.execute("SELECT Z_PK, ZPARTNERNAME, ZSESSIONTYPE FROM ZWACHATSESSION "
                       "WHERE ZSESSIONTYPE IN (0, 1, 4)").fetchall()
    desde = time.time() - dias * 86400 - EPOCA_APPLE

    SALIDA.mkdir(mode=0o700, exist_ok=True)
    for anterior in SALIDA.glob("*.txt"):
        anterior.unlink()

    resumen = ["Actualizado: %s. Periodo: últimos %d días." %
               (datetime.now().strftime("%Y-%m-%d %H:%M"), dias)]
    for numero, pedido in enumerate(nombres, 1):
        buscado = normalizar(pedido)
        exactos = [c for c in chats if buscado and normalizar(c[1]) == buscado]
        aviso = ""
        if not exactos and buscado:
            # Acepta nombres mas largos (por ejemplo, con emojis o notas al final)
            # solo si un unico chat empieza con el nombre pedido.
            empiezan = [c for c in chats if normalizar(c[1]).startswith(buscado + " ")]
            if len(empiezan) == 1:
                exactos = empiezan
                aviso = " [nombre en WhatsApp: %s]" % empiezan[0][1]
            elif len(empiezan) > 1:
                resumen.append("AMBIGUA: %s. Calza con: %s. Escribe el nombre completo en lista.txt" %
                               (pedido, "; ".join(c[1] for c in empiezan[:5])))
                continue
        lineas = []
        for chat_id, nombre, tipo in exactos:
            con_voz = voz if buscado in transcribir_en else None
            con_respaldo = respaldo if buscado in archivos_en else None
            lineas += transcribir(db, chat_id, nombre, tipo != 0, desde, con_voz,
                                  con_respaldo, buscado[:60])
        if not exactos:
            palabras = set(buscado.split())
            parecidos = sorted({c[1] for c in chats if palabras & set(normalizar(c[1]).split())
                                and len(palabras & set(normalizar(c[1]).split())) >= min(2, len(palabras))})
            resumen.append("NO ENCONTRADA: %s. Nombres parecidos: %s" %
                           (pedido, "; ".join(parecidos[:5]) or "ninguno"))
            continue
        lineas.sort(key=lambda l: l[1:17])
        archivo = SALIDA / ("%02d %s.txt" % (numero, buscado[:60]))
        archivo.write_text("Conversación: %s\n\n%s\n" % (pedido, "\n".join(lineas)), encoding="utf-8")
        archivo.chmod(0o600)
        resumen.append("Copiada: %s (%d mensajes)%s" % (pedido, len(lineas), aviso))

    if voz and not voz.listo:
        resumen.append("AUDIOS: no se transcribieron; falta whisper-cpp, ffmpeg o el modelo en la carpeta modelos.")
    elif voz:
        resumen.append("AUDIOS: %d transcritos ahora, %d guardados en total, %d con error." %
                       (voz.nuevos, len(voz.cache), voz.fallidos))
    if respaldo:
        resumen.append("ARCHIVOS: %d copiados ahora, %d ya estaban respaldados, %d no estaban descargados en el Mac." %
                       (respaldo.copiados, respaldo.existentes, respaldo.sin_descargar))
    (SALIDA / "resumen.txt").write_text("\n".join(resumen) + "\n", encoding="utf-8")
    print("\n".join(resumen))


if __name__ == "__main__":
    try:
        main()
    except (sqlite3.Error, OSError) as error:
        print("No se pudo completar la copia: %s\n" % error)
        print("Si dice 'unable to open', 'not permitted' o 'authorization denied':")
        print("1. Abre Ajustes del Sistema > Privacidad y seguridad > Acceso total al disco.")
        print("2. Activa Terminal.")
        print("3. Cierra Terminal por completo y vuelve a hacer doble clic.")
        sys.exit(1)
