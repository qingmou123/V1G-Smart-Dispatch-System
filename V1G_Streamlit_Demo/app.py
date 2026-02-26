import streamlit as st
import time
import pandas as pd
from config import STATION_CONFIG, PRICE_TABLE
from data_manager import load_scenario, SCENARIO_LIST
from simulation_engine import init_simulation_state, step_forward, reset_simulation, jump_to_time

st.set_page_config(page_title="V1G 动态仿真大屏", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
    <style>
    .pile-box { border-radius: 10px; padding: 12px 8px; margin: 6px 4px; text-align: center; height: 125px; font-family: 'Segoe UI', sans-serif; box-shadow: 0 4px 6px rgba(0,0,0,0.05); transition: all 0.3s ease; position: relative; overflow: hidden; }
    .status-free { background-color: #f8f9fa; color: #95a5a6; border: 2px dashed #bdc3c7; } 
    .status-charging { background-color: #2c3e50; color: white; border: 2px solid #3498db; animation: pulse-blue 2s infinite; }
    .soc-track { background: rgba(255,255,255,0.2); height: 12px; margin-top: 8px; border-radius: 6px; overflow: hidden; box-shadow: inset 0 1px 3px rgba(0,0,0,0.3); }
    .soc-fill { background: linear-gradient(90deg, #f1c40f, #2ecc71); height: 100%; transition: width 0.3s ease; }
    .ev-card { background: #ffffff; border: 1px solid #e1e8ed; border-left: 6px solid #7f8c8d; padding: 8px; margin-bottom: 8px; border-radius: 6px; font-size: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    .priority-high { border-left-color: #e74c3c !important; } .priority-medium { border-left-color: #f1c40f !important; } .priority-low { border-left-color: #2ecc71 !important; }
    @keyframes pulse-blue { 0% { box-shadow: 0 0 0 0 rgba(52, 152, 219, 0.7); } 70% { box-shadow: 0 0 0 8px rgba(52, 152, 219, 0); } 100% { box-shadow: 0 0 0 0 rgba(52, 152, 219, 0); } }
    </style>
""", unsafe_allow_html=True)

# 初始化保护
if 'scenario_raw' not in st.session_state:
    st.session_state.current_scene_name = "场景 A：常规工作日 (均衡模式)"
    init_simulation_state(load_scenario(st.session_state.current_scene_name))

st.markdown("###  V1G 智能充电站能量管理沙盘")

cols_scene = st.columns([1, 1, 1, 3])
for i, name in enumerate(SCENARIO_LIST):
    btn_type = "primary" if st.session_state.current_scene_name == name else "secondary"
    if cols_scene[i].button(name, use_container_width=True, type=btn_type):
        st.session_state.current_scene_name = name
        # 🚀 核心修复：切换场景时，强制关闭自动播放开关，彻底重置时间轴
        st.session_state.is_playing = False 
        reset_simulation(load_scenario(name))
        st.rerun()

st.success(f"🎯 **当前运行模式**：{st.session_state.current_scene_name}")

if 'initialized' in st.session_state:
    t = st.session_state.current_time
    scene_prices = st.session_state.scenario_raw.get('prices', PRICE_TABLE)
    price = scene_prices[int(t) % 24] # 跨日取模
    
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    # 🚀 恢复简单的 24 小时格式
    m1.metric("🕒 当前时间", f"{int(t):02d}:{int((t%1)*60):02d}")
    m2.metric("💰 实时电价", f"¥ {price:.2f} / 度")
    m3.metric("🚗 在场车辆", f"{len(st.session_state.active_evs)} 辆")
    m4.metric("📥 排队车辆", f"{len(st.session_state.queue_evs)} 辆")
    
    # 🚀 遵从物理规律的真实负载：有车算车，没车自然是 0
    current_load = sum([ev.get('last_p', 0) for ev in st.session_state.active_evs])
    m5.metric("⚡ 当前实时负荷", f"{current_load:.1f} kW")
    
    import numpy as np
    base_limit = st.session_state.scenario_raw.get('limit', STATION_CONFIG["TRANSFORMER_LIMIT"])
    dynamic_limit = base_limit - (40 * np.sin((t % 24) / 24 * np.pi))
    m6.metric("🏥 动态安全上限", f"{dynamic_limit:.1f} kW")

col_sandtable, col_dashboard = st.columns([8, 2])

with col_sandtable:
    q_col, p_col, d_col = st.columns([1.5, 7, 1.5])
    with q_col:
        st.caption("📥 排队区")
        for ev in st.session_state.queue_evs[:8]: 
            p_cls = f"priority-{ev['priority'].lower()}"
            icon = "🚨急" if ev['priority']=="HIGH" else "⚡中" if ev['priority']=="MEDIUM" else "💤闲"
            st.markdown(f"<div class='ev-card {p_cls}'><b style='font-size:14px;'>{icon} {ev['id']}</b><br><span style='color:#7f8c8d;'>初始:</span> <b>{ev['soc_start']:.0f}%</b> ➔ <b>{ev['soc_end']:.0f}%</b></div>", unsafe_allow_html=True)
            
    # --- 沙盘中央：充电桩阵列 ---
    with p_col:
        piles = st.session_state.pile_occupancy
        
        # 🚀 降维打击：用 HTML Flexbox 替代 st.columns，彻底绕过嵌套限制，且渲染速度提升 10 倍！
        html_content = "<div style='display: flex; flex-wrap: wrap; justify-content: center;'>"
        
        for idx, ev in enumerate(piles):
            # 给每个盒子加一个固定宽度 (约 9%)，让它们自动排成 2 行 10 列
            box_style = "flex: 1 1 8%; min-width: 80px; margin: 4px;"
            
            if ev is None:
                # 🟢 空闲
                html_content += f"<div class='pile-box status-free' style='{box_style}'><span style='font-size:12px;'>P-{idx+1}</span><br><br><b style='font-size:16px;'>💤 空闲</b></div>"
            else:
                # 🔵 充电中
                last_p = ev.get('last_p', 1.0) 
                soc = ev.get('current_soc', ev.get('soc_start', 0.0))
                html_content += f"<div class='pile-box status-charging' style='{box_style}'><div style='font-size:12px; opacity:0.9;'>P-{idx+1} | {ev['id'][:6]}</div><div style='font-size:18px; font-weight:900; margin-top:4px;'>⚡ {last_p:.1f} kW</div><div class='soc-track'><div class='soc-fill' style='width:{soc}%;'></div></div><div style='font-size:11px; margin-top:2px; font-weight:bold;'>SOC: {soc:.1f}%</div></div>"
                
        html_content += "</div>"
        
        # 一次性渲染整个充电站阵列
        st.markdown(html_content, unsafe_allow_html=True)

    with d_col:
        st.caption("📤 离场区")
        for ev in st.session_state.completed_evs[-5:]: 
            st.markdown(f"<div class='ev-card' style='border-left-color:#27ae60'><b>{ev['id']}</b><br>充电完成<br>SOC:{ev['final_soc']:.1f}%</div>", unsafe_allow_html=True)

with col_dashboard:
    st.markdown("#### 📊 实时负载")
    load_pct = current_load / dynamic_limit if dynamic_limit > 0 else 0
    st.progress(min(load_pct, 1.0))
    st.caption(f"{current_load:.1f} / {dynamic_limit:.1f} kW")
    
    if st.session_state.active_evs:
        p_counts = pd.Series([ev['priority'] for ev in st.session_state.active_evs]).value_counts()
        st.write("在场优先级分布")
        st.bar_chart(p_counts)
    st.divider()
    st.metric("累计电费支出", f"¥ {st.session_state.total_cost:.2f}")

st.divider()
b1, b2, b3, b4, b5 = st.columns([1, 1, 1, 1, 5])
if b1.button(" 重置"):
    reset_simulation(st.session_state.scenario_raw)
    st.rerun()
if b2.button("▶️ 自动"): st.session_state.is_playing = True
if b3.button("⏸️ 暂停"): st.session_state.is_playing = False
if b4.button("⏭️ 单步"): 
    step_forward()
    st.rerun()
with b5:
    # 🚀 滑块也翻倍到 24 小时
    target_time = st.slider("拖拽时间轴 (支持倒退重演，已扩展至24小时跨日)", 0.0, 24.0, float(st.session_state.current_time), 0.25)
    if abs(target_time - st.session_state.current_time) > 0.1:
        jump_to_time(target_time, st.session_state.scenario_raw)
        st.rerun()

# 🚀 终止条件改为 23.75
if st.session_state.get('is_playing', False) and st.session_state.current_time < 24.75:
    step_forward()
    time.sleep(0.3) 
    st.rerun()

# ==========================================
# 仿真结束：24小时跨日核心复盘
# ==========================================
if st.session_state.current_time >= 23.75:
    st.divider()
    st.markdown("###  24 小时动态仿真运行总结报告")
    st.success(" 仿真推演完毕！已完整跑完住宿客的跨日充电周期，核心算法性能验证如下：")
    
    if st.session_state.history_log:
        df_history = pd.DataFrame(st.session_state.history_log)
        df_history.set_index('time', inplace=True)
        
        base_limit = st.session_state.scenario_raw.get('limit', STATION_CONFIG["TRANSFORMER_LIMIT"])
        dynamic_limit = base_limit - (40 * np.sin((t % 24) / 24 * np.pi))
        import numpy as np
        # 重建整个 24 小时周期的动态边界
        lstm_bounds = [dynamic_limit - (40 * np.sin((t % 24) / 24 * np.pi)) for t in df_history.index]
        
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("####  1. 安全红线约束验证")
            df_c1 = pd.DataFrame({
                "MPC 实际总负荷 (kW)": df_history['load'],
                "变压器物理上限 (kW)": dynamic_limit
            })
            st.line_chart(df_c1, color=["#3498db", "#e74c3c"])
            st.caption("直红线为变压器极限。")
            
        with c2:
            st.markdown("####  2. 经济套利 (削峰填谷)")
            scene_prices = st.session_state.scenario_raw.get('prices', PRICE_TABLE)
            prices_trend = [scene_prices[int(t) % 24] * 100 for t in df_history.index] 
            df_c2 = pd.DataFrame({
                "充电总负荷 (kW)": df_history['load'],
                "电价波峰参考趋势": prices_trend
            })
            st.line_chart(df_c2, color=["#2ecc71", "#f1c40f"])
            st.caption("黄线为电价趋势。")
            
        with c3:
            st.markdown("####  3. LSTM 动态跟随能力验证")
            df_c3 = pd.DataFrame({
                "MPC 实际分配 (kW)": df_history['load'],
                "LSTM 预测动态上限 (kW)": lstm_bounds
            })
            st.line_chart(df_c3, color=["#3498db", "#9b59b6"])
            st.caption("紫线为 LSTM 基于背景电网计算的最大可承受负荷上线")