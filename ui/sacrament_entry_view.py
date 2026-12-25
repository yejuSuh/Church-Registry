from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea, QFrame,
    QLabel, QListWidget, QListWidgetItem, QMessageBox, QTabWidget,
    QGridLayout, QRadioButton, QButtonGroup, QLineEdit,
)
from PyQt6.QtCore import Qt, pyqtSignal

from core.constants import (
    C, AREA_DISP, HOME_PARISH, FAMILY_RELATIONS, DEATH_FAMILY_RELATIONS,
)
from forms.person_picker import HouseholdPicker
from ui.ui_helpers import (
    fv, mk_btn, mk_entry, mk_date, mk_combo, vbox_field, shdr, ge, age_at, DateEntry,
)

WEDDING_TYPES = ["성사혼", "관면혼", "단순유효화혼", "바오로특전혼", "근본유효화혼", "기타"]


class _MemberSearch(QWidget):
    """Optional member search: links to a registered member or falls back to free-text name.

    Either path is valid on save. member_id is None for non-member records;
    get_name() always returns a usable display name. set_registered(False)
    hides the search row for the "교적 없음" path; on_link(member_id) is called
    whenever a member is picked so the tab can auto-fill its other fields.
    """

    def __init__(self, db, on_link=None):
        super().__init__()
        self.db = db
        self.member_id = None
        self.on_link = on_link

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)

        # search row: type to find existing member
        self.search_row = QWidget()
        row = QHBoxLayout(self.search_row); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        self.search_e = mk_entry()
        self.search_e.setPlaceholderText("등록 신자 검색 (이름/세례명) — 없으면 아래에 직접 입력")
        self.unlink_btn = mk_btn("연결 해제", "btn_muted")
        self.unlink_btn.setFixedWidth(76); self.unlink_btn.setVisible(False)
        row.addWidget(self.search_e, 1); row.addWidget(self.unlink_btn)
        lay.addWidget(self.search_row)

        self.results = QListWidget(); self.results.setFixedHeight(80)
        self.results.setVisible(False)
        lay.addWidget(self.results)

        # linked-member badge (shown after selection)
        self.linked_lbl = QLabel(); self.linked_lbl.setObjectName("mu")
        self.linked_lbl.setStyleSheet(f"color:{C['success']};font-weight:bold;background:transparent;")
        self.linked_lbl.setVisible(False)
        lay.addWidget(self.linked_lbl)

        # free-text name field (always visible; locked when a member is linked)
        self.name_e = mk_entry()
        self.name_e.setPlaceholderText("이름 *")
        lay.addWidget(self.name_e)

        self.search_e.textChanged.connect(self._on_search)
        self.results.itemClicked.connect(self._on_select)
        self.unlink_btn.clicked.connect(self._unlink)

    def _on_search(self, text):
        if not text.strip():
            self.results.setVisible(False); return
        rows = self.db.search_people(text.strip(), limit=8)
        self.results.clear()
        if rows:
            for r in rows:
                label = f"{fv(r,'name')}  {fv(r,'baptismal_name')}  [{fv(r,'display_id')}]"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, (r["member_id"], fv(r, "name")))
                self.results.addItem(item)
            self.results.setVisible(True)
        else:
            self.results.setVisible(False)

    def _on_select(self, item):
        mid, name = item.data(Qt.ItemDataRole.UserRole)
        self.member_id = mid
        self.linked_lbl.setText(f"✓  {name}  [ID {mid}]")
        self.linked_lbl.setVisible(True)
        self.results.setVisible(False); self.search_e.clear()
        self.unlink_btn.setVisible(True)
        self.name_e.setText(name); self.name_e.setEnabled(False)
        if self.on_link:
            self.on_link(mid)

    def _unlink(self):
        self.member_id = None
        self.linked_lbl.setVisible(False)
        self.unlink_btn.setVisible(False)
        self.name_e.setEnabled(True)

    def set_registered(self, registered):
        """교적 있음 → show search; 교적 없음 → plain name entry only."""
        if not registered and self.member_id:
            self._unlink()
        self.search_row.setVisible(registered)
        if not registered:
            self.results.setVisible(False)

    def reset(self):
        self.member_id = None
        self.search_e.clear()
        self.results.setVisible(False)
        self.linked_lbl.setVisible(False)
        self.unlink_btn.setVisible(False)
        self.name_e.clear(); self.name_e.setEnabled(True)

    def get_name(self):
        return self.name_e.text().strip()


class _Choice(QWidget):
    """Two radio buttons in a row (e.g. 교적 있음 / 교적 없음).
    yes() is True when the first option is selected; on_change(yes) fires on switch."""

    def __init__(self, yes_text, no_text, on_change=None):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(20)
        self.yes_rb = QRadioButton(yes_text); self.no_rb = QRadioButton(no_text)
        grp = QButtonGroup(self); grp.addButton(self.yes_rb); grp.addButton(self.no_rb)
        lay.addWidget(self.yes_rb); lay.addWidget(self.no_rb); lay.addStretch()
        self.yes_rb.setChecked(True)
        if on_change:
            self.yes_rb.toggled.connect(on_change)

    def yes(self):
        return self.yes_rb.isChecked()


class _SpouseBlock(QWidget):
    """One side (신랑 or 신부) of the wedding tab. With 교적 있음, picking a
    member auto-fills name, birth date, baptism info and parents from their
    records; every field stays editable either way."""

    def __init__(self, db, title, side):
        super().__init__()
        self.db = db; self.side = side
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        lay.addWidget(shdr(title))
        self.choice = _Choice("본당 교적 있음", "교적 없음 (직접 입력)",
                              on_change=lambda yes: self.ms.set_registered(yes))
        lay.addWidget(self.choice)
        self.ms = _MemberSearch(db, on_link=self._autofill)
        lay.addWidget(self.ms)

        self.bname_e = mk_entry();  self.birth_e = mk_date();  self.place_e = mk_entry()
        self.dioc_e  = mk_entry();  self.par_e   = mk_entry()
        self.b_dioc_e = mk_entry(); self.b_par_e = mk_entry(); self.b_date_e = mk_date()
        self.f_name_e = mk_entry(); self.f_bn_e  = mk_entry()
        self.m_name_e = mk_entry(); self.m_bn_e  = mk_entry()
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(6)
        for col in range(2): g.setColumnStretch(col, 1)
        for i, (label, w) in enumerate([
            ("세례명",              self.bname_e),
            ("생년월일",            self.birth_e),
            ("현재 소속 교구",      self.dioc_e),
            ("현재 소속 본당",      self.par_e),
            ("세례 교구",           self.b_dioc_e),
            ("세례 본당",           self.b_par_e),
            ("세례일",              self.b_date_e),
            ("출신지",              self.place_e),
            ("부 성명",             self.f_name_e),
            ("부 세례명",           self.f_bn_e),
            ("모 성명",             self.m_name_e),
            ("모 세례명",           self.m_bn_e),
        ]):
            g.addWidget(vbox_field(label, w, C["card"]), i // 2, i % 2)
        lay.addLayout(g)

    def _fields(self):
        return [self.bname_e, self.birth_e, self.place_e, self.dioc_e, self.par_e,
                self.b_dioc_e, self.b_par_e, self.b_date_e,
                self.f_name_e, self.f_bn_e, self.m_name_e, self.m_bn_e]

    def _autofill(self, mid):
        m = self.db.get(mid)
        self.bname_e.setText(fv(m, "baptismal_name"))
        self.birth_e.set_value(fv(m, "birth_date"))
        self.par_e.setText(HOME_PARISH)   # registered here → currently belongs to this parish
        baps = self.db.get_baptism_records(mid)
        if baps:
            b = baps[0]
            self.b_dioc_e.setText(fv(b, "diocese"))
            self.b_par_e.setText(fv(b, "parish"))
            self.b_date_e.set_value(fv(b, "date"))
            for e, key in [(self.f_name_e, "father_name"), (self.f_bn_e, "father_name_bapt"),
                           (self.m_name_e, "mother_name"), (self.m_bn_e, "mother_name_bapt")]:
                if fv(b, key):
                    e.setText(fv(b, key))

    def check(self, parent, label):
        if self.choice.yes() and not self.ms.member_id:
            QMessageBox.warning(parent, "신자 미선택", f"{label} 교적을 검색해서 선택하거나 '교적 없음'을 선택하세요.")
            return False
        if not self.ms.get_name():
            QMessageBox.warning(parent, "이름 필요", f"{label} 이름을 입력하세요.")
            return False
        return True

    def data(self):
        s = self.side
        return {
            f"{s}_id":               self.ms.member_id if self.choice.yes() else None,
            f"{s}_name":             self.ms.get_name(),
            f"{s}_name_bapt":        ge(self.bname_e) or None,
            f"{s}_birth_date":       ge(self.birth_e) or None,
            f"{s}_diocese":          ge(self.dioc_e) or None,
            f"{s}_parish":           ge(self.par_e) or None,
            f"{s}_baptism_diocese":  ge(self.b_dioc_e) or None,
            f"{s}_baptism_parish":   ge(self.b_par_e) or None,
            f"{s}_baptism_date":     ge(self.b_date_e) or None,
            f"{s}_birthplace":       ge(self.place_e) or None,
            f"{s}_father_name":      ge(self.f_name_e) or None,
            f"{s}_father_name_bapt": ge(self.f_bn_e) or None,
            f"{s}_mother_name":      ge(self.m_name_e) or None,
            f"{s}_mother_name_bapt": ge(self.m_bn_e) or None,
        }

    def reset(self):
        self.ms.reset()
        for e in self._fields():
            e.clear()
        self.choice.yes_rb.setChecked(True)


def _tab_shell(content_fn):
    """Wrap a content-building function in a scroll area."""
    outer = QWidget()
    scroll = QScrollArea(); scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    body = QWidget(); body.setObjectName("card")
    scroll.setWidget(body)
    lay = QVBoxLayout(body); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(12)
    vl = QVBoxLayout(outer); vl.setContentsMargins(0, 0, 0, 0); vl.setSpacing(0)
    vl.addWidget(scroll)
    content_fn(lay)
    lay.addStretch()
    return outer


def _field_grid(parent_lay, rows):
    """Add a QGridLayout of vbox_field widgets; rows is list of (label, widget, col, span)."""
    g = QGridLayout(); g.setHorizontalSpacing(16); g.setVerticalSpacing(6)
    for col in range(4): g.setColumnStretch(col, 1)
    r = 0; col = 0
    for label, widget, span in rows:
        g.addWidget(vbox_field(label, widget, C["card"]), r, col, 1, span)
        col += span
        if col >= 4: col = 0; r += 1
    parent_lay.addLayout(g)


def _parish_entry():
    """Sacrament-place field pre-filled with this parish."""
    return mk_entry(HOME_PARISH)


class SacramentEntryView(QWidget):
    """Independent sacrament creation page; each tab creates one type of record."""

    # emitted after a save that created or changed a member (new 교적, death, move-out)
    members_changed = pyqtSignal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        hdr = QWidget(); hdr.setObjectName("toolbar"); hdr.setFixedHeight(48)
        hl = QHBoxLayout(hdr); hl.setContentsMargins(20, 0, 20, 0)
        title = QLabel("성사 기록 추가"); title.setStyleSheet("font-size:15px;font-weight:bold;")
        hl.addWidget(title); hl.addStretch()
        outer.addWidget(hdr)

        tabs = QTabWidget()
        tabs.addTab(self._baptism_tab(),      "✝  세례")
        tabs.addTab(self._confirmation_tab(), "🕊  견진")
        tabs.addTab(self._wedding_tab(),      "💒  혼인")
        tabs.addTab(self._communion_tab(),    "🍞  첫영성체")
        tabs.addTab(self._movein_tab(),       "📥  전입")
        tabs.addTab(self._moveout_tab(),      "📤  전출")
        tabs.addTab(self._death_tab(),        "✟  사망")
        outer.addWidget(tabs, 1)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _save_btn(self, lay, callback):
        bb = QWidget(); bl = QHBoxLayout(bb); bl.setContentsMargins(0, 8, 0, 0)
        bl.addStretch()
        btn = mk_btn("💾  저장", "btn_accent"); btn.setFixedWidth(100)
        btn.clicked.connect(lambda: self._run(callback)); bl.addWidget(btn)
        lay.addWidget(bb)

    def _run(self, callback):
        """Run a save callback; report DB errors instead of letting them escape the slot."""
        try:
            callback()
        except Exception as e:
            QMessageBox.critical(self, "저장 오류", str(e))

    def _check_name(self, picker, parent):
        """Return True if a name is available (member linked or free-text entered)."""
        if not picker.get_name():
            QMessageBox.warning(parent, "이름 필요", "신자를 선택하거나 이름을 직접 입력하세요.")
            return False
        return True

    def _check_member(self, picker, parent):
        """Return True only when a registered member is linked (required for move/death)."""
        if not picker.member_id:
            QMessageBox.warning(parent, "신자 미선택", "신자를 검색해서 선택하세요.")
            return False
        return True

    def _check_dates(self, *widgets):
        """Return True if every date field is empty or a valid YYYY/MM/DD."""
        for w in widgets:
            if isinstance(w, DateEntry) and not w.is_valid():
                QMessageBox.warning(self, "날짜 오류", "날짜를 YYYY/MM/DD 형식으로 입력하세요.")
                w.setFocus()
                return False
        return True

    def _ok(self, picker, *entries):
        """Clear picker + entry fields after a successful save."""
        if picker:
            picker.reset()
        for e in entries:
            # QComboBox.clear() would delete its items -- reset the selection instead
            if hasattr(e, "setCurrentIndex"): e.setCurrentIndex(0)
            elif hasattr(e, "clear"): e.clear()

    # ── 세례 ─────────────────────────────────────────────────────────────────

    def _baptism_tab(self):
        def build(lay):
            # 가족 교적: join an existing household, or start a new 교적 as 세대주
            lay.addWidget(shdr("👪  가족 교적"))
            choice = _Choice("가족 교적 있음 — 그 세대에 추가",
                             "가족 교적 없음 — 새 교적 생성 (본인이 세대주)")
            lay.addWidget(choice)

            fam_box = QWidget(); fl = QVBoxLayout(fam_box); fl.setContentsMargins(0, 0, 0, 0)
            rel_cb = mk_combo([r for r in FAMILY_RELATIONS if r != "본인"], "아들")

            def on_household(head_id):
                head = self.db.get(head_id) if head_id else None
                if head:
                    if not ge(addr_e): addr_e.setText(fv(head, "address"))
                    if not ge(phone_e): phone_e.setText(fv(head, "phone"))
            hh = HouseholdPicker(self.db, on_pick=on_household)
            fl.addWidget(hh)
            rl = QHBoxLayout(); rl.setContentsMargins(0, 0, 0, 0)
            rl.addWidget(vbox_field("세대주와의 관계 *", rel_cb, C["card"]), 1); rl.addStretch(3)
            fl.addLayout(rl)
            lay.addWidget(fam_box)

            area_box = QWidget(); al = QHBoxLayout(area_box); al.setContentsMargins(0, 0, 0, 0)
            area_cb = mk_combo(AREA_DISP, AREA_DISP[-1])
            al.addWidget(vbox_field("구역 *", area_cb, C["card"]), 1); al.addStretch(3)
            area_box.setVisible(False)
            lay.addWidget(area_box)

            def on_choice(has_family):
                fam_box.setVisible(has_family); area_box.setVisible(not has_family)
            choice.yes_rb.toggled.connect(on_choice)

            lay.addWidget(shdr("👤  세례자"))
            name_e = mk_entry(); name_en_e = mk_entry(); bname_e = mk_entry()
            sex_cb = mk_combo(["", "남", "여"]); birth_e = mk_date()
            phone_e = mk_entry(); addr_e = mk_entry()
            _field_grid(lay, [
                ("이름 (한글) *", name_e,    1),
                ("이름 (영문)",   name_en_e, 1),
                ("세례명 *",      bname_e,   1),
                ("성별 *",        sex_cb,    1),
                ("생년월일",      birth_e,   1),
                ("전화",          phone_e,   1),
                ("주소",          addr_e,    2),
            ])
            def on_sex(t):
                # only swap the 아들/딸 default; never override 남편, 아내, 부...
                if ge(rel_cb) in ("아들", "딸") and t:
                    rel_cb.setCurrentText("딸" if t == "여" else "아들")
            sex_cb.currentTextChanged.connect(on_sex)

            lay.addWidget(shdr("👨‍👩‍👧  부모"))
            f_name_e = mk_entry(); f_bn_e = mk_entry(); m_name_e = mk_entry(); m_bn_e = mk_entry()
            _field_grid(lay, [
                ("부 성명",   f_name_e, 1),
                ("부 세례명", f_bn_e,   1),
                ("모 성명",   m_name_e, 1),
                ("모 세례명", m_bn_e,   1),
            ])

            lay.addWidget(shdr("🕊  대부모"))
            gp_name_e = mk_entry(); gp_bn_e = mk_entry()
            _field_grid(lay, [
                ("대부/대모 성명",   gp_name_e, 1),
                ("대부/대모 세례명", gp_bn_e,   1),
            ])

            lay.addWidget(shdr("✝  세례 정보"))
            date_e = mk_date(); dioc_e = mk_entry(); par_e = _parish_entry(); off_e = mk_entry()
            _field_grid(lay, [
                ("세례일",    date_e, 1),
                ("교구",      dioc_e, 1),
                ("세례 성당", par_e,  1),
                ("집전자",    off_e,  1),
            ])

            def save():
                has_family = choice.yes()
                if has_family and not hh.household_id:
                    QMessageBox.warning(self, "세대 미선택", "가족(세대주)을 검색해서 선택하세요.")
                    return
                for w, msg in [(name_e, "세례자 한글 이름을 입력하세요."),
                               (bname_e, "세례명을 입력하세요."),
                               (sex_cb, "성별을 선택하세요.")]:
                    if not ge(w):
                        QMessageBox.warning(self, "입력 필요", msg); w.setFocus(); return
                if not self._check_dates(birth_e, date_e): return

                if has_family:
                    head = self.db.get(hh.head_id) if hh.head_id else None
                    area = fv(head, "reg_area") or AREA_DISP[-1].split()[0]
                else:
                    area = ge(area_cb).split(None, 1)[0]
                mid = self.db.create(dict(
                    member_id=area,
                    name=ge(name_e),
                    name_english=ge(name_en_e) or None,
                    baptismal_name=ge(bname_e),
                    birth_date=ge(birth_e) or None,
                    sex={"남": "M", "여": "F"}.get(ge(sex_cb)),
                    address=ge(addr_e) or None,
                    phone=ge(phone_e) or None,
                ))
                if has_family:
                    self.db.add_new_member_to_household(mid, hh.household_id, ge(rel_cb))
                else:
                    self.db.create_household(mid)
                self.db.create_baptism(dict(
                    member_id=mid,
                    date=ge(date_e) or None,
                    diocese=ge(dioc_e) or None,
                    parish=ge(par_e) or None,
                    officiant_name=ge(off_e) or None,
                    father_name=ge(f_name_e) or None,
                    father_name_bapt=ge(f_bn_e) or None,
                    mother_name=ge(m_name_e) or None,
                    mother_name_bapt=ge(m_bn_e) or None,
                    godparent_name_ko=ge(gp_name_e) or None,
                    godparent_name_bapt=ge(gp_bn_e) or None,
                ))
                reg = fv(self.db.get(mid), "display_id")
                how = "가족 세대에 추가" if has_family else "새 세대(본인이 세대주)"
                QMessageBox.information(
                    self, "저장 완료",
                    f"{ge(name_e)} 교적이 생성되고({reg}, {how}) 세례 기록이 저장되었습니다.")
                self.members_changed.emit()
                hh.reset()
                self._ok(None, name_e, name_en_e, bname_e, sex_cb, birth_e, phone_e, addr_e,
                         f_name_e, f_bn_e, m_name_e, m_bn_e, gp_name_e, gp_bn_e,
                         date_e, dioc_e, off_e)
                par_e.setText(HOME_PARISH)
            self._save_btn(lay, save)
        return _tab_shell(build)

    # ── 견진 ─────────────────────────────────────────────────────────────────

    def _confirmation_tab(self):
        def build(lay):
            lay.addWidget(shdr("👤  견진자"))

            def on_link(mid):
                # pre-fill baptism info from the member's existing baptism record
                baps = self.db.get_baptism_records(mid)
                if baps:
                    b = baps[0]
                    b_date_e.set_value(fv(b, "date"))
                    b_dioc_e.setText(fv(b, "diocese"))
                    b_par_e.setText(fv(b, "parish"))
            choice = _Choice("본인 교적 있음 — 교적에 견진 추가",
                             "본인 교적 없음 — 본당에서 견진만 받음")
            lay.addWidget(choice)
            ms = _MemberSearch(self.db, on_link=on_link); lay.addWidget(ms)
            bname_row = QWidget(); brl = QHBoxLayout(bname_row); brl.setContentsMargins(0, 0, 0, 0)
            bname_e = mk_entry()
            brl.addWidget(vbox_field("세례명", bname_e, C["card"]), 1); brl.addStretch(3)
            bname_row.setVisible(False)
            lay.addWidget(bname_row)

            def on_choice(registered):
                ms.set_registered(registered); bname_row.setVisible(not registered)
            choice.yes_rb.toggled.connect(on_choice)

            lay.addWidget(shdr("✝  세례 정보"))
            b_date_e = mk_date(); b_dioc_e = mk_entry(); b_par_e = mk_entry()
            _field_grid(lay, [
                ("세례일",    b_date_e, 1),
                ("세례 교구", b_dioc_e, 1),
                ("세례 성당", b_par_e,  2),
            ])

            lay.addWidget(shdr("🕊  견진 정보"))
            date_e  = mk_date(); cname_e = mk_entry()
            dioc_e  = mk_entry(); par_e  = _parish_entry(); off_e = mk_entry()
            _field_grid(lay, [
                ("견진일",    date_e,  1),
                ("견진명",    cname_e, 1),
                ("교구",      dioc_e,  1),
                ("견진 성당", par_e,   1),
                ("집전자",    off_e,   2),
            ])

            def save():
                registered = choice.yes()
                if registered and not self._check_member(ms, self): return
                if not self._check_name(ms, self): return
                if not self._check_dates(b_date_e, date_e): return
                baptism = dict(
                    date=ge(b_date_e) or None,
                    diocese=ge(b_dioc_e) or None,
                    parish=ge(b_par_e) or None,
                )
                data = dict(
                    member_id=ms.member_id if registered else None,
                    date=ge(date_e) or None,
                    confirmation_name=ge(cname_e) or None,
                    diocese=ge(dioc_e) or None,
                    parish=ge(par_e) or None,
                    officiant_name=ge(off_e) or None,
                    baptism_date=baptism["date"],
                    baptism_diocese=baptism["diocese"],
                    baptism_parish=baptism["parish"],
                )
                if registered:
                    # 교적에 세례 기록이 없으면 입력한 세례 정보로 함께 추가
                    if any(baptism.values()) and not self.db.get_baptism_records(ms.member_id):
                        self.db.create_baptism(dict(member_id=ms.member_id, status="완료", **baptism))
                else:
                    data["person_name"] = ms.get_name()
                    data["person_name_bapt"] = ge(bname_e) or None
                self.db.create_confirmation_record(data)
                where = "교적에 추가" if registered else "교적 없이 기록"
                QMessageBox.information(self, "저장 완료", f"{ms.get_name()} 견진 기록이 저장되었습니다 ({where}).")
                self._ok(ms, bname_e, b_date_e, b_dioc_e, b_par_e, date_e, cname_e, dioc_e, off_e)
                par_e.setText(HOME_PARISH)
            self._save_btn(lay, save)
        return _tab_shell(build)

    # ── 혼인 ─────────────────────────────────────────────────────────────────

    def _wedding_tab(self):
        def build(lay):
            lay.addWidget(shdr("💒  혼인 정보"))
            date_e  = mk_date()
            type_cb = mk_combo(WEDDING_TYPES)
            par_e   = _parish_entry()
            off_e   = mk_entry()

            # '기타' type → show free-text field
            other_row = QWidget(); orl = QHBoxLayout(other_row)
            orl.setContentsMargins(0, 0, 0, 0)
            type_other_e = mk_entry(); type_other_e.setPlaceholderText("혼인 형태 직접 입력")
            orl.addWidget(vbox_field("형태 직접입력", type_other_e, C["card"]))
            other_row.setVisible(False)
            type_cb.currentTextChanged.connect(lambda t: other_row.setVisible(t == "기타"))

            _field_grid(lay, [
                ("혼인일",     date_e,  1),
                ("혼인 형태",  type_cb, 1),
                ("혼인 장소",  par_e,   1),
                ("집전자",     off_e,   1),
            ])
            lay.addWidget(other_row)

            # 신랑 · 신부 side by side on one screen
            groom = _SpouseBlock(self.db, "🤵  신랑", "groom")
            bride = _SpouseBlock(self.db, "👰  신부", "bride")
            pair = QHBoxLayout(); pair.setSpacing(24)
            pair.addWidget(groom, 1); pair.addWidget(bride, 1)
            lay.addLayout(pair)

            def save():
                if not (groom.check(self, "신랑") and bride.check(self, "신부")): return
                if not self._check_dates(date_e, groom.birth_e, groom.b_date_e,
                                         bride.birth_e, bride.b_date_e): return
                wtype = ge(type_cb)
                data = dict(
                    date=ge(date_e) or None,
                    wedding_type=wtype,
                    parish=ge(par_e) or None,
                    officiant_name=ge(off_e) or None,
                )
                if wtype == "기타":
                    data["type_other"] = ge(type_other_e) or None
                data.update(groom.data())
                data.update(bride.data())
                self.db.create_wedding_record(data)
                QMessageBox.information(
                    self, "저장 완료",
                    f"{groom.ms.get_name()} · {bride.ms.get_name()} 혼인 기록이 저장되었습니다.")
                groom.reset(); bride.reset()
                self._ok(None, date_e, off_e, type_other_e)
                type_cb.setCurrentIndex(0); par_e.setText(HOME_PARISH)
            self._save_btn(lay, save)
        return _tab_shell(build)

    # ── 첫영성체 ─────────────────────────────────────────────────────────────

    def _communion_tab(self):
        def build(lay):
            ms = _MemberSearch(self.db); lay.addWidget(ms)
            date_e = mk_date(); dioc_e = mk_entry()
            par_e  = mk_entry(); off_e  = mk_entry()
            _field_grid(lay, [
                ("첫영성체일", date_e, 1),
                ("교구",       dioc_e, 1),
                ("성당",       par_e,  1),
                ("집전자",     off_e,  1),
            ])
            def save():
                if not self._check_name(ms, self): return
                if not self._check_dates(date_e): return
                data = dict(
                    member_id=ms.member_id,
                    date=ge(date_e) or None,
                    diocese=ge(dioc_e) or None,
                    parish=ge(par_e) or None,
                    officiant_name=ge(off_e) or None,
                )
                if not ms.member_id:
                    data["person_name"] = ms.get_name()
                self.db.create_communion_record(data)
                QMessageBox.information(self, "저장 완료", f"{ms.get_name()} 첫영성체 기록이 저장되었습니다.")
                self._ok(ms, date_e, dioc_e, par_e, off_e)
            self._save_btn(lay, save)
        return _tab_shell(build)

    # ── 전입 ─────────────────────────────────────────────────────────────────

    def _movein_tab(self):
        def build(lay):
            lay.addWidget(shdr("📥  전입 교적 등록"))
            info = QLabel("새로 전입한 신자의 교적을 만듭니다. "
                          "세례·견진·혼인 정보와 세대주/관계, 이전 본당을 함께 입력합니다.")
            info.setObjectName("mu"); info.setWordWrap(True)
            lay.addWidget(info)
            reg_row = QHBoxLayout(); reg_row.setContentsMargins(0, 0, 0, 0)
            reg_btn = mk_btn("📥  전입 교적 등록", "btn_accent"); reg_btn.setFixedWidth(180)
            reg_btn.clicked.connect(self._open_movein_registration)
            reg_row.addWidget(reg_btn); reg_row.addStretch()
            lay.addLayout(reg_row)

            lay.addWidget(shdr("기존 교적에 전입 기록만 추가"))
            ms = _MemberSearch(self.db); lay.addWidget(ms)
            date_e = mk_date(); dioc_e = mk_entry(); par_e = mk_entry(); addr_e = mk_entry()
            _field_grid(lay, [
                ("전입일",          date_e, 1),
                ("이전 교구",       dioc_e, 1),
                ("이전 성당",       par_e,  1),
                ("이전 성당 주소",   addr_e, 4),
            ])
            def save():
                if not self._check_member(ms, self): return
                if not self._check_dates(date_e): return
                self.db.create_movein_record(dict(
                    member_id=ms.member_id,
                    date=ge(date_e) or None,
                    former_diocese=ge(dioc_e) or None,
                    former_parish=ge(par_e) or None,
                    former_address=ge(addr_e) or None,
                ))
                QMessageBox.information(self, "저장 완료", f"{ms.get_name()} 전입 기록이 저장되었습니다.")
                self._ok(ms, date_e, dioc_e, par_e, addr_e)
            self._save_btn(lay, save)
        return _tab_shell(build)

    def _open_movein_registration(self):
        from forms.parishioner_form import ParishionerForm
        ParishionerForm(self, self.db, movein=True, on_save=self.members_changed.emit).exec()

    # ── 전출 ─────────────────────────────────────────────────────────────────

    def _moveout_tab(self):
        def build(lay):
            ms = _MemberSearch(self.db); lay.addWidget(ms)
            date_e = mk_date(); dioc_e = mk_entry(); par_e = mk_entry(); addr_e = mk_entry()
            _field_grid(lay, [
                ("전출일",       date_e, 1),
                ("새 교구",      dioc_e, 1),
                ("새 성당",      par_e,  1),
                ("새 성당 주소",  addr_e, 4),
            ])
            def save():
                if not self._check_member(ms, self): return
                if not self._check_dates(date_e): return
                self.db.create_moveout_record(dict(
                    member_id=ms.member_id,
                    date=ge(date_e) or None,
                    dest_diocese=ge(dioc_e) or None,
                    dest_parish=ge(par_e) or None,
                    dest_address=ge(addr_e) or None,
                ))
                self.db.set_movedout(ms.member_id)
                QMessageBox.information(self, "저장 완료", f"{ms.get_name()} 전출 기록이 저장되었습니다.")
                self.members_changed.emit()
                self._ok(ms, date_e, dioc_e, par_e, addr_e)
            self._save_btn(lay, save)
        return _tab_shell(build)

    # ── 사망 ─────────────────────────────────────────────────────────────────

    def _death_tab(self):
        def build(lay):
            def on_link(mid):
                birth_e.set_value(fv(self.db.get(mid), "birth_date"))
                update_age()
            ms = _MemberSearch(self.db, on_link=on_link); lay.addWidget(ms)

            lay.addWidget(shdr("✟  고인 정보"))
            birth_e = mk_date(); date_e = mk_date()
            age_e = QLineEdit(); age_e.setReadOnly(True)
            age_e.setPlaceholderText("생년월일·사망일 입력 시 자동 계산")
            age_e.setStyleSheet(f"background:{C['header']};")
            place_e = mk_entry()
            _field_grid(lay, [
                ("생년월일",     birth_e, 1),
                ("사망일",       date_e,  1),
                ("나이 (만)",    age_e,   1),
                ("장소 (묘지)",  place_e, 1),
            ])

            def update_age():
                a = age_at(ge(birth_e), ge(date_e))
                age_e.setText(f"{a}세" if a is not None else "")
            birth_e.textChanged.connect(lambda _: update_age())
            date_e.textChanged.connect(lambda _: update_age())

            lay.addWidget(shdr("👪  유족"))
            family_e = mk_entry()
            rel_cb = mk_combo(DEATH_FAMILY_RELATIONS); rel_cb.setEditable(True)
            _field_grid(lay, [
                ("가족 이름", family_e, 2),
                ("관계",      rel_cb,   1),
            ])

            lay.addWidget(shdr("🕯  병자성사"))
            rites_e = mk_date(); rites_off_e = mk_entry()
            _field_grid(lay, [
                ("병자성사일", rites_e,     1),
                ("집전자",     rites_off_e, 1),
            ])

            def save():
                if not self._check_member(ms, self): return
                if not self._check_dates(birth_e, date_e, rites_e): return
                birth = ge(birth_e) or None
                if birth != (fv(self.db.get(ms.member_id), "birth_date") or None):
                    self.db.update_member_fields(ms.member_id, {"birth_date": birth})
                self.db.create_death_record(dict(
                    member_id=ms.member_id,
                    date_death=ge(date_e) or None,
                    cemetery=ge(place_e) or None,
                    last_rites_date=ge(rites_e) or None,
                    last_rites_officiant=ge(rites_off_e) or None,
                    family_name=ge(family_e) or None,
                    family_relation=(ge(rel_cb) or None) if ge(family_e) else None,
                ))
                QMessageBox.information(self, "저장 완료", f"{ms.get_name()} 사망 기록이 저장되었습니다.")
                self.members_changed.emit()
                self._ok(ms, birth_e, date_e, age_e, place_e, family_e, rel_cb, rites_e, rites_off_e)
            self._save_btn(lay, save)
        return _tab_shell(build)
