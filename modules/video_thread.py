# ============================================================
#  video_thread.py v6 - 全英文OSD，无中文乱码
# ============================================================

import cv2
import numpy as np
import mediapipe as mp
import os
from datetime import datetime
from PyQt5.QtCore import QObject, pyqtSignal, QTimer
from .analyzer import MotionAnalyzer
from .strategy import StrategyEngine
from .stats import StatsCollector

mp_pose    = mp.solutions.pose
mp_drawing = mp.solutions.drawing_utils

# 状态英文映射（OpenCV不支持中文，全部用英文）
STATE_EN = {
    "准备姿态":"Ready",    "引拍起始":"Backswing",
    "抛球蓄力":"Toss",     "蹬地发力":"Drive",
    "击球瞬间":"Contact",  "随挥跟进":"Follow",
    "疲劳预警":"FATIGUE",  "检测中...":"Detecting",
}

STATE_BGR = {
    "准备姿态":(138,184,26),  "引拍起始":(232,107,155),
    "抛球蓄力":(23,168,230),  "蹬地发力":(58,109,224),
    "击球瞬间":(110,196,41),  "随挥跟进":(224,168,58),
    "疲劳预警":(58,58,224),   "检测中...":(128,128,128),
}


def put_text(img, text, x, y, scale=0.55, color=(255,255,255), thickness=1):
    cv2.putText(img, text, (x,y), cv2.FONT_HERSHEY_SIMPLEX,
                scale, color, thickness, cv2.LINE_AA)


def draw_bar(img, x, y, w, h, value, max_val, color=(26,184,138)):
    cv2.rectangle(img,(x,y),(x+w,y+h),(50,50,50),-1)
    fill=int(w*min(max(value,0),max_val)/max_val)
    if fill>0: cv2.rectangle(img,(x,y),(x+fill,y+h),color,-1)


class VideoThread(QObject):
    data_ready    = pyqtSignal(bytes, int, int, str, int, dict, tuple, tuple, float)
    fps_updated   = pyqtSignal(float)
    finished      = pyqtSignal()
    record_status = pyqtSignal(str)
    stats_updated = pyqtSignal(dict)
    screenshot_saved = pyqtSignal(str)

    def __init__(self, source=0):
        super().__init__()
        self.source      = source
        self.cap         = None
        self.pose        = None
        self.analyzer    = MotionAnalyzer()
        self.strategy    = StrategyEngine()
        self.stats       = StatsCollector()
        self.timer       = QTimer()
        self.timer.timeout.connect(self._process_frame)
        self._frame_count    = 0
        self._writer         = None
        self._recording      = False
        self._save_path      = None
        self._video_fps      = 30
        self._cur_fps        = 0
        self._last_state     = ""
        self._screenshot_dir = ""
        import time; self._last_time = time.time()

    def start(self):
        self.cap  = cv2.VideoCapture(self.source)
        self.pose = mp_pose.Pose(
            static_image_mode=False, model_complexity=1,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self._video_fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        self.timer.start(max(1, int(1000/self._video_fps)))

    def set_screenshot_dir(self, d):
        self._screenshot_dir = d
        os.makedirs(d, exist_ok=True)

    def start_recording(self, save_dir=""):
        if self._recording: return
        os.makedirs(save_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._save_path = os.path.join(save_dir, f"tennis_analysis_{ts}.mp4")
        ret, test_frame = self.cap.read()
        if not ret: return
        vh, vw = test_frame.shape[:2]
        self.cap.set(cv2.CAP_PROP_POS_FRAMES,
                     self.cap.get(cv2.CAP_PROP_POS_FRAMES)-1)
        self._rec_size = (vw+360, vh)
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        self._writer    = cv2.VideoWriter(self._save_path, fourcc, self._video_fps, self._rec_size)
        self._recording = True
        self.stats.reset()
        self.record_status.emit("Recording...")

    def stop_recording(self):
        if not self._recording: return
        self._recording = False
        if self._writer: self._writer.release(); self._writer = None
        self.record_status.emit(f"Saved: {os.path.basename(self._save_path)}")

    def export_stats(self, save_dir):
        return self.stats.export_csv(save_dir)

    def _annotate_angles(self, frame, landmarks, angles):
        """在关节旁标注角度数值（纯英文/数字，无乱码）"""
        if not landmarks: return frame
        h, w = frame.shape[:2]
        P = mp_pose.PoseLandmark

        def lm_px(idx):
            lm = landmarks.landmark[idx]
            return int(lm.x*w), int(lm.y*h)

        annotations = [
            (P.RIGHT_ELBOW,    'r_elbow',     8, -8),
            (P.LEFT_ELBOW,     'l_elbow',   -70, -8),
            (P.RIGHT_KNEE,     'r_knee',      8, -8),
            (P.LEFT_KNEE,      'l_knee',    -70, -8),
            (P.RIGHT_SHOULDER, 'r_shoulder',  8, -8),
        ]
        for lm_idx, key, ox, oy in annotations:
            v = angles.get(key)
            if v is None: continue
            px, py = lm_px(lm_idx)
            tx, ty = px+ox, py+oy
            text = f"{v:.0f}d"
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
            cv2.rectangle(frame, (tx-2, ty-th-2), (tx+tw+2, ty+2), (0,0,0), -1)
            put_text(frame, text, tx, ty, 0.48, (0,255,180), 1)
        return frame

    def _auto_screenshot(self, frame, state):
        if (state == "击球瞬间" and
                self._last_state != "击球瞬间" and
                self._screenshot_dir):
            ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self._screenshot_dir, f"contact_{ts}.jpg")
            cv2.imwrite(path, frame)
            self.screenshot_saved.emit(path)

    def _make_panel(self, h, state, score, angles, strat, delta_g):
        panel = np.zeros((h,360,3), dtype=np.uint8); panel[:]=(22,27,34)
        x0=14; y=28
        color = STATE_BGR.get(state,(128,128,128))
        state_label = STATE_EN.get(state, state)   # 英文标签

        put_text(panel,"Current State",x0,y,0.46,(139,148,158)); y+=20
        cv2.rectangle(panel,(x0,y),(346,y+42),(26,26,26),-1)
        cv2.rectangle(panel,(x0,y),(346,y+42),color,1)
        put_text(panel, state_label, x0+8, y+28, 0.85, color, 2); y+=52
        put_text(panel,f"Score: {score} pts",x0,y,0.56,(200,200,200)); y+=18
        draw_bar(panel,x0,y,332,7,score,100,color); y+=20

        cv2.line(panel,(x0,y),(346,y),(48,54,61),1); y+=10
        put_text(panel,"Joint Angles",x0,y,0.46,(139,148,158)); y+=18
        for key,label in [('r_elbow','R.Elbow'),('l_elbow','L.Elbow'),
                           ('r_knee','R.Knee'),('l_knee','L.Knee'),
                           ('r_shoulder','R.Shoulder'),('trunk','Trunk')]:
            v=angles.get(key); vs=f"{v:.1f}d" if v else "---"
            put_text(panel,f"{label:<12}{vs:>7}",x0,y,0.5,(180,180,180)); y+=5
            draw_bar(panel,x0,y,332,4,v or 0,180,(26,184,138)); y+=13

        cv2.line(panel,(x0,y),(346,y),(48,54,61),1); y+=10
        put_text(panel,"COG Shift",x0,y,0.46,(139,148,158)); y+=18
        dgx,dgy=delta_g
        put_text(panel,f"H: {dgx:+.3f}  V: {dgy:+.3f}",x0,y,0.5,(180,180,180)); y+=10
        mid=x0+166; bw=166
        cv2.rectangle(panel,(x0,y),(x0+332,y+5),(50,50,50),-1)
        sp=int(np.clip(dgx*400,-bw,bw))
        if sp>0: cv2.rectangle(panel,(mid,y),(mid+sp,y+5),(58,109,224),-1)
        elif sp<0: cv2.rectangle(panel,(mid+sp,y),(mid,y+5),(224,109,58),-1)
        cv2.line(panel,(mid,y-1),(mid,y+6),(200,200,200),1); y+=18

        cv2.line(panel,(x0,y),(346,y),(48,54,61),1); y+=10
        put_text(panel,"Serving Strategy",x0,y,0.46,(139,148,158)); y+=18
        zone,speed,spin,reason=strat
        put_text(panel,f"Zone : {zone}",x0,y,0.55,(26,196,138),1); y+=20
        put_text(panel,f"Speed: {speed}",x0,y,0.5,(180,180,180)); y+=18
        put_text(panel,f"Spin : {spin}",x0,y,0.5,(180,180,180)); y+=18
        for line in [reason[i:i+42] for i in range(0,len(reason),42)][:2]:
            put_text(panel,line,x0,y,0.42,(120,120,120)); y+=15

        cv2.line(panel,(x0,y),(346,y),(48,54,61),1); y+=10
        put_text(panel,"Stats",x0,y,0.46,(139,148,158)); y+=18
        s=self.stats.get_summary()
        put_text(panel,f"Frames:{s['total_frames']}  FPS:{s['avg_fps']}",x0,y,0.46,(160,160,160)); y+=16
        put_text(panel,f"Detect:{s['detection_rate']}%  Avg:{s['avg_score']}pts",x0,y,0.46,(160,160,160))

        if self._recording:
            cv2.circle(panel,(336,14),8,(0,0,220),-1)
            put_text(panel,"REC",300,20,0.5,(0,0,220))
        return panel

    def _process_frame(self):
        import time
        if not self.cap or not self.cap.isOpened(): return
        ret, frame = self.cap.read()
        if not ret:
            self.stop_recording(); self.stop(); self.finished.emit(); return

        self._frame_count+=1
        if self._frame_count%30==0:
            now=time.time()
            self._cur_fps=30/(now-self._last_time+1e-9)
            self.fps_updated.emit(self._cur_fps)
            self._last_time=now
            self.stats_updated.emit(self.stats.get_summary())

        rgb     = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(rgb)

        state="Detecting"; score=0; angles={}
        strat_data=('---','---','---','Detecting...'); delta_g=(0.0,0.0); vg=0.0

        if results.pose_landmarks:
            mp_drawing.draw_landmarks(
                frame, results.pose_landmarks, mp_pose.POSE_CONNECTIONS,
                mp_drawing.DrawingSpec(color=(0,255,180),thickness=2,circle_radius=3),
                mp_drawing.DrawingSpec(color=(255,255,255),thickness=2))

            lm_list = results.pose_landmarks.landmark
            result  = self.analyzer.analyze(lm_list)
            state_cn = result['state']          # 中文状态（供PyQt5界面用）
            score    = result['score']
            angles   = result['angles']
            delta_g  = result['delta_g']
            vg       = result.get('vg', 0.0)
            strat_data = self.strategy.generate(state_cn, score)

            # OpenCV画面上用英文
            state_display = STATE_EN.get(state_cn, state_cn)
            frame = self._annotate_angles(frame, results.pose_landmarks, angles)
            self._auto_screenshot(frame, state_cn)

            # 左上角状态（纯英文）
            color_bgr = STATE_BGR.get(state_cn,(128,128,128))
            cv2.rectangle(frame,(8,8),(300,50),(0,0,0),-1)
            put_text(frame, f"{state_display} {score}pts", 14, 36, 0.75, color_bgr, 2)

            self._last_state = state_cn
            self.stats.record(state_cn, score, angles, self._cur_fps)

            if self._recording and self._writer:
                panel = self._make_panel(frame.shape[0], state_cn, score, angles, strat_data, delta_g)
                self._writer.write(np.hstack([frame, panel]))

            frame = np.ascontiguousarray(frame)
            h,w,_ = frame.shape
            self.data_ready.emit(frame.tobytes(),h,w, state_cn, score, angles, strat_data, delta_g, float(vg))
            return

        # 未检测到人
        cv2.rectangle(frame,(8,8),(240,50),(0,0,0),-1)
        put_text(frame,"Detecting...", 14, 36, 0.75, (128,128,128), 2)
        self.stats.record("检测中...", 0, {}, self._cur_fps)

        frame = np.ascontiguousarray(frame)
        h,w,_ = frame.shape
        self.data_ready.emit(frame.tobytes(),h,w,"检测中...",0,{},('---','---','---','Detecting...'),(0.0,0.0),0.0)

    def stop(self):
        self.timer.stop()
        if self.cap:  self.cap.release();  self.cap  = None
        if self.pose: self.pose.close();   self.pose = None

    def isRunning(self): return self.timer.isActive()
    def wait(self): pass