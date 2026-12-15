import numpy as np
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication, QLabel


class GrainImageWidget(QLabel):
    def showImage(self, image):
        np.ma.set_fill_value(image, 0)
        image = np.logical_not(image.filled())
        image = image.astype(np.uint8) * 255
        height, width = image.shape

        # Invert colors in dark mode (isDarkMode exists only on the
        # App QApplication subclass; guard for plain QApplication).
        app = QApplication.instance()
        if app is not None and getattr(app, "isDarkMode", lambda: False)():
            image[image == 255] = 30
            image[image == 0] = 192

        qImg = QImage(image.data, width, height, QImage.Format.Format_Grayscale8)
        pixmap = QPixmap(qImg)
        self.setPixmap(pixmap)
