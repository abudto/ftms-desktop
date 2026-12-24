from ftms.ui.main_window import SCREENS, MainWindow


def test_every_workflow_screen_opens(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()

    assert window.pages.count() == len(SCREENS)
    for row, name in enumerate(SCREENS):
        window.navigation.setCurrentRow(row)
        assert window.pages.currentWidget().text().startswith(name)
