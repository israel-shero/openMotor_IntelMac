from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QSpinBox, QVBoxLayout, QWidget

import motorlib

from .numericTextEditor import NumericTextEditor
from .polygonEditor import PolygonEditor
from .responsiveLayout import applyReadableMinimum
from .tabularEditor import TabularEditor


class PropertyEditor(QWidget):

    valueChanged = pyqtSignal()

    def __init__(self, parent, prop, preferences):
        super(PropertyEditor, self).__init__(QWidget(parent))
        self.preferences = preferences
        self.setLayout(QVBoxLayout())
        self.layout().setSpacing(0)
        self.layout().setContentsMargins(5, 5, 5, 5)
        self.prop = prop

        if self.preferences is not None:
            self.dispUnit = self.preferences.getUnit(self.prop.unit)
        else:
            self.dispUnit = self.prop.unit

        if isinstance(prop, motorlib.properties.FloatProperty):
            # INT-02: float properties use the generic numeric text
            # editor (UX-01/08) wired at this boundary. Canonical
            # values/bounds stay in prop.unit; the display unit starts
            # at the preference unit and can be changed per field.
            units = motorlib.units.getAllConversions(prop.unit)
            if len(units) > 1 and prop.unit in units and self.dispUnit in units:
                self.editor = NumericTextEditor(
                    self, value=prop.getValue(),
                    minimum=prop.min, maximum=prop.max,
                    units=units, unit=self.dispUnit,
                    canonicalUnit=prop.unit,
                    unitConverter=motorlib.units.convert)
            else:
                suffix = ' {}'.format(self.dispUnit) if self.dispUnit else ''
                self.editor = NumericTextEditor(
                    self, value=prop.getValue(),
                    minimum=prop.min, maximum=prop.max, suffix=suffix)
            # Readable floors (UX-09/INT-03): the line edit never
            # squeezes below its current display text (long values
            # and long unit suffixes included, minimum ~12 digits)
            # and the unit selector always fits its widest unit
            # label, so values are not cropped when the editor pane
            # is narrow.
            applyReadableMinimum(
                self.editor.lineEdit(),
                max(12, len(self.editor.text()) + 2))
            selector = self.editor.unitSelector()
            if selector is not None:
                selector.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToContents)
                selector.setMinimumContentsLength(
                    max(len(u) for u in self.editor.units()))
            self.editor.valueChanged.connect(self.valueChanged.emit)
            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.IntProperty):
            self.editor = QSpinBox()

            convMin = motorlib.units.convert(self.prop.min, self.prop.unit, self.dispUnit)
            convMax = motorlib.units.convert(self.prop.max, self.prop.unit, self.dispUnit)
            self.editor.setRange(convMin, convMax)

            self.editor.setValue(self.prop.getValue())
            self.editor.valueChanged.connect(self.valueChanged.emit)
            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.StringProperty):
            self.editor = QLineEdit()
            self.editor.setText(self.prop.getValue())
            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.BooleanProperty):
            self.editor = QCheckBox()
            self.editor.setCheckState(Qt.CheckState.Checked if self.prop.getValue() else Qt.CheckState.Unchecked)
            self.editor.stateChanged.connect(self.valueChanged.emit)
            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.EnumProperty):
            self.editor = QComboBox()

            self.editor.addItems(self.prop.values)
            self.editor.setCurrentText(self.prop.value)
            self.editor.currentTextChanged.connect(self.valueChanged.emit)

            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.PolygonProperty):
            self.editor = PolygonEditor(self)

            self.editor.pointsChanged.connect(self.valueChanged.emit)
            self.editor.points = self.prop.getValue()
            self.editor.preferences = self.preferences

            self.layout().addWidget(self.editor)

        elif isinstance(prop, motorlib.properties.TabularProperty):
            self.editor = TabularEditor()

            self.editor.setPreferences(self.preferences)
            for tab in prop.tabs:
                self.editor.addTab(tab)
            self.editor.updated.connect(self.valueChanged.emit)

            self.layout().addWidget(self.editor)

    def getValue(self):
        if isinstance(self.prop, motorlib.properties.FloatProperty):
            # NumericTextEditor.value() is already in canonical
            # (prop.unit) units, including any per-field unit switch.
            return self.editor.value()

        if isinstance(self.prop, motorlib.properties.IntProperty):
            return motorlib.units.convert(self.editor.value(), self.dispUnit, self.prop.unit)

        if isinstance(self.prop, motorlib.properties.StringProperty):
            return self.editor.text()

        if isinstance(self.prop, motorlib.properties.BooleanProperty):
            return self.editor.isChecked()

        if isinstance(self.prop, motorlib.properties.EnumProperty):
            return self.editor.currentText()

        if isinstance(self.prop, motorlib.properties.PolygonProperty):
            return self.editor.points

        if isinstance(self.prop, motorlib.properties.TabularProperty):
            return self.editor.getTabs()

        return None
