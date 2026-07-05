# ============================================================
#  court_widget.py - 网球场落点可视化控件
#  显示球场俯视图，高亮当前策略推荐的落点区域
# ============================================================

from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import (QPainter, QPen, QBrush, QColor,
                          QFont, QPainterPath)


# 6个落点区域定义（归一化坐标，原点左上，1x1范围内）
# 球场俯视图：上半场为对手区域，下半场为发球方
# 发球落点在上半场（对手的发球区）
ZONES = {
    'T-Wide':   {'rect': (0.0,  0.0,  0.25, 0.5),  'label': 'T-Wide',   'color': '#9B6BE8'},
    'Body':     {'rect': (0.25, 0.0,  0.5,  0.5),  'label': 'Body',      'color': '#E6A817'},
    'Baseline': {'rect': (0.5,  0.0,  0.75, 0.5),  'label': 'Baseline',  'color': '#3AA8E0'},
    'T-Inner':  {'rect': (0.75, 0.0,  1.0,  0.5),  'label': 'T-Inner',   'color': '#9B6BE8'},
    'Center':   {'rect': (0.25, 0.0,  0.75, 0.25), 'label': 'Center',    'color': '#1DB88A'},
    'Jam':      {'rect': (0.0,  0.25, 1.0,  0.5),  'label': 'Jam',       'color': '#E06D3A'},
}

# 中文名映射
ZONE_CN = {
    'T-Wide': 'T区外角', 'Body': '身体正面', 'Baseline': '底线外侧',
    'T-Inner': 'T区内角', 'Center': '中路压制', 'Jam': '追身球',
}
ZONE_EN_TO_KEY = {v: k for k, v in ZONE_CN.items()}


class CourtWidget(QWidget):
    """
    网球场落点可视化控件
    - 显示球场俯视简图
    - 高亮显示当前策略推荐的落点区域
    - 支持动态更新
    """

    def __init__(self):
        super().__init__()
        self.active_zone = None   # 当前高亮区域的英文key
        self.setMinimumHeight(180)
        self.setMinimumWidth(160)

    def set_zone(self, zone_name: str):
        """设置高亮区域，zone_name可以是中文或英文"""
        # 中文转英文key
        if zone_name in ZONE_CN.values():
            for k, v in ZONE_CN.items():
                if v == zone_name:
                    self.active_zone = k
                    break
        elif zone_name in ZONES:
            self.active_zone = zone_name
        else:
            self.active_zone = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        pad = 20   # 内边距

        # 球场区域
        court_x = pad
        court_y = pad
        court_w = w - 2 * pad
        court_h = h - 2 * pad

        # ── 背景 ──────────────────────────────
        p.fillRect(0, 0, w, h, QColor("#0D1117"))

        # ── 画6个落点区域 ────────────────────
        for key, zone in ZONES.items():
            rx, ry, rx2, ry2 = zone['rect']
            zx = court_x + rx  * court_w
            zy = court_y + ry  * court_h
            zw = (rx2 - rx)    * court_w
            zh = (ry2 - ry)    * court_h

            if key == self.active_zone:
                # 高亮：填充颜色
                color = QColor(zone['color'])
                color.setAlpha(200)
                p.fillRect(int(zx), int(zy), int(zw), int(zh), color)
                # 边框加粗
                p.setPen(QPen(QColor(zone['color']), 2.5))
            else:
                # 非高亮：半透明填充
                color = QColor(zone['color'])
                color.setAlpha(30)
                p.fillRect(int(zx), int(zy), int(zw), int(zh), color)
                p.setPen(QPen(QColor(zone['color']), 1))

            p.drawRect(int(zx), int(zy), int(zw), int(zh))

            # 区域标签
            font = QFont("Arial", 7)
            p.setFont(font)
            label_color = QColor(zone['color']) if key == self.active_zone else QColor("#555")
            p.setPen(QPen(label_color))
            p.drawText(
                QRectF(zx, zy, zw, zh),
                Qt.AlignCenter,
                zone['label']
            )

        # ── 球场线 ────────────────────────────
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))

        # 外框
        p.drawRect(court_x, court_y, court_w, court_h)

        # 中线（发球线）
        mid_y = court_y + court_h * 0.5
        p.drawLine(court_x, int(mid_y), court_x + court_w, int(mid_y))

        # 中心线（纵向）
        mid_x = court_x + court_w * 0.5
        p.drawLine(int(mid_x), court_y, int(mid_x), int(mid_y))

        # ── 网（中间横线）────────────────────
        net_y = court_y + court_h * 0.5
        p.setPen(QPen(QColor("#888888"), 2, Qt.DashLine))
        p.drawLine(court_x, int(net_y), court_x + court_w, int(net_y))

        # ── 标注文字 ──────────────────────────
        p.setPen(QPen(QColor("#8B949E")))
        p.setFont(QFont("Arial", 8))
        p.drawText(court_x, court_y - 5, "← Opponent Court →")

        # ── 高亮区域名称 ────────────────────
        if self.active_zone and self.active_zone in ZONES:
            zone = ZONES[self.active_zone]
            cn_name = ZONE_CN.get(self.active_zone, self.active_zone)
            p.setPen(QPen(QColor(zone['color'])))
            p.setFont(QFont("Microsoft YaHei", 9, QFont.Bold))
            p.drawText(
                QRectF(0, h - 18, w, 18),
                Qt.AlignCenter,
                f"推荐落点：{cn_name}"
            )

        p.end()