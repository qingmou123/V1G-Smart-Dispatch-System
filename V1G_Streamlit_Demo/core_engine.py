import os
import torch
import torch.nn as nn
import numpy as np
import cvxpy as cp
import streamlit as st
from config import MODEL_DIR, DATA_DIR, STATION_CONFIG, EV_CONFIG

# ==========================================
# 1. AI 预测模块 (对齐训练模型结构)
# ==========================================
class LoadPredictorLSTM(nn.Module):
    def __init__(self, input_size=5, hidden_size=64, num_layers=2, output_size=24):
        super(LoadPredictorLSTM, self).__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, 64),
            nn.ReLU(),
            nn.Linear(64, output_size)
        )
    def forward(self, x):
        yesterday_baseline = x[:, -24:, 0] 
        lstm_out, _ = self.lstm(x)
        return yesterday_baseline + self.fc(lstm_out[:, -1, :])

@st.cache_resource
def load_ai_model():
    """加载模型与归一化参数，若缺失则提供模拟数据接口"""
    model = LoadPredictorLSTM()
    model_path = os.path.join(MODEL_DIR, 'lstm_predictor_best.pth')
    
    if os.path.exists(model_path):
        model.load_state_dict(torch.load(model_path, map_location='cpu', weights_only=True))
    model.eval()
    
    d_min = np.load(os.path.join(DATA_DIR, 'scaler_min.npy'))[0] if os.path.exists(os.path.join(DATA_DIR, 'scaler_min.npy')) else 0
    d_max = np.load(os.path.join(DATA_DIR, 'scaler_max.npy'))[0] if os.path.exists(os.path.join(DATA_DIR, 'scaler_max.npy')) else 100
    return model, d_min, d_max

# ==========================================
# 2. 调度核心模块 (MPC 算法封装)
# ==========================================
def get_priority_weight(ev, current_price, current_time):
    """ 核心逻辑升级：基于当前的实时动态 SOC 判定优先级"""
    current_soc = ev.get('current_soc', ev['soc_start'])
    time_left = max(0.1, ev['dep_h'] - current_time) 
    
    #  你的需求：已经快充满了 (距离目标仅剩 < 5%)，强制降权让出功率
    if current_soc >= ev['soc_end'] - 5.0:
        return "LOW", 0.5
    
    # 紧急：电量极低 (<35%) 且快走了
    if current_soc < 35.0 and time_left < 1.5:
        return "HIGH", 100.0
        
    # 闲置：电量多 (>60%) 且时间长 (>3h)
    if current_soc > 60.0 and time_left > 3.0:
        price_weight = 5.0 if current_price < 0.5 else 1.0 # 谷电加大权重
        return "LOW", price_weight
        
    return "MEDIUM", 10.0

def power_allocation(ev_list, total_power_limit, current_price, current_time):
    n = len(ev_list)
    if n == 0: return []

    min_p = max(1.0, STATION_CONFIG.get("MIN_PILE_POWER", 1.0))
    max_p_default = STATION_CONFIG.get("MAX_PILE_POWER", 6.6)
    
    weights = np.zeros(n)
    p_max_constraints = np.zeros(n)
    
    for i, ev in enumerate(ev_list):
        label, weight = get_priority_weight(ev, current_price, current_time)
        ev['priority'] = label # 动态更新 UI 标签
        weights[i] = weight
        
        # 差异化约束：低优先级高峰时压降为 1.0kW
        if label == "LOW" and current_price > 0.5:
            p_max_constraints[i] = min_p
        elif label == "MEDIUM" and current_price > 1.0:
            p_max_constraints[i] = max_p_default * 0.5
        else:
            p_max_constraints[i] = max_p_default

    p_max_constraints = np.maximum(p_max_constraints, min_p)
    safe_limit = max(float(total_power_limit), n * min_p)

    # =============== 核心求解与备用方案 ===============
    try:
        # 尝试使用高级求解器
        p_vars = cp.Variable(n)
        constraints = [cp.sum(p_vars) <= safe_limit, p_vars >= min_p, p_vars <= p_max_constraints]
        objective = cp.Maximize(weights @ p_vars)
        prob = cp.Problem(objective, constraints)
        prob.solve()
        
        if p_vars.value is not None and prob.status not in ["infeasible", "unbounded"]:
            return np.clip(p_vars.value, min_p, p_max_constraints)
        else:
            raise ValueError("Solver Returned None")
            
    except Exception as e:
        #  终极备用引擎 (Fallback)：当环境导致 CVXPY 崩溃时，依然保证完美调度！
        alloc = np.full(n, min_p) # 先给所有人发 1.0kW 保命
        rem_power = safe_limit - np.sum(alloc) # 算算还剩多少容量
        
        # 按优先级权重从大到小排序，优先喂饱红车！
        sorted_idx = np.argsort(weights)[::-1]
        for idx in sorted_idx:
            if rem_power <= 0: break
            # 看看这辆车还能吃下多少（最大限制 - 已分配的 1.0）
            addable = p_max_constraints[idx] - min_p
            give = min(addable, rem_power)
            alloc[idx] += give
            rem_power -= give
            
        return alloc # 返回备用引擎的完美分配结果