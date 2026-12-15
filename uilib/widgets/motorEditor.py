from PyQt6.QtWidgets import QLabel, QSizePolicy

import motorlib.grain
import motorlib.motor
import motorlib.nozzle

from .collectionEditor import CollectionEditor
from .grainPreviewWidget import GrainPreviewWidget
from .nozzlePreviewWidget import NozzlePreviewWidget


class MotorEditor(CollectionEditor):
    def __init__(self, parent):
        super().__init__(parent, True)

        self.expRatioLabel = QLabel("Expansion ratio: -")
        self.expRatioLabel.hide()
        self.stats.addWidget(self.expRatioLabel)

        self.grainPreview = GrainPreviewWidget()
        self.grainPreview.hide()
        self.stats.addWidget(self.grainPreview)

        self.nozzlePreview = NozzlePreviewWidget()
        self.nozzlePreview.hide()
        self.stats.addWidget(self.nozzlePreview)

        # INT-03: diagrams stay inline with the text inputs. The
        # previews are fixed at 330px wide by their .ui definitions,
        # so they no longer line up with the (wider) editor fields.
        # Follow-up: unbounded stretching made them far too wide on
        # large windows. The grain preview is square (round grains;
        # see GrainPreviewWidget.sizeHint) at 330px tall pinned --
        # Fixed vertical policy sizes to the explicit minimum, so
        # min == max == 330 -- and capped at 330px wide; the
        # (elongated) nozzle preview is capped at 440px wide with
        # its original fixed 175px height. On narrow panes the grain
        # preview stays 330px tall (a tall rectangle, never wide).
        grain_policy = QSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.grainPreview.setSizePolicy(grain_policy)
        self.grainPreview.setMinimumWidth(0)
        self.grainPreview.setMaximumWidth(330)
        self.grainPreview.setMinimumHeight(330)
        self.grainPreview.setMaximumHeight(330)

        self.nozzlePreview.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.nozzlePreview.setMinimumWidth(0)
        self.nozzlePreview.setMaximumWidth(440)

        self.objType = None

    def propertyUpdate(self):
        if issubclass(self.objType, motorlib.nozzle.Nozzle):
            exitDia = self.propertyEditors['exit'].getValue()
            throatDia = self.propertyEditors['throat'].getValue()
            if throatDia == 0:
                self.expRatioLabel.setText('Expansion ratio: -')
            else:
                self.expRatioLabel.setText('Expansion ratio: {:.3f}'.format((exitDia / throatDia) ** 2))
            nozzle = self.objType()
            nozzle.setProperties(self.getProperties())
            self.nozzlePreview.loadNozzle(nozzle)

        if issubclass(self.objType, motorlib.grain.PerforatedGrain):
            testGrain = self.objType()
            testGrain.setProperties(self.getProperties())
            self.grainPreview.loadGrain(testGrain)

    def loadObject(self, obj):
        self.objType = type(obj)
        self.loadProperties(obj)

        if issubclass(self.objType, motorlib.grain.PerforatedGrain):
            self.grainPreview.show()
            self.nozzlePreview.hide()
            self.expRatioLabel.hide()
            self.propertyUpdate()

        if issubclass(self.objType, motorlib.nozzle.Nozzle):
            self.expRatioLabel.show()
            self.nozzlePreview.show()
            self.grainPreview.hide()

        if issubclass(self.objType, motorlib.motor.MotorConfig):
            self.expRatioLabel.hide()
            self.nozzlePreview.hide()
            self.grainPreview.hide()

    def cleanup(self):
        self.expRatioLabel.hide()
        self.grainPreview.hide()
        self.nozzlePreview.hide()
        self.grainPreview.cleanup()
        super().cleanup()
