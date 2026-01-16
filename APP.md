### Moxin-TTS 前端应用开发指南

#### 概述

本文档旨在为 Moxin-TTS 后端服务创建一个前端客户端。该后端是一个集成了大型语言模型（LLM）和文本转语音（TTS）功能的语音对话系统。
客户端的核心功能是：允许用户输入文本，将其发送到后端进行 LLM 处理和语音合成，并接收状态更新。

核心技术:

- 主要通信方式: WebSocket，用于实现客户端与服务器之间的实时、双向通信。
- 辅助通信方式: RESTful API，用于获取配置信息，如可用的语音角色（"speaker"）。

#### 核心交互流程

典型的交互流程完全通过一个持久化的 WebSocket 连接进行管理。 1. 连接 (Connect): 客户端与服务器建立 WebSocket 连接。 2. 发送文本 (Send Text): 用户在客户端输入文本，客户端将文本封装成一个 JSON 消息发送给服务器。 3. 处理与响应 (Process & Respond): - 服务器收到文本后，交由 LLM 服务处理，生成回复文本。 - LLM 生成的文本被传递给 TTS 服务，合成语音。 - 合成的语音由后端的音频播放服务直接播放。 4. 状态同步 (State Synchronization): 在整个处理过程中，服务器会持续向客户端推送 JSON 格式的状态消息，客户端需要根据这些消息更新
UI，向用户展示当前状态（例如：“正在思考中...”、“正在生成语音...”、“正在播放”）。

#### WebSocket API 详解

这是实现核心对话功能的关键。

- Endpoint URL: ws://<服务器地址:端口>/api/v1/ws

  例如，本地开发环境为: ws://127.0.0.1:8000/api/v1/ws

- 客户端 -> 服务器消息 (Client-to-Server)

  客户端通过发送 JSON 消息来控制对话。

- 启动一次对话/发送文本

  这是最核心的消息。当用户输入文本并点击发送时，客户端必须发送此消息。

  ```json
  {
    "type": "text",
    "data": {
      "text": "你好，请你介绍一下自己。"
    }
  }
  ```

- 3.2. 服务器 -> 客户端消息 (Server-to-Client)

  服务器通过推送 JSON 消息来同步其内部状态。客户端 必须 监听并处理这些消息以更新 UI。

- LLM 状态更新
  告知 LLM 服务的当前状态。

  ```json
  {
    "type": "llm_status",
    "data": {
      "status": "processing" // "processing" (处理中) | "completed" (已完成)
    }
  }
  ```

- TTS 状态更新

  告知 TTS 服务的当前状态。

  ```json
  {
    "type": "tts_status",
    "data": {
      "status": "processing" // "processing" (处理中) | "completed" (已完成)
    }
  }
  ```

- 音频播放器状态更新

  告知后端音频播放器的状态。

  ```json
  {
    "type": "player_status",
    "data": {
      "status": "playing" // "playing" (正在播放) | "stopped" (已停止)
    }
  }
  ```

#### REST API 详解

这些是用于获取应用配置的辅助接口。

- 获取所有可用的说话人 (Speakers)

  用于获取 TTS 支持的声音列表，以便用户在 UI 中进行选择。

  - Endpoint: GET /api/v1/tts/speakers
  - 成功响应 (200 OK):

  ```json
  {
    "speakers": [
      {
        "character_name": "罗翔",
        "model_id": "xtts_罗翔",
        "tts_type": "xtts"
      },
      {
        "character_name": "派蒙",
        "model_id": "xtts_派蒙",
        "tts_type": "xtts"
      }
      // ... 其他说话人
    ]
  }
  ```

- 获取当前用户设置

  用于获取当前默认的说话人等配置。

  - Endpoint: GET /api/v1/settings/user

- 更新用户设置

  用于保存用户选择的说话人等配置。

  - Endpoint: POST /api/v1/settings/user
  - 请求体 (Body):

  ```json
  {
    "default_speaker": "派蒙"
  }
  ```

5. 前端应用实现建议

- UI 状态: 应用界面应包含明确的视觉指示器，以反映从 WebSocket 收到的服务器状态（例如，一个显示“思考中...”的动画，一个表示“正在播放”的图标）。
- 输入区域: 提供一个文本输入框和一个“发送”按钮。在服务器处理请求期间（从发送"type": "text"消息到收到"status": "stopped"的 player_status 消息），输入框和发送按钮应被禁用，以防重复发送。
- 说话人选择:
  1.  应用启动时，调用 GET /api/v1/tts/speakers 获取说话人列表。
  2.  将列表呈现在一个下拉菜单或选项列表中。
  3.  当用户选择一个新的说话人时，调用 POST /api/v1/settings/user 来更新后端的默认设置。
- 连接管理:
  - 应用启动时自动尝试连接 WebSocket。
  - 实现重连逻辑：如果 WebSocket 连接意外断开，应尝试在几秒钟后自动重新连接。
  - 在 UI 上显示 WebSocket 的连接状态（例如，一个表示“已连接”或“已断开”的图标）。
