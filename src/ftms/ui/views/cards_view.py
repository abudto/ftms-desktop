"""Test cards screen: write a card for each test point (SRS section 3.6)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.statuses import TestPointStatus
from ftms.services.conditions import condition_rows
from ftms.services.inputs import CardInput, build
from ftms.services.programs import Program
from ftms.services.test_cards import Card
from ftms.ui.context import AppContext
from ftms.ui.theme import APPROVED_COLOURS, NOT_APPROVED_COLOURS, coloured_item, make_primary
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.forms import FormDialog, text_area
from ftms.ui.widgets.records import NOT_SPECIFIED, fields_html, record_table, text_html


class CardsView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._cards: list[Card] = []
        self.notice = QLabel()
        self.notice.setObjectName("notice")
        self.new_button = QPushButton("New test card…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(self.notice)
        top.addStretch()
        top.addWidget(self.new_button)

        self.table = record_table(["Card", "Test point", "Title", "Hazard analysis"], stretch=2)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.detail = QTextBrowser()
        self.delete_button = QPushButton("Delete…")
        self.delete_button.clicked.connect(self._delete)
        self.edit_button = QPushButton("Edit…")
        self.edit_button.clicked.connect(self._edit)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.delete_button)
        actions.addWidget(self.edit_button)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.detail)
        right_layout.addLayout(actions)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(right)
        splitter.setSizes([580, 420])
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter, stretch=1)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program, selected = self._context.program, self.selected()
        self._cards = self._context.cards.find(program.id) if program else []
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._cards))
        for row, card in enumerate(self._cards):
            texts = [card.number, card.point.number, card.point.content.title]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
            colours = APPROVED_COLOURS if card.approved else NOT_APPROVED_COLOURS
            state = f"{card.ftha_label} approved" if card.approved else "FTHA not approved"
            self.table.setItem(row, 3, coloured_item(state, colours))
            if selected is not None and card.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        writable = program is not None and not program.archived
        closed = "This program is archived. It can only be read."
        missing = "Open or create a program on the Program screen first."
        self.notice.setText("" if writable else closed if program else missing)
        self.new_button.setEnabled(writable)
        self._show_selected()

    def selected(self) -> Card | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._cards):
            return None
        return self._cards[rows[0].row()]

    def _show_selected(self) -> None:
        card, program = self.selected(), self._context.program
        flown = (TestPointStatus.FLOWN, TestPointStatus.CLEARED)
        writable = card is not None and program is not None and not program.archived
        self.edit_button.setVisible(
            writable and card is not None and card.point.status not in flown
        )
        self.delete_button.setVisible(writable)
        if card is None or program is None:
            self.detail.setPlainText("Select a test card to see it here.")
            return
        content = card.content
        rows = [
            ("Program", program.details.name),
            ("Test point", card.point.number),
            ("Requirements", ", ".join(card.point.requirement_numbers)),
            ("Technique", card.point.content.technique_code or NOT_SPECIFIED),
            ("Hazard analysis", card.ftha_text),
            *condition_rows(card.point, program.details.unit_system),
            ("Tolerances", content.tolerances or NOT_SPECIFIED),
            ("Procedure", content.procedure_steps),
            ("Data to record", content.data_to_record or NOT_SPECIFIED),
            ("Limits", content.limits or NOT_SPECIFIED),
            ("Abort criteria", content.abort_criteria),
        ]
        title = f"{card.number}: {text_html(card.point.content.title)}"
        self.detail.setHtml(f"<h3>{title}</h3>{fields_html(rows)}")

    def _new(self) -> None:
        program = self._context.program
        if program is not None and (actor := ensure_actor(self._context, self)):
            CardDialog(self._context, actor, program, parent=self).exec()

    def _edit(self) -> None:
        card, program = self.selected(), self._context.program
        if card and program and (actor := ensure_actor(self._context, self)):
            CardDialog(self._context, actor, program, card, self).exec()

    def _delete(self) -> None:
        card = self.selected()
        if card is None:
            return
        actor = ensure_actor(self._context, self)
        yes = QMessageBox.StandardButton.Yes
        question = f"Delete {card.number}? This cannot be undone."
        if actor and QMessageBox.question(self, "Delete test card", question) == yes:
            try:
                self._context.cards.delete(card.id, actor)
            except FtmsError as error:
                QMessageBox.warning(self, card.number, str(error))
            self._context.refresh()


class CardDialog(FormDialog):
    """Writes a card for a point, with data and limits filled in (SRS-CARD-001)."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        card: Card | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Edit {card.number}" if card else "New test card", "Save", parent)
        self._context, self._actor, self._program, self._card = context, actor, program, card
        self._filled: dict[str, str] = {}
        self._points = [card.point] if card else context.cards.points_without_card(program.id)
        content = card.content if card else None
        self.point = QComboBox()
        for point in self._points:
            self.point.addItem(f"{point.number}: {point.content.title}", point.id)
        self.point.setEnabled(card is None)
        self.conditions = QLabel()
        self.conditions.setWordWrap(True)
        self.conditions.setTextFormat(Qt.TextFormat.PlainText)
        self.tolerances = text_area(content.tolerances if content else "")
        self.tolerances.setPlaceholderText("For example: altitude ±200 ft, speed ±3 KCAS")
        self.procedure = text_area(content.procedure_steps if content else "")
        self.procedure.setFixedHeight(120)
        self.data = text_area(content.data_to_record if content else "")
        self.limits = text_area(content.limits if content else "")
        self.abort = text_area(content.abort_criteria if content else "")
        self.form.addRow("Test point", self.point)
        self.form.addRow("Target conditions", self.conditions)
        self.form.addRow("Tolerances", self.tolerances)
        self.form.addRow("Procedure, one step per line", self.procedure)
        self.form.addRow("Data to record", self.data)
        self.form.addRow("Limits", self.limits)
        self.form.addRow("Abort criteria", self.abort)
        self.point.currentIndexChanged.connect(self._show_point)
        self._show_point()
        if not self._points:
            self.show_message("Every test point has a card already, or there are no points yet.")
        self.resize(680, 680)

    def _show_point(self) -> None:
        index = self.point.currentIndex()
        if index < 0:
            return
        point = self._points[index]
        rows = condition_rows(point, self._program.details.unit_system)
        self.conditions.setText("\n".join(f"{name}: {value}" for name, value in rows))
        if self._card is not None:
            return
        values = self._context.cards.prefill(point.id)
        fields = {
            "procedure_steps": self.procedure,
            "data_to_record": self.data,
            "limits": self.limits,
        }
        for name, field in fields.items():
            if field.toPlainText() in ("", self._filled.get(name)):
                field.setPlainText(values[name])
        self._filled = values

    def save(self) -> bool:
        content = build(
            CardInput,
            tolerances=self.tolerances.toPlainText(),
            procedure_steps=self.procedure.toPlainText(),
            data_to_record=self.data.toPlainText(),
            limits=self.limits.toPlainText(),
            abort_criteria=self.abort.toPlainText(),
        )
        if self._card is not None:
            self._context.cards.update(self._card.id, content, self._actor)
        elif self.point.currentData() is None:
            raise ValidationError("Choose a test point.")
        else:
            self._context.cards.create(self.point.currentData(), content, self._actor)
        self._context.refresh()
        return True
