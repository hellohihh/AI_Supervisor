# 🧠 赛博学习管家

> 一个 AI 驱动的本地学习监督助手 —— 用摄像头检测专注度，用 AI 陪你聊天、复盘、规划日程。

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Flask](https://img.shields.io/badge/Flask-2.3.3-green.svg)
![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10.8-red.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

---

## ✨ 特性

### 👁️ 双模式视觉监督
- **书本模式**：检测低头看书，识别“抬头分心”、“疑似玩手机”
- **电脑模式**：检测离席 + 窗口标题读取 + 浏览器标签页URL抓取
- **3级打断机制**：边框闪烁 → 右下角弹窗 → 全屏遮罩警告
- **沉思豁免**：按 `F9` 进入3分钟“沉思模式”（适合思考难题）

### ⏱️ 智能计时器
- 可自定义专注时长（默认 25 分钟）
- 倒计时归零自动夸奖（控制台输出）
- 连续专注达设定时长（默认 120 分钟）强制休息

### 🎙️ 语音陪伴（本地免费）
- 基于 Web Speech API，持续监听麦克风
- 检测到“公式、定理、理解、背”等学习关键词，自动重置分心计数
- **全程不消耗 API Token**

### 🤖 AI 对话（本地 / 云端双切换）
- **本地模式**：基于 Ollama + qwen2.5:3b，完全离线免费
- **云端模式**：基于 DeepSeek API，更聪明
- 自动感知当前任务、专注时长、摆烂次数作为上下文

### 🗓️ 日程管家
- 固定周课表 + 每日待办清单
- 到点自动弹窗提醒“该学什么了”
- 与计时器联动，一键开始

### 📊 数据看板
- 今日概览（专注分钟 / 摆烂次数 / 待办数）
- 摆烂排行榜（按任务统计）
- 分类饼图、近7天时间轴甘特图
- 支持自定义时间范围查询

### 📝 错题反馈闭环
- 录入错题知识点标签（如“导数不等式”）
- 晚间复盘时 AI 结合错题数据生成学习建议

### 🔇 心流保护
- 开始专注自动静音系统音量
- 内置白噪音联动
- 勿扰模式

### 🔒 隐私第一
- 所有数据本地处理（摄像头不联网、不上传）
- 配置文件（含 API Key）不提交到 Git
- 支持一键导出/清空所有数据

---

## 🚀 快速开始

### 系统要求
- Windows 10/11（目前仅支持 Windows）
- Python 3.10 或 3.11（**不要用 3.13**）
- 摄像头（内置或外接）

### 1. 克隆项目

```bash
git clone https://github.com/hellohihh/AI_Supervisor.git
cd AI_Supervisor
```

### 2. 创建虚拟环境并激活

```bash
# 创建虚拟环境
python -m venv venv

# 激活（CMD）
venv\Scripts\activate.bat

# 激活（PowerShell）
.\venv\Scripts\Activate.ps1

# 激活（Git Bash）
source venv/Scripts/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 如果安装过程中 `mediapipe` 报错，请确保使用 Python 3.10/3.11。若仍有问题，参考[常见问题](#-常见问题)。

### 4. 启动程序

```bash
python app.py
```

终端会显示：

```
🚀 赛博学习管家已启动！
   访问 http://127.0.0.1:5000
   按 F9 进入沉思豁免 (180秒)
   ⚠️ 建议以管理员身份运行以启用热键
   📁 配置请编辑 settings.json
```

### 5. 打开浏览器

访问 `http://127.0.0.1:5000`，即可开始使用。

---

## ⚙️ 配置说明

所有配置统一存放在 `settings.json`（首次启动自动生成）。

| 配置项 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `camera_index` | 摄像头索引（0=内置，1=外接） | 0 |
| `focus_duration_minutes` | 单次专注时长（分钟） | 25 |
| `force_rest_interval_minutes` | 强制休息间隔（分钟） | 120 |
| `force_rest_duration_minutes` | 强制休息时长（分钟） | 15 |
| `exempt_duration_seconds` | 豁免时长（秒） | 180 |
| `study_keywords` | 自言自语检测关键词列表 | 见文件 |
| `blocked_sites` | 分心网站黑名单 | 见文件 |
| `allowed_window_keywords` | 窗口白名单关键词 | 见文件 |
| `llm_mode` | 大模型模式（`local` / `cloud`） | `local` |
| `api_key` | DeepSeek API Key（云端模式需要） | `""` |

修改后保存文件，重启 `app.py` 生效，或点击界面「设置 → 保存设置」即时生效。

---

## 🤖 AI 大模型配置

### 本地模式（免费离线）

1. 下载安装 [Ollama](https://ollama.com/)
2. 在终端执行：
   ```bash
   ollama run qwen2.5:3b
   ```
   等待下载完成（约 2GB）
3. 保持 Ollama 后台运行，软件自动识别

### 云端模式（更聪明）

1. 注册 [DeepSeek 平台](https://platform.deepseek.com/) 获取 API Key（新用户送 5 元额度）
2. 在软件「设置」中填入 API Key，切换为「云端」模式
3. 或在 `settings.json` 中修改：
   ```json
   "llm_mode": "cloud",
   "api_key": "sk-你的API密钥"
   ```

---

## 📷 摄像头相关问题

### 使用手机摄像头（IP Webcam）

1. 手机安装 **IP Webcam** App
2. 确保手机与电脑在同一 WiFi
3. 启动 App，记下 IP 地址（如 `http://192.168.1.100:8080/video`）
4. 在 `settings.json` 中将 `camera_index` 改为该地址（字符串格式）

> ⚠️ 注意：改为字符串后，`cv2.VideoCapture` 需要适配。建议先用 USB 摄像头测试。

### 摄像头打不开

- 检查 `settings.json` 中的 `camera_index`（0=内置，1=外接）
- 检查其他软件是否占用摄像头（如 Zoom、微信）
- 在软件「设置」中修改摄像头索引并保存

---

## 🔧 常见问题

| 问题 | 解决办法 |
| :--- | :--- |
| `ModuleNotFoundError: No module named 'cv2'` | 执行 `pip install -r requirements.txt` |
| NumPy 版本冲突 | 降级 NumPy：`pip install "numpy<2"` |
| MediaPipe 找不到 `solutions` | 降级 MediaPipe：`pip install mediapipe==0.10.8` |
| F9 热键无效 | **以管理员身份运行** CMD 或 PowerShell |
| 端口 5000 被占用 | 修改 `app.py` 最后一行 `port=5000` 为其他端口 |
| Ollama 连接失败 | 确认 Ollama 已启动（系统托盘有图标） |
| 摄像头预览黑屏 | 检查浏览器是否已授权摄像头权限 |

---

## 🗂️ 项目结构

```
AI_Supervisor/
├── app.py                 # 后端主程序（Flask + MediaPipe + 所有API）
├── templates/
│   └── index.html         # 前端界面（响应式 + ECharts）
├── requirements.txt       # Python 依赖清单
├── settings.json          # 用户配置（API Key、参数等，不上传Git）
├── data.db                # SQLite 数据库（学习记录、日程等，不上传Git）
├── .gitignore             # Git 忽略规则
└── README.md              # 项目说明
```

---

## 📊 数据库结构

| 表名 | 用途 |
| :--- | :--- |
| `sessions` | 学习会话记录（任务名、时长、摆烂次数） |
| `schedule` | 固定周课表 |
| `todos` | 每日待办清单 |
| `distractions` | 分心事件记录（可删除/标记误判） |
| `daily_activities` | 每30秒活动快照（健康使用电脑） |
| `error_feedback` | 错题知识点反馈 |

---

## 🛠️ 打包成 EXE

如果不想每次用命令行启动，可以打包为独立 exe：

```bash
pip install pyinstaller
pyinstaller --onefile --add-data "templates;templates" --name "赛博管家" app.py
```

生成的 `dist/赛博管家.exe` 双击即可运行。

---

## 📝 TODO

- [ ] 桌面宠物 / 撒花庆祝动画
- [ ] 经验值与等级系统
- [ ] 专注热力图
- [ ] 自定义主题配色
- [ ] 导出周报 PDF
- [ ] macOS / Linux 支持

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

1. Fork 本项目
2. 创建你的功能分支：`git checkout -b feature/amazing-feature`
3. 提交：`git commit -m 'Add some amazing feature'`
4. 推送：`git push origin feature/amazing-feature`
5. 提交 Pull Request

---

## 📄 许可证

MIT License © 2026 hellohihh

---

## 🙏 致谢

- [MediaPipe](https://mediapipe.dev/) — 人体姿态检测
- [Flask](https://flask.palletsprojects.com/) — 轻量级 Web 框架
- [Ollama](https://ollama.com/) — 本地大模型运行
- [DeepSeek](https://deepseek.com/) — 云端大模型 API
- [ECharts](https://echarts.apache.org/) — 数据可视化
- [Bootstrap](https://getbootstrap.com/) — 前端 UI 框架

---

**祝你学习愉快，永不摆烂！** 🚀