"""Choose who is acting, by name and role (SRS 2.2)."""

from PySide6.QtWidgets import QComboBox, QWidget

from ftms.domain.errors import ValidationError
from ftms.domain.people import Actor, Role
from ftms.ui.context import AppContext
from ftms.ui.widgets.forms import FormDialog, choice


class ActorDialog(FormDialog):
    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__("Acting as", "Use this name", parent)
        self._context = context
        self.name = QComboBox()
        self.name.setEditable(True)
        self.name.addItems(context.programs.known_names())
        actor = context.actor
        self.name.setCurrentText(actor.name if actor else "")
        self.role = choice(Role, actor.role if actor else None)
        self.form.addRow("Name", self.name)
        self.form.addRow("Role", self.role)

    def save(self) -> bool:
        if self.role.currentData() is None:
            raise ValidationError("Role is required.")
        self._context.set_actor(Actor(self.name.currentText(), Role(self.role.currentData())))
        return True


def ensure_actor(context: AppContext, parent: QWidget) -> Actor | None:
    """The current actor. Asks first if nobody is set; None when the user cancels."""
    if context.actor is None:
        ActorDialog(context, parent).exec()
    return context.actor
