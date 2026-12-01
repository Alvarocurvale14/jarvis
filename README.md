# JARVIS · tu asistente de voz con Claude

Le hablás desde el navegador y te contesta con voz. Conoce tus notas y tu negocio, te da el parte del día, trae tus números y, en **modo hacer**, lanza un Claude Code que ejecuta lo que le pedís (lo que toca plata espera tu «sí»). Corre en tu computadora: nada de servidores ni suscripciones nuevas aparte de las tuyas.

## Instalar (lo hace tu Claude)

**Necesitás:** Claude Code con sesión iniciada (plan Pro o Max), una cuenta de [ElevenLabs](https://elevenlabs.io) para la voz, Python 3.9 o más nuevo y Chrome, Edge o Safari. Funciona en Mac, Windows y Linux.

Abrí Claude Code en una terminal y pegale esto:

```
Instalame JARVIS: cloná https://github.com/Alvarocurvale14/jarvis en una carpeta «jarvis» dentro de mi carpeta de usuario, entrá y seguí las instrucciones de su CLAUDE.md, paso a paso, preguntándome lo que haga falta.
```

Claude te va a preguntar quién sos, a qué te dedicás y cuál es tu meta, dónde están tus notas, qué herramientas usás, qué voz querés (las escuchás antes de elegir) y los colores de tu marca. La clave de ElevenLabs la pegás vos en tu terminal: nunca pasa por el chat. Lleva unos 15 minutos.

<details>
<summary>Instalación a mano</summary>

```bash
git clone https://github.com/Alvarocurvale14/jarvis ~/jarvis && cd ~/jarvis
python3 instalar.py chequear
python3 instalar.py clave          # pega la clave de ElevenLabs sin mostrarla
python3 instalar.py voces --idioma es --genero female
python3 instalar.py escuchar <voice_id>
mkdir mi && cp plantillas/config.ejemplo.json mi/config.json   # completalo
cp plantillas/perfil.ejemplo.md mi/perfil.md && cp plantillas/jefe.ejemplo.md mi/jefe.md
python3 instalar.py verificar
./jarvis.sh                        # Windows: jarvis.cmd
```
</details>

## Arrancar

```bash
~/jarvis/jarvis.sh        # Windows: doble clic en jarvis.cmd
```

Se abre http://localhost:8791. `./jarvis.sh demo` arranca con datos inventados (no ejecuta nada).

## Cómo se usa

| Acción | Cómo |
|---|---|
| Hablarle | Botón del micrófono o **Espacio**. Corta solo cuando dejás de hablar. |
| Conversación | Con el micrófono prendido, después de cada respuesta vuelve a escuchar solo. |
| Interrumpirlo | **Espacio** mientras habla. |
| Cortar todo | **Esc**. |
| Silenciar la voz | Botón del parlante: las respuestas salen escritas y no gastan créditos. |
| Escribirle | La barra de abajo y Enter. |
| Mapa | Tus notas como un mapa: clic abre una nota, la rueda hace zoom. |

**Lo que sabe hacer:** charlar, buscar en tus notas, investigar en internet, darte el parte del día, guardar cosas en su memoria («recordá que…»), planear tu día, decirte tus números en vivo (si los conectás) y, en **modo hacer**, ejecutar: cambiar cosas en tus herramientas, mandar órdenes a tus chats abiertos de Claude Code, correr análisis.

## Modo hacer

Cuando pedís algo que hay que HACER, JARVIS arma la orden y lanza en segundo plano un Claude Code completo (con tus skills, conectores y reglas) que la ejecuta. Lo ves avanzar en el panel **Tareas** y te avisa en voz al terminar.

- **Lo que toca plata o sale afuera** (presupuestos, anuncios, publicar, correos a clientes, precios, reembolsos) pregunta «¿Confirmás?» y espera tu «sí» (en voz o con el botón).
- El ejecutor corre en **Sonnet**, en el modo de permisos automático de Claude Code (nunca con permisos totales sin supervisión), con solo las herramientas que usa.
- Arranca con tu **machete** (`mi/jefe.md`: dónde está cada cosa y tus reglas), los números de hoy y tus últimas tareas, así no pierde tiempo ni cuota averiguando.

## Tu configuración (carpeta `mi/`, nunca se sube)

| Archivo | Qué tiene |
|---|---|
| `mi/config.json` | nombre del asistente, tu nombre, idioma y tono, carpetas que lee, voz, colores, puerto, números en vivo |
| `mi/perfil.md` | quién sos y tu meta (lo lee en cada respuesta) |
| `mi/jefe.md` | el machete del ejecutor |
| `mi/numeros.py` | opcional: imprime tus números de `hoy`, `ayer`, `7` o `30` días |
| `.env` | la clave de ElevenLabs (solo la lee el servidor) |

Para cambiar algo, editá el archivo y reiniciá JARVIS. Para actualizar: `git pull` (lo de `mi/` no se toca).

## Correo y calendario (opcional)

Mientras no conectes nada, JARVIS dice «no conectado» y no inventa. Se leen de `data/real/`:
- **Calendario:** exportá tu Google Calendar (Configuración → Importar y exportar → Exportar) y copiá el `.ics` a `data/real/`.
- **Correo:** en https://takeout.google.com exportá solo *Correo* en MBOX y convertilo con `python3 data/mbox_a_inbox.py <archivo.mbox> 50`.

## Límites

- **Solo vos le das órdenes:** el servidor escucha solo en tu computadora (127.0.0.1) y rechaza todo pedido que no venga de su propia página (Host, Origin y un encabezado propio).
- **La charla no ejecuta nada:** corre encerrada en `agent/sala/`, sin herramientas salvo internet, con Bash, Edit, Write y la lectura de `.env` prohibidos. Solo arma órdenes; las ejecuta el modo hacer, con las reglas de arriba.
- **La clave no sale:** vive en `.env` y nunca llega al navegador ni a una respuesta.
- **Tus notas solo se leen:** JARVIS nunca modifica tus carpetas. Escribe solo su memoria (`memory/`) y su caché (`data/cache/`).

## Costo

| Pieza | De dónde sale | Cuánto |
|---|---|---|
| Charla | Tu suscripción de Claude | poco por pregunta (Sonnet, sin razonamiento extendido) |
| Modo hacer | Tu suscripción de Claude | ≈ 0,40 USD de cuota equivalente por tarea simple; comparte el límite con tus otros chats |
| Voz que habla | Tu plan de ElevenLabs | ≈ 75 créditos por respuesta |
| Voz que escucha | Tu plan de ElevenLabs | unos segundos de transcripción por pregunta |

## Ajustes (variables de entorno)

| Variable | Qué cambia | Por defecto |
|---|---|---|
| `JARVIS_PORT` | puerto (manda sobre `mi/config.json`) | 8791 |
| `JARVIS_VOICE_SPEED` | velocidad de la voz (0,7-1,2) | 1,08 |
| `JARVIS_MAX_TAREAS` | tareas a la vez en el modo hacer | 3 |
| `JARVIS_TIMEOUT_TAREA` | corte de una tarea, en segundos | 2700 |
| `JARVIS_MODELO_TAREA` | modelo del ejecutor | sonnet |
| `JARVIS_CLAUDE_BIN` | ruta de `claude` si no está en el PATH | — |

## Archivos

```
CLAUDE.md            instrucciones para tu Claude (instalación y mantenimiento)
instalar.py          ayudante del instalador: chequeo, clave, voces, verificación
jarvis.sh / .cmd     arranque (Mac y Linux / Windows)
plantillas/          modelos de config, perfil, machete, cerebro inicial y números
agent/main.py        servidor y API
agent/config.py      lee tu carpeta mi/
agent/data.py        único que toca tus datos (carpetas, correo, calendario, demo)
agent/vault.py       mapa e índice de búsqueda
agent/tools.py       herramientas que corren antes de llamar a Claude
agent/cerebro.py     la charla (claude -p en agent/sala/)
agent/prompt.md      personalidad y reglas
agent/voice.py       ElevenLabs (hablar y escuchar)
agent/ejecutor.py    modo hacer
ui/                  la pantalla: mapa, reactor, voz y tareas
```
