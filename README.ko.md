# Power Monitor

**언어를 선택하고 이동하세요:**

[简体中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | **한국어** | [Español](README.es.md)

**HP OMEN** 노트북을 위해 개발된 Windows 실시간 전력 / 배터리 모니터입니다.

[사전 빌드 버전 다운로드(Releases)](https://github.com/sunkaiwei-powershell/PowerMonitor/releases)

## 배경

이 프로젝트는 처음에 **HP OMEN 16-am0xxx(i9-14900HX + RTX 5060)** 에서 어댑터 입력, 배터리 충방전, CPU/GPU/메모리/저장장치/플랫폼 전력을 확인하기 위해 개발되었습니다. 이후 범용화되었으며 다른 브랜드에서도 실행될 수 있지만, 센서 가용성은 기종과 드라이버에 따라 달라집니다.

OMEN은 HP의 상표이며, 이 프로젝트는 HP와 제휴하지 않습니다.

## 기능

- 어댑터 → 메인보드: 입력 전력/전류 추정, 시스템 전체 소비 전력, 정격 대비 비율
- 배터리: 전압, 전류, 전력, 잔량, 건강도, 사이클 수, 남은 시간/완충 시간
- CPU: 패키지 전력, 온도, 주파수, 전압, 부하, 등가 전류
- GPU: NVIDIA 전력/온도/부하/VRAM/주파수. AMD/Intel은 LHM이 제공하는 센서 사용
- 메모리/저장장치: 사용률, 주파수, 온도, 읽기/쓰기 속도, 여유 공간
- 플랫폼 기타: 메모리/저장장치/PCH/화면/팬 등의 잔여 전력
- 실시간 전력/전류 그래프(60/120/300초)
- 배터리 CSV 진단 로그
- Dell DDV WMI 배터리 전류(지원 기종)
- 데모 모드: `python main.py --demo`

## 중요한 설명

1. **어댑터 입력 전력/전류는 하드웨어 센서 실측값이 아닙니다.** CPU + GPU + 플랫폼 기타 + 배터리 충전 전력에서 추정한 뒤 어댑터 전압으로 환산합니다. UI에는 "추정"으로 표시됩니다.
2. **배터리 전류**는 EC/ACPI의 ChargeRate/DischargeRate 또는 Dell DDV WMI를 우선 사용합니다. 사용할 수 없으면 배터리 잔량 변화율로 추정하며 안정화에 약 45–60초가 걸립니다. 일부 기종(일부 HP 등)은 EC가 전류를 보고하지 않아 완충/미충방전 시 0으로 표시될 수 있습니다.
3. **전량계는 드리프트될 수 있습니다.** 100% → 92% 같은 점프가 실제로 8%의 에너지가 사라졌다는 뜻은 아닙니다. 전압, 전류, 전력, OS 배터리 보고서를 함께 보고 판단하세요.
4. **CPU 온도/주파수/전압 등 전체 센서는 일반적으로 관리자 권한이 필요합니다.** 제한 모드에서는 일부 데이터만 읽을 수 있습니다.
5. 메모리/저장장치/PCH에는 공개된 순간 전력 인터페이스가 없습니다. 사용률/온도를 표시하고 전력은 "플랫폼 기타"에 합산합니다.
6. 소비자용 NVIDIA 드라이버는 GPU 전압/전류를 공개하지 않습니다. GPU 전력은 NVML에서 가져옵니다.
7. 어댑터 정격 전력/전압은 설정에서 변경할 수 있습니다. 기본값은 230W / 19.5V이며 추정에만 사용됩니다.

## 요구 사항

- Windows 10/11
- Python 3.10+
- .NET Framework 4.8(LibreHardwareMonitorLib 필요)
- 전체 CPU 센서를 읽으려면 관리자 권한 권장

## 설치 및 실행

```powershell
pip install -r requirements.txt
python main.py
```

데모 모드:

```powershell
python main.py --demo
```

## 다운로드 / Releases

사전 빌드 EXE는 [Releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases) 페이지에 있습니다.  
아직 빌드가 없으면 소스에서 실행하거나 직접 빌드하세요.

## 빌드

```powershell
pip install -r requirements-dev.txt
python build.py --no-uac
# 또는 python build.py(관리자 권한을 요구하는 exe 생성)
```

출력: `dist/PowerMonitor.exe`

## 멀티 플랫폼 빌드

- Windows: `python build.py --no-uac` (또는 `python build.py`로 관리자 권한 요청)
- Linux: `bash build_deb.sh` (WSL / Debian / Ubuntu)
- macOS: `bash build_macos.sh`

Linux/macOS는 psutil / RAPL / sysfs / NVML 제한 백엔드를 사용하고, Windows는 전체 센서 백엔드를 제공합니다. 자세한 내용은 [PACKAGING.md](PACKAGING.md)를 참고하세요.

## 진단 로그

앱에서 "진단" → "기록 시작"을 누르면 다음 위치에 로그가 저장됩니다:

`%USERPROFILE%\Documents\PowerMonitorLogs`

헤드리스 기록기:

```powershell
python live_monitor.py --duration 1800
```

CSV에는 AC 상태, 배터리 전압/전류/전력, CPU/GPU 전력, 시스템 전체/어댑터 추정 전력 등이 포함되어 "어댑터를 꽂아도 배터리가 줄어드는" 문제를 조사하는 데 유용합니다.

## 디렉터리 구조

```text
main.py                 진입점
build.py                PyInstaller 빌드
live_monitor.py         헤드리스 진단 로거
power_monitor/
  sensors.py            하드웨어/배터리/전력 수집
  ui.py                 메인 창
  widgets.py            사용자 정의 위젯
  theme.py              테마
  diagnostics.py        CSV 로그
  worker.py             Qt 수집 스레드
assets/                 아이콘
lib/                    LibreHardwareMonitorLib / HidSharp
tools/make_icon.py      아이콘 생성(개발 보조)
```

## 서드파티 구성 요소

- LibreHardwareMonitorLib 0.9.3 — MPL-2.0
- HidSharp 2.1.0 — Apache-2.0
- PySide6 — LGPL-3.0
- pyqtgraph — MIT
- psutil — BSD-3-Clause
- pywin32 — PSF
- nvidia-ml-py — BSD-3-Clause
- pythonnet — MIT

자세한 내용은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)를 참고하세요.

## 개인정보

이 앱은 네트워크에 연결하거나 데이터를 업로드하지 않습니다. 모든 로그와 스크린샷은 로컬에만 저장됩니다.

## 문의

문제나 질문은 **2409172545@qq.com**(QQ 메일)로 보내주세요.
