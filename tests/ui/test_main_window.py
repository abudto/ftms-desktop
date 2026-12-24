from ftms.ui.main_window import SCREENS, SECTIONS, MainWindow
from ftms.ui.theme import app_icon


def test_every_workflow_screen_opens(qtbot, context):
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()

    assert window.pages.count() == len(SCREENS)
    for name in SCREENS:
        window.open_screen(name)
        assert window.screen_name == name
        assert window.navigation.currentItem().text() == name
        assert window.pages.currentWidget().isVisible()


def test_SRS_NFR_005_header_shows_program_screen_and_actor(qtbot, context, program):
    window = MainWindow(context)
    qtbot.addWidget(window)
    assert window.path_label.text() == "No program open  ›  Program"
    context.open_program(program.id)
    window.open_screen("Requirements")
    assert window.path_label.text() == "Demo program  ›  Requirements"
    assert window.user_label.text() == "Acting as: Sam Sample (Flight test engineer)"


def test_SRS_PRG_006_overview_leads_to_each_built_screen(qtbot, context, program):
    context.open_program(program.id)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.open_screen("Overview")
    view = window.pages.currentWidget()
    assert view.total.number.text() == "0"
    assert view.activity.item(0, 2).text() == "Active"
    assert set(view.tiles) == set(SCREENS) - {"Overview"}

    view.tiles["Requirements"].click()
    assert window.screen_name == "Requirements"


def test_section_headings_cannot_be_selected(qtbot, context):
    window = MainWindow(context)
    qtbot.addWidget(window)
    items = [window.navigation.item(row) for row in range(window.navigation.count())]
    headings = [item.text() for item in items if not item.flags()]
    assert headings == [name.upper() for name, _ in SECTIONS]
    assert window.screen_name == "Program"


def test_SRS_NFR_008_app_has_its_own_icon(qtbot, context):
    assert not app_icon().isNull()
    assert not app_icon().pixmap(256, 256).isNull()
