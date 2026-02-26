@echo off
echo 正在修复 Numpy 版本冲突，请稍候...
pip install "numpy<2" -q

echo 正在安装并对齐其他所有核心依赖库...
pip install streamlit pandas cvxpy scipy torch -q

echo 环境准备完毕，即将启动 V1G 智能调度沙盘...
streamlit run app.py
pause