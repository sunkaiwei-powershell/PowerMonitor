# Power Monitor

**Selecciona un idioma y salta:**

[简体中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | **Español**

Monitor de energía / batería en tiempo real para Windows, desarrollado para portátiles **HP OMEN**.

[Descargar versiones precompiladas (Releases)](https://github.com/sunkaiwei-powershell/PowerMonitor/releases)

## Contexto

Este proyecto se desarrolló originalmente para un **HP OMEN 16-am0xxx (i9-14900HX + RTX 5060)**, con el objetivo de observar la entrada del adaptador, la carga/descarga de la batería y el consumo de CPU/GPU/memoria/almacenamiento/plataforma. Después se generalizó; otras marcas pueden funcionar, pero la disponibilidad de sensores depende del modelo y de los controladores.

OMEN es una marca registrada de HP. Este proyecto no está afiliado a HP.

## Funciones

- Adaptador → placa base: potencia/corriente de entrada estimadas, consumo total del sistema y porcentaje respecto a la potencia nominal
- Batería: voltaje, corriente, potencia, nivel de carga, salud, ciclos, tiempo restante/tiempo de carga completa
- CPU: potencia del paquete, temperatura, frecuencia, voltaje, carga, corriente equivalente
- GPU: potencia/temperatura/carga/VRAM/frecuencia de NVIDIA; sensores AMD/Intel mediante LHM cuando estén disponibles
- Memoria/almacenamiento: uso, frecuencia, temperatura, velocidad de lectura/escritura, espacio libre
- Plataforma y otros: potencia residual de memoria/almacenamiento/PCH/pantalla/ventiladores, etc.
- Gráficas de potencia/corriente en tiempo real con ventanas de 60/120/300 segundos
- Registro de diagnóstico CSV de la batería
- Soporte de corriente de batería por Dell DDV WMI (en modelos compatibles)
- Modo demostración: `python main.py --demo`

## Notas importantes

1. **La potencia/corriente de entrada del adaptador no es una lectura de un sensor de hardware.** Se estima a partir de CPU + GPU + plataforma y otros + potencia de carga de la batería, y se convierte usando el voltaje del adaptador. La interfaz lo marca como estimación.
2. **La corriente de la batería** usa preferentemente ChargeRate/DischargeRate de EC/ACPI o Dell DDV WMI. Si no está disponible, se estima a partir de la variación de la capacidad restante y tarda unos 45–60 segundos en estabilizarse. Algunos modelos (por ejemplo, algunos HP) no informan la corriente por EC; la estimación puede mostrar 0 cuando está llena o no se está cargando/descargando.
3. **El indicador de carga puede desviarse.** Un salto como 100% → 92% no significa necesariamente que se hayan perdido 8% de energía. Conviene interpretarlo junto con el voltaje, la corriente, la potencia y el informe de batería del sistema.
4. **Los sensores completos de CPU (temperatura/frecuencia/voltaje) suelen requerir permisos de administrador.** El modo limitado solo expone parte de los datos.
5. La memoria, el almacenamiento y el PCH no tienen una interfaz pública de potencia instantánea. La app muestra uso/temperatura y agrupa su potencia en "plataforma y otros".
6. Los controladores NVIDIA de consumo no exponen voltaje/corriente de GPU; la potencia de GPU proviene de NVML.
7. La potencia/voltaje nominal del adaptador se puede cambiar en Ajustes. Los valores por defecto son 230 W / 19.5 V y solo se usan para la estimación.

## Requisitos

- Windows 10/11
- Python 3.10+
- .NET Framework 4.8 (necesario para LibreHardwareMonitorLib)
- Se recomiendan permisos de administrador para los sensores completos de CPU

## Instalación y ejecución

```powershell
pip install -r requirements.txt
python main.py
```

Modo demostración:

```powershell
python main.py --demo
```

## Descarga / Releases

Los EXE precompilados están en la página de [Releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases).  
Si todavía no hay una compilación disponible, ejecuta desde el código fuente o compílalo tú mismo.

## Compilación

```powershell
pip install -r requirements-dev.txt
python build.py --no-uac
# o: python build.py (genera un exe que requiere permisos de administrador)
```

La salida es `dist/PowerMonitor.exe`.

## Compilación multiplataforma

- Windows: `python build.py --no-uac` (o `python build.py` para solicitar permisos de administrador)
- Linux: `bash build_deb.sh` (WSL / Debian / Ubuntu)
- macOS: `bash build_macos.sh`

Linux/macOS usan el backend limitado de psutil / RAPL / sysfs / NVML; Windows ofrece el backend completo de sensores. Consulta [PACKAGING.md](PACKAGING.md) para más detalles.

## Registro de diagnóstico

En la app, pulsa "Diagnóstico" → "Iniciar registro". Los registros se guardan en:

`%USERPROFILE%\Documents\PowerMonitorLogs`

Registrador sin interfaz:

```powershell
python live_monitor.py --duration 1800
```

El CSV incluye estado de AC, voltaje/corriente/potencia de la batería, potencia de CPU/GPU, potencia total/del adaptador estimada, etc. Es útil para investigar casos como "la batería sigue bajando con el adaptador conectado".

## Estructura del proyecto

```text
main.py                 Punto de entrada
build.py                Compilación con PyInstaller
live_monitor.py         Registrador de diagnóstico sin interfaz
power_monitor/
  sensors.py            Captura de hardware/batería/potencia
  ui.py                 Ventana principal
  widgets.py            Widgets personalizados
  theme.py              Tema
  diagnostics.py        Registro CSV
  worker.py             Hilo de captura Qt
assets/                 Iconos
lib/                    LibreHardwareMonitorLib / HidSharp
tools/make_icon.py      Generador de iconos (ayuda de desarrollo)
```

## Componentes de terceros

- LibreHardwareMonitorLib 0.9.3 — MPL-2.0
- HidSharp 2.1.0 — Apache-2.0
- PySide6 — LGPL-3.0
- pyqtgraph — MIT
- psutil — BSD-3-Clause
- pywin32 — PSF
- nvidia-ml-py — BSD-3-Clause
- pythonnet — MIT

Consulta [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) para más detalles.

## Privacidad

La app no se conecta a la red ni sube datos. Todos los registros y capturas permanecen en el equipo local.

## Contacto

Para problemas o preguntas, escribe a **2409172545@qq.com** (QQ Mail).
