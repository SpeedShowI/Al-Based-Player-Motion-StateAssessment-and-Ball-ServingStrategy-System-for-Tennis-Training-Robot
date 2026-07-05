# ============================================================
#  strategy.py - 发球策略决策模块（全英文，兼容OpenCV录制）
# ============================================================


class StrategyEngine:
    ZONES = {
        'T-Wide':    {'攻击性': 0.9, '稳定性': 0.5, '适用评分': 75},
        'Body':      {'攻击性': 0.6, '稳定性': 0.8, '适用评分': 50},
        'Baseline':  {'攻击性': 0.7, '稳定性': 0.6, '适用评分': 65},
        'T-Inner':   {'攻击性': 0.8, '稳定性': 0.6, '适用评分': 70},
        'Center':    {'攻击性': 0.5, '稳定性': 0.9, '适用评分': 40},
        'Jam':       {'攻击性': 0.7, '稳定性': 0.7, '适用评分': 60},
    }

    SPEEDS = {
        'Slow(60km/h)':   {'强度': 0.3, '适用评分': 0},
        'Mid(100km/h)':   {'强度': 0.6, '适用评分': 50},
        'Fast(140km/h)':  {'强度': 1.0, '适用评分': 75},
    }

    SPINS = ['Topspin', 'Sidespin', 'Flat']

    def _weighted_score(self, zone_name, speed_name, player_score, fatigue_level):
        W_ATTACK = 0.40
        W_STABLE = 0.35
        W_MATCH  = 0.25
        zone  = self.ZONES[zone_name]
        speed = self.SPEEDS[speed_name]
        if fatigue_level > 0.5:
            w_attack = W_ATTACK * (1 - fatigue_level * 0.5)
            w_stable = W_STABLE + W_ATTACK * fatigue_level * 0.5
        else:
            w_attack = W_ATTACK
            w_stable = W_STABLE
        match_zone  = 1.0 - abs(player_score - zone['适用评分']) / 100
        match_speed = 1.0 - abs(player_score - speed['适用评分']) / 100
        return (w_attack * zone['攻击性'] +
                w_stable * zone['稳定性'] +
                W_MATCH  * (match_zone + match_speed) / 2)

    def generate(self, state: str, score: int) -> tuple:
        fatigue_level = 0.8 if state == "疲劳预警" else 0.0

        if state == "疲劳预警":
            return ('Center', 'Slow(60km/h)', 'Topspin',
                    'FATIGUE! Reduce intensity, focus on stable placement')

        if state == "检测中...":
            return ('---', '---', '---', 'Detecting...')

        best_zone  = 'Center'
        best_speed = 'Slow(60km/h)'
        best_val   = -1
        for zone_name in self.ZONES:
            for speed_name in self.SPEEDS:
                val = self._weighted_score(zone_name, speed_name, score, fatigue_level)
                if val > best_val:
                    best_val   = val
                    best_zone  = zone_name
                    best_speed = speed_name

        if score > 75:
            spin = 'Flat'
        elif score > 55:
            spin = 'Sidespin'
        else:
            spin = 'Topspin'

        reason = self._make_reason(state, score, best_zone, best_speed, spin)
        return (best_zone, best_speed, spin, reason)

    def _make_reason(self, state, score, zone, speed, spin):
        state_map = {
            "击球瞬间": "Contact", "准备姿态": "Ready",
            "蹬地发力": "Drive",   "抛球蓄力": "Toss",
            "引拍起始": "Backswing","随挥跟进": "Follow"
        }
        s = state_map.get(state, state)
        if state == "击球瞬间" and score > 75:
            return f'Excellent contact({score}pts)! Go {zone}+{speed}'
        if state == "击球瞬间":
            return f'Contact score {score}pts, try {zone} to improve rhythm'
        if state == "准备姿态" and score > 80:
            return f'Stable stance({score}pts), practice {zone} {spin}'
        if state == "蹬地发力" and score < 60:
            return f'Weak drive({score}pts), use {speed} conservative serve'
        if state == "蹬地发力":
            return f'Good drive({score}pts), try {zone} for faster pace'
        return f'Score {score}pts -> {zone} | {speed} | {spin}'