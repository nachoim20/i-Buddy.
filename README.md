# i-Buddy for Teams

El proyecto incluye un controlador nativo de Windows, pruebas de hardware por consola, una demo local en el navegador y un lector de avisos de escritorio de Microsoft Teams. El instalador MSI queda para la aplicación definitiva.

Podés probar la demo en **Simulación** sin un i-Buddy. Para usar el muñeco, cambiá a **USB real** y elegí una secuencia. Si querés que Teams active el i-Buddy automáticamente, instalá las dependencias opcionales y abrí **Iniciar i-Buddy.cmd**.

- [Instalación paso a paso en Windows](#instalación-en-windows-11-x64)
- [Notificaciones de Microsoft Teams](#usar-el-i-buddy-con-microsoft-teams)
- [Cómo funciona](#cómo-funciona)
- [Solución de problemas](#solución-de-problemas)
- [Estado y pruebas realizadas](PROJECT_STATUS.md)

## Instalación en Windows 11 x64

Necesitás una PC con Windows 11 de 64 bits, conexión a Internet para la instalación y un i-Buddy USB. Para recibir avisos, usá la aplicación de escritorio de Microsoft Teams. Podés probar la demo sin el muñeco.

### 1. Instalá Python

Descargá el instalador oficial de 64 bits y abrí el archivo `.exe`. Elegí **Install Now** y, cuando termine, **Close**. Si ya tenés Python 3.13 de 64 bits, podés pasar al paso 2. [Descargar Python 3.13 para Windows x64](https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe).

### 2. Descargá y extraé i-Buddy

Descargá el ZIP. En el Explorador de archivos, hacé clic derecho sobre el ZIP y elegí **Extraer todo…** y después **Extraer**. Abrí la carpeta extraída hasta ver **Iniciar i-Buddy** y **README**. Windows puede ocultar las extensiones `.cmd` y `.md`. [Descargar i-Buddy en ZIP](https://github.com/nachoim20/i-Buddy./archive/refs/heads/main.zip).

### 3. Prepará la app una sola vez

En esa carpeta, hacé clic en la barra de direcciones del Explorador, donde aparece la ruta. Escribí `powershell` y presioná **Enter**. En la ventana que se abre, pegá todo el bloque y presioná **Enter**.

```powershell
& {
    $python = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
    if (Test-Path -LiteralPath $python) {
        & $python -m venv .venv
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        py -3.13 -m venv .venv
    } else {
        throw "Instala Python 3.13 siguiendo el paso 1."
    }
    if ($LASTEXITCODE -ne 0) { throw "No se pudo preparar Python. Revisa el paso 1." }
    .\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r .\requirements-teams.txt
    if ($LASTEXITCODE -ne 0) { throw "No se completo la instalacion. Verifica tu conexion y que abriste la carpeta de i-Buddy." }
    Write-Host "Listo. Ya podes abrir Iniciar i-Buddy desde el Explorador."
}
```

Cuando veas **Listo**, cerrá PowerShell. Si aparece **No Python at…**, renombrá la carpeta `.venv` a `.venv-anterior` y repetí este paso.

### 4. Abrí i-Buddy y probá las luces

Conectá el muñeco por USB y abrí Teams de escritorio. Hacé doble clic en **Iniciar i-Buddy** (`Iniciar i-Buddy.cmd`). En la página que se abre, elegí **USB real** y tocá **Espectro**. La cabeza debería recorrer varios colores. Para probar sin el muñeco, elegí **Simulación**.

Cuando la página diga **Teams · Escuchando**, i-Buddy queda listo para los avisos. Podés cerrar la pestaña y seguirá en segundo plano. **Cerrar i-Buddy** dentro de la página detiene la app. La próxima vez basta con abrir **Iniciar i-Buddy**.

### Solo probar la demo

Si preferís probar la demo desde PowerShell sin instalar las dependencias de Teams, creá `.venv` con `py -3.13 -m venv .venv` y ejecutá `.\.venv\Scripts\python.exe -B .\serve_demo.py` desde la carpeta del proyecto. También se probó Python 3.12 x64. La página se sirve en `http://127.0.0.1:8765/`. Si el puerto está ocupado, agregá `--port 0`. Ctrl+C en la consola cierra la demo.

### Qué hace la demo

- **Espectro** recorre los siete colores de cabeza. **Latido doble** reproduce dos pares de pulsos del corazón. **Celebración** combina luces, alas y giros cortos del torso.
- **Baile RGB** alterna cuatro giros cortos y dos movimientos de alas con distintos colores. **Aleteo neón** hace dos ciclos de alas. **Ola de luces** recorre los colores alternando pulsos del corazón.
- **Simulación** usa las mismas secuencias y muestra las salidas en la figura de la página. **USB real** usa el controlador HID de Windows y muestra cuántos informes aceptó Windows. En este modo, la figura representa los comandos enviados. La comprobación del movimiento se hace mirando el i-Buddy.
- `serve_demo.py` escucha solo en `127.0.0.1`. El proceso local controla los tiempos de los motores y ejecuta una sola secuencia por vez. La interfaz se sirve sin recursos externos y la demo no usa cuentas, Teams ni datos corporativos.

## Usar el i-Buddy con Microsoft Teams

Después de seguir los pasos de arriba, abrí **Iniciar i-Buddy** con el muñeco conectado y con tu sesión abierta en Teams de escritorio. La demo muestra si el lector está escuchando y si hay un aviso en espera.

Si querés usar el diagnóstico o el lector por consola, cerrá i-Buddy desde la demo y ejecutá lo siguiente en PowerShell desde la carpeta del proyecto.

```powershell
.\.venv\Scripts\python.exe -B .\teams_listener.py --diagnostico
.\.venv\Scripts\python.exe -B .\teams_listener.py
```

Si usás el lector por consola, dejala abierta mientras quieras recibir avisos. Ctrl+C detiene el lector. Si Windows devuelve `DENIED` o `UNSPECIFIED`, revisá el acceso a las notificaciones para aplicaciones de escritorio en **Configuración → Privacidad y seguridad → Notificaciones**, según la disponibilidad en tu equipo. El diagnóstico muestra el permiso y la cantidad de avisos de Teams que expone Windows. Si no llega un aviso al centro de notificaciones, revisá los avisos en Teams y Windows. [Permiso de acceso al lector de notificaciones](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener), [configuración de notificaciones de Teams](https://support.microsoft.com/en-us/teams/notifications-settings/manage-notifications-in-microsoft-teams).

### Inicio automático en segundo plano

Si querés que i-Buddy arranque al iniciar tu sesión de Windows, abrí PowerShell desde la carpeta de i-Buddy como en el paso 3. Pegá este bloque y presioná **Enter**.

```powershell
& {
    $python = (Resolve-Path -LiteralPath .\.venv\Scripts\pythonw.exe -ErrorAction Stop).Path
    $demo = (Resolve-Path -LiteralPath .\serve_demo.py -ErrorAction Stop).Path
    $inicio = [Environment]::GetFolderPath('Startup')
    $w = New-Object -ComObject WScript.Shell
    $acceso = $w.CreateShortcut((Join-Path $inicio 'i-Buddy for Teams.lnk'))
    $acceso.TargetPath = $python
    $acceso.Arguments = '-B "{0}" --teams --background --no-browser --no-start-teams' -f $demo
    $acceso.WorkingDirectory = Split-Path -Parent $demo
    $acceso.Save()
    Write-Host "Listo. i-Buddy se iniciara al entrar a Windows."
}
```

La próxima vez que inicies sesión, i-Buddy quedará escuchando en segundo plano y esperará a que abras Teams. Podés abrir la demo en cualquier momento con **Iniciar i-Buddy**. Para desactivar el inicio automático, abrí `shell:startup` desde **Ejecutar** y quitá **i-Buddy for Teams** de esa carpeta.

| Aviso de Teams detectado por Windows | Animación |
| --- | --- |
| Aviso general o aumento del contador de no leídos de Teams | Dos giros de torso, dos aleteos, un destello blanco y un cierre violeta con el corazón encendido. Durante una llamada, dos pulsos de corazón con la cabeza roja fija. |
| Título reconocible de mención directa | Amarillo y corazón |
| Llamada entrante detectada | Baile, aleteos, cambios de color y corazón parpadeante |
| Título reconocible de reacción | Magenta y corazón |
| Llamada o reunión activa en Teams de escritorio | Cabeza roja fija y un aleteo breve cada 30 s |

La distinción por título es orientativa en español e inglés. El respaldo local de Windows permite detectar aumentos del contador de no leídos y reconocer un aviso que Windows marque como llamada entrante. Un cambio de contador dispara el baile violeta, sin atribuirlo a una persona. El lector ignora el historial previo al inicio y agrupa los avisos simultáneos para ejecutar una sola animación. Presencia y favoritos siguen pendientes.

La app detecta mensajes nuevos que aparecen en el chat abierto del cliente de escritorio consultando la marca temporal y la posición de los controles de accesibilidad. Ese respaldo requiere que Teams muestre el mensaje en el chat y use el diseño que alinea los mensajes recibidos a la izquierda. También avisa cuando una conversación que Teams expone en la lista cambia a **Mensaje sin leer**. La consulta solo emite un evento de mensaje. Si una conversación queda marcada como no leída y recibe otro mensaje, o si Teams deja de exponer su fila, el aviso depende de las notificaciones de Windows o de un aumento del contador agregado de actividad de Teams. Los avisos recibidos mientras se ejecuta otra secuencia esperan a que termine, agrupados por prioridad.

Cuando el cliente de escritorio muestra el timbre, i-Buddy encadena ciclos con giros de torso, dos aleteos, siete colores y un corazón intermitente. Respeta el reposo entre pulsos de motor. La animación se corta al atender, rechazar o cuando deja de sonar. Si el único aviso es una notificación de Windows, se reproduce un ciclo. En la demo podés probar un ciclo con el botón **Llamada entrante**.

El modo web con Teams también comprueba los controles de llamada que expone el cliente de escritorio a la API de accesibilidad de Windows. Durante una llamada activa mantiene la cabeza roja, incluso mientras mueve las alas. Inicia un ciclo breve de aleteo cada 30 s y al terminar la llamada apaga la luz. Si pausás el efecto con **Detener y apagar**, podés recuperarlo en la misma llamada con **Reanudar aviso de llamada**. El siguiente aleteo empieza 30 s después de reanudar. [Controles de llamada de Teams](https://support.microsoft.com/en-us/accessibility/teams/use-a-screen-reader-to-make-and-answer-calls-in-microsoft-teams).

Mientras se muestra el aviso, la app mantiene abierta la conexión USB y reenvía el rojo cada 150 ms cuando los motores están en reposo. El reenvío nunca repite un pulso de motor.

El lector filtra por la identidad del cliente `MSTeams` antes de consultar el título. Solo procesa ese título en memoria. El respaldo abre la base local de notificaciones de Windows en modo de solo lectura para identificar el escenario del aviso y el valor de la insignia. La consulta de controles de llamada solo devuelve el estado de la ventana. La consola registra categorías y resultados USB, sin cuerpos, remitentes, títulos ni IDs de notificaciones. La conexión es local y no requiere una aplicación registrada en Entra ID. [Insignias de Windows](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/badges), [PyWinRT](https://pywinrt.readthedocs.io/en/latest/installing/).

Para verificar las animaciones directamente o ver las categorías sin mover el muñeco:

```powershell
.\.venv\Scripts\python.exe -B .\teams_listener.py --prueba llamada
.\.venv\Scripts\python.exe -B .\teams_listener.py --simulacion
```

## Cómo funciona

```mermaid
flowchart LR
    Web[Demo HTML] --> Server[Servidor local de la demo]
    Teams[Teams de escritorio] --> Toast[Avisos de Windows]
    Toast --> Listener[Lector WinRT]
    Listener --> Server
    Server --> Seq[Secuencias y pausas]
    Seq --> HID[Controlador HID de Windows]
    HID --> Buddy[i-Buddy USB]
```

| Archivo | Responsabilidad |
| --- | --- |
| `serve_demo.py` y `demo/` | Página local, simulación, controles USB y estado del lector de Teams. El servidor ejecuta una animación a la vez. |
| `ibuddy_hid.py` | Detección de interfaces HID, selección del i-Buddy y envío de informes comprobados por Win32. |
| `ibuddy_sequences.py` | Secuencias compartidas con pulsos breves, pausas de motor y apagado de salida. |
| `teams_listener.py` y `teams_events.py` | Lectura local de avisos nuevos de Teams, clasificación orientativa y selección de una animación. También ofrecen modo de consola. |
| `teams_windows_store.py` | Lectura de respaldo de avisos e insignia de no leídos del centro de notificaciones. |
| `teams_call_status.py` y `teams_call_status.ps1` | Detección local y de solo lectura de controles de llamada del cliente de escritorio. |
| `test_ibuddy.py` | Diagnóstico de las interfaces y pruebas individuales de luces, alas y torso. |

## Solución de problemas

| Qué ves | Qué revisar |
| --- | --- |
| La página se abre y el muñeco queda apagado | Verificá que esté seleccionado **USB real** y ejecutá `test_ibuddy.py diagnostico` con el mismo usuario que abrió la demo. |
| Windows informa acceso denegado o dispositivo ocupado | Cerrá otras aplicaciones que usen el i-Buddy y ejecutá la prueba desde tu sesión normal de Windows. |
| Escucha activa y ningún aviso de Teams | Minimizá el chat que estás probando y confirmá que el mensaje genera un aviso de Windows o aumenta el contador de no leídos de Teams. El lector observa cambios desde que se inicia. |
| La luz roja no aparece durante una llamada | Usá el cliente de escritorio de Teams y comprobá que la página indique **Detección de llamadas activa**. El lector se basa en los controles de la ventana de Teams. |
| El HTML no abre | Reabrí el lanzador o ejecutá `serve_demo.py --port 0` con el Python del entorno para elegir un puerto libre. |
| El lector no encuentra PyWinRT | Instalá `requirements-teams.txt` con el mismo Python que vas a usar para lanzar la app. La simulación web sigue disponible. |
| Al abrir i-Buddy aparece **No Python at…** | El entorno virtual apunta a una instalación de Python que ya no está en esa ruta. Renombrá el entorno anterior, creá uno nuevo con Python x64 instalado para tu usuario y volvé a instalar `requirements-teams.txt`. |

## Obtener y compartir el proyecto

Cloná el repositorio o descargalo con **Code → Download ZIP** y seguí la instalación de arriba. Cada PC crea su propio entorno virtual. El repositorio contiene código y documentación y se distribuye bajo la licencia existente. [Licencia GPL-3.0 del repositorio](https://github.com/nachoim20/i-Buddy./blob/main/LICENSE).

## Etapa 1 · Diagnóstico y pruebas de hardware

Windows identificó el dispositivo conectado como un **i-Buddy `1130:0002`**, revisión `0100`, en el puerto 1 del concentrador `058F:6254`. Con el controlador HID nativo, Windows aceptó 3 informes en la prueba de apagado y 53 en la batería completa. El usuario confirmó visualmente todos los efectos de la batería.

### Windows y dispositivos conectados

- **Sistema.** Windows 11 Pro 26H2 x64, compilación `26300.10075`. El campo heredado `ProductName` del Registro dice `Windows 10 Pro`. Se usaron la versión 26H2, la compilación y la identificación de Microsoft para determinar el nombre del sistema. [Microsoft, Windows 11 versión 26H2](https://blogs.windows.com/windowsexperience/2026/09/29/how-to-get-the-windows-11-2026-update/), [familia de compilaciones 26300](https://learn.microsoft.com/en-us/windows-insider/release-notes/release-preview-24h2-25h2/build-26200-10066-26300-10066).
- **Inventario.** PnPUtil enumeró 20 nodos conectados con el filtro de bus USB y 19 con el filtro de clase HID. Los filtros pueden incluir un mismo nodo. Se identificó un dispositivo compuesto i-Buddy `1130:0002`. La búsqueda del PID `0001` dio cero coincidencias conectadas.
- **Pila de controladores.** Dispositivo compuesto iniciado, código de problema PnP `0`, con `usb.inf` y servicio `usbccgp`. Las dos interfaces usan `input.inf` y `HidUsb` y tienen su colección HID habilitada.

### Descriptores medidos en el dispositivo

| Interfaz | Clase/subclase/protocolo USB | Uso HID | Endpoint de interrupción | Descriptor de informes | Bytes de informe en Windows (entrada/salida/feature) |
| --- | --- | --- | --- | --- | --- |
| `MI_00` | `03 / 00 / 00` | `0001:0000` | `0x81` IN, 8 bytes, 10 ms | 41 bytes | `0 / 9 / 9` |
| `MI_01` | `03 / 00 / 00` | `0001:0003` | `0x82` IN, 8 bytes, 10 ms | 23 bytes | `0 / 9 / 0` |

USB 1.10 a baja velocidad, endpoint de control `EP0` con paquete máximo de 8 bytes, una configuración de 59 bytes y dos interfaces HID 1.10. La configuración declara alimentación por bus y 100 mA. Los descriptores de cadena identifican el idioma `0x0409` y el producto `i-Buddy`. Fabricante y número de serie tienen índice cero. Los endpoints adicionales son ambos IN. Los dos descriptores de informes declaran 8 bytes de salida sin ID explícito y Windows presenta el prefijo `00`, que eleva la longitud a 9 bytes. Las capacidades HID se leyeron con `HidP_GetCaps` y los descriptores USB mediante consultas al concentrador. [Microsoft, velocidad USB](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbspec/ne-usbspec-_usb_device_speed), [descriptores desde un concentrador USB](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbioctl/ni-usbioctl-ioctl_usb_get_descriptor_from_node_connection).

<details>
<summary>Descriptores USB y HID en hexadecimal</summary>

```text
Dispositivo
12 01 10 01 00 00 00 08 30 11 02 00 00 01 00 02 00 01

Configuración, interfaces, HID y endpoints
09 02 3b 00 02 01 00 80 32
09 04 00 00 01 03 00 00 00
09 21 10 01 00 01 22 29 00
07 05 81 03 08 00 0a
09 04 01 00 01 03 00 00 00
09 21 10 01 21 01 22 17 00
07 05 82 03 08 00 0a

Informes HID MI_00
05 01 09 00 a1 01 95 08 75 08 15 00 26 ff 00 05 07 19 00 2a ff 00
b1 00 15 00 25 01 95 40 75 01 05 08 19 01 29 40 91 02 c0

Informes HID MI_01
05 01 09 03 a1 01 15 00 25 01 95 40 75 01 05 08 19 01 29 40 91 02 c0
```

</details>

### Python y revisión de `ibuddy`

Se encontró un Python **3.12.16 AMD64 de 64 bits** en el runtime de Codex y se creó `work\.venv`. El alias `python.exe` del PATH falló al arrancar en esta sesión. El controlador y el script nativos usan la biblioteca estándar de Python.

Antes de instalar `ibuddy` 1.0.1, se descargaron el wheel y el paquete fuente, se verificaron sus SHA-256 publicados en PyPI y se compararon los tres módulos de Python de ambos paquetes byte por byte. Se revisaron la búsqueda de interfaces, las llamadas a Win32, la formación del informe, los efectos y el cierre. También se verificó el SHA-256 de `pywinusb` 0.4.2 y se revisaron su script de instalación y las rutas HID pertinentes. [Distribución de `ibuddy`](https://pypi.org/project/ibuddy/1.0.1/), [distribución de `pywinusb`](https://pypi.org/project/pywinusb/0.4.2/).

Ambos paquetes quedaron instalados y `pip check` pasó. En el entorno restringido, `pywinusb` falló con `0xC0000008` (`STATUS_INVALID_HANDLE`) al consultar atributos durante la enumeración. Fuera del sandbox, `pywinusb` enumeró las dos colecciones reales `0002` e `IBuddyDevice(auto_reset=False)` devolvió `IBuddyNotFoundError`.

- El constructor de `ibuddy` llama al descubrimiento que filtra `1130:0001`. Su ruta alternativa, que el constructor no usa, también filtra `0001`. Por ese filtro, la versión publicada no selecciona el equipo conectado `1130:0002`.
- El método que envía informes ignora el valor de retorno de `HidD_SetOutputReport`. Una llamada de alto nivel sin excepción resulta insuficiente para comprobar la entrega.
- El método de color enciende también un bit activo en bajo de las alas. Las pruebas de color de este proyecto construyen cada estado desde apagado y solo habilitan los bits RGB.

### Controlador nativo

`ibuddy_hid.py` enumera las rutas HID mediante Configuration Manager y abre el dispositivo mediante `CreateFileW`. Solo permite emitir un comando por una colección `MI_01` con VID/PID compatibles, un informe de salida de nueve bytes y capacidad declarada para el identificador `0`. Para `0001` también exige que la cadena de producto identifique al i-Buddy, dado que ese identificador aparece asociado a otro producto en el repositorio de IDs USB. [USB ID Repository, VID 1130](https://usb-ids.gowdy.us/read/UD/1130).

La trama validada para `0002` usa un byte `00` para el ID de informe de Windows y un cuerpo `55 53 42 43 00 40 02 XX`. `XX` parte de `FF` para apagado completo y se limpian únicamente los bits de las salidas seleccionadas. El código histórico tiene la misma cabecera de acción y refiere a la interfaz 1. Esa implementación usa dos transferencias `SET_REPORT` con libusb. La alternativa usa el informe único de `ibuddy` mediante `HidD_SetOutputReport` y verifica el resultado de Win32. Funcionó en `MI_01` del i-Buddy conectado, con `HidUsb` y los permisos del usuario de Windows fuera del sandbox de Codex. [Código histórico de libibuddy](https://github.com/rosorio/libibuddy/blob/master/src/ibuddy.c), [biblioteca histórica para Windows](https://ibuddylib.sourceforge.net/), [Microsoft, HidD_SetOutputReport](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/hidsdi/nf-hidsdi-hidd_setoutputreport).

### Uso

Los ejemplos parten del directorio del proyecto. Ejecutalos desde una sesión de Windows con acceso HID. El primer comando solo consulta las colecciones. El segundo solo envía el estado apagado. El último ejecuta una vuelta con cuenta regresiva para observar la figura.

```powershell
.\.venv\Scripts\python.exe -B .\test_ibuddy.py diagnostico
.\.venv\Scripts\python.exe -B .\test_ibuddy.py apagar
.\.venv\Scripts\python.exe -B .\test_ibuddy.py todo --espera 5
```

| Prueba | Argumento |
| --- | --- |
| Cabeza, un color | `rojo`, `verde`, `azul`, `amarillo`, `cian`, `magenta`, `blanco` |
| Ocho estados RGB, incluido apagado | `rgb` |
| Corazón | `corazon-encender`, `corazon-apagar`, `corazon` |
| Alas, subir y bajar | `alas` |
| Torso | `torso-izquierda`, `torso-derecha`, `torso` |
| Animaciones | `arcoiris`, `celebracion`, `animacion` |
| Apagado completo | `apagar` |

El arnés usa pulsos de 150 ms para alas y de hasta 200 ms para torso, con al menos 400 ms de reposo entre movimientos consecutivos. Cada paso parte de un estado independiente. El script envía apagado entre pasos activos e intenta apagar al salir, incluso al interrumpirlo con Ctrl+C. Los tiempos son los programados por el proceso y dependen de cuánto tarden las llamadas HID. Los nombres de las posiciones siguen la asignación de `ibuddy` y se deben observar en la unidad conectada.

En la batería realizada, Windows aceptó 53 informes y el usuario confirmó todos los efectos consultados, incluidos los cambios de color, el corazón, las alas, el torso en ambos sentidos y el apagado final.
