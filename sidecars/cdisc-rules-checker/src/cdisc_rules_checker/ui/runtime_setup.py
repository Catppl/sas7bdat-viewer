from __future__ import annotations

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from ..runtime import ManagedRuntimeManager, RuntimeSetupError, RuntimeStep


class RuntimeSetupDialog(QDialog):
    def __init__(self, manager: ManagedRuntimeManager, parent=None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.steps: tuple[RuntimeStep, ...] = ()
        self.step_index = 0
        self.last_output = ""
        self.done = False
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._step_finished)
        self.process.errorOccurred.connect(self._process_error)
        self.setWindowTitle("Install CDISC Runtime")
        self.setMinimumSize(620, 360)
        self.setModal(True)

        self.message = QLabel(
            "CDISC Rules Checker needs a private Python 3.12 environment. "
            "It will be installed once and reused by later Viewer versions."
        )
        self.message.setWordWrap(True)
        self.status = QLabel("Preparing installation…")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.message)
        layout.addWidget(self.status)
        layout.addWidget(self.progress)
        layout.addWidget(self.log, 1)
        layout.addWidget(self.buttons)
        QTimer.singleShot(0, self._start)

    def _start(self) -> None:
        try:
            self.steps = self.manager.installation_steps()
        except RuntimeSetupError as error:
            self._fail(str(error))
            return
        self._start_step()

    def _start_step(self) -> None:
        step = self.steps[self.step_index]
        self.status.setText(
            f"Step {self.step_index + 1} of {len(self.steps)}: {step.label}"
        )
        self.last_output = ""
        self.process.setProgram(step.command[0])
        self.process.setArguments(list(step.command[1:]))
        self.process.start()

    def _read_output(self) -> None:
        output = bytes(self.process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )
        self.last_output += output
        self.log.moveCursor(QTextCursor.MoveOperation.End)
        self.log.insertPlainText(output)
        self.log.ensureCursorVisible()

    def _step_finished(self, exit_code: int) -> None:
        if self.done:
            return
        self._read_output()
        if exit_code != 0:
            self._fail(
                f"{self.steps[self.step_index].label} failed with exit code {exit_code}."
            )
            return
        self.step_index += 1
        if self.step_index < len(self.steps):
            self._start_step()
            return
        try:
            self.manager.finalize(self.last_output)
        except RuntimeSetupError as error:
            self._fail(str(error))
            return
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.status.setText("CDISC runtime installation completed.")
        self.done = True
        self.accept()

    def _process_error(self, _error) -> None:
        if not self.done and self.process.state() == QProcess.ProcessState.NotRunning:
            self._fail(f"Unable to start: {self.process.program()}")

    def _fail(self, message: str) -> None:
        if self.done:
            return
        self.done = True
        self.manager.remove_incomplete()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText(message)
        QMessageBox.critical(self, "CDISC Runtime Installation Failed", message)
        super().reject()

    def reject(self) -> None:
        if self.done:
            super().reject()
            return
        self.done = True
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
            self.process.waitForFinished(2_000)
        self.manager.remove_incomplete()
        super().reject()

    def closeEvent(self, event) -> None:
        self.reject()
        event.accept()


def ensure_managed_runtime(
    manager: ManagedRuntimeManager, parent: QWidget | None = None
):
    if manager.is_ready():
        return manager.config.python_executable
    answer = QMessageBox.question(
        parent,
        "Install CDISC Runtime",
        "CDISC Rules Checker needs to install its Python dependencies once.\n\n"
        "Python 3.12 x64 and network access to PyPI are required. The private "
        "runtime will be stored under Local AppData and reused. Continue?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return None
    dialog = RuntimeSetupDialog(manager, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return manager.config.python_executable
