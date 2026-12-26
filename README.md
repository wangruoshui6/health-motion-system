# 个人健康管理与运动分析系统的设计与实现（HealthMotion Lab v3.0）

[![CI](https://github.com/wangruoshui6/health-motion-system/actions/workflows/ci.yml/badge.svg)](https://github.com/wangruoshui6/health-motion-system/actions/workflows/ci.yml)

> 面向无专用穿戴硬件场景的 **B/S 跨端 Web 系统** —— 集成 **视觉运动姿态分析**、**本地多模态拍照食物热量识别**、**运动生理负荷建模与孤立森林健康风险预警** 三大纯本地智能引擎（零黑盒大模型 API 套壳）。

## 核心功能亮点

1. **视觉运动姿态分析引擎 (`backend/app/engines/pose/`)**
   - **YOLOv8n-Pose (CUDA 加速)** 17 维人体骨骼关键点检测（自动兼容 MediaPipe / KeypointRCNN）
   - **5 类互补动作**：标准深蹲、标准俯卧撑、标准哑铃弯举、**标准开合跳（正面有氧 + 左右对称性）**、**标准平板支撑（静态有效保持计时）**
   - **RandomForest 动作自动分类器**：提取 12 维运动学统计特征，上传视频支持 `auto` 自动识别并路由至对应状态机
   - **One-Euro Filter 自适应防抖滤波** + 手写动态规划 **DTW** 动作标准度量化评分（0~100）
   - 幽灵参考基准线、最低点红框错姿回溯抓拍、FFmpeg H.264 转码、**Web Speech API 中文实时语音纠错播报**
2. **本地拍照食物热量识别引擎 (`backend/app/engines/food/`)**
   - **Chinese-CLIP ViT-B/16 (ONNX INT8)** 跨模态检索 **76 种**中国家常菜 / 食堂 / 健身食品 Top-5 候选（预缓存文本向量，单图 ~315 ms）
   - **OpenCV Lab 色彩显著性前景分割**：自动估计餐盘食物占比并给出建议克重与可视化标注图
   - 拖动滑块微调克重，实时核算热量 / 蛋白质 / 碳水 / 脂肪并一键记入每日饮食与营养环形图
3. **户外轨迹、生理负荷与风险预警引擎 (`backend/app/engines/physiology/`)**
   - 标准 **GPX 1.1** 解析 + **道格拉斯-普克（Douglas-Peucker）** 轨迹抽稀（240→38 点，压缩 84.2%）
   - 高德中文地图心率强度分段着色 + **动态轨迹回放进度条** + 配速/心率/海拔三轴联动曲线
   - **Karvonen 储备心率五区间** + **有氧解耦率（Pw:Hr）与 EF** + **Banister（TRIMP / ATL / CTL / TSB）**
   - **OLS 线性回归** 未来 14 天体重趋势预测
   - **Scikit-learn 孤立森林（IsolationForest）+ EWMA 动态基线** 个体化健康风险预警
   - 基于本地安全规则库输出可溯源健康周报与自适应 7 日计划 + 一键 **导出 PDF 报告**
4. **完整工程闭环**
   - 分屏登录 / 注册页（JWT 多用户数据隔离，内置一键演示账号 `demo / demo123`）
   - 支持穿戴设备 CSV 导入、28 天公开穿戴数据集回放、前端路由按需懒加载与 `manualChunks` 分包

## 目录结构

```text
health-motion-system/
├── backend/                     # FastAPI 后端与三大本地算法引擎
│   ├── main.py
│   ├── requirements.txt
│   └── app/
│       ├── api/                 # REST & WebSocket 路由
│       ├── core/                # 配置、数据库、JWT 鉴权、演示数据种子
│       ├── models/              # SQLAlchemy ORM 9 张核心表
│       ├── engines/             # pose / food / physiology / advisor
│       └── data/                # standard_templates.json / food_nutrition.json
├── frontend/                    # Vue 3 + TypeScript + Element Plus + ECharts + Leaflet
└── docs/
    ├── 项目结构与架构设计文档.md
    ├── 个人健康管理与运动分析系统_项目结构与架构设计文档.docx
    └── experiments/
        └── run_thesis_experiments.py  # 论文第 5 章 5 组对比实验自动化脚本
```

## 快速启动

### 1. 准备后端环境
```powershell
cd backend
pip install -r requirements.txt
# 首次运行真实视频分析时，ultralytics 会自动下载 yolov8n-pose.pt (6.5MB) 到 backend/app/data/
```

### 2. 下载本地拍照识食量化模型（可选，约 182 MB）
```powershell
python -c "from huggingface_hub import hf_hub_download; dst='backend/app/data/chinese_clip'; [hf_hub_download('Xenova/chinese-clip-vit-base-patch16', f, local_dir=dst) for f in ['config.json','preprocessor_config.json','special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.txt','onnx/model_quantized.onnx']]"
```

### 3. 启动后端（默认端口 `8000`）
```powershell
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
- 接口文档：`http://127.0.0.1:8000/docs`
- 默认使用零配置 SQLite；如需切换 MySQL 8.0，设置环境变量 `DATABASE_URL=mysql+pymysql://root:密码@127.0.0.1:3306/health_motion?charset=utf8mb4`

### 4. 启动前端（默认端口 `5173`）
```powershell
cd frontend
npm install
npm run dev
```
- 浏览器访问：`http://127.0.0.1:5173/login`（可点击“一键使用演示账号进入”）

### 5. 运行论文第 5 章 5 组对比实验
```powershell
cd backend
python ..\docs\experiments\run_thesis_experiments.py
```

## 主要实验结果速览

| 实验 | 关键结论 |
| :--- | :--- |
| **实验一：滤波器横向对比 (@25FPS)** | One-Euro 自适应滤波 RMSE **`3.45°`**、滞后 **`0 ms`**（优于滑动均值 `7.76°/80ms` 与卡尔曼 `14.44°/160ms`） |
| **实验二：5 类动作状态机与静态计时** | 深蹲/俯卧撑/弯举/开合跳均达 `5/5` 计数，平板支撑有效保持 `10.0s/12.4s`，错姿全部精准抓拍 |
| **实验三：RandomForest 5 动作自动分类** | 100 样本独立噪声测试集准确率 **`100.0%`**（全对角混淆矩阵） |
| **实验四：真实视频端到端验证** | `YOLOv8n-Pose CUDA` 实时推理单视频 **~1.81s** |
| **实验五：健康异常预警算法对比** | 静态固定阈值法 `F1 = 0.333` vs 本系统 `IsolationForest + EWMA` **`F1 = 1.000`** |
