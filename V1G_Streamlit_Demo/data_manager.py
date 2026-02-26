import os
import pandas as pd
import numpy as np
import random
import streamlit as st
from config import EV_CONFIG, PRICE_TABLE, DATA_DIR

# ==========================================
# 1. 外部数据加载逻辑 (CSV 兼容层)
# ==========================================
def load_from_csv(file_name="training_data.csv"):
    """
    尝试从 data 文件夹读取外部 CSV 数据
    """
    file_path = os.path.join(DATA_DIR, file_name)
    
    if os.path.exists(file_path):
        try:
            df = pd.read_csv(file_path)
            vehicles = []
            for i, row in df.head(50).iterrows(): 
                vehicles.append({
                    "id": f"CSV-{i}",
                    "arr_h": float(row.get('Arr_H', 8.0)), 
                    "dep_h": float(row.get('Dep_H', 18.0)),
                    "soc_start": float(row.get('SoC_Start_PCT', 30.0)),
                    "soc_end": float(row.get('SoC_End_PCT', 90.0)),
                    "priority": "MEDIUM", 
                    "p_max": 6.6
                })
            return vehicles
        except Exception as e:
            st.error(f"读取 CSV 失败: {e}")
            return None
    return None

# ==========================================
# 2. 内置场景生成逻辑 (基础生成器)
# ==========================================
def generate_synthetic_vehicles(count, arrival_peak, stay_avg, soc_avg):
    vehicles = []
    for i in range(count):
        arr_h = max(0, min(23, int(np.random.normal(arrival_peak, 2.0))))
        stay_duration = max(1.0, np.random.normal(stay_avg, 1.5))
        soc_start = max(5.0, min(80.0, np.random.normal(soc_avg, 15.0)))
        
        vehicles.append({
            "id": f"EV-{1000 + i}",
            "arr_h": float(arr_h),
            "dep_h": float(arr_h + stay_duration),
            "soc_start": float(soc_start),
            "soc_end": 100.0,
            "priority": "MEDIUM",
            "p_max": 6.6
        })
    return vehicles

# ==========================================
# 3. 统一标准化接口 (支持混合模式与精细化场景)
# ==========================================
def load_scenario(scenario_name):
    base_price = list(PRICE_TABLE)
    
    # ---------------- 外部 CSV 模式 ----------------
    if "外部数据" in scenario_name:
        csv_vehicles = load_from_csv()
        if csv_vehicles:
            return {
                "desc": "正在运行外部导入的真实数据集。",
                "limit": 200.0,
                "prices": base_price,
                "vehicles": csv_vehicles
            }
        else:
            st.warning("未检测到外部数据文件，自动切换至内置场景 A。")
            scenario_name = "场景 A：常规工作日 (均衡模式)"
    
    # ---------------- 场景 A：常规工作日 ----------------
    if scenario_name == "场景 A：常规工作日 (均衡模式)":
        return {
            "desc": "模拟场站日常运行。早高峰到达，电价保持标准峰谷分布。",
            "limit": 200.0,
            "prices": base_price,
            "vehicles": generate_synthetic_vehicles(count=40, arrival_peak=8.5, stay_avg=8.0, soc_avg=45.0)
        }
        
    # ---------------- 场景 B：电网限电 ----------------
    elif scenario_name == "场景 B：电网限电 (安全挑战)":
        custom_price = [p * 1.5 for p in base_price] 
        return {
            "desc": "模拟突发限电 (仅100kW)。测试极度匮乏下的保供调度。",
            "limit": 100.0,
            "prices": custom_price,
            "vehicles": generate_synthetic_vehicles(count=55, arrival_peak=10.0, stay_avg=4.0, soc_avg=35.0)
        }
        
    # ---------------- 场景 C：节日高峰 (极致优化版) ----------------
    elif scenario_name == "场景 C：节日高峰 (经济套利)":
        # 群体 1：过路游客 (快充需求) - 下午 13 点集中爆发，数量多，停留短，电量见底
        tourists = generate_synthetic_vehicles(count=70, arrival_peak=13.0, stay_avg=2.0, soc_avg=15.0)
        
        # 群体 2：住宿旅客 (慢充套利需求) - 傍晚 17 点到达，数量适中，停一整夜
        guests = generate_synthetic_vehicles(count=40, arrival_peak=17.0, stay_avg=14.0, soc_avg=30.0)
        
        # 合并两股车流
        all_vehicles = tourists + guests
        # 重置 ID，加一个霸气的前缀，防止和普通场景混淆
        for i, v in enumerate(all_vehicles):
            v['id'] = f"EV-MAX-{i+1:03d}"
            
        # 节日专属高昂电价：放大平时峰段的电价，突显半夜谷电套利的经济价值
        holiday_price = [p * 1.3 if p > 0.5 else p for p in base_price]
            
        return {
            "desc": "模拟景区混合客流。包含大批『短停急充』游客与『夜间长停』住宿客，完美检验智能套利与分流调度。",
            "limit": 250.0, 
            "prices": holiday_price,
            "vehicles": all_vehicles
        }

SCENARIO_LIST = [
    " 外部数据模式 (需读取CSV)",
    "场景 A：常规工作日 (均衡模式)",
    "场景 B：电网限电 (安全挑战)",
    "场景 C：节日高峰 (经济套利)"
]