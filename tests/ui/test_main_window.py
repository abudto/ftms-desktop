from ftms.ui.main_window import SCREENS, MainWindow


def test_every_workflow_screen_opens(qtbot, context):
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()

    assert window.pages.count() == len(SCREENS)
    for row in range(len(SCREENS)):
        window.navigation.setCurrentRow(row)
        assert window.pages.currentIndex() == row
        assert window.pages.currentWidget().isVisible()


def test_SRS_NFR_005_header_shows_program_screen_and_actor(qtbot, context, program):
    window = MainWindow(context)
    qtbot.addWidget(window)
    assert window.path_label.text() == "No program open  ›  Overview"
    context.open_program(program.id)
    window.open_screen("Requirements")
    assert window.path_label.text() == "Demo program  ›  Requirements"
    assert window.user_label.text() == "Acting as: Sam Sample (Flight test engineer)"


def test_SRS_PRG_006_overview_leads_to_each_built_screen(qtbot, context, program):
    context.open_program(program.id)
    window = MainWindow(context)
    qtbot.addWidget(window)
    view = window.pages.currentWidget()
    assert view.total.number.text() == "0"
    assert view.activity.item(0, 2).text() == "Active"
    assert all(tile.isEnabled() for tile in view.tiles.values())

    view.tiles["Requirements"].click()
    assert SCREENS[window.pages.currentIndex()] == "Requirements"
