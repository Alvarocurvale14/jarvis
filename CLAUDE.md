# JARVIS · instrucciones para Claude

Esta carpeta es **JARVIS**, un asistente de voz local: la persona le habla desde el navegador, él lee sus notas, le contesta con voz (ElevenLabs) y, en «modo hacer», lanza un Claude Code que ejecuta lo que le pide (lo que toca plata espera su «sí»).

- **Si `mi/config.json` NO existe:** la persona quiere instalarlo. Seguí «Instalación» de punta a punta.
- **Si ya existe:** está instalado. Ayudala con lo que pida (ver «Después de instalar»).

## Reglas mientras instalás
1. **Una pregunta por vez**, corta y concreta, en el idioma de la persona. Si una respuesta ya contesta lo que sigue, no lo preguntes. Si la persona dice «elegí vos», elegí lo razonable y decilo.
2. **La clave de ElevenLabs nunca pasa por el chat.** La persona la pega en SU terminal con `instalar.py clave` (no se ve al escribir). Nunca muestres el `.env` ni la clave: para saber si está, usá `python3 instalar.py chequear`.
3. **No toques la configuración global de Claude** (`~/.claude/`, `CLAUDE.md` del usuario, otros proyectos) ni instales nada en el sistema sin preguntar.
4. Todo lo personal va en `mi/` (está en `.gitignore`): `mi/config.json`, `mi/perfil.md`, `mi/jefe.md` y, si hay, `mi/numeros.py`.
5. En Windows usá `py` donde dice `python3`, y `jarvis.cmd` donde dice `./jarvis.sh`.
6. Al final de cada paso, una línea de lo que quedó hecho. Nada de párrafos largos.

## Instalación

### Paso 0 · Bienvenida y chequeo
Explicá en 3 líneas qué es JARVIS y que la instalación lleva unos 15 minutos: unas preguntas sobre la persona y su negocio, elegir la voz y los colores. Después corré:
```
python3 instalar.py chequear
```
- Falta Python 3.9+: indicale cómo instalarlo (Mac: `brew install python` o python.org; Windows: python.org, tildando «Add to PATH»).
- Falta Claude Code o la sesión: que corra `claude` en una terminal e inicie sesión con su cuenta (necesita plan Pro o Max: JARVIS usa la cuota de esa suscripción).
- La clave de ElevenLabs falta siempre al principio: es el paso 4.

### Paso 1 · Quién es (para `mi/perfil.md`)
Preguntá, de a una:
1. Su nombre y cómo quiere que el asistente la llame.
2. Cómo quiere que se llame el asistente (por defecto «JARVIS»).
3. A qué se dedica: qué vende u ofrece, a quién y por qué canales.
4. Su meta, con número y plazo (por ejemplo «1.000 USD de ganancia por día»). Si no tiene, ayudala a ponerle un número.
5. Cómo quiere que le hable: idioma y variante (voseo rioplatense, tuteo, usted), formal o informal, largo de las respuestas.
6. Lo que el asistente nunca tiene que hacer o decir.

Escribí `mi/perfil.md` a partir de `plantillas/perfil.ejemplo.md`, en primera persona, corto (máximo unas 40 líneas). Mostráselo y ajustá si pide.

### Paso 2 · Sus notas (las carpetas que JARVIS lee)
Preguntá dónde guarda sus notas o su conocimiento: una bóveda de Obsidian, una carpeta de proyectos, documentos en `.md`, `.txt` o `.pdf`. JARVIS solo LEE esas carpetas, nunca las modifica.
- Si tiene: anotá las rutas completas (verificá que existan) y preguntá si hay alguna subcarpeta que no quiere que lea (va en `excluir`, como «carpeta/subcarpeta»).
- Si no tiene: proponé crear `~/jarvis-cerebro` copiando `plantillas/cerebro/` (HOT.md con la meta y el estado, tareas.md, lecciones.md) y completá el HOT.md con la meta y lo que contó en el paso 1. Explicale que conviene ir sumando notas ahí.
- Si hay muchísimos archivos (más de ~5.000), avisale que la primera carga tarda un poco más.

### Paso 3 · Sus herramientas (para `mi/jefe.md`, el machete del ejecutor)
El ejecutor es un Claude Code completo que hace lo que la persona pide por voz. Para que no arranque de cero, preguntá:
1. Qué herramientas tiene conectadas a Claude (Meta Ads, Gmail, Google Drive, Calendar, su tienda…) o usa desde la terminal.
2. Dónde mira sus números (ventas, gasto, resultados) y dónde anota sus tareas.
3. Reglas del negocio que el asistente nunca debe romper (por ejemplo «nunca subir presupuesto más de 20 % por día»).

Escribí `mi/jefe.md` a partir de `plantillas/jefe.ejemplo.md`, reemplazando cada `{…}` con lo que contestó (si algo no aplica, sacá esa línea). Máximo unas 60 líneas: es un machete, no un manual.

### Paso 4 · La voz
1. Si no tiene cuenta de ElevenLabs, que la cree en https://elevenlabs.io (el plan gratis sirve para probar; para uso diario conviene un plan pago: cada respuesta hablada gasta unos 75 créditos).
2. Que cree una clave en https://elevenlabs.io/app/settings/api-keys. Si la clave tiene permisos por función, que active: Text to Speech, Speech to Text, Voices (leer y escribir) y User (leer).
3. Que abra **su propia terminal** en esta carpeta y corra (vos no podés escribir la clave por ella):
   ```
   python3 instalar.py clave
   ```
   Pega la clave (no se ve) y el comando confirma con su plan. Esperá a que te diga que salió bien.
4. Preguntá cómo quiere la voz: hombre o mujer, edad, acento (por ejemplo argentino, mexicano, español, neutro) y estilo (cálida, enérgica, seria, tipo locutor…).
5. Buscá candidatas:
   ```
   python3 instalar.py voces --idioma es --genero female --acento argentine
   ```
   (`--genero` male o female; `--acento` en inglés, como lo usa ElevenLabs: argentine, mexican, peninsular, colombian, latin american…; `--buscar` para palabras clave). Proponé las 3 a 5 que mejor encajan, con una línea cada una.
6. Que las escuche: corré `python3 instalar.py escuchar <voice_id>` (suena en su computadora) o pasale el enlace de la muestra. Repetí hasta que elija.
7. Si eligió una de la biblioteca (tiene «dueño»), agregala a su cuenta:
   ```
   python3 instalar.py agregar <dueño> <voice_id> "<nombre>"
   ```
   y usá el id que devuelve. Si eligió una que ya tenía en su cuenta, usá su id directo.

### Paso 5 · Los colores
Preguntá los colores de su marca (códigos hex, o que describa o comparta el logo). JARVIS es de fondo oscuro, así que elegí:
- `fondo`: un casi negro con un leve tono del color de la marca (por ejemplo `#07060b`).
- `acento`: el color principal de la marca, que se lea bien sobre ese fondo.
- `acento_suave`: una versión más clara del acento, para textos y brillos.
Si el color de la marca es muy oscuro, aclaralo para el acento. Mostrale los tres códigos antes de guardarlos.

### Paso 6 · Números en vivo (opcional)
JARVIS puede contestar «¿cuánto vendimos hoy?» en segundos sin lanzar el ejecutor, si hay un comando que imprima los números. Preguntá si tiene sus ventas en algún lado accesible desde la terminal (una API con clave, una planilla exportada, una base de datos).
- Si sí: escribí `mi/numeros.py` (podés partir de `plantillas/numeros.ejemplo.py`): recibe `hoy|ayer|7|30` e imprime un texto corto con ventas, cobrado, gasto, ganancia y lo que falta para la meta. Las claves van en el `.env` o en variables de entorno, nunca en el código ni en pantalla. Probalo y poné en la config `"numeros": {"comando": "python3 mi/numeros.py {periodo}", "descripcion": "<de dónde salen>"}`.
- Si no: dejalo vacío. Cuando pida números, JARVIS se los manda a buscar al ejecutor.

### Paso 7 · Guardar la configuración
Escribí `mi/config.json` a partir de `plantillas/config.ejemplo.json` con todo lo anterior: `asistente`, `persona`, `idioma` (código de 2 letras), `tono` (una línea, por ejemplo «Rioplatense (voseo), corto y directo. Primero el número.»), `carpetas`, `excluir`, `voz` (id y nombre), `colores`, `puerto` (8791 salvo que esté ocupado), `numeros`. Mostrale un resumen en 6 líneas.

### Paso 8 · Verificar y arrancar
```
python3 instalar.py verificar
```
Tiene que decir OK en todo y la voz saluda por los parlantes. Si algo dice FALTA, arreglalo y volvé a verificar. Después:
```
./jarvis.sh
```
Se abre http://localhost:8791 (con el puerto elegido). La primera vez el navegador pide permiso para el micrófono: que lo acepte. Explicale cómo se usa:
- Tocar el micrófono (o la barra espaciadora) y hablar; cuando se calla, JARVIS contesta. Esc corta todo.
- Para cosas que hay que HACER («mandale un mail a…», «bajale el presupuesto a…»), JARVIS arma la tarea; lo que toca plata pregunta «¿Confirmás?» y espera el «sí». El panel «Tareas» muestra el avance.
- El botón del parlante silencia la voz (las respuestas salen escritas y no gastan créditos).

Si quiere abrirlo más fácil, ofrecé (con su OK) un acceso directo: en Mac, `alias jarvis="<ruta>/jarvis.sh"` en `~/.zshrc`; en Windows, un acceso directo a `jarvis.cmd` en el escritorio.

## Después de instalar
- **Cambiar voz, colores, tono o carpetas:** editá `mi/config.json` (para la voz, repetí el paso 4 desde el punto 4) y reiniciá JARVIS (Ctrl+C en su terminal y `./jarvis.sh`).
- **Cambiar lo que sabe de la persona:** `mi/perfil.md`. **Lo que sabe el ejecutor:** `mi/jefe.md`.
- **Actualizar JARVIS:** `git pull` en esta carpeta (lo de `mi/` no se toca) y reiniciar.
- **Probar sin sus datos:** `./jarvis.sh demo` (datos inventados, no ejecuta nada).
- **Costos:** la charla y las tareas usan la cuota de su suscripción de Claude (una tarea simple ≈ 0,40 USD de cuota equivalente, con Sonnet); la voz, unos 75 créditos de ElevenLabs por respuesta.
- **Seguridad:** el servidor solo escucha en la propia computadora y solo acepta órdenes de su propia página; la charla corre encerrada en `agent/sala/` sin poder ejecutar ni escribir nada; la clave vive solo en `.env`.
