import os

# ==========================================
# 1. 路径配置模块 (确保跨电脑运行的关键)
# ==========================================
# 动态获取当前文件所在的根目录，所有路径均以此为基准
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 数据与模型文件夹的相对路径
DATA_DIR = os.path.join(BASE_DIR, 'data')
MODEL_DIR = os.path.join(BASE_DIR, 'models')

# 确保文件夹存在，不存在则自动创建（防止初次运行报错）
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)


# ==========================================
# 2. 场站基础参数 (硬件规格)
# ==========================================
STATION_CONFIG = {
    "PILE_COUNT": 20,              # 充电桩总数
    "ROWS": 2,                     # 分 2 排布局 (用于后续 UI 视觉渲染)
    "MAX_PILE_POWER": 6.6,         # 单桩最大充电功率 (kW)
    "MIN_PILE_POWER": 1.0,         # 单桩最小充电功率 (kW) - 涓流保底
    "TRANSFORMER_LIMIT": 200.0     # 变压器额定总功率上限 (kW)
}


# ==========================================
# 3. 电价参数 (商业规则)
# ==========================================
# 定义 24 小时价格表 (下标 0 代表 00:00-01:00)
# 峰段 (7-9, 17-19): 1.2元 | 平段 (9-17): 0.8元 | 谷段 (19-次日7): 0.3元
PRICE_TABLE = []
for hour in range(24):
    if 7 <= hour < 9 or 17 <= hour < 19:
        PRICE_TABLE.append(1.2)
    elif 9 <= hour < 17:
        PRICE_TABLE.append(0.8)
    else:
        PRICE_TABLE.append(0.3)


# ==========================================
# 4. 车辆基础参数与调度逻辑
# ==========================================
EV_CONFIG = {
    "BATTERY_CAPACITY": 60.0,      # 默认电池额定容量 (kWh)
    
    # 优先级判定阈值 (用于差异化功率分配逻辑)
    "PRIORITY_THRESHOLD": {
        "SOC_CRITICAL": 30.0,      # SOC 低于 30% 判定为高优先级 (紧急补电)
        "TIME_CRITICAL": 2.0,      # 剩余停留时间少于 2h 判定为高优先级
        "SOC_SATISFIED": 85.0      # SOC 高于 85% 判定为低优先级 (可以随时停充/让步)
    }
}

# 优先级标签定义
PRIORITY_LEVELS = {
    "HIGH": "🔥 高优先级 (急需/低电量)",
    "MEDIUM": "⚡ 中优先级 (正常调度)",
    "LOW": "💤 低优先级 (电量充裕)"
}