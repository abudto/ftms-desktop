"""Crew screen: pilots and flight test engineers (SRS section 3.13)."""

from PySide6.QtWidgets import QComboBox, QLineEdit, QWidget

from ftms.domain.people import Actor, Affiliation, CrewFunction
from ftms.services.crew import CrewMember
from ftms.services.inputs import CrewInput, build
from ftms.ui.context import AppContext
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.forms import FormDialog, choice, text_area
from ftms.ui.widgets.register import RegisterView


class CrewView(RegisterView[CrewMember]):
    columns = ("Name", "Callsign", "Function", "Affiliation")
    one, many = "crew member", "crew members"

    def load(self, include_retired: bool) -> list[CrewMember]:
        return self._context.crew.find(include_retired)

    def name(self, item: CrewMember) -> str:
        return item.content.name

    def cells(self, item: CrewMember) -> list[str]:
        content = item.content
        affiliation = content.affiliation or ""
        return [content.name, content.callsign, content.function, affiliation, content.notes]

    def open_form(self, item: CrewMember | None) -> None:
        if actor := ensure_actor(self._context, self):
            CrewDialog(self._context, actor, item, self).exec()

    def set_active(self, item: CrewMember, active: bool, actor: Actor) -> None:
        self._context.crew.set_active(item.id, active, actor)


class CrewDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        member: CrewMember | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Edit crew member" if member else "New crew member", "Save", parent)
        self._context, self._actor, self._member = context, actor, member
        content = member.content if member else None
        self.name = QLineEdit(content.name if content else "")
        self.callsign = QLineEdit(content.callsign if content else "")
        self.function = choice(CrewFunction, content.function if content else None)
        self.affiliation = QComboBox()
        self.affiliation.addItem("Not specified", None)
        for item in Affiliation:
            self.affiliation.addItem(item.value, item)
        if content and content.affiliation:
            self.affiliation.setCurrentText(content.affiliation)
        self.notes = text_area(content.notes if content else "")
        self.form.addRow("Name", self.name)
        self.form.addRow("Callsign", self.callsign)
        self.form.addRow("Function", self.function)
        self.form.addRow("Affiliation", self.affiliation)
        self.form.addRow("Notes", self.notes)

    def save(self) -> bool:
        content = build(
            CrewInput,
            name=self.name.text(),
            callsign=self.callsign.text(),
            function=self.function.currentData(),
            affiliation=self.affiliation.currentData(),
            notes=self.notes.toPlainText(),
        )
        if self._member is None:
            self._context.crew.create(content, self._actor)
        else:
            self._context.crew.update(self._member.id, content, self._actor)
        self._context.refresh()
        return True
