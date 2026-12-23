"""Offline text editing. Generated playback always follows the immutable draft."""

import re
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QKeySequence,
    QPainter,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..controller import REVIEW_HEADERS
from ..storage import check_destination, regular_bytes

TOKEN = re.compile(r"\([^)]*(?:\)|$)|;.*|[a-z]\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)", re.IGNORECASE)
COMMENT_COLOR = "#e8e4d9"
COLORS = {
    "G0": "#ff7878",
    "G1": "#76d698",
    "G2": "#65d9ed",
    "G3": "#d48af2",
    "G4": "#edaf60",
    "G20": "#aabae0",
    "G21": "#aabae0",
    "G28": "#fb9969",
    "G30": "#fb9969",
    "G": "#86cfff",
    "M": "#69c5ad",
    "F": "#96dda1",
    "S": "#e38bad",
    "T": "#ffb965",
    "N": "#91a4b8",
    "(": COMMENT_COLOR,
    ";": COMMENT_COLOR,
    **{f"G{i}": "#57caba" for i in range(40, 44)},
    **{f"G{i}": "#9daff1" for i in range(54, 60)},
}


class Syntax(QSyntaxHighlighter):
    def highlightBlock(self, text):
        # Qt offsets count UTF-16 code units.
        offset = 0
        last = 0
        for match in TOKEN.finditer(text):
            token = match.group()
            word = token[0].upper()
            key = word + token[1:].strip().lstrip("0") if word == "G" else word
            if key == "G" and word == "G":
                key = "G0"
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(COLORS.get(key, COLORS.get(word, "#edb85f"))))
            if word in "GMT":
                fmt.setFontWeight(QFont.Weight.Bold)
            offset += len(text[last : match.start()].encode("utf-16-le")) // 2
            size = len(token.encode("utf-16-le")) // 2
            self.setFormat(offset, size, fmt)
            offset += size
            last = match.end()


class Numbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.margin(), 0)

    def paintEvent(self, event):
        e = self.editor
        p = QPainter(self)
        p.fillRect(event.rect(), QColor("#0d1824"))
        p.setFont(e.font())
        block = e.firstVisibleBlock()
        while block.isValid():
            top = round(e.blockBoundingGeometry(block).translated(e.contentOffset()).top())
            if top > event.rect().bottom():
                break
            if block.isVisible():
                p.setPen(
                    QColor(
                        "#71e2cc"
                        if block.blockNumber() == e.textCursor().blockNumber()
                        else "#8094ad"
                    )
                )
                p.drawText(
                    0,
                    top,
                    self.width() - 7,
                    e.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    str(block.blockNumber() + 1),
                )
            block = block.next()
        p.end()


class Code(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        self.setStyleSheet(f"QPlainTextEdit {{padding:2px;font:10pt '{family}';}}")
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.syntax = Syntax(self.document())
        self.numbers = Numbers(self)
        self.blockCountChanged.connect(self.margins)
        self.updateRequest.connect(self.numbers_update)
        self.cursorPositionChanged.connect(self.numbers.update)
        self.margins()

    def margin(self):
        return 12 + self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount())))

    def margins(self):
        width = self.margin()
        self.setViewportMargins(width, 0, 0, 0)
        self.numbers.setGeometry(0, self.viewport().y(), width, self.viewport().height())

    def numbers_update(self, rect, dy):
        self.numbers.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.margins()


def save_program(path, raw, expected):
    """Stage first, then compare with the bytes the operator agreed to replace."""
    check_destination(path)
    out = QSaveFile(str(path))
    if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(raw) != len(raw):
        raise OSError(out.errorString())
    if path.is_symlink() or (regular_bytes(path) if path.exists() else None) != expected:
        out.cancelWriting()
        raise ValueError("G-code changed during save. Check the file and try again.")
    if not out.commit():
        raise OSError(out.errorString())


class EditTab(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.window_ref = parent
        self.text = Code()
        self.file = None
        self.digest = None
        self.generated = True
        self.saved_bytes = None
        self.draft = ""
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        for label, callback in [
            ("Open", self.open_file),
            ("Save", self.save),
            ("Save as", self.save_as),
            ("Clear", self.clear),
            ("Reload", self.reload),
            ("Find", self.find_bar),
            ("Use draft", self.use_draft),
            ("Check NGC", self.check),
        ]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            bar.addWidget(button)
            if label == "Use draft":
                self.copy_button = button
                button.setEnabled(False)
        bar.addStretch()
        self.search_panel = QWidget()
        layout.addWidget(self.search_panel)
        row = QHBoxLayout(self.search_panel)
        row.setContentsMargins(0, 0, 0, 0)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find")
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText("Replace with")
        row.addWidget(self.find, 1)
        row.addWidget(self.replacement, 1)
        self.match_case = QCheckBox("Aa")
        self.match_case.setToolTip("Match case")
        row.addWidget(self.match_case)
        for label, callback in [
            ("Prev", lambda: self.search(True)),
            ("Next", self.search),
            ("Replace", self.replace_one),
            ("All", self.replace_all),
            ("×", self.search_panel.hide),
        ]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.find.returnPressed.connect(self.search)
        self.replacement.returnPressed.connect(self.replace_one)
        self.search_panel.hide()
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        layout.addWidget(self.text, 1)
        self.text.textChanged.connect(self.edited)
        self.text.document().modificationChanged.connect(self.describe)
        for sequence, callback in [
            ("Ctrl+F", self.find_bar),
            ("Ctrl+H", self.find_bar),
            ("F3", self.search),
            ("Shift+F3", lambda: self.search(True)),
            ("Esc", self.search_panel.hide),
        ]:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
        self.describe()

    def describe(self, *_):
        title = self.file.name if self.file else "Draft copy" if self.generated else "Untitled"
        if self.text.document().isModified():
            title += " *"
        self.note.setText(
            title
            + "   ·   "
            + (
                "Simulation only · Unposted steps"
                if self.generated
                and self.draft
                and self.draft.partition("\n")[0] in REVIEW_HEADERS.values()
                else "Generated program · Verify setup before running"
                if self.generated and self.draft
                else "Editor only · Playback follows the generated draft"
            )
        )
        if hasattr(self.window_ref, "editor"):
            tabs = self.window_ref.tabs
            tabs.setTabText(
                tabs.indexOf(self), "Edit *" if self.text.document().isModified() else "Edit"
            )

    def edited(self):
        self.generated = False
        self.describe()

    def update_draft(self, content):
        self.draft = content
        self.copy_button.setEnabled(bool(content))
        if self.generated:
            self.load(content, generated=True)

    def load(self, content, file=None, raw=None, generated=False):
        self.file = file
        self.digest = sha256(raw).hexdigest() if raw is not None else None
        self.saved_bytes = raw
        self.text.setPlainText(content)
        self.text.document().setModified(False)
        self.generated = generated
        self.describe()

    def can_replace(self):
        if not self.text.document().isModified():
            return True
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self,
            "Unsaved G-code",
            "Save changes in the G-code editor?",
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Cancel,
        )
        return answer == buttons.Discard or (answer == buttons.Save and self.save())

    def clear(self):
        if self.can_replace():
            self.load("")

    def use_draft(self):
        if self.draft and self.can_replace():
            self.load(self.draft, generated=True)

    def reload(self):
        if self.file:
            self.read(self.file)
        else:
            self.use_draft()

    def open_file(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Open G-code", "", "G-code (*.ngc *.nc *.tap *.txt);;All files (*)"
        )
        if name:
            self.read(Path(name))

    def read(self, path):
        if not self.can_replace():
            return
        try:
            raw = regular_bytes(path)
            text = raw.decode("utf-8-sig")
            if "\0" in text:
                raise ValueError("Choose a text program.")
            self.load(text, path, raw)
            self.text.setFocus()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Open G-code", str(exc))

    def save_as(self):
        name, selected = QFileDialog.getSaveFileName(
            self,
            "Save G-code as",
            str(self.file or self.window_ref.save_location(True)),
            "G-code (*.ngc *.nc *.tap);;Text (*.txt)",
            "",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if not name:
            return False
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix(".txt" if selected.startswith("Text") else ".ngc")
        return self.write(path)

    def save(self):
        return self.write(self.file) if self.file else self.save_as()

    def program_bytes(self):
        # Qt's toPlainText converts nonbreaking spaces to ordinary spaces.
        content = self.text.document().toRawText().replace("\u2029", "\n")
        if self.saved_bytes is None:
            return content.encode("utf8")
        original = self.saved_bytes.decode("utf-8-sig")
        if original.replace("\r\n", "\n").replace("\r", "\n") == content:
            return self.saved_bytes
        # Keep each original terminator for in-place edits. For a changed line
        # count use the first file terminator, or LF for a single-line file.
        endings = re.findall(r"\r\n|[\r\n]", original)
        if endings and len(endings) == content.count("\n"):
            parts = content.split("\n")
            content = "".join(a + b for a, b in zip(parts[:-1], endings, strict=True)) + parts[-1]
        elif endings:
            content = content.replace("\n", endings[0])
        return content.encode(
            "utf-8-sig" if self.saved_bytes.startswith(b"\xef\xbb\xbf") else "utf8"
        )

    def write(self, path):
        try:
            if path.suffix.lower() not in (".ngc", ".nc", ".tap", ".txt"):
                raise ValueError("Use .ngc, .nc, .tap or .txt for G-code.")
            if path.is_symlink():
                raise ValueError("This G-code path is a link. Save under a new name.")
            current = regular_bytes(path) if path.exists() else None
            if self.file is not None and path.resolve() == self.file.resolve():
                if current is None or sha256(current).hexdigest() != self.digest:
                    raise ValueError("File changed on disk. Reload or save under a new name.")
            elif current is not None:
                buttons = QMessageBox.StandardButton
                if (
                    QMessageBox.question(
                        self,
                        "Save G-code",
                        f"Replace existing file {path}?",
                        buttons.Yes | buttons.No,
                        buttons.No,
                    )
                    != buttons.Yes
                ):
                    return False
            raw = self.program_bytes()
            save_program(path, raw, current)
            self.saved_bytes = raw
            self.file = path
            self.digest = sha256(raw).hexdigest()
            self.generated = False
            self.text.document().setModified(False)
            self.describe()
            return True
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Save G-code", str(exc))
            return False

    def check(self):
        self.window_ref.check_file(self.text.toPlainText())

    def find_bar(self):
        self.search_panel.show()
        if self.text.textCursor().hasSelection():
            self.find.setText(self.text.textCursor().selectedText())
        self.find.selectAll()
        self.find.setFocus()

    def flags(self):
        return (
            QTextDocument.FindFlag.FindCaseSensitively
            if self.match_case.isChecked()
            else QTextDocument.FindFlag(0)
        )

    def search(self, backwards=False):
        term = self.find.text()
        if not term:
            return
        flags = self.flags()
        if backwards:
            flags |= QTextDocument.FindFlag.FindBackward
        start = self.text.textCursor()
        if not self.text.find(term, flags):
            self.text.moveCursor(
                QTextCursor.MoveOperation.End if backwards else QTextCursor.MoveOperation.Start
            )
            if not self.text.find(term, flags):
                self.text.setTextCursor(start)
                self.note.setText("No match")
                return
        self.describe()

    def replace_one(self):
        cursor = self.text.textCursor()
        selected = cursor.selectedText()
        term = self.find.text()
        if term and (
            selected == term
            if self.match_case.isChecked()
            else selected.casefold() == term.casefold()
        ):
            cursor.insertText(self.replacement.text())
            self.text.setTextCursor(cursor)
        self.search()

    def replace_all(self):
        term = self.find.text()
        if not term:
            return
        doc = self.text.document()
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        count = 0
        while True:
            hit = doc.find(term, cursor, self.flags())
            if hit.isNull():
                break
            hit.insertText(self.replacement.text())
            cursor.setPosition(hit.position())
            count += 1
        cursor.endEditBlock()
        self.note.setText(f"{count} replacements")
