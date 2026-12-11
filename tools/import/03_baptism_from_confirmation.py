#!/usr/bin/env python3
"""Phase 3: (1) restore the confirmation table (its 762 rows went missing from
parish.db after phase 2; recovered from the known-good /tmp/p2.db, byte-identical
to the phase-2 migration), and (2) add baptism records carried inside
confirmation.numbers (세례교구/세례본당/세례번호/세례날자) to the baptism table
where that baptism data does not already exist.

A confirmation row's baptism is treated as "already present" if its 세례번호 is
already a baptism_no in the table, OR the linked member already has a baptism.
Otherwise a new baptism row is added for that member (real or placeholder).
"""
import os, re, sqlite3, sys
from numbers_parser import Document

# usage: python 03_baptism_from_confirmation.py <source_dir> <db> <phase2_backup.db>
#   db               = working copy of the current DB (modified in place)
#   phase2_backup.db = known-good phase-2 output (has confirmation rows)
if len(sys.argv) != 4:
    sys.exit("usage: python 03_baptism_from_confirmation.py <source_dir> <db> <phase2_backup.db>")
SRC, CUR, GOOD = sys.argv[1:4]

def s(v):
    if v is None: return None
    v = str(v).strip()
    return v if v not in ("", "?", "-", "/") else None
def norm_no(v):
    if v is None: return None
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v).strip() or None
def conv_date(v):
    if not v: return None
    v = str(v).strip()
    m = re.match(r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})", v)
    if m:
        y, mo, d = m.groups(); return f"{int(mo):02d}/{int(d):02d}/{y}"
    m = re.match(r"(\d{4})[/.\-](\d{1,2})$", v)
    if m:
        y, mo = m.groups(); return f"{int(mo):02d}/01/{y}"
    return None

def load(f, hdr=2):
    t = Document(os.path.join(SRC, f)).sheets[0].tables[0]
    rows = t.rows(values_only=True); head = rows[hdr]
    return [dict(zip(head, r)) for r in rows[hdr+1:] if any(x is not None for x in r)]

c = sqlite3.connect(CUR)
c.execute("PRAGMA foreign_keys = ON")

# ---- (1) restore confirmation rows from the known-good db ----
cur_conf = c.execute("SELECT COUNT(*) FROM confirmation").fetchone()[0]
g = sqlite3.connect(GOOD)
cols = [r[1] for r in g.execute("PRAGMA table_info(confirmation)")]
rows = g.execute(f"SELECT {','.join(cols)} FROM confirmation").fetchall()
g.close()
restored = 0
if cur_conf == 0:
    ph = ",".join("?" * len(cols))
    c.executemany(f"INSERT INTO confirmation ({','.join(cols)}) VALUES ({ph})", rows)
    restored = len(rows)
print(f"confirmation restored: {restored} (was {cur_conf} in current db)")

# map confirmation_no -> member_id  (no PK collisions, so == norm_no(견진번호))
cno2mid = {r[0]: r[1] for r in c.execute("SELECT confirmation_no, member_id FROM confirmation")}

# ---- (2) add missing baptism data from confirmation source ----
bap_nos = set(r[0] for r in c.execute("SELECT baptism_no FROM baptism"))
mem_has_bap = set(r[0] for r in c.execute("SELECT member_id FROM baptism WHERE member_id IS NOT NULL"))

conf = load("confirmation.numbers")
added_num = added_gen = skip_bno = skip_member = skip_nomatch = 0
gen_seq = 0
for x in conf:
    binfo = {
        "bno": s(x.get("세례번호")),
        "date": conv_date(x.get("세례날자")),
        "diocese": s(x.get("세례교구")),
        "parish": s(x.get("세례본당")),
    }
    if not any(binfo.values()):
        continue
    cno = norm_no(x.get("견진번호"))
    mid = cno2mid.get(cno)
    if mid is None:
        skip_nomatch += 1
        continue
    if binfo["bno"] and binfo["bno"] in bap_nos:
        skip_bno += 1            # this baptism_no already recorded
        continue
    if mid in mem_has_bap:
        skip_member += 1         # member already has a baptism
        continue
    # add it
    if binfo["bno"]:
        bno = binfo["bno"]; added_num += 1
    else:
        gen_seq += 1
        bno = f"CB-{gen_seq:05d}"          # baptism-from-confirmation, no source number
        while bno in bap_nos:
            gen_seq += 1; bno = f"CB-{gen_seq:05d}"
        added_gen += 1
    c.execute(
        "INSERT INTO baptism (baptism_no, member_id, is_adp, date, diocese, parish, status) "
        "VALUES (?,?,?,?,?,?,?)",
        (bno, mid, 0, binfo["date"], binfo["diocese"], binfo["parish"], None))
    bap_nos.add(bno); mem_has_bap.add(mid)

c.commit()
print(f"baptisms added (with 세례번호)   : {added_num}")
print(f"baptisms added (generated CB-id): {added_gen}")
print(f"skipped (세례번호 already exists): {skip_bno}")
print(f"skipped (member already baptized): {skip_member}")
print(f"skipped (no confirmation match)  : {skip_nomatch}")
print(f"baptism table now: {c.execute('SELECT COUNT(*) FROM baptism').fetchone()[0]}")
print(f"confirmation table now: {c.execute('SELECT COUNT(*) FROM confirmation').fetchone()[0]}")
c.close()
