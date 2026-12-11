#!/usr/bin/env python3
"""Phase 2: migrate sacrament / status / move / pre-parishioner files into parish.db.

Per user decisions:
  - Unmatched history records are preserved by creating tagged placeholder member
    rows (BAP/CONF/MVI/MVO/DEA/INA), following the DB_SCHEMA_GUIDE pattern.
  - Weddings: import all; link groom/bride only where confidently matched.
Matching: by original 교적번호 (stored in member.notes) first, then by a UNIQUE
(name_ko, baptismal_name). Ambiguous name collisions -> treated as unmatched.
Placeholders are de-duplicated by (name_ko, baptismal_name) so one historical
person shared across files becomes a single member. RRN (주민등록번호) backfills
birth_date/sex; move-in/inactive phones backfill member.phone when empty.
Dates normalized to MM/DD/YYYY.
"""
import sqlite3, os, re, csv, sys
from numbers_parser import Document

# usage: python 02_history.py <source_dir> <db>   (db = output of 01_members.py; modified in place)
if len(sys.argv) != 3:
    sys.exit("usage: python 02_history.py <source_dir> <db>")
SRC, DB = sys.argv[1:3]

# ---------------- source loaders ----------------
def load(fname, hdr=2):
    t = Document(os.path.join(SRC, fname)).sheets[0].tables[0]
    rows = t.rows(values_only=True)
    head = rows[hdr]
    return [dict(zip(head, r)) for r in rows[hdr+1:] if any(x is not None for x in r)]

def load_tsv_euckr(fname, hdr=2):
    with open(os.path.join(SRC, fname), "rb") as f:
        text = f.read().decode("euc-kr", errors="replace")
    rows = [line.split("\t") for line in text.splitlines()]
    head = rows[hdr]
    out = []
    for r in rows[hdr+1:]:
        if not any(cell.strip() for cell in r):
            continue
        d = {head[i].strip(): (r[i].strip() if i < len(r) else "") for i in range(len(head))}
        out.append(d)
    return out

# ---------------- normalizers ----------------
def s(v):
    if v is None: return None
    v = str(v).strip()
    if v in ("", "?", "/", "-"): return None
    return v

def norm_no(v):
    """Record number -> clean string ('1.0' -> '1')."""
    if v is None: return None
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v).strip() or None

def conv_date(v):
    if not v: return None
    v = str(v).strip()
    m = re.match(r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})", v)
    if m:
        y, mo, d = m.groups()
        return f"{int(mo):02d}/{int(d):02d}/{y}"
    m = re.match(r"(\d{4})[/.\-](\d{1,2})$", v)
    if m:
        y, mo = m.groups()
        return f"{int(mo):02d}/01/{y}"
    return None

CUR_YEAR = 2026
def parse_rrn(rrn, event_year=None):
    """Century inferred from 2-digit year (gender digit only sets sex): prefer the
    2000s reading unless it lands after the record's event date / today."""
    if not rrn: return None, None
    rrn = str(rrn).strip().replace(" ", "")
    m = re.match(r"(\d{2})(\d{2})(\d{2})-?([0-9])", rrn)
    if not m: return None, None
    yy, mm, dd, g = m.groups(); g = int(g); yy = int(yy)
    sex = "M" if g % 2 == 1 else "F"
    mo, day = int(mm), int(dd)
    if not (1 <= mo <= 12 and 1 <= day <= 31):
        return None, sex
    cutoff = min(event_year or CUR_YEAR, CUR_YEAR)
    year = (2000 + yy) if (2000 + yy) <= cutoff else (1900 + yy)
    return f"{mo:02d}/{day:02d}/{year}", sex

def year_of(v):
    m = re.match(r"(\d{4})", str(v).strip()) if v else None
    return int(m.group(1)) if m else None

# ---------------- db + match indexes ----------------
c = sqlite3.connect(DB)
c.execute("PRAGMA foreign_keys = ON")

reg2mid = {}
nb2mids = {}   # (name,bapt) -> [member_id,...] (real roster members only)
for mid, name, bapt, notes in c.execute(
        "SELECT member_id,name_ko,baptismal_name,notes FROM member WHERE reg_area GLOB '[0-9]*'"):
    m = re.search(r"교적번호:(\S+)", notes or "")
    if m: reg2mid[m.group(1)] = mid
    nb2mids.setdefault(((name or "").strip(), (bapt or "").strip()), []).append(mid)

placeholder = {}   # (name,bapt) -> member_id  (created historical members)

def match_real(reg, name, bapt):
    if reg and reg in reg2mid:
        return reg2mid[reg]
    key = ((name or "").strip(), (bapt or "").strip())
    ids = nb2mids.get(key)
    if ids and len(ids) == 1:
        return ids[0]
    return None

def backfill(mid, birth=None, sex=None, phone=None):
    row = c.execute("SELECT birth_date,sex,phone FROM member WHERE member_id=?", (mid,)).fetchone()
    if not row: return
    b, sx, ph = row
    sets, vals = [], []
    if birth and not b: sets.append("birth_date=?"); vals.append(birth)
    if sex and not sx:  sets.append("sex=?");        vals.append(sex)
    if phone and not ph: sets.append("phone=?");     vals.append(phone)
    if sets:
        vals.append(mid)
        c.execute(f"UPDATE member SET {', '.join(sets)} WHERE member_id=?", vals)

def get_or_create(reg, name, bapt, tag, birth=None, sex=None, phone=None, status="active", extra_notes=None):
    """Return member_id: match a real member (backfilling), else reuse/create a placeholder."""
    name = (name or "").strip() or "?"
    bapt = (bapt or "").strip()
    mid = match_real(reg, name, bapt)
    if mid:
        backfill(mid, birth, sex, phone)
        return mid, False
    key = (name, bapt)
    if key in placeholder:
        return placeholder[key], True
    notes = f"교적번호:{reg}" if reg else f"[{tag}]"
    if extra_notes: notes += " " + extra_notes
    cur = c.execute(
        "INSERT INTO member (reg_area,name_ko,name_en,baptismal_name,birth_date,sex,"
        "address,postal_code,phone,email,occupation,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (tag, name, None, bapt or None, birth, sex, None, None, phone, None, None, notes))
    mid = cur.lastrowid
    c.execute("INSERT INTO member_status (member_id,status) VALUES (?,?)", (mid, status))
    placeholder[key] = mid
    return mid, True

def set_status(mid, status):
    c.execute("UPDATE member_status SET status=? WHERE member_id=?", (status, mid))
    if c.execute("SELECT changes()").fetchone()[0] == 0:
        c.execute("INSERT OR IGNORE INTO member_status (member_id,status) VALUES (?,?)", (mid, status))

stats = {}

# ---------------- BAPTISM ----------------
n=ph=0
for x in load("baptism.numbers"):
    reg = s(x.get("교적번호"))
    mid,isph = get_or_create(reg, s(x.get("성명")), s(x.get("세례명")), "BAP")
    ph += isph
    bno = norm_no(x.get("세례번호")) or f"BAP-{n+1:05d}"
    # ensure unique baptism_no
    if c.execute("SELECT 1 FROM baptism WHERE baptism_no=?", (bno,)).fetchone():
        bno = f"{bno}/{n+1}"
    c.execute("INSERT INTO baptism (baptism_no,member_id,is_adp,date,diocese,parish,"
              "officiant_name,officiant_name_bapt,status) VALUES (?,?,?,?,?,?,?,?,?)",
              (bno, mid, 0, conv_date(x.get("세례일자")), s(x.get("소속교구")), s(x.get("소속본당")),
               s(x.get("집전자성명")), s(x.get("집전자세례명")), None))
    n+=1
stats["baptism"]=(n,ph)

# ---------------- CONFIRMATION ----------------
n=ph=0
for x in load("confirmation.numbers"):
    reg = s(x.get("교적번호"))
    birth,sex = parse_rrn(x.get("주민등록번호"), year_of(x.get("견진일자")))
    mid,isph = get_or_create(reg, s(x.get("성명")), s(x.get("세례명")), "CONF", birth=birth, sex=sex)
    ph += isph
    cno = norm_no(x.get("견진번호")) or f"CONF-{n+1:05d}"
    if c.execute("SELECT 1 FROM confirmation WHERE confirmation_no=?", (cno,)).fetchone():
        cno = f"{cno}/{n+1}"
    c.execute("INSERT INTO confirmation (confirmation_no,member_id,is_adp,date,diocese,parish,"
              "officiant_name,officiant_name_bapt,status) VALUES (?,?,?,?,?,?,?,?,?)",
              (cno, mid, 0, conv_date(x.get("견진일자")), s(x.get("소속교구")), s(x.get("소속본당")),
               s(x.get("집전자")), s(x.get("집전자 세례명")), None))
    n+=1
stats["confirmation"]=(n,ph)

# ---------------- WEDDING (import all; link where matched, no placeholders) ----------------
n=0
for i,x in enumerate(load("wedding.numbers")):
    wno = norm_no(x.get("혼인번호")) or f"WED-{i+1:05d}"
    if c.execute("SELECT 1 FROM wedding WHERE wedding_no=?", (wno,)).fetchone():
        wno = f"{wno}/{i+1}"
    gname, gbapt = s(x.get("신랑성명")), s(x.get("신랑세례명"))
    bname, bbapt = s(x.get("신부성명")), s(x.get("신부세례명"))
    gid = match_real(None, gname, gbapt)
    bid = match_real(None, bname, bbapt)
    c.execute("INSERT INTO wedding (wedding_no,date,wedding_type,officiant_name,officiant_name_bapt,"
              "groom_id,groom_name,groom_name_bapt,bride_id,bride_name,bride_name_bapt) "
              "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (wno, conv_date(x.get("혼인일자")), s(x.get("혼인종류")),
               s(x.get("주례자성명")), s(x.get("주례자세례명")),
               gid, gname, gbapt, bid, bname, bbapt))
    n+=1
stats["wedding"]=(n,0)

# ---------------- DEATH (member_id NOT NULL UNIQUE) ----------------
n=ph=skip=0
for i,x in enumerate(load("death.numbers")):
    reg = s(x.get("교적번호"))
    spouse = s(x.get("배우자")); addr = s(x.get("주소"))
    extra = " ".join(filter(None, [f"배우자:{spouse}" if spouse else "", f"주소:{addr}" if addr else ""])) or None
    mid,isph = get_or_create(reg, s(x.get("성명")), s(x.get("세례명")), "DEA",
                             status="deceased", extra_notes=extra)
    ph += isph
    if c.execute("SELECT 1 FROM death WHERE member_id=?", (mid,)).fetchone():
        skip+=1; continue           # one death per member (UNIQUE)
    set_status(mid, "deceased")
    did = norm_no(x.get("번호")) or f"DEA-{i+1:04d}"
    if c.execute("SELECT 1 FROM death WHERE death_id=?", (did,)).fetchone():
        did = f"{did}/{i+1}"
    c.execute("INSERT INTO death (death_id,member_id,date_death,cemetery,last_rites_date,viaticum) "
              "VALUES (?,?,?,?,?,?)",
              (did, mid, conv_date(x.get("사망일")), s(x.get("묘지")),
               conv_date(x.get("병자성사일")), conv_date(x.get("노자성체일"))))
    n+=1
stats["death"]=(n,ph)

# ---------------- INACTIVE (member_id NOT NULL UNIQUE; skip if cancelled 취소일자) ----------------
n=ph=skip=0
for i,x in enumerate(load("inactive.numbers")):
    reg = s(x.get("교적번호"))
    phone = s(x.get("전화번호"))
    cancelled = s(x.get("취소일자")) is not None
    mid,isph = get_or_create(reg, s(x.get("성명")), s(x.get("세례명")), "INA",
                             phone=phone, status=("active" if cancelled else "inactive"))
    ph += isph
    if cancelled:
        continue                     # returned from inactive -> record not stored as active-inactive
    if c.execute("SELECT 1 FROM inactive WHERE member_id=?", (mid,)).fetchone():
        skip+=1; continue
    set_status(mid, "inactive")
    iid = norm_no(x.get("냉담번호")) or f"INA-{i+1:04d}"
    if c.execute("SELECT 1 FROM inactive WHERE inactive_id=?", (iid,)).fetchone():
        iid = f"{iid}/{i+1}"
    c.execute("INSERT INTO inactive (inactive_id,member_id,date_processed) VALUES (?,?,?)",
              (iid, mid, conv_date(x.get("처리일자"))))
    n+=1
stats["inactive"]=(n,ph)

# ---------------- MOVEIN (member_id NOT NULL; movein_id unique) ----------------
n=ph=0
for i,x in enumerate(load("movein.numbers")):
    birth,sex = parse_rrn(x.get("주민등록번호"), year_of(x.get("전입일자")))
    phone = s(x.get("전화번호"))
    mid,isph = get_or_create(None, s(x.get("성명")), s(x.get("세례명")), "MVI",
                             birth=birth, sex=sex, phone=phone)
    ph += isph
    base = norm_no(x.get("전입번호")) or f"MVI-{i+1:05d}"
    mvid = base
    k=1
    while c.execute("SELECT 1 FROM movein WHERE movein_id=?", (mvid,)).fetchone():
        k+=1; mvid=f"{base}/{k}"
    c.execute("INSERT INTO movein (movein_id,member_id,date,former_diocese,former_parish) "
              "VALUES (?,?,?,?,?)",
              (mvid, mid, conv_date(x.get("전입일자")), s(x.get("이전 교구")), s(x.get("이전 본당"))))
    n+=1
stats["movein"]=(n,ph)

# ---------------- MOVEOUT (member_id NOT NULL; moveout_id unique) ----------------
n=ph=0
for i,x in enumerate(load("moveout.numbers")):
    reg = s(x.get("교적번호"))
    mid,isph = get_or_create(reg, s(x.get("성명")), s(x.get("세례명")), "MVO")
    ph += isph
    base = norm_no(x.get("전출번호")) or f"MVO-{i+1:05d}"
    moid = base
    k=1
    while c.execute("SELECT 1 FROM moveout WHERE moveout_id=?", (moid,)).fetchone():
        k+=1; moid=f"{base}/{k}"
    c.execute("INSERT INTO moveout (moveout_id,member_id,date,dest_diocese,dest_parish) "
              "VALUES (?,?,?,?,?)",
              (moid, mid, conv_date(x.get("전출일자")), s(x.get("전출교구")), s(x.get("전출본당"))))
    n+=1
stats["moveout"]=(n,ph)

# ---------------- PRE_PARISHIONER (standalone table) ----------------
n=0
for x in load_tsv_euckr("pre_parishioner.xls"):
    birth,sex = parse_rrn(x.get("주민등록번호"), year_of(x.get("입교일자")))
    guide = " ".join(filter(None, [s(x.get("인도자성명")), s(x.get("인도자 세례명"))]))
    notes_parts = []
    if s(x.get("예비신자번호")): notes_parts.append(f"예비번호:{s(x.get('예비신자번호'))}")
    if guide: notes_parts.append(f"인도자:{guide}")
    if s(x.get("회사/학교명")): notes_parts.append(f"회사/학교:{s(x.get('회사/학교명'))}")
    if s(x.get("입교일자")): notes_parts.append(f"입교일자:{s(x.get('입교일자'))}")
    notes = " | ".join(notes_parts) or None
    c.execute("INSERT INTO pre_parishioner (name_ko,name_en,birth_date,place_of_birth,sex,"
              "address,phone,email,occupation,notes,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (s(x.get("성명")) or "?", None, birth, None, sex, s(x.get("주소")),
               s(x.get("집 Tel")), None, s(x.get("직업구분")), notes, conv_date(x.get("입교일자"))))
    n+=1
stats["pre_parishioner"]=(n,0)

c.commit()

print("table            inserted  placeholders_created")
for k,(n,p) in stats.items():
    print(f"{k:16s} {n:8d}  {p}")
print("total placeholder members:", len(placeholder))
print("total members now:", c.execute("SELECT COUNT(*) FROM member").fetchone()[0])
c.close()
