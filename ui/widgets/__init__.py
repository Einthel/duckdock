"""
Re-export shim: виджеты перенесены в core.widgets.
"""
from core.widgets.sparkline import SparklineWidget
from core.widgets.touch_slider import TouchSlider
from core.widgets.marquee_label import MarqueeLabel

__all__ = ["SparklineWidget", "TouchSlider", "MarqueeLabel"]
