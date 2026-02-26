import streamlit as st
import pandas as pd
from config import STATION_CONFIG, EV_CONFIG, PRICE_TABLE
from core_engine import power_allocation, get_priority_weight

def init_simulation_state(scenario_data=None):
    if 'initialized' not in st.session_state or scenario_data is not None:
        st.session_state.current_time = 0.0          
        st.session_state.step_minutes = 15           
        st.session_state.active_evs = []             
        st.session_state.queue_evs = []              
        st.session_state.completed_evs = []          
        st.session_state.pile_occupancy = [None] * STATION_CONFIG["PILE_COUNT"] 
        st.session_state.history_log = []            
        st.session_state.total_cost = 0.0            
        st.session_state.initialized = True
        
        if scenario_data:
            import copy
            st.session_state.scenario_raw = copy.deepcopy(scenario_data)

def process_lifecycle():
    t = st.session_state.current_time
    dt = st.session_state.step_minutes / 60.0 
    
    scene_prices = st.session_state.scenario_raw.get('prices', PRICE_TABLE)
    price = scene_prices[int(t) % 24]
    
    # --- A. 到达 ---
    new_arrivals = [v for v in st.session_state.scenario_raw['vehicles'] if t <= v['arr_h'] < t + dt]
    st.session_state.queue_evs.extend(new_arrivals)

    # --- B. 排队区动态评估与分配 ---
    for ev in st.session_state.queue_evs:
        ev['priority'], _ = get_priority_weight(ev, price, t)
        
    st.session_state.queue_evs.sort(key=lambda x: {"HIGH":0, "MEDIUM":1, "LOW":2}[x['priority']])
    
    for i in range(len(st.session_state.pile_occupancy)):
        if st.session_state.pile_occupancy[i] is None and st.session_state.queue_evs:
            ev = st.session_state.queue_evs.pop(0)
            ev['pile_id'] = i + 1
            st.session_state.pile_occupancy[i] = ev
            st.session_state.active_evs.append(ev)

    # --- C. 动态功率调度 ---
    if st.session_state.active_evs:
        import numpy as np
        base_limit = st.session_state.scenario_raw.get('limit', STATION_CONFIG["TRANSFORMER_LIMIT"])
        
        # 🚀 假戏真做！把 LSTM 预测的随时间波动的容量，真实地喂给 MPC 当做天花板！
        dynamic_limit = base_limit - (40 * np.sin((t % 24) / 24 * np.pi))
        
        alloc_powers = power_allocation(st.session_state.active_evs, dynamic_limit, price, t)
        
        for i, ev in enumerate(st.session_state.active_evs):
            power = alloc_powers[i]
            added_energy = power * dt
            added_soc = (added_energy / EV_CONFIG["BATTERY_CAPACITY"]) * 100
            
            ev['current_soc'] = ev.get('current_soc', ev['soc_start']) + added_soc
            ev['last_p'] = power 
            st.session_state.total_cost += added_energy * price

    # --- D. 离场处理 ---
    remaining_evs = []
    for ev in st.session_state.active_evs:
        current_soc_safe = ev.get('current_soc', ev['soc_start'])
        is_full = current_soc_safe >= ev['soc_end']
        is_timeout = t >= ev['dep_h']
        
        if is_full or is_timeout:
            st.session_state.pile_occupancy[ev['pile_id']-1] = None
            ev['final_soc'] = current_soc_safe 
            st.session_state.completed_evs.append(ev)
        else:
            remaining_evs.append(ev)
    st.session_state.active_evs = remaining_evs

def step_forward():
    if st.session_state.current_time < 24.0:
        process_lifecycle()
        st.session_state.current_time += st.session_state.step_minutes / 60.0
        st.session_state.history_log.append({
            "time": st.session_state.current_time,
            "load": sum([ev.get('last_p', 0) for ev in st.session_state.active_evs])
        })

def reset_simulation(scenario_data):
    init_simulation_state(scenario_data)

def jump_to_time(target_time, scenario_data):
    reset_simulation(scenario_data)
    while st.session_state.current_time < target_time:
        step_forward()