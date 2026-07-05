# ============================================================
#  robot_panel.py - 发球机控制指令面板
#  模拟发球机接收到策略后输出的控制参数
# ============================================================

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtWidgets import QSizePolicy


SPEED_MAP = {
    'Slow(60km/h)':  {'rpm': 800,  'power': 30, 'label': '60 km/h'},
    'Mid(100km/h)':  {'rpm': 1400, 'power': 55, 'label': '100 km/h'},
    'Fast(140km/h)': {'rpm': 1900, 'power': 80, 'label': '140 km/h'},
    '---': {'rpm': 0, 'power': 0, 'label': '---'},
}

ZONE_ANGLE_MAP = {
    'T-Wide':   {'h_angle': -15, 'v_angle': 8,  'label': 'T区外角'},
    'Body':     {'h_angle':   0, 'v_angle': 8,  'label': '身体正面'},
    'Baseline': {'h_angle':  12, 'v_angle': 6,  'label': '底线外侧'},
    'T-Inner':  {'h_angle':  -8, 'v_angle': 9,  'label': 'T区内角'},
    'Center':   {'h_angle':   0, 'v_angle': 10, 'label': '中路压制'},
    'Jam':      {'h_angle':   5, 'v_angle': 7,  'label': '追身球'},
    '---':      {'h_angle':   0, 'v_angle': 0,  'label': '---'},
}

SPIN_MAP = {
    'Topspin':  {'top_rpm': 600,  'side_rpm': 0,   'label': '上旋'},
    'Sidespin': {'top_rpm': 200,  'side_rpm': 500, 'label': '侧旋'},
    'Flat':     {'top_rpm': 0,    'side_rpm': 0,   'label': '平击'},
    '---':      {'top_rpm': 0,    'side_rpm': 0,   'label': '---'},
}


class RobotPanel(QWidget):
    """发球机控制指令显示面板"""

    def __init__(self):
        super().__init__()
        self._build_ui()

    def _build_ui(self):
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(6)

        # 标题
        title = QLabel("🤖  发球机控制指令")
        title.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        title.setStyleSheet("color:#00D4FF; padding:4px 0;")
        lo.addWidget(title)

        # 指令参数
        params = QWidget()
        params.setStyleSheet(
            "background:#161B22; border:1px solid #30363D; border-radius:8px; padding:8px;")
        pl = QVBoxLayout(params); pl.setSpacing(8)

        self.lbl_zone    = self._cmd_row(pl, "落点方向", "H: 0°  V: 0°", "#E6A817")
        self.lbl_speed   = self._cmd_row(pl, "转轮转速", "0 RPM", "#29C46E")
        self.lbl_power   = self._cmd_row(pl, "发射强度", "0%", "#3AA8E0")
        self.lbl_spin    = self._cmd_row(pl, "旋转参数", "Top:0 Side:0", "#9B6BE8")
        self.lbl_status  = self._cmd_row(pl, "指令状态", "待机", "#666666")

        lo.addWidget(params)

    def _cmd_row(self, layout, label, default, color):
        row = QHBoxLayout()
        lb = QLabel(label + "：")
        lb.setFixedWidth(72)
        lb.setStyleSheet("color:#8B949E; font-size:11px;")
        vl = QLabel(default)
        vl.setFont(QFont("Consolas", 12, QFont.Bold))
        vl.setStyleSheet(f"color:{color};")
        vl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(lb); row.addWidget(vl); row.addStretch()
        layout.addLayout(row)
        return vl

    def update_command(self, zone: str, speed: str, spin: str):
        """根据策略更新发球机指令"""
        # 查找英文key
        zone_key = zone if zone in ZONE_ANGLE_MAP else '---'
        # 中文转英文
        zone_en_map = {
            'T区外角':'T-Wide','身体正面':'Body','底线外侧':'Baseline',
            'T区内角':'T-Inner','中路压制':'Center','追身球':'Jam',
        }
        if zone in zone_en_map:
            zone_key = zone_en_map[zone]

        z = ZONE_ANGLE_MAP.get(zone_key, ZONE_ANGLE_MAP['---'])
        s = SPEED_MAP.get(speed, SPEED_MAP['---'])
        sp = SPIN_MAP.get(spin, SPIN_MAP.get('---'))
        # 中文旋转转英文
        spin_en_map = {'上旋':'Topspin','侧旋':'Sidespin','平击':'Flat'}
        if spin in spin_en_map:
            sp = SPIN_MAP.get(spin_en_map[spin], SPIN_MAP['---'])

        h = z['h_angle']; v = z['v_angle']
        self.lbl_zone.setText(f"H: {h:+d}°  V: {v}°")
        self.lbl_speed.setText(f"{s['rpm']} RPM")
        self.lbl_power.setText(f"{s['power']}%")
        self.lbl_spin.setText(f"Top:{sp['top_rpm']}  Side:{sp['side_rpm']}")

        if zone_key != '---':
            self.lbl_status.setText("✅ 指令就绪")
            self.lbl_status.setStyleSheet("color:#1DB88A; font-family:Consolas; font-size:12px;")
        else:
            self.lbl_status.setText("⏳ 等待策略")
            self.lbl_status.setStyleSheet("color:#666; font-family:Consolas; font-size:12px;")
