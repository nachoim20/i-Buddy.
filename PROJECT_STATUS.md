# Estado del proyecto

**3 de diciembre de 2026, Buenos Aires. Etapa 1 completada.** El i-Buddy `1130:0002` quedó validado con el controlador HID nativo y el usuario confirmó visualmente los efectos de la batería.

## Comprobaciones realizadas

| Comprobación | Resultado |
| --- | --- |
| Windows y arquitectura | Windows 11 Pro 26H2 x64, compilación `26300.10075`. |
| Inventario conectado | 20 nodos del bus USB y 19 de clase HID según PnPUtil. |
| Identidad del equipo | i-Buddy `1130:0002`, revisión `0100`, dispositivo compuesto iniciado, sin problema PnP. `0001` ausente del inventario conectado. |
| Interfaces HID | `MI_00` y `MI_01` habilitadas, con `HidUsb`. Los usos publicados son `0001:0000` y `0001:0003`, respectivamente. |
| Descriptores y endpoints | Descriptores binarios de dispositivo, configuración, HID e informes leídos. `EP0` admite 8 bytes. `MI_00` tiene interrupción IN `0x81` y `MI_01` tiene interrupción IN `0x82`, ambas con máximo de 8 bytes e intervalo de 10 ms. |
| Python | Python 3.12.16 AMD64 comprobado. Entorno `work\.venv` creado. |
| Revisión e instalación de `ibuddy` | Código del wheel y del sdist 1.0.1 revisado antes de la instalación. Ambos artefactos y el sdist de `pywinusb` 0.4.2 se verificaron contra los SHA-256 de PyPI. Paquetes instalados y `pip check` correcto. |
| `IBuddyDevice(auto_reset=False)` | Fuera del sandbox, `pywinusb` enumeró ambas colecciones `1130:0002`. El paquete publicado devolvió `IBuddyNotFoundError`, tal como anticipaba el filtro `0001` del código fuente. |
| Alternativa nativa | Se leyeron las capacidades de ambas colecciones. `MI_01` aceptó informes de salida de 9 bytes con ID `0` usando `HidD_SetOutputReport`. |
| Comando de apagado | `test_ibuddy.py apagar` terminó correctamente con **3 informes aceptados**. |
| Batería de hardware | `test_ibuddy.py todo --espera 15` terminó correctamente con **53 informes aceptados**. El usuario confirmó todos los efectos consultados, incluidos los cambios de color de la cabeza, corazón, alas, torso en ambos sentidos y apagado final. |
| Prueba del arnés por simulación | Se verificaron los 20 comandos de actuación y sus pausas, el intento de apagado ante un error simulado y Ctrl+C, y la propagación de un fallo de Win32. |

## Problemas encontrados y recuperación

- Las consultas CIM fallaron en la sesión. PnPUtil, el Registro y las APIs de enumeración de Configuration Manager permitieron recopilar el inventario y las propiedades disponibles.
- La instalación aislada de `pywinusb` se quedó en la compilación. Se canceló ese intento y se completó el armado local del wheel con `setuptools` 80.9.0 y `wheel` 0.45.1, usando una carpeta temporal del proyecto.
- El sandbox de Codex devolvió `WinError 5` al abrir las interfaces y el concentrador. La solicitud inicial de acceso por ruta no era compatible con una ruta HID. La repetición autorizada fuera del sandbox, con los permisos del usuario y sin pedir privilegios de administrador, permitió abrir ambas colecciones, leer descriptores y completar la prueba física.

## Demostración en el navegador

- Se probó **Espectro** en simulación. La secuencia completó sus siete colores y volvió a apagado.
- Se ejecutó **Celebración en modo USB** desde la página. Windows aceptó 12 informes HID. También se probó interrumpir una secuencia USB y se ejecutó el apagado independiente, que Windows aceptó con 3 informes. La validación visual previa del muñeco consta en la etapa 1.
- Se comprobó que el servidor local rechaza órdenes procedentes de otros orígenes y una segunda reproducción mientras hay una activa. Pasaron las pruebas de cancelación, apagado y regresión de las 20 pruebas de consola después de compartir el ejecutor con la demo.
- El paquete de código contiene el servidor, la interfaz web, el controlador HID, el diagnóstico y la documentación. La instalación en Windows y los pasos para GitHub están en el README.
- `Iniciar i-Buddy.cmd` abre el HTML de pruebas y el lector de Teams en el mismo proceso. El acceso directo del escritorio se ejecutó en Windows y se verificó que la página tuviera las tres secuencias y que el lector quedara en estado `escuchando`. Los avisos y las pruebas manuales usan el mismo controlador, que admite una animación a la vez.
- El acceso directo actualizado inicia `pythonw.exe` sin CMD. Al abrirlo, Chrome cargó el HTML y el lector de Teams quedó escuchando. El botón **Cerrar i-Buddy** se comprobó en una instancia de prueba durante una animación activa. Solicitó apagado y cerró el servidor.
- Se añadieron **Baile RGB**, **Aleteo neón** y **Ola de luces**. Las tres secuencias se ejecutaron vía USB y Windows aceptó 16, 12 y 16 informes, respectivamente. Cada secuencia terminó enviando el estado apagado. Baile RGB usa seis pulsos breves de motor y Aleteo neón usa cuatro.

## Etapa 2 · Integración local con Teams

Windows enumeró el paquete `MSTeams` x64 versión `26304.1207.5384.858` con la identidad `MSTeams_8wekyb3d8bbwe!MSTeams`. Se abrió el cliente de escritorio y se verificó que estuviera en ejecución. `UserNotificationListener.GetAccessStatus` devolvió `Allowed` y `GetNotificationsAsync` respondió correctamente, primero con Windows PowerShell y luego desde `teams_listener.py`. El diagnóstico del lector encontró cero avisos de Teams vigentes.

- Se implementó un lector local con PyWinRT y un ejecutor que reutiliza el controlador HID y las pausas de la etapa 1. El lector filtra por identidad de aplicación, ignora el historial, deduplica los avisos nuevos y agrupa los que llegan juntos.
- Se verificaron con datos simulados el filtro, la clasificación orientativa de títulos en español e inglés, la deduplicación, las pausas de motores y el apagado. Un evento de llamada generado desde la consola mediante `--prueba llamada` envió **8 informes HID aceptados** por Windows.
- El lector completó dos minutos de escucha con Teams en ejecución y registró cero avisos entrantes. La comprobación con un aviso real queda pendiente. Los títulos se inspeccionan solo en memoria y la consola muestra categorías y resultados de hardware. La ruta local usa WinRT y el controlador HID.

| Vía | Disponibilidad y autorización |
| --- | --- |
| Windows UserNotificationListener | Implementado para los avisos de Teams que Windows muestra al lector. La sesión probada ya devolvía permiso `Allowed`. Mención, llamada y reacción tienen patrones por título y recurren al aviso general cuando el título no coincide. Falta validarlos con avisos reales de cada clase. [Documentación de Windows](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener). |
| Teams Third-party App API | Microsoft documenta el emparejamiento para controles de reuniones y llamadas. La política de TI tiene que permitirlo y el usuario debe autorizar el emparejamiento. Falta comprobar qué cambios de sesión devuelve el cliente real. [Microsoft Support](https://support.microsoft.com/en-us/teams/calls-devices/connect-to-third-party-devices-in-microsoft-teams), [paquete de terceros en NuGet](https://www.nuget.org/packages/Teams.ThirdPartyAppApi). |
| Microsoft Graph | La presencia propia admite `Presence.Read` delegado para una cuenta laboral o educativa. Las suscripciones a mensajes usan permisos que dependen del recurso y un destino de notificaciones. Esta vía queda sujeta a la autorización de la organización y a los requisitos de privacidad del proyecto. [Presencia](https://learn.microsoft.com/en-us/graph/api/presence-get), [suscripciones de mensajes de Teams](https://learn.microsoft.com/en-us/graph/teams-changenotifications-chatmessage). |

La detección de presencia, favoritos, reacciones y ciclo de reuniones todavía requiere validación con Teams. La etapa 3 depende de esta evaluación.
