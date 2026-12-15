# whatsapp-ia

Copia a texto **solo las conversaciones de WhatsApp que tú elijas**, leyendo la base que la aplicación WhatsApp para Mac ya guarda en tu computador. Así puedes conversarlas con un asistente de IA (por ejemplo, Claude) para preparar respuestas, sin darle acceso a todo tu WhatsApp.

- **Solo lectura:** abre la base de WhatsApp en modo de solo lectura. No envía mensajes ni modifica nada.
- **Sin conexión:** no usa internet, no vincula un dispositivo nuevo y no usa clientes no oficiales de WhatsApp.
- **Selectivo:** solo copia los chats de `lista.txt`.
- **Opcional:** transcribe audios dentro del Mac (con whisper.cpp) y respalda fotos, videos y documentos de los chats que elijas.

> No está afiliado a WhatsApp ni a Meta. Depende del formato interno de la aplicación, que puede cambiar.

## Requisitos

- Un Mac con la aplicación WhatsApp instalada y con la sesión iniciada.
- Python 3, que ya viene con macOS.

## Instalación

1. Descarga este repositorio (botón verde **Code → Download ZIP**) y descomprímelo en tu carpeta personal, por ejemplo en `~/Proyectos/whatsapp-lectura`.
   Mejor no dejarlo en iCloud Drive: las copias de tus conversaciones se subirían a la nube.
2. Abre `lista.txt` con TextEdit y escribe los nombres de las personas y grupos tal como aparecen en WhatsApp.
3. Haz doble clic en `Actualizar conversaciones.command`.
   Si macOS lo bloquea: **Ajustes del Sistema → Privacidad y seguridad → Abrir de todos modos**.
   Si dice que no tienes permiso para abrirlo, abre Terminal, escribe `chmod +x ` (con un espacio al final), arrastra el archivo a la ventana y presiona Enter. Se hace una sola vez.
4. Si da error al abrir la base: **Ajustes del Sistema → Privacidad y seguridad → Acceso total al disco** y activa **Terminal**. Cierra Terminal por completo y repite el paso 3.
5. Revisa `conversaciones/resumen.txt`. Si un chat sale como "NO ENCONTRADA", el resumen sugiere nombres parecidos.

Cada doble clic vuelve a generar la carpeta `conversaciones` con lo más reciente.

## Configuración (`lista.txt`)

| Línea | Qué hace |
|---|---|
| `DIAS = 90` | Cuántos días hacia atrás se copian |
| `TRANSCRIBIR = Nombre, Otro` | Chats cuyos audios se transcriben |
| `ARCHIVOS = Nombre, Otro` | Chats cuyos archivos se respaldan en `archivos/` |
| Una línea por nombre | Chats que se copian |

## Transcribir audios (opcional, todo dentro del Mac)

1. Instala [Homebrew](https://brew.sh) si no lo tienes.
2. En Terminal:
   ```
   brew install whisper-cpp ffmpeg
   ```
3. Dentro de la carpeta del proyecto, descarga el modelo de voz (574 MB):
   ```
   mkdir -p modelos
   curl -L -o modelos/ggml-large-v3-turbo-q5_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin
   ```
4. Escribe los chats en la línea `TRANSCRIBIR =` de `lista.txt`.

Las transcripciones se guardan en `transcripciones/` para no repetir el trabajo.

## Límites

- Solo ve lo que WhatsApp para Mac ya sincronizó y descargó. Los archivos que nunca abriste en el Mac aparecen como "no descargado".
- Las imágenes aparecen como `[imagen]`; su contenido no se describe.
- Los participantes de grupos sin nombre guardado aparecen como "Participante 1", "Participante 2", etc. No se copian números de teléfono.

## Privacidad

- Las carpetas `conversaciones/`, `transcripciones/` y `archivos/` contienen mensajes de otras personas. No las compartas ni las subas a ningún repositorio (el `.gitignore` las excluye).
- Úsalo solo con tus propias conversaciones.
- Lo que entregues a un asistente de IA se procesa en ese servicio.

## Licencia

MIT
