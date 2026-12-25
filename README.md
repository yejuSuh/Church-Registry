# 교적 관리 시스템 (Church Registry)
보스톤 한인성당의 교적을 관리하는 데스크톱 애플리케이션입니다.
교인 등록, 성사 기록, 세대(가구) 관리, 전입·전출 이력, 명단 출력 및 인쇄를 지원합니다.

PyQt6 + SQLite 기반이며, 데이터베이스는 파일 하나(`church_registry.db`)로 관리됩니다.

---

## 📥 다운로드

**최신 버전: [v1.4.0](https://github.com/yejuSuh/Church-Registry/releases/latest)**

| 운영체제 | 다운로드 |
|---|---|
| Windows 10 / 11 | [church_app_windows.zip](https://github.com/yejuSuh/Church-Registry/releases/latest/download/church_app_windows.zip) |
| macOS (Apple Silicon, M1 이상) | [church_app_mac.zip](https://github.com/yejuSuh/Church-Registry/releases/latest/download/church_app_mac.zip) |

설치 방법과 기존 자료를 옮기는 방법은 [릴리스 페이지](https://github.com/yejuSuh/Church-Registry/releases/latest)를 참고하세요.
**업데이트하기 전에 `church_registry.db`를 꼭 백업하세요.**

### 🆕 v1.4.0 업데이트

- 성사 기록 저장 시 프로그램이 갑자기 닫히던 문제 수정
- 일부 성사 기록을 저장하면 교인의 다른 정보가 지워지던 문제 수정
- 세례·견진·혼인·전입·사망 입력 화면 개선 (가족 교적 연결, 신랑·신부 동시 입력, 나이 자동 계산 등)
- 날짜 입력 시 `/` 자동 입력, 본당 이름 기본 입력

---

## 📁 프로젝트 구조

```
church/
├── church_app.py          # 실행 진입점 — DB 초기화, 로그인 → 메인 창 루프
├── core/                  # UI와 무관한 로직
│   ├── constants.py       # 테마 색상, 스타일시트, 구역·관계 목록, DB 경로
│   ├── database.py        # DB 클래스 — 스키마 생성·마이그레이션 및 모든 쿼리
│   └── session.py         # 현재 로그인한 사용자 정보
├── ui/                    # 화면 및 공용 위젯
│   ├── main_window.py     # 사이드바 내비게이션 + 화면 전환(QStackedWidget)
│   ├── login_dialog.py    # 로그인 / 회원가입 창
│   ├── list_view.py       # 교적 목록 (검색·구역 필터)
│   ├── detail_panel.py    # 선택한 교인의 상세 정보
│   ├── sacraments_tab.py  # 상세 패널 내 성사 기록 탭
│   ├── move_records_tab.py# 상세 패널 내 전입·전출 탭
│   ├── sacrament_entry_view.py, movedout_view.py, stats_view.py,
│   │   user_mgmt_view.py, certificate_view.py   # 메인 창의 각 화면
│   ├── ui_helpers.py      # 공용 위젯 헬퍼
│   └── views.py           # LoginDialog, MainWindow 재노출
├── forms/                 # 생성·수정용 대화상자
│   ├── parishioner_form.py# 교인 등록/수정
│   ├── household_dialog.py# 세대 관리
│   ├── intake_forms.py    # 성사 신청서 (성인 견진, 예비신자(RCIA), 유아 세례, 청소년 견진)
│   ├── sacrament_forms.py # 성사 기록 빠른 입력
│   ├── person_picker.py   # 교인 검색·선택 위젯
│   └── export_dialog.py   # 명단 PDF 저장 / 인쇄
├── assets/                # 아이콘 등 정적 파일
└── .github/workflows/     # Windows·macOS 실행 파일 빌드 (PyInstaller)
```

### 실행 흐름

1. `church_app.py`가 저장된 글꼴 크기와 스타일시트를 적용하고 `DB(DB_PATH)`로 데이터베이스를 엽니다.
2. DB 파일이 없으면 최신 스키마로 새로 만들고, 기존 파일이면 필요한 마이그레이션을 자동으로 적용합니다.
3. 로그인 창 → 메인 창 순서로 실행되며, 로그아웃하면 프로그램이 종료되지 않고 로그인 창으로 돌아갑니다.
4. 하나의 `DB` 객체를 공유해 데이터를 읽고 씁니다.

### 주요 테이블

| 테이블 | 내용 |
|---|---|
| `member`, `member_status` | 교인 기본 정보 및 상태 |
| `household`, `district` | 세대, 구역 |
| `baptism`, `confirmation`, `communion`, `wedding`, `death` | 성사 및 사망 기록 |
| `sacrament_counter` | 성사 대장 번호 발급 |
| `movein`, `moveout` | 전입·전출 기록 |
| `app_users` | 프로그램 사용자 계정 (관리자 / 직원) |

---

## ✨ 주요 기능

- 교적 목록: 이름·세례명·세대주로 검색, 구역별 필터
- 상세 패널: 수정, 삭제(보관), 복원, 영구 삭제
- 성사 기록 탭: 세례, 견진, 혼인 등 조회 및 추가
- 성사 신청서 입력 및 성사 기록 빠른 입력 화면
- 전입·전출 이력 관리, 전출 교인 목록
- 현황 통계: 전체 교인 수, 구역별 교인 현황
- 명단 PDF 저장 및 프린터 인쇄
- 사용자 관리: 계정 생성, 권한(관리자/직원) 변경, 비밀번호는 bcrypt로 암호화 저장
- 글꼴 크기 조절, 창 크기·위치 기억
- 증명서 출력 화면 (준비 중 — 추후 구현 예정)

### ⌨️ 단축키

| 단축키 | 기능 |
|---|---|
| `Ctrl+N` | 새 교적 등록 |
| `Ctrl+F` | 검색창으로 이동 |
| `Ctrl+P` | 명단 출력 |
| `Esc` | 검색어 지우기 |

---

## 📦 요구 사항

- Python 3.10 이상 (빌드는 3.11 사용)
- PyQt6
- reportlab (PDF 출력)
- bcrypt (비밀번호 암호화)

---

## 🚀 설치 및 실행

```sh
pip install -r requirements.txt
python3 church_app.py
```

처음 실행하면 프로젝트 폴더에 `church_registry.db`가 자동으로 생성됩니다.
실행 파일(PyInstaller 빌드)로 실행하는 경우에는 실행 파일과 같은 폴더에 생성됩니다.

### 🔑 초기 관리자 계정

사용자 계정이 하나도 없으면 기본 관리자 계정이 자동으로 만들어집니다.

- 아이디: `admin`
- 비밀번호: `admin1234`

**처음 로그인한 뒤 반드시 비밀번호를 변경하세요.**

---

## 🛠 실행 파일 빌드

GitHub Actions 워크플로(`.github/workflows/build.yml`, `build-mac.yml`)가 PyInstaller로 Windows용과 macOS용 실행 파일을 빌드합니다.

---

## 💾 데이터베이스 백업

모든 데이터는 `church_registry.db` 파일 하나에 저장됩니다.

**수동 백업 (터미널):**

```sh
cp church_registry.db "church_registry_$(date +%Y%m%d).db"
```

예: `church_registry_20261022.db`

**권장 사항:**

- 많은 자료를 입력한 뒤에는 꼭 백업하세요.
- 백업 파일은 외장 드라이브, iCloud, Google Drive 등 다른 장소에 보관하세요.
- 복원할 때는 프로그램을 종료한 뒤, 백업 파일을 프로그램 폴더에 복사하고 이름을 `church_registry.db`로 바꾸세요.
- DB 파일은 개인정보가 담겨 있으므로 Git 저장소에 올리지 않습니다 (`.gitignore`에 포함됨).
