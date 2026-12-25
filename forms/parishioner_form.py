from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget,
    QLabel, QLineEdit, QComboBox, QTextEdit,
    QScrollArea, QFrame, QGridLayout, QMessageBox,
)
from PyQt6.QtCore import Qt

from core.constants import C, AREA_DISP, FAMILY_RELATIONS
from ui.ui_helpers import fv, mk_btn, shdr, vbox_field, mk_entry, mk_date, mk_combo, ge, dates_ok
from forms.person_picker import HouseholdPicker


class ParishionerForm(QDialog):
    """New/edit 교적. A new 교적 also takes 세대 (세대주 + relation) and the
    person's past 세례/견진/혼인 records; movein=True adds the 전입 section
    (이전 본당) for someone transferring in from another parish."""

    def __init__(self, parent, db, pno=None, on_save=None, prefill_host="", prefill_area="",
                 movein=False):
        super().__init__(parent)
        self.db = db
        self.pno = pno
        self.on_save = on_save
        self.movein = movein and not pno
        self.setWindowTitle("교적 수정" if pno else ("전입 교적 등록" if self.movein else "교적 추가"))
        self.resize(720, 560 if pno else 820)
        self.setModal(True)

        existing = db.get(pno) if pno else None
        ev = lambda k: fv(existing, k) if existing else ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("card")
        scroll.setWidget(body)
        grid = QGridLayout(body)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        for col in range(4):
            grid.setColumnStretch(col, 1)
        outer.addWidget(scroll, 1)

        r = 0

        def add(label, widget, row, col, span=1):
            grid.addWidget(vbox_field(label, widget, C['card']), row, col, 1, span)
            return widget

        grid.addWidget(shdr("📋  기본 정보"), r, 0, 1, 4); r += 1

        # area_cb picks the reg_area code (구역 name is derived from it);
        # no_le shows formatted reg_area-reg_code
        if existing:
            cur_area = next((d for d in AREA_DISP if d.startswith(ev("reg_area"))), AREA_DISP[-1])
        elif prefill_area:
            cur_area = next((d for d in AREA_DISP if d.startswith(prefill_area)), AREA_DISP[-1])
        else:
            cur_area = AREA_DISP[-1]

        self.area_cb = mk_combo(AREA_DISP, cur_area)
        if existing:
            # 구역 is part of the registration number (reg_area); changing it
            # would mean renumbering, which edit doesn't support
            self.area_cb.setEnabled(False)
        self.no_le = QLineEdit(ev("display_id") if existing else "")
        self.no_le.setReadOnly(True)
        self.no_le.setStyleSheet(f"background:{C['header']};color:{C['muted']};")
        grid.addWidget(vbox_field("구역 *", self.area_cb, C['card']), r, 0, 1, 2)
        grid.addWidget(vbox_field("교적번호 (자동 생성)", self.no_le, C['card']), r, 2, 1, 2); r += 1

        self.name_kr_e = add("이름 (한글) *", mk_entry(ev("name")),           r, 0)
        self.name_en_e = add("이름 (영문) *", mk_entry(ev("name_english")),   r, 1)
        self.bname_e   = add("세례명 *",      mk_entry(ev("baptismal_name")), r, 2)
        sex_disp = {'M': '남', 'F': '여'}.get(ev("sex"), '')
        self.sex_cb    = add("성별 *",        mk_combo(['', '남', '여'], sex_disp), r, 3); r += 1

        self.birth_e = add("생년월일 *", mk_date(ev("birth_date")), r, 0, 2); r += 1

        self.addr_e   = add("주소 *", mk_entry(ev("address")), r, 0, 3)
        self.postal_e = add("우편번호", mk_entry(ev("postal_code")), r, 3); r += 1

        self.phone_e = add("전화",   mk_entry(ev("phone")),      r, 0)
        self.email_e = add("이메일", mk_entry(ev("email")),      r, 1)
        self.occ_e   = add("직업",   mk_entry(ev("occupation")), r, 2); r += 1

        if not pno:
            r = self._build_new_sections(grid, add, r)

        grid.addWidget(shdr("📝  메모"), r, 0, 1, 4); r += 1
        self.notes_te = QTextEdit()
        self.notes_te.setFixedHeight(80)
        self.notes_te.setPlainText(ev("notes"))
        grid.addWidget(vbox_field("메모", self.notes_te, C['card']), r, 0, 1, 4); r += 1
        grid.setRowStretch(r, 1)

        bb = QWidget(); bb.setObjectName("card"); bb.setFixedHeight(54)
        bbl = QHBoxLayout(bb); bbl.setContentsMargins(12, 8, 12, 8)
        bbl.addStretch()
        cancel_b = mk_btn("취소", "btn_muted")
        save_b   = mk_btn("💾  저장", "btn_accent")
        cancel_b.clicked.connect(self.reject)
        save_b.clicked.connect(self._save)
        bbl.addWidget(cancel_b); bbl.addWidget(save_b)
        outer.addWidget(bb)

    def _build_new_sections(self, grid, add, r):
        """세대 + past sacraments (+ 전입) sections, shown only for a new 교적."""
        grid.addWidget(shdr("👪  세대"), r, 0, 1, 4); r += 1
        self.rel_cb = add("세대주와의 관계 *", mk_combo(FAMILY_RELATIONS, "본인"), r, 0)
        hint = QLabel("‘본인’이면 새 세대를 만들고 본인이 세대주가 됩니다.")
        hint.setObjectName("mu")
        grid.addWidget(hint, r, 1, 1, 3); r += 1

        def on_household(head_id):
            head = self.db.get(head_id) if head_id else None
            if not head:
                return
            # 같은 세대 → 구역·주소를 세대주와 맞춤
            i = next((k for k, d in enumerate(AREA_DISP) if d.startswith(fv(head, "reg_area"))), -1)
            if i >= 0:
                self.area_cb.setCurrentIndex(i)
            if not ge(self.addr_e):
                self.addr_e.setText(fv(head, "address"))
                self.postal_e.setText(fv(head, "postal_code"))
        self.household = HouseholdPicker(self.db, on_pick=on_household)
        self._hh_field = vbox_field("세대주 *", self.household, C['card'])
        grid.addWidget(self._hh_field, r, 0, 1, 4); r += 1
        self.rel_cb.currentTextChanged.connect(lambda t: self._hh_field.setVisible(t != "본인"))
        self._hh_field.setVisible(False)

        def sacrament_rows(title, prefix, r):
            grid.addWidget(shdr(title), r, 0, 1, 4); r += 1
            widgets = dict(
                diocese=add(f"{prefix} 교구", mk_entry(), r, 0),
                parish=add(f"{prefix} 본당", mk_entry(), r, 1),
                date=add(f"{prefix} 일자", mk_date(), r, 2),
                no=add(f"{prefix} 번호", mk_entry(), r, 3),
            )
            return widgets, r + 1

        self.bap_w, r  = sacrament_rows("✝  세례", "세례", r)
        self.conf_w, r = sacrament_rows("🕊  견진", "견진", r)
        self.wed_w, r  = sacrament_rows("💒  혼인", "혼인", r)

        if self.movein:
            grid.addWidget(shdr("📥  전입"), r, 0, 1, 4); r += 1
            self.mi_date_e = add("전입일",    mk_date(),  r, 0)
            self.mi_dioc_e = add("이전 교구", mk_entry(), r, 1)
            self.mi_par_e  = add("이전 본당", mk_entry(), r, 2, 2); r += 1
            self.mi_addr_e = add("이전 본당 주소", mk_entry(), r, 0, 4); r += 1
        return r

    def _save_new_records(self, mid, data):
        """After creating the member: household, past sacraments, move-in."""
        rel = ge(self.rel_cb)
        if rel == "본인":
            self.db.create_household(mid)
        else:
            self.db.add_new_member_to_household(mid, self.household.household_id, rel)

        def vals(w):
            return {k: ge(e) or None for k, e in w.items()}

        b = vals(self.bap_w)
        if any(b.values()):
            self.db.create_baptism(dict(
                member_id=mid, baptism_no=b["no"], date=b["date"],
                diocese=b["diocese"], parish=b["parish"], status="완료"))
        cf = vals(self.conf_w)
        if any(cf.values()):
            self.db.create_confirmation_record(dict(
                member_id=mid, confirmation_no=cf["no"], date=cf["date"],
                diocese=cf["diocese"], parish=cf["parish"], status="완료"))
        w = vals(self.wed_w)
        if any(w.values()):
            side = "bride" if data["sex"] == "F" else "groom"
            self.db.create_wedding_record({
                "wedding_no": w["no"], "date": w["date"],
                "diocese": w["diocese"], "parish": w["parish"], "status": "완료",
                f"{side}_id": mid, f"{side}_name": data["name"],
                f"{side}_name_bapt": data["baptismal_name"] or None,
            })
        if self.movein:
            self.db.create_movein_record(dict(
                member_id=mid,
                date=ge(self.mi_date_e) or None,
                former_diocese=ge(self.mi_dioc_e) or None,
                former_parish=ge(self.mi_par_e) or None,
                former_address=ge(self.mi_addr_e) or None,
            ))

    def _save(self):
        required = [
            (self.name_kr_e, "한글 이름을 입력하세요."),
            (self.name_en_e, "영문 이름을 입력하세요."),
            (self.bname_e,   "세례명을 입력하세요."),
            (self.sex_cb,    "성별을 선택하세요."),
            (self.birth_e,   "생년월일을 입력하세요."),
            (self.addr_e,    "주소를 입력하세요."),
        ]
        for widget, msg in required:
            if not ge(widget):
                QMessageBox.warning(self, "오류", msg)
                widget.setFocus()
                return
        if not dates_ok(self):
            return
        if not self.pno and ge(self.rel_cb) != "본인" and not self.household.household_id:
            QMessageBox.warning(self, "오류", "세대주를 검색해서 선택하세요. (본인이 세대주면 관계를 ‘본인’으로)")
            return

        area_code = ge(self.area_cb).split(None, 1)[0]
        pno = self.pno if self.pno else self.db.next_no(area_code)
        sex_db = {'남': 'M', '여': 'F'}.get(ge(self.sex_cb)) or None
        data = dict(
            member_id=pno,
            name=ge(self.name_kr_e),
            name_english=ge(self.name_en_e),
            baptismal_name=ge(self.bname_e),
            birth_date=ge(self.birth_e),
            sex=sex_db,
            address=ge(self.addr_e),
            postal_code=ge(self.postal_e) or None,
            phone=ge(self.phone_e) or None,
            email=ge(self.email_e) or None,
            occupation=ge(self.occ_e) or None,
            notes=ge(self.notes_te),
        )
        self._last_created_mid = None
        try:
            if self.pno:
                del data["member_id"]
                self.db.update(self.pno, data)
            else:
                self._last_created_mid = self.db.create(data)
                self._save_new_records(self._last_created_mid, data)
            if self.on_save:
                self.on_save()
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "저장 오류", str(e))
