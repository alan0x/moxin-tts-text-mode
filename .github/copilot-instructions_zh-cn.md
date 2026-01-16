# Moxin-TTS（语音对话系统）- AI 编码说明

## 项目概述

**Moxin-TTS** 是一个由 AI 驱动的语音对话系统，支持实时 **ASR（语音识别）**、**LLM 推理** 和 **TTS（文本转语音）**。
系统采用 **基于多线程队列的流水线架构**，以实现低延迟的语音交互。

## 关键架构模式

### 基于全局队列的流水线架构

系统使用定义在
[src/voice_dialogue/core/constants.py](src/voice_dialogue/core/constants.py)
中的 **全局 multiprocessing 队列** 来连接各个服务模块：

```python
audio_frames_queue → user_voice_queue → transcribed_text_queue → text_input_queue → audio_output_queue
```

数据流说明：

- **音频采集** → `audio_frames_queue` → **语音监测器** → `user_voice_queue`
- **ASR 服务** 消费 `user_voice_queue` → 产出 `transcribed_text_queue`
- **LLM 服务** 消费 `transcribed_text_queue` → 产出 `text_input_queue`
- **TTS 服务** 消费 `text_input_queue` → 产出 `audio_output_queue`
- **音频播放器** 消费 `audio_output_queue`

### 使用全局管理器的状态管理

- **`voice_state_manager`**：跟踪当前任务 ID 和语音活动状态（线程安全）
- **`session_manager`**：基于 UUID 管理对话会话 ID
- 所有服务均继承自
  [BaseThread](src/voice_dialogue/core/base.py)，
  并具备 `is_ready`、`is_exited`、`is_stopped` 等状态属性

### ASR / TTS 的插件化架构

ASR 和 TTS 均采用 **基于注册表（registry）的插件系统**：

- **TTS**：
  [src/voice_dialogue/tts/manager.py](src/voice_dialogue/tts/manager.py)
  使用 `TTSManager.register()` 装饰器
- **ASR**：
  [src/voice_dialogue/asr/manager.py](src/voice_dialogue/asr/manager.py)
  使用 `ASRManager.register()` 装饰器
- 具体实现必须继承 `BaseTTSConfig` / `ASRInterface`，并通过装饰器完成注册
- 配置会从以下目录中 **动态发现**：

  - `src/voice_dialogue/tts/models/`
  - `src/voice_dialogue/asr/models/`

示例模式：

```python
@tts_registry.register('tts_classes', key='kokoro')
class KokoroTTS(TTSInterface):
    ...
```

### VoiceTask 模型

[VoiceTask](src/voice_dialogue/models/voice_task.py) 是在整个流水线中传递的 **核心数据结构**：

- 包含各阶段的时间指标：

  - `whisper_start_time`
  - `llm_start_time`
  - `tts_start_time`
  - 等等

- 保存会话上下文信息：

  - `session_id`
  - `task_id`
  - `language`

- 累积处理结果数据：

  - `transcribed_text`
  - `answer_sentence`
  - `tts_generated_sentence_audio`

## 双运行模式

### 1️⃣ CLI 模式（`main.py --mode cli`）

- 通过
  [launch_system()](src/voice_dialogue/core/launcher.py)
  启动独立的语音对话系统
- 直接启动所有服务线程（ASR、LLM、TTS、AudioPlayer）
- 说话人配置解析：
  中文名 → 英文名，见
  [speaker_config.py](src/voice_dialogue/config/speaker_config.py)

### 2️⃣ API 模式（`main.py --mode api`）

- 通过
  [server.py](src/voice_dialogue/api/server.py)
  启动 FastAPI 服务
- 提供 `/api/v1/ws` WebSocket 接口，用于实时对话
- 服务生命周期由
  [ServiceManager](src/voice_dialogue/api/core/service_manager.py)
  统一管理
- 前端静态资源从 `assets/` 目录挂载到 `/app`

## 关键开发模式

### 添加新的 TTS / ASR 模型

1. 在
   `src/voice_dialogue/tts/models/`
   中创建配置类，继承 `BaseTTSConfig`
2. 实现以下方法：

   - `get_model_storage_path()`
   - `is_model_complete()`
   - `download_model()`
   - `delete_model()`

3. 使用 `@tts_config_registry.register()` 装饰器完成注册
4. 如有需要，在
   [speaker_config.py](src/voice_dialogue/config/speaker_config.py)
   中添加说话人映射

### 线程安全约定

- 所有服务继承 `BaseThread`，使用事件控制：

  - `_exit_event`
  - `_stop_event`

- 状态管理器通过 `threading.Lock()` 保证并发安全
  （参见
  [SessionIdManager](src/voice_dialogue/core/session_manager.py)）
- 服务间通信统一使用 `multiprocessing.Queue()`

### 多进程设置（⚠️ 关键）

在 [main.py](main.py) 中：

- 强制使用 `spawn` 启动方式
- 设置 `TOKENIZERS_PARALLELISM=false`
  以避免 PyTorch / HuggingFace 在 fork 模式下的问题

👉 **这些设置绝对不要删除**

## 构建与部署

### 开发环境

```bash
# 安装依赖（使用 uv）
uv sync

# CLI 模式运行
python main.py --mode cli --language zh --speaker "罗翔"

# 启动 API 服务
python main.py --mode api --port 8000 --reload
```

### 生产构建

```bash
# 完整构建（Python + Electron）
bash scripts/build.sh

# 仅 Python 打包
bash scripts/build-python.sh
```

- 使用 PyInstaller，spec 文件位于：
  `build/pyinstaller/voice_dialogue.spec`
- 构建产物输出到：
  `electron-app/python-dist/`（供 Electron 集成）
- 模型存储路径：
  `assets/models/tts/{kokoro,moyoyo}/`

## 第三方集成

- **moyoyo_tts**：内置的 TTS 引擎
  位于 `third_party/moyoyo_tts/`
- **AECAudioRecorder**：基于 Swift 的 macOS 回声消除组件
  位于 `third_party/AECAudioRecorder/`

## 测试

测试文件位于 `tests/`，主要覆盖：

- `test_audio_generator.py`：TTS 服务验证
- `test_llm_dialogue.py`：LLM 对话集成测试

## 常见陷阱

- **队列阻塞**：`queue.get()` 一定要使用 `timeout`，防止死锁
- **任务失效处理**：处理前检查
  `voice_state_manager.get_task_id()`，以应对用户中断
- **模型路径**：统一使用 `Path` 对象，并通过
  [config/paths.py](src/voice_dialogue/config/paths.py)
  处理跨平台问题
- **中文编码**：所有文档字符串和日志均使用 UTF-8，字符串处理时需显式考虑中文
