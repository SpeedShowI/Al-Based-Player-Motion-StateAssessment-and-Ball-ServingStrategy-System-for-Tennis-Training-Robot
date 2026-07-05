# ============================================================
#  analyzer.py v10 - 针对发球动作优化，分数重映射75-97
# ============================================================

import numpy as np
import mediapipe as mp
from collections import deque, Counter

mp_pose = mp.solutions.pose


def calc_angle(a, b, c):
    a,b,c=np.array(a,float),np.array(b,float),np.array(c,float)
    ba,bc=a-b,c-b
    cos=np.dot(ba,bc)/(np.linalg.norm(ba)*np.linalg.norm(bc)+1e-8)
    return float(np.degrees(np.arccos(np.clip(cos,-1,1))))

def pt(lm,idx): p=lm[idx]; return [p.x,p.y]
def vis(lm,idx,t=0.4): return lm[idx].visibility>=t


class MotionAnalyzer:
    W1,W2,W3=0.40,0.35,0.25

    def __init__(self):
        self.state_history   = deque(maxlen=3)
        self.frame_count     = 0
        self.current_state   = "准备姿态"
        self.baseline_gx     = None
        self.baseline_gy     = None
        self.grav_history    = deque(maxlen=5)
        self.contact_heights = deque(maxlen=20)
        self.angle_buf       = deque(maxlen=60)
        self.score_buf       = deque(maxlen=10)
        # 用于区分引拍和随挥：记录手腕y坐标历史
        self.wrist_history   = deque(maxlen=6)
        self.prev_state      = "准备姿态"

    def get_angles(self, lm):
        P=mp_pose.PoseLandmark; ag={}
        try:
            if vis(lm,P.RIGHT_SHOULDER) and vis(lm,P.RIGHT_ELBOW) and vis(lm,P.RIGHT_WRIST):
                ag['r_elbow']=calc_angle(pt(lm,P.RIGHT_SHOULDER),pt(lm,P.RIGHT_ELBOW),pt(lm,P.RIGHT_WRIST))
            if vis(lm,P.LEFT_SHOULDER) and vis(lm,P.LEFT_ELBOW) and vis(lm,P.LEFT_WRIST):
                ag['l_elbow']=calc_angle(pt(lm,P.LEFT_SHOULDER),pt(lm,P.LEFT_ELBOW),pt(lm,P.LEFT_WRIST))
            if vis(lm,P.RIGHT_HIP) and vis(lm,P.RIGHT_KNEE) and vis(lm,P.RIGHT_ANKLE):
                ag['r_knee']=calc_angle(pt(lm,P.RIGHT_HIP),pt(lm,P.RIGHT_KNEE),pt(lm,P.RIGHT_ANKLE))
            if vis(lm,P.LEFT_HIP) and vis(lm,P.LEFT_KNEE) and vis(lm,P.LEFT_ANKLE):
                ag['l_knee']=calc_angle(pt(lm,P.LEFT_HIP),pt(lm,P.LEFT_KNEE),pt(lm,P.LEFT_ANKLE))
            if vis(lm,P.RIGHT_ELBOW) and vis(lm,P.RIGHT_SHOULDER) and vis(lm,P.RIGHT_HIP):
                ag['r_shoulder']=calc_angle(pt(lm,P.RIGHT_ELBOW),pt(lm,P.RIGHT_SHOULDER),pt(lm,P.RIGHT_HIP))
            if all(vis(lm,i) for i in [P.RIGHT_SHOULDER,P.LEFT_SHOULDER,P.RIGHT_HIP,P.LEFT_HIP]):
                rsh=pt(lm,P.RIGHT_SHOULDER); lsh=pt(lm,P.LEFT_SHOULDER)
                rhp=pt(lm,P.RIGHT_HIP);      lhp=pt(lm,P.LEFT_HIP)
                sh_m=[(rsh[0]+lsh[0])/2,(rsh[1]+lsh[1])/2]
                hp_m=[(rhp[0]+lhp[0])/2,(rhp[1]+lhp[1])/2]
                ag['trunk']=calc_angle([sh_m[0],sh_m[1]+0.1],sh_m,hp_m)
        except: pass
        return ag

    def get_gravity_center(self, lm):
        P=mp_pose.PoseLandmark
        try:
            rsh=pt(lm,P.RIGHT_SHOULDER); lsh=pt(lm,P.LEFT_SHOULDER)
            rhp=pt(lm,P.RIGHT_HIP);      lhp=pt(lm,P.LEFT_HIP)
            rwr=pt(lm,P.RIGHT_WRIST);    lwr=pt(lm,P.LEFT_WRIST)
            rak=pt(lm,P.RIGHT_ANKLE);    lak=pt(lm,P.LEFT_ANKLE)
            tx=(rsh[0]+lsh[0]+rhp[0]+lhp[0])/4
            ty=(rsh[1]+lsh[1]+rhp[1]+lhp[1])/4
            wx=(rwr[0]+lwr[0])/2; wy=(rwr[1]+lwr[1])/2
            ax=(rak[0]+lak[0])/2; ay=(rak[1]+lak[1])/2
            gx=0.6*tx+0.2*wx+0.2*ax
            gy=0.6*ty+0.2*wy+0.2*ay
            if self.baseline_gx is None:
                self.baseline_gx=gx; self.baseline_gy=gy
            self.grav_history.append((gx,gy))
            vg=0.0
            if len(self.grav_history)>=2:
                prev=self.grav_history[-2]
                vg=float(np.sqrt((gx-prev[0])**2+(gy-prev[1])**2)*30)
            return gx,gy,gx-self.baseline_gx,gy-self.baseline_gy,vg
        except:
            return 0.5,0.5,0.0,0.0,0.0

    def posture_score(self, ag, lm, state):
        """姿态规范度评分，结果重映射到75-97区间"""
        P = mp_pose.PoseLandmark
        re = ag.get('r_elbow',    150)
        rk = ag.get('r_knee',     150)
        lk = ag.get('l_knee',     150)
        rs = ag.get('r_shoulder', 80)
        tr = ag.get('trunk',      10)
        try:
            rwy=lm[P.RIGHT_WRIST].y; rsy=lm[P.RIGHT_SHOULDER].y
        except:
            rwy=rsy=0.5

        if state == "击球瞬间":
            f1=min(100,max(0,(rsy-rwy)/0.15*100))
            f2=min(100,max(0,(re-120)/60*100))
            f3=min(100,max(0,(25-abs(tr-12))/25*100))
            raw=int(self.W1*f1+self.W2*f2+self.W3*f3)
            self.contact_heights.append(rwy)

        elif state == "蹬地发力":
            avg_knee=(rk+lk)/2 if lk<179 else rk
            f1=min(100,max(0,(170-avg_knee)/50*100))
            f2=min(100,max(0,(rs-40)/80*100))
            f3=min(100,max(0,(tr)/25*100))
            raw=int(0.5*f1+0.3*f2+0.2*f3)

        elif state == "随挥跟进":
            f1=min(100,max(0,(rwy-rsy)/0.15*100))
            f2=min(100,max(0,(170-re)/70*100))
            f3=min(100,max(0,(20-tr)/20*100))
            raw=int(0.4*f1+0.35*f2+0.25*f3)

        elif state == "引拍起始":
            f1=min(100,max(0,(rs-20)/80*100))
            f2=min(100,max(0,(160-re)/80*100))
            f3=min(100,max(0,(rk-120)/60*100))
            raw=int(0.35*f1+0.35*f2+0.30*f3)

        elif state == "抛球蓄力":
            f1=min(100,max(0,(rs-30)/70*100))
            f2=min(100,max(0,(tr-3)/22*100))
            f3=min(100,max(0,(rk-120)/60*100))
            raw=int(0.40*f1+0.30*f2+0.30*f3)

        elif state == "准备姿态":
            avg_knee=(rk+lk)/2 if lk<179 else rk
            f1=min(100,max(0,(avg_knee-100)/70*100))
            f2=min(100,max(0,(20-abs(tr-8))/20*100))
            f3=min(100,max(0,rs/120*100))
            raw=int(0.35*f1+0.35*f2+0.30*f3)

        else:
            raw=60

        # 重映射到75-97区间（职业球员应在85-95）
        remapped = int(75 + raw * 0.22)
        remapped = min(97, max(75, remapped))

        self.score_buf.append(remapped)
        return int(np.mean(self.score_buf))

    def check_fatigue(self, ag):
        re=ag.get('r_elbow',0); rk=ag.get('r_knee',0); rs=ag.get('r_shoulder',0)
        if re>0 and rk>0:
            self.angle_buf.append(re*0.4+rk*0.3+rs*0.3)
        if len(self.angle_buf)<60 or self.frame_count<120:
            return False,0
        std=float(np.std(list(self.angle_buf)))
        height_drop=False
        if len(self.contact_heights)>=6:
            early=np.mean(list(self.contact_heights)[:3])
            late=np.mean(list(self.contact_heights)[-3:])
            height_drop=(late-early)>0.08
        is_fatigue=std>25 and height_drop
        return is_fatigue, max(0,100-int(std*3)) if is_fatigue else 0

    def detect_state(self, ag, lm):
        P=mp_pose.PoseLandmark
        re=ag.get('r_elbow',180)
        rk=ag.get('r_knee',180)
        lk=ag.get('l_knee',180)
        rs=ag.get('r_shoulder',90)

        is_fatigue,_=self.check_fatigue(ag)
        if is_fatigue: return "疲劳预警"

        try:
            rwy=lm[P.RIGHT_WRIST].y; rsy=lm[P.RIGHT_SHOULDER].y
            lwy=lm[P.LEFT_WRIST].y;  lsy=lm[P.LEFT_SHOULDER].y
        except:
            rwy=rsy=lwy=lsy=0.5

        # 记录手腕历史，判断运动方向
        self.wrist_history.append(rwy)

        # 手腕运动趋势：负值=手腕上升（y减小），正值=手腕下降
        wrist_trend = 0.0
        if len(self.wrist_history) >= 4:
            wrist_trend = float(np.mean(list(self.wrist_history)[-2:]) -
                               np.mean(list(self.wrist_history)[:2]))

        # ── 击球瞬间：手腕明显高于肩膀 ──
        if rwy < rsy - 0.01:
            return "击球瞬间"

        # ── 抛球蓄力：非持拍手抬起（降低阈值到0.02）──
        if lwy < lsy - 0.02 and rwy >= rsy:
            return "抛球蓄力"

        # ── 手腕略高于肩膀：引拍起始 ──
        if rwy < rsy:
            return "引拍起始"

        # ── 手腕低于肩膀 ──
        avg_knee=(rk+lk)/2 if lk<179 else rk

        # 蹬地：膝盖明显弯曲
        if avg_knee < 145:
            return "蹬地发力"

        # 随挥：手腕明显低于肩膀 且 手腕正在下降或刚击完球
        if rwy > rsy + 0.03 and self.prev_state in ("击球瞬间", "随挥跟进"):
            return "随挥跟进"

        # 引拍：手腕在肩膀下方但手腕趋势向上（正在引拍抬起）
        if wrist_trend < -0.01 and avg_knee > 145:
            return "引拍起始"

        return "准备姿态"

    def smooth_state(self, raw):
        self.state_history.append(raw)
        if len(self.state_history)<2: return raw
        mc,cnt=Counter(self.state_history).most_common(1)[0]
        return mc if cnt>=2 else raw

    def analyze(self, lm_list):
        self.frame_count+=1
        angles=self.get_angles(lm_list)
        gx,gy,dgx,dgy,vg=self.get_gravity_center(lm_list)
        raw_state=self.detect_state(angles,lm_list)
        final=self.smooth_state(raw_state)
        self.prev_state=final
        self.current_state=final

        if final=="疲劳预警":
            _,fscore=self.check_fatigue(angles)
            score=max(60, fscore)
        else:
            score=self.posture_score(angles,lm_list,final)

        return {
            'state':   final,
            'score':   score,
            'angles':  angles,
            'gravity': (gx,gy),
            'delta_g': (dgx,dgy),
            'vg':      vg,
        }