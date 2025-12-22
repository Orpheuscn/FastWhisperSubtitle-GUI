#!/bin/bash

# 获取脚本所在目录
cd "$(dirname "$0")"

echo "🚀 启动 FastWhisperSubtitle 应用..."
echo "================================"

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "❌ 错误：未找到虚拟环境"
    echo "请先运行: python3 -m venv venv && ./venv/bin/pip install -r requirements.txt"
    exit 1
fi

# 检查 web-ui/node_modules
if [ ! -d "web-ui/node_modules" ]; then
    echo "❌ 错误：未找到前端依赖"
    echo "请先运行: cd web-ui && npm install"
    exit 1
fi

# 启动后端服务器（后台运行）
echo "📡 启动后端服务器..."
./venv/bin/python web_server.py > backend.log 2>&1 &
BACKEND_PID=$!
echo "✅ 后端服务器已启动 (PID: $BACKEND_PID)"

# 等待后端启动
sleep 2

# 启动前端开发服务器（后台运行）
echo "🎨 启动前端服务器..."
cd web-ui
npm run dev > ../frontend.log 2>&1 &
FRONTEND_PID=$!
cd ..
echo "✅ 前端服务器已启动 (PID: $FRONTEND_PID)"

# 等待前端启动
sleep 3

# 打开浏览器
echo "🌐 打开浏览器..."
open http://localhost:5173

echo ""
echo "================================"
echo "✅ 应用已启动！"
echo "📍 前端地址: http://localhost:5173"
echo "📍 后端地址: http://localhost:5002"
echo ""
echo "📝 日志文件:"
echo "   - 后端: backend.log"
echo "   - 前端: frontend.log"
echo ""
echo "⚠️  关闭此窗口将停止应用"
echo "================================"
echo ""

# 保存 PID 到文件
echo $BACKEND_PID > .backend.pid
echo $FRONTEND_PID > .frontend.pid

# 等待用户按 Ctrl+C
trap "echo ''; echo '🛑 正在停止应用...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; rm -f .backend.pid .frontend.pid; echo '✅ 应用已停止'; exit 0" INT TERM

# 保持脚本运行
echo "按 Ctrl+C 停止应用..."
wait

