# 데이터 이전 스크립트 (tools/import)

기존 교적 자료(`.numbers`, `.xls`)를 SQLite DB로 옮길 때 사용한 일회성 스크립트입니다.
프로그램 본체(`core/`, `ui/`, `forms/`)와는 별개이며, PyInstaller 빌드에 포함되지 않습니다.

2026-07-24에 실제로 실행한 스크립트를 그대로 보관한 것입니다. 원래 실행 환경의 고정 경로만 명령줄 인자로 바꿨습니다.
이전 방법과 규칙은 `docs/MIGRATION_GUIDE.md`, 실행 기록은 `docs/MIGRATIONS.md`를 참고하세요.

## 실행 순서

| 순서 | 스크립트 | 원본 파일 | 내용 |
|---|---|---|---|
| 1 | `01_members.py` | `registration.numbers`, `registration_new.numbers` | 현재 교적 명단 → `member`, `household`, `family`, `member_status` |
| 2 | `02_history.py` | `baptism`, `confirmation`, `wedding`, `death`, `inactive`, `movein`, `moveout` (`.numbers`), `pre_parishioner.xls` | 성사·상태·전입출 기록. 매칭되지 않는 기록은 태그가 붙은 임시 교인(BAP/CONF/MVI/MVO/DEA/INA)으로 보존 |
| 3 | `03_baptism_from_confirmation.py` | `confirmation.numbers` | 견진 자료에 들어 있는 세례 정보를 `baptism`에 보충. 2단계 후 사라진 `confirmation` 행을 백업에서 복구하는 부분 포함 |

```sh
pip install -r tools/import/requirements.txt

python tools/import/01_members.py  <원본폴더> <빈_스키마.db> <결과.db>
python tools/import/02_history.py  <원본폴더> <결과.db>
cp <결과.db> <2단계_백업.db>
python tools/import/03_baptism_from_confirmation.py <원본폴더> <결과.db> <2단계_백업.db>
```

빈 스키마 DB는 새 폴더에서 프로그램을 한 번 실행하면 만들어집니다. (`DB(path)`가 최신 스키마로 생성)

## ⚠️ 현재 스키마와 다른 점

스크립트 작성 이후 프로그램 스키마가 바뀌어서, 지금 그대로 다시 실행하면 `02_history.py`가 실패합니다.

- `death.viaticum` 컬럼이 삭제됨 → DEATH 부분의 INSERT에서 `viaticum` 제거 필요
- `inactive`, `pre_parishioner` 테이블이 없음 → 해당 부분을 건너뛰거나 현재 구조(`member_status` 등)에 맞게 수정 필요

다시 이전할 일이 생기면 `docs/DB_SCHEMA_GUIDE.md`와 현재 `core/database.py` 스키마에 맞춰 먼저 고치세요.

## 주의

- 원본 자료와 생성된 DB에는 개인정보가 들어 있으므로 **절대 커밋하지 마세요.** (`.gitignore`에서 `*.db`, `*.numbers`, `*.xls`, `tools/import/source/` 제외)
- 항상 DB 사본에서 실행하고, 결과를 확인한 뒤에 교체하세요.
