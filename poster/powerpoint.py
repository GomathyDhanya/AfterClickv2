"""Render the shared print layout as editable PowerPoint shapes (Arial required)."""
from pathlib import Path
import runpy
from unittest.mock import patch
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from reportlab.pdfbase import pdfmetrics

class PowerPointCanvas:
    def __init__(self, filename, pagesize, **kwargs):
        self.deck = Presentation()
        width, self.height = pagesize
        self.deck.slide_width, self.deck.slide_height = Pt(width), Pt(self.height)
        self.slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])

    def setTitle(self, title):
        self.deck.core_properties.title = title

    def setFillColor(self, color):
        self.fill = RGBColor(*color.bitmap_rgb())

    def setStrokeColor(self, color):
        self.stroke = RGBColor(*color.bitmap_rgb())

    def setLineWidth(self, width):
        self.width = Pt(width)

    def setFont(self, face, size):
        self.face, self.size = face, size

    def rect(self, x, y, w, h, **kwargs):
        shape = self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(self.height-y-h), Pt(w), Pt(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = self.fill
        shape.line.fill.background()

    def line(self, x, y, x2, y2):
        shape = self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(x), Pt(self.height-y), Pt(x2), Pt(self.height-y2))
        shape.line.color.rgb = self.stroke
        shape.line.width = self.width

    def drawString(self, x, y, value):
        width = pdfmetrics.stringWidth(value, self.face, self.size)
        box = self.slide.shapes.add_textbox(Pt(x), Pt(self.height-y-self.size*.92), Pt(width+6), Pt(self.size*1.25))
        tf = box.text_frame
        tf.margin_top = tf.margin_bottom = tf.margin_left = tf.margin_right = 0
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.word_wrap = False
        tf.vertical_anchor = MSO_ANCHOR.TOP
        run = tf.paragraphs[0].add_run()
        run.text = value
        run.font.name = 'Arial'
        run.font.size = Pt(self.size)
        run.font.bold = self.face == 'B'
        run.font.color.rgb = self.fill

    def showPage(self):
        pass

    def save(self):
        self.deck.save(Path(__file__).with_name('AfterClick.pptx'))

if __name__ == '__main__':
    with patch('reportlab.pdfgen.canvas.Canvas', PowerPointCanvas):
        runpy.run_path(str(Path(__file__).with_name('layout.py')))
