import sys,os,numpy as np
from collections import deque
from PyQt5.QtWidgets import (
    QApplication,QMainWindow,QWidget,QLabel,QPushButton,
    QVBoxLayout,QHBoxLayout,QProgressBar,QGroupBox,
    QFileDialog,QSizePolicy,QScrollArea,QTabWidget,
    QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage,QPixmap,QFont,QColor,QPainter,QPen,QBrush
from modules import VideoThread
from modules.court_widget import CourtWidget
from modules.robot_panel import RobotPanel
from modules.report_generator import ReportGenerator

STATE_COLORS={
    "准备姿态":"#1DB88A","引拍起始":"#9B6BE8","抛球蓄力":"#E6A817",
    "蹬地发力":"#E06D3A","击球瞬间":"#29C46E","随挥跟进":"#3AA8E0",
    "疲劳预警":"#E03A3A","检测中...":"#666666",
}

# 18种参数组合矩阵
ZONES_LIST  = ['T区外角','身体正面','底线外侧','T区内角','中路压制','追身球']
SPEEDS_LIST = ['慢速60km/h','中速100km/h','快速140km/h']
SPIN_MAP_18 = {
    ('T区外角',   '快速140km/h'): '平击',
    ('T区外角',   '中速100km/h'): '侧旋',
    ('T区外角',   '慢速60km/h'):  '上旋',
    ('身体正面',  '快速140km/h'): '平击',
    ('身体正面',  '中速100km/h'): '上旋',
    ('身体正面',  '慢速60km/h'):  '上旋',
    ('底线外侧',  '快速140km/h'): '侧旋',
    ('底线外侧',  '中速100km/h'): '侧旋',
    ('底线外侧',  '慢速60km/h'):  '上旋',
    ('T区内角',   '快速140km/h'): '平击',
    ('T区内角',   '中速100km/h'): '上旋',
    ('T区内角',   '慢速60km/h'):  '上旋',
    ('中路压制',  '快速140km/h'): '平击',
    ('中路压制',  '中速100km/h'): '上旋',
    ('中路压制',  '慢速60km/h'):  '上旋',
    ('追身球',    '快速140km/h'): '平击',
    ('追身球',    '中速100km/h'): '侧旋',
    ('追身球',    '慢速60km/h'):  '上旋',
}
SCORE_REQ = {
    ('T区外角',  '快速140km/h'):75, ('T区外角',  '中速100km/h'):55, ('T区外角',  '慢速60km/h'):0,
    ('身体正面', '快速140km/h'):60, ('身体正面', '中速100km/h'):40, ('身体正面', '慢速60km/h'):0,
    ('底线外侧', '快速140km/h'):70, ('底线外侧', '中速100km/h'):50, ('底线外侧', '慢速60km/h'):0,
    ('T区内角',  '快速140km/h'):70, ('T区内角',  '中速100km/h'):50, ('T区内角',  '慢速60km/h'):0,
    ('中路压制', '快速140km/h'):50, ('中路压制', '中速100km/h'):30, ('中路压制', '慢速60km/h'):0,
    ('追身球',   '快速140km/h'):65, ('追身球',   '中速100km/h'):45, ('追身球',   '慢速60km/h'):0,
}


class ScoreChart(QWidget):
    def __init__(self):
        super().__init__()
        self.scores=deque(maxlen=150)
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    def add(self,score): self.scores.append(score); self.update()
    def paintEvent(self,e):
        if not self.scores: return
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height(); pad=8
        p.fillRect(0,0,w,h,QColor("#161B22"))
        p.setPen(QPen(QColor("#21262D"),1))
        for pct in [25,50,75]:
            y=h-pad-int((h-2*pad)*pct/100)
            p.drawLine(pad,y,w-pad,y)
            p.setPen(QPen(QColor("#444"),1))
            p.drawText(2,y+4,str(pct))
            p.setPen(QPen(QColor("#21262D"),1))
        scores=list(self.scores); n=len(scores)
        if n<2: p.end(); return
        dx=(w-2*pad)/max(n-1,1)
        p.setPen(QPen(QColor("#00D4FF"),2))
        for i in range(1,n):
            x1=pad+(i-1)*dx; y1=h-pad-int((h-2*pad)*scores[i-1]/100)
            x2=pad+i*dx;     y2=h-pad-int((h-2*pad)*scores[i]/100)
            p.drawLine(int(x1),int(y1),int(x2),int(y2))
        lx=pad+(n-1)*dx; ly=h-pad-int((h-2*pad)*scores[-1]/100)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor("#00D4FF")))
        p.drawEllipse(int(lx)-4,int(ly)-4,8,8)
        p.setPen(QPen(QColor("#E0E0E0"),1)); p.setFont(QFont("Consolas",10))
        p.drawText(int(lx)+6,int(ly)+4,f"{scores[-1]}")
        p.end()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.vt=None; self._ui_tick=0; self._last_summary={}
        self._cur_zone=""; self._cur_speed=""
        self.reporter=ReportGenerator()
        self.setWindowTitle("基于AI的网球陪练机器人 - 运动状态评估与发球策略系统")
        self.resize(1500,900); self.setMinimumSize(1000,650)
        self._build_ui(); self._apply_styles()

    def _build_ui(self):
        central=QWidget(); self.setCentralWidget(central)
        root=QHBoxLayout(central); root.setContentsMargins(12,12,12,12); root.setSpacing(12)

        left=QVBoxLayout(); left.setSpacing(8)
        self.vid_label=QLabel("请点击【选择视频文件】或【摄像头检测】开始")
        self.vid_label.setAlignment(Qt.AlignCenter)
        self.vid_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.vid_label.setStyleSheet("background:#111;color:#555;border-radius:10px;font-size:15px;")
        left.addWidget(self.vid_label,stretch=1)

        br1=QHBoxLayout()
        self.btn_cam =QPushButton("📷  摄像头检测")
        self.btn_file=QPushButton("🎬  选择视频文件")
        self.btn_stop=QPushButton("■  停止"); self.btn_stop.setEnabled(False)
        for b in [self.btn_cam,self.btn_file,self.btn_stop]:
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed); b.setMinimumHeight(46)
        self.btn_cam.clicked.connect(self._start_camera)
        self.btn_file.clicked.connect(self._open_file)
        self.btn_stop.clicked.connect(self._stop)
        br1.addWidget(self.btn_cam); br1.addWidget(self.btn_file); br1.addWidget(self.btn_stop)
        left.addLayout(br1)

        br2=QHBoxLayout()
        self.btn_rec   =QPushButton("🔴  开始录制");   self.btn_rec.setEnabled(False)
        self.btn_save  =QPushButton("⏹  停止并保存"); self.btn_save.setEnabled(False)
        self.btn_export=QPushButton("📊  导出CSV");    self.btn_export.setEnabled(False)
        self.btn_report=QPushButton("📋  生成报告");   self.btn_report.setEnabled(False)
        self.rec_label =QLabel("未录制")
        self.rec_label.setStyleSheet("color:#666;font-size:14px;")
        self.rec_label.setAlignment(Qt.AlignCenter)
        for b in [self.btn_rec,self.btn_save,self.btn_export,self.btn_report]:
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed); b.setMinimumHeight(46)
        self.rec_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.btn_rec.clicked.connect(self._start_record)
        self.btn_save.clicked.connect(self._stop_record)
        self.btn_export.clicked.connect(self._export_stats)
        self.btn_report.clicked.connect(self._gen_report)
        br2.addWidget(self.btn_rec); br2.addWidget(self.btn_save)
        br2.addWidget(self.btn_export); br2.addWidget(self.btn_report)
        br2.addWidget(self.rec_label)
        left.addLayout(br2)
        root.addLayout(left,stretch=3)

        rw=QWidget(); rw.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        ro=QVBoxLayout(rw); ro.setContentsMargins(0,0,0,0)
        self.tabs=QTabWidget(); self.tabs.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        t1=QWidget(); self._build_realtime_tab(t1); self.tabs.addTab(t1,"实时数据")
        t2=QWidget(); self._build_stats_tab(t2);    self.tabs.addTab(t2,"统计分析")
        t3=QWidget(); self._build_matrix_tab(t3);   self.tabs.addTab(t3,"策略矩阵")
        ro.addWidget(self.tabs)
        root.addWidget(rw,stretch=1)
        self.statusBar().showMessage("就绪 | 选择视频文件或点击摄像头检测")

    def _build_realtime_tab(self,parent):
        scroll=QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}"
                             "QScrollBar:vertical{width:6px;background:#161B22;}"
                             "QScrollBar::handle:vertical{background:#30363D;border-radius:3px;}")
        panel=QWidget(); panel.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        rv=QVBoxLayout(panel); rv.setSpacing(10); rv.setContentsMargins(4,4,4,4)

        g1=QGroupBox("当前运动状态"); g1l=QVBoxLayout(g1)
        self.state_label=QLabel("检测中...")
        self.state_label.setAlignment(Qt.AlignCenter)
        self.state_label.setFont(QFont("Microsoft YaHei",24,QFont.Bold))
        self.state_label.setMinimumHeight(60)
        self.state_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.state_label.setStyleSheet("color:#1DB88A;background:#1A2A24;border-radius:8px;padding:8px;")
        g1l.addWidget(self.state_label)
        self.score_label=QLabel("动作评分：-- 分")
        self.score_label.setAlignment(Qt.AlignCenter)
        self.score_label.setFont(QFont("Microsoft YaHei",16))
        self.score_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        g1l.addWidget(self.score_label)
        self.score_bar=QProgressBar(); self.score_bar.setRange(0,100); self.score_bar.setValue(0)
        self.score_bar.setTextVisible(False); self.score_bar.setFixedHeight(16)
        self.score_bar.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        g1l.addWidget(self.score_bar)
        rv.addWidget(g1)

        g_chart=QGroupBox("动作评分趋势"); g_cl=QVBoxLayout(g_chart)
        self.score_chart=ScoreChart(); g_cl.addWidget(self.score_chart)
        rv.addWidget(g_chart)

        g2=QGroupBox("关节角度实时数值"); g2l=QVBoxLayout(g2)
        self.angle_widgets={}
        for key,name in [('r_elbow','右肘关节'),('l_elbow','左肘关节'),
                          ('r_knee','右膝关节'),('l_knee','左膝关节'),
                          ('r_shoulder','右肩关节'),('trunk','躯干倾斜')]:
            row=QHBoxLayout()
            nl=QLabel(name); nl.setFixedWidth(72); nl.setStyleSheet("color:#AAA;font-size:14px;")
            vl=QLabel("--- °"); vl.setFont(QFont("Consolas",15,QFont.Bold))
            vl.setMinimumWidth(90); vl.setAlignment(Qt.AlignLeft); vl.setStyleSheet("color:#E0E0E0;")
            bar=QProgressBar(); bar.setRange(0,180); bar.setValue(0)
            bar.setTextVisible(False); bar.setFixedHeight(8)
            bar.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            row.addWidget(nl); row.addWidget(vl); row.addWidget(bar,stretch=1)
            g2l.addLayout(row); self.angle_widgets[key]=(vl,bar)
        rv.addWidget(g2)

        g4=QGroupBox("重心偏移分析"); g4l=QVBoxLayout(g4)
        self.cog_x_label =self._info_row(g4l,"水平偏移","0.000")
        self.cog_y_label =self._info_row(g4l,"垂直偏移","0.000")
        self.cog_vg_label=self._info_row(g4l,"偏移速度vG","0.000")
        self.cog_bar_x=QProgressBar(); self.cog_bar_x.setRange(-100,100); self.cog_bar_x.setValue(0)
        self.cog_bar_x.setTextVisible(False); self.cog_bar_x.setFixedHeight(6)
        self.cog_bar_x.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        g4l.addWidget(self.cog_bar_x)
        rv.addWidget(g4)

        g3=QGroupBox("发球策略建议（加权模型）"); g3l=QVBoxLayout(g3)
        strat_row=QHBoxLayout()
        strat_left=QVBoxLayout()
        self.zone_lbl =self._info_row(strat_left,"落点区域","---")
        self.speed_lbl=self._info_row(strat_left,"建议球速","---")
        self.spin_lbl =self._info_row(strat_left,"旋转方式","---")
        self.reason_lbl=QLabel("等待检测...")
        self.reason_lbl.setWordWrap(True)
        self.reason_lbl.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.reason_lbl.setStyleSheet("color:#888;font-size:13px;padding:6px;"
            "background:#1A1A2A;border-radius:6px;margin-top:4px;")
        strat_left.addWidget(self.reason_lbl)
        strat_row.addLayout(strat_left,stretch=1)
        self.court=CourtWidget(); self.court.setFixedWidth(140)
        strat_row.addWidget(self.court)
        g3l.addLayout(strat_row)
        rv.addWidget(g3)

        self.robot_panel=RobotPanel()
        rv.addWidget(self.robot_panel)

        g5=QGroupBox("击球瞬间自动截图"); g5l=QVBoxLayout(g5)
        self.screenshot_label=QLabel("检测到击球瞬间时自动保存截图到 screenshots/ 文件夹")
        self.screenshot_label.setStyleSheet("color:#666;font-size:13px;")
        self.screenshot_label.setWordWrap(True)
        g5l.addWidget(self.screenshot_label)
        rv.addWidget(g5)

        self.fps_label=QLabel("FPS: --")
        self.fps_label.setStyleSheet("color:#555;font-size:13px;")
        self.fps_label.setAlignment(Qt.AlignRight)
        rv.addWidget(self.fps_label)
        rv.addStretch()

        scroll.setWidget(panel)
        lo=QVBoxLayout(parent); lo.setContentsMargins(0,0,0,0); lo.addWidget(scroll)

    def _build_stats_tab(self,parent):
        lo=QVBoxLayout(parent); lo.setSpacing(10); lo.setContentsMargins(8,8,8,8)
        g1=QGroupBox("关键性能指标"); g1l=QVBoxLayout(g1)
        self.stat_frames   =self._info_row(g1l,"总帧数","0")
        self.stat_det_rate =self._info_row(g1l,"人体检测率","0%")
        self.stat_avg_score=self._info_row(g1l,"平均评分","0 分")
        self.stat_max_score=self._info_row(g1l,"最高评分","0 分")
        self.stat_avg_fps  =self._info_row(g1l,"平均帧率","0 FPS")
        self.stat_duration =self._info_row(g1l,"分析时长","0 秒")
        lo.addWidget(g1)
        g2=QGroupBox("运动状态识别分布"); g2l=QVBoxLayout(g2)
        self.state_table=QTableWidget(8,2)
        self.state_table.setHorizontalHeaderLabels(["运动状态","占比"])
        self.state_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.state_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        self.state_table.verticalHeader().setVisible(False)
        self.state_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.state_table.setStyleSheet(
            "QTableWidget{background:#161B22;border:1px solid #30363D;color:#E0E0E0;}"
            "QHeaderView::section{background:#21262D;color:#8B949E;border:none;padding:4px;}"
            "QTableWidget::item{padding:4px;}")
        states=["准备姿态","引拍起始","抛球蓄力","蹬地发力","击球瞬间","随挥跟进","疲劳预警","检测中..."]
        for i,s in enumerate(states):
            self.state_table.setItem(i,0,QTableWidgetItem(s))
            self.state_table.setItem(i,1,QTableWidgetItem("0%"))
        g2l.addWidget(self.state_table)
        lo.addWidget(g2); lo.addStretch()

    def _build_matrix_tab(self,parent):
        """3×6=18种策略参数配置矩阵（对应开题报告核心设计）"""
        lo=QVBoxLayout(parent); lo.setSpacing(10); lo.setContentsMargins(8,8,8,8)

        # 说明
        desc=QLabel("发球策略参数矩阵：3档球速 × 6个落点区域 = 18种参数配置\n"
                     "绿色高亮为当前推荐策略，括号内为建议最低动作评分要求")
        desc.setStyleSheet("color:#8B949E;font-size:14px;padding:4px;")
        desc.setWordWrap(True)
        lo.addWidget(desc)

        # 表格：行=落点区域×6，列=球速×3，+旋转
        g=QGroupBox("3×6 策略参数配置矩阵（含旋转方式）")
        gl=QVBoxLayout(g)

        self.matrix_table=QTableWidget(6,4)
        self.matrix_table.setHorizontalHeaderLabels([
            "落点区域","慢速 60km/h","中速 100km/h","快速 140km/h"])
        self.matrix_table.verticalHeader().setVisible(False)
        self.matrix_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.matrix_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeToContents)
        for c in [1,2,3]:
            self.matrix_table.horizontalHeader().setSectionResizeMode(c,QHeaderView.Stretch)
        self.matrix_table.setStyleSheet(
            "QTableWidget{background:#161B22;border:1px solid #30363D;color:#E0E0E0;font-size:14px;}"
            "QHeaderView::section{background:#21262D;color:#8B949E;border:none;padding:6px;"
            "font-weight:bold;}"
            "QTableWidget::item{padding:6px;}")

        for r,zone in enumerate(ZONES_LIST):
            # 落点区域列
            z_item=QTableWidgetItem(zone)
            z_item.setTextAlignment(Qt.AlignCenter)
            z_item.setFont(QFont("Microsoft YaHei",11,QFont.Bold))
            z_item.setForeground(QColor("#E0E0E0"))
            self.matrix_table.setItem(r,0,z_item)
            # 三档球速列
            for c,speed in enumerate(SPEEDS_LIST):
                spin=SPIN_MAP_18.get((zone,speed),'上旋')
                req =SCORE_REQ.get((zone,speed),0)
                text=f"{spin}\n(≥{req}分)" if req>0 else f"{spin}\n(无要求)"
                item=QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                self.matrix_table.setItem(r,c+1,item)

        self.matrix_table.setMinimumHeight(220)
        gl.addWidget(self.matrix_table)
        lo.addWidget(g)

        # 当前推荐提示
        self.matrix_hint=QLabel("3�6策略参数配置矩阵，系统实时根据动作评分选择最优组合")
        self.matrix_hint.setStyleSheet(
            "color:#1DB88A;font-size:14px;padding:6px;"
            "background:#1A2A24;border-radius:6px;")
        self.matrix_hint.setAlignment(Qt.AlignCenter)
        lo.addWidget(self.matrix_hint)
        lo.addStretch()

    def _highlight_matrix(self, zone, speed):
        """高亮当前推荐策略在矩阵中的位置"""
        # 英文区域名转中文（策略输出英文，矩阵显示中文）
        zone_map = {
            "T-Wide":"T区外角", "Body":"身体正面", "Baseline":"底线外侧",
            "T-Inner":"T区内角", "Center":"中路压制", "Jam":"追身球"
        }
        zone = zone_map.get(zone, zone)
        if zone==self._cur_zone and speed==self._cur_speed: return
        self._cur_zone=zone; self._cur_speed=speed

        # 还原所有单元格颜色
        for r in range(6):
            for c in range(4):
                item=self.matrix_table.item(r,c)
                if item:
                    item.setBackground(QColor("#161B22"))
                    item.setForeground(QColor("#E0E0E0"))

        # 查找并高亮
        try:
            r_idx=ZONES_LIST.index(zone)
            # 球速列映射
            spd_map={'慢速60km/h':1,'中速100km/h':2,'快速140km/h':3}
            # 策略输出的球速格式转换
            speed_key='---'
            if 'Slow' in speed or '60' in speed:   speed_key='慢速60km/h'
            elif 'Mid' in speed or '100' in speed: speed_key='中速100km/h'
            elif 'Fast' in speed or '140' in speed: speed_key='快速140km/h'
            c_idx=spd_map.get(speed_key,0)
            if c_idx>0:
                # 高亮整行（区域列）
                z_item=self.matrix_table.item(r_idx,0)
                if z_item:
                    z_item.setBackground(QColor("#1A2A1A"))
                    z_item.setForeground(QColor("#1DB88A"))
                # 高亮目标单元格
                t_item=self.matrix_table.item(r_idx,c_idx)
                if t_item:
                    t_item.setBackground(QColor("#1DB88A"))
                    t_item.setForeground(QColor("#000000"))
                self.matrix_hint.setText(
                    f"当前推荐：{zone} × {speed_key}  →  "
                    f"{SPIN_MAP_18.get((zone,speed_key),'上旋')}  "
                    f"（评分要求≥{SCORE_REQ.get((zone,speed_key),0)}分）")
        except (ValueError, KeyError):
            pass

    def _info_row(self,layout,label,default):
        row=QHBoxLayout()
        lb=QLabel(label+"："); lb.setStyleSheet("color:#AAA;font-size:14px;"); lb.setFixedWidth(86)
        vl=QLabel(default); vl.setFont(QFont("Microsoft YaHei",15,QFont.Bold))
        vl.setStyleSheet("color:#E0E0E0;"); vl.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        row.addWidget(lb); row.addWidget(vl); row.addStretch()
        layout.addLayout(row); return vl

    def _apply_styles(self):
        self.setStyleSheet("""
            QMainWindow,QWidget{background:#0D1117;color:#E0E0E0;}
            QTabWidget::pane{border:1px solid #30363D;background:#0D1117;}
            QTabBar::tab{background:#161B22;color:#8B949E;padding:8px 16px;
                border:1px solid #30363D;border-bottom:none;border-radius:4px 4px 0 0;}
            QTabBar::tab:selected{background:#21262D;color:#E0E0E0;}
            QGroupBox{border:1px solid #30363D;border-radius:8px;margin-top:8px;
                padding:14px;font-size:15px;font-weight:bold;color:#8B949E;}
            QGroupBox::title{subcontrol-origin:margin;left:10px;padding:0 4px;}
            QPushButton{background:#21262D;color:#E0E0E0;border:1px solid #30363D;
                border-radius:6px;padding:9px 12px;font-size:15px;
                font-family:"Microsoft YaHei";}
            QPushButton:hover{background:#30363D;}
            QPushButton:pressed{background:#161B22;}
            QPushButton:disabled{color:#444;}
            QProgressBar{background:#21262D;border:none;border-radius:3px;}
            QProgressBar::chunk{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #1DB88A,stop:1 #00D4FF);border-radius:3px;}
            QStatusBar{color:#666;font-size:13px;}
            QScrollArea{border:none;background:transparent;}
            QScrollBar:vertical{width:6px;background:#161B22;}
            QScrollBar::handle:vertical{background:#30363D;border-radius:3px;}""")

    def _start_camera(self):
        self._launch(0); self.statusBar().showMessage("摄像头检测中...")

    def _open_file(self):
        path,_=QFileDialog.getOpenFileName(self,"选择视频文件","",
            "视频文件 (*.mp4 *.avi *.mov *.mkv);;所有文件 (*)")
        if path:
            self._launch(path)
            self.statusBar().showMessage(f"正在分析：{os.path.basename(path)}")

    def _launch(self,source):
        self._stop(); self._ui_tick=0
        self.btn_cam.setEnabled(False); self.btn_file.setEnabled(False)
        self.btn_stop.setEnabled(True); self.btn_rec.setEnabled(True)
        self.btn_export.setEnabled(True); self.btn_report.setEnabled(True)
        self.vt=VideoThread(source)
        shot_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)),"screenshots")
        self.vt.set_screenshot_dir(shot_dir)
        self.vt.data_ready.connect(self._on_data)
        self.vt.fps_updated.connect(lambda f:self.fps_label.setText(f"FPS: {f:.1f}"))
        self.vt.finished.connect(self._on_finished)
        self.vt.record_status.connect(self._on_rec_status)
        self.vt.stats_updated.connect(self._on_stats)
        self.vt.screenshot_saved.connect(self._on_screenshot)
        self.vt.start()

    def _stop(self):
        if self.vt and self.vt.isRunning():
            self.vt.stop_recording(); self.vt.stop()
        self.btn_cam.setEnabled(True); self.btn_file.setEnabled(True)
        self.btn_stop.setEnabled(False); self.btn_rec.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.vid_label.setText("请点击【选择视频文件】或【摄像头检测】开始")
        self.vid_label.setPixmap(QPixmap()); self.rec_label.setText("未录制")
        self.statusBar().showMessage("已停止")

    def _on_finished(self):
        self.btn_cam.setEnabled(True); self.btn_file.setEnabled(True)
        self.btn_stop.setEnabled(False); self.btn_rec.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.statusBar().showMessage("✅ 分析完毕 | 可导出CSV或生成训练报告")

    def _start_record(self):
        if self.vt:
            d=os.path.join(os.path.dirname(os.path.abspath(__file__)),"recordings")
            self.vt.start_recording(d)
            self.btn_rec.setEnabled(False); self.btn_save.setEnabled(True)

    def _stop_record(self):
        if self.vt:
            self.vt.stop_recording()
            self.btn_rec.setEnabled(True); self.btn_save.setEnabled(False)

    def _export_stats(self):
        if not self.vt: return
        d=os.path.join(os.path.dirname(os.path.abspath(__file__)),"recordings")
        path=self.vt.export_stats(d)
        QMessageBox.information(self,"导出成功",f"统计数据已保存：\n{path}")

    def _gen_report(self):
        if not self._last_summary:
            QMessageBox.warning(self,"提示","请先运行视频分析再生成报告"); return
        d=os.path.join(os.path.dirname(os.path.abspath(__file__)),"recordings")
        path=self.reporter.generate(self._last_summary,d)
        QMessageBox.information(self,"报告生成成功",
            f"训练分析报告已保存：\n{path}\n\n")

    def _on_rec_status(self,msg):
        self.rec_label.setText(msg)
        self.rec_label.setStyleSheet(
            "color:#E03A3A;font-size:14px;" if "Recording" in msg
            else "color:#1DB88A;font-size:14px;")
        self.statusBar().showMessage(msg)

    def _on_screenshot(self,path):
        self.screenshot_label.setText(f"✅ 已保存截图：{os.path.basename(path)}")
        self.screenshot_label.setStyleSheet("color:#1DB88A;font-size:13px;")

    def _on_stats(self,summary):
        self._last_summary=summary
        self.stat_frames.setText(str(summary['total_frames']))
        self.stat_det_rate.setText(f"{summary['detection_rate']}%")
        self.stat_avg_score.setText(f"{summary['avg_score']} 分")
        self.stat_max_score.setText(f"{summary['max_score']} 分")
        self.stat_avg_fps.setText(f"{summary['avg_fps']} FPS")
        self.stat_duration.setText(f"{summary['duration_sec']} 秒")
        states=["准备姿态","引拍起始","抛球蓄力","蹬地发力","击球瞬间","随挥跟进","疲劳预警","检测中..."]
        pct=summary.get('state_pct',{})
        for i,s in enumerate(states):
            p2=pct.get(s,0); item=QTableWidgetItem(f"{p2}%")
            item.setTextAlignment(Qt.AlignCenter)
            if p2>20: item.setForeground(QColor(STATE_COLORS.get(s,"#E0E0E0")))
            self.state_table.setItem(i,1,item)

    def _on_data(self,raw,h,w,state,score,angles,strat,delta_g,vg=0.0):
        img=np.frombuffer(raw,dtype=np.uint8).reshape((h,w,3))
        qi=QImage(img.data,w,h,3*w,QImage.Format_BGR888)
        pix=QPixmap.fromImage(qi).scaled(
            self.vid_label.width(),self.vid_label.height(),
            Qt.KeepAspectRatio,Qt.SmoothTransformation)
        self.vid_label.setPixmap(pix)

        self._ui_tick+=1
        if self._ui_tick%5!=0: return

        if state!="检测中...": self.score_chart.add(score)
        color=STATE_COLORS.get(state,"#666")
        self.state_label.setText(state)
        self.state_label.setStyleSheet(
            f"color:{color};background:#1A1A1A;border-radius:8px;"
            f"padding:8px;border:1px solid {color}44;")
        self.score_label.setText(f"动作评分：{score} 分")
        self.score_bar.setValue(score)

        for key,(vl,bar) in self.angle_widgets.items():
            v=angles.get(key)
            if v is not None: vl.setText(f"{v:.1f} °"); bar.setValue(int(min(180,max(0,v))))
            else: vl.setText("--- °")

        dgx,dgy=delta_g
        self.cog_x_label.setText(f"{dgx:+.3f}")
        self.cog_y_label.setText(f"{dgy:+.3f}")
        self.cog_vg_label.setText(f"{vg:.3f}")
        self.cog_bar_x.setValue(int(np.clip(dgx*200,-100,100)))

        zone,speed,spin,reason=strat
        self.zone_lbl.setText(zone); self.speed_lbl.setText(speed)
        self.spin_lbl.setText(spin); self.reason_lbl.setText(reason)
        self.court.set_zone(zone)
        self.robot_panel.update_command(zone,speed,spin)
        # 同步高亮策略矩阵
        self._highlight_matrix(zone,speed)

    def closeEvent(self,e):
        self._stop(); e.accept()


if __name__=="__main__":
    app=QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei",11))
    win=MainWindow(); win.show()
    sys.exit(app.exec_())