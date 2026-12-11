#!/usr/bin/env python3
"""Migrate the three registration .numbers files into parish.db (current schema).

Decisions (per user):
  - Scope: current roster (registration.numbers) as active members, enriched with
    birth_date / sex / phone / registration date from registration_new.numbers where
    the 교적번호 matches. Historical old/new-only records are NOT imported.
  - reg_area = 3-digit district code (leading "00" stripped) to match district.code.
  - Full original 교적번호 preserved in member.notes.
  - Households reconstructed from the reg number; family + member_status populated.
Dates stored MM/DD/YYYY to match the app's created_at trigger / date convention.
"""
import sqlite3, os, shutil, re, sys
from collections import defaultdict
from numbers_parser import Document

# usage: python 01_members.py <source_dir> <empty_template.db> <out.db>
if len(sys.argv) != 4:
    sys.exit("usage: python 01_members.py <source_dir> <empty_template.db> <out.db>")
SRC, TEMPLATE, OUT = sys.argv[1:4]   # TEMPLATE = empty DB with the current schema

# ---------- load source ----------
def load(fname, hdr=2):
    t = Document(os.path.join(SRC, fname)).sheets[0].tables[0]
    rows = t.rows(values_only=True)
    head = [h for h in rows[hdr]]
    out = []
    for r in rows[hdr+1:]:
        if not any(x is not None for x in r):
            continue
        out.append(dict(zip(head, r)))
    return out

main = load("registration.numbers")
new  = load("registration_new.numbers")

# ---------- helpers ----------
def s(v):
    if v is None: return None
    v = str(v).strip()
    return v or None

def strip_area(left):
    """'00101' -> '101'  (leading zeros stripped)."""
    a = str(left).lstrip("0")
    return a or "0"

def parse_reg(reg):
    """'00101-00103' -> (left='00101', hh='001', seq='03')."""
    reg = str(reg).strip()
    left, right = reg.split("-")
    return left, right[:3], right[3:]

def conv_date(v):
    """'2000/12/09' -> '12/09/2000'. Returns None if unparseable."""
    if not v: return None
    v = str(v).strip()
    m = re.match(r"(\d{4})/(\d{1,2})/(\d{1,2})", v)
    if m:
        y, mo, d = m.groups()
        return f"{int(mo):02d}/{int(d):02d}/{y}"
    return None

def conv_ym(v):
    """'2002/01' -> '01/2002' (dues start, year-month only)."""
    if not v: return None
    v = str(v).strip()
    m = re.match(r"(\d{4})/(\d{1,2})", v)
    if m:
        y, mo = m.groups()
        return f"{int(mo):02d}/{y}"
    return None

CUR_YEAR = 2026
def parse_rrn(rrn, event_year=None):
    """'570130-1' -> (birth 'MM/DD/YYYY', sex 'M'/'F'). Returns (None,None) if bad.
    The gender digit is unreliable for century in this dataset, so century is
    inferred from the 2-digit year: prefer the 2000s reading unless it lands
    after the record's event date (or after today) -- a person cannot be born
    after they were registered / confirmed / etc."""
    if not rrn: return None, None
    rrn = str(rrn).strip().replace(" ", "")
    m = re.match(r"(\d{2})(\d{2})(\d{2})-?([0-9])", rrn)
    if not m: return None, None
    yy, mm, dd, g = m.groups()
    g = int(g); yy = int(yy)
    sex = "M" if g % 2 == 1 else "F"          # 1,3,5,7 male / 2,4,6,8 female
    mo, day = int(mm), int(dd)
    if not (1 <= mo <= 12 and 1 <= day <= 31):
        return None, sex
    cutoff = min(event_year or CUR_YEAR, CUR_YEAR)
    year = (2000 + yy) if (2000 + yy) <= cutoff else (1900 + yy)
    return f"{mo:02d}/{day:02d}/{year}", sex

def year_of(v):
    m = re.match(r"(\d{4})", str(v).strip()) if v else None
    return int(m.group(1)) if m else None

# enrichment index from new file, keyed by full 교적번호
enrich = {}
for x in new:
    reg = s(x.get("교적번호"))
    if not reg: continue
    birth, sex = parse_rrn(x.get("주민등록번호"), year_of(x.get("작성일자")))
    enrich[reg] = {
        "birth_date": birth,
        "sex": sex,
        "phone": s(x.get("자택전화")),
        "created_at": conv_date(x.get("작성일자")),
    }

HEAD_RELATIONS = {"본인", "호주", "세대주"}

# group members into households by (left, hh)
households = defaultdict(list)
for x in main:
    reg = s(x.get("교적번호"))
    left, hh, seq = parse_reg(reg)
    x["_left"], x["_hh"], x["_seq"], x["_reg"] = left, hh, seq, reg
    households[(left, hh)].append(x)

# ---------- build fresh db from template ----------
shutil.copyfile(TEMPLATE, OUT)
c = sqlite3.connect(OUT)
c.execute("PRAGMA foreign_keys = ON")

# sanity: template must be empty of members
assert c.execute("SELECT COUNT(*) FROM member").fetchone()[0] == 0, "template not empty!"

n_members = n_family = n_house = 0

for (left, hh), members in households.items():
    reg_area = strip_area(left)
    # determine head: explicit 본인/호주/세대주, else lowest seq
    heads = [m for m in members if s(m.get("관계")) in HEAD_RELATIONS]
    if heads:
        head_row = sorted(heads, key=lambda m: m["_seq"])[0]
    else:
        head_row = sorted(members, key=lambda m: m["_seq"])[0]

    # create household first (head_member_id filled after we know member ids)
    cur = c.execute("INSERT INTO household (head_member_id) VALUES (NULL)")
    household_id = cur.lastrowid
    n_house += 1

    head_mid = None
    for m in sorted(members, key=lambda r: r["_seq"]):
        reg = m["_reg"]
        en = enrich.get(reg, {})
        notes = f"교적번호:{reg}"
        c.execute(
            "INSERT INTO member (reg_area, name_ko, name_en, baptismal_name,"
            " birth_date, sex, address, postal_code, phone, email, occupation, notes, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                reg_area,
                s(m.get("성명")) or "?",
                None,
                s(m.get("세례명")),
                en.get("birth_date"),
                en.get("sex"),
                None, None,
                en.get("phone"),
                None, None,
                notes,
                en.get("created_at"),   # None -> trigger fills today's date
            ),
        )
        mid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        n_members += 1
        if m is head_row:
            head_mid = mid

        # family row
        dues_raw = s(m.get("교무금"))
        dues_paying = 1 if dues_raw == "Y" else 0
        monthly = m.get("월정액")
        monthly = float(monthly) if isinstance(monthly, (int, float)) else None
        dues_start = conv_ym(m.get("적용년월"))
        last = s(m.get("최종납부"))
        dues_last = None if last in (None, "/", "") else last
        relation = s(m.get("관계"))
        c.execute(
            "INSERT INTO family (member_id, household_id, relation, dues_paying,"
            " monthly_amount, dues_start_date, dues_last_date, notes)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (mid, household_id, relation, dues_paying, monthly, dues_start, dues_last, None),
        )
        n_family += 1

        # status
        c.execute("INSERT INTO member_status (member_id, status) VALUES (?, 'active')", (mid,))

    # set household head
    c.execute("UPDATE household SET head_member_id=? WHERE household_id=?", (head_mid, household_id))

c.commit()

print(f"members inserted : {n_members}")
print(f"family rows      : {n_family}")
print(f"households       : {n_house}")
print(f"member_status    : {c.execute('SELECT COUNT(*) FROM member_status').fetchone()[0]}")
print(f"enriched (birth) : {c.execute('SELECT COUNT(*) FROM member WHERE birth_date IS NOT NULL').fetchone()[0]}")
print(f"enriched (phone) : {c.execute('SELECT COUNT(*) FROM member WHERE phone IS NOT NULL').fetchone()[0]}")
c.close()
print("wrote", OUT)
