# Moxin-TTS 调试与修复指南 (Moxin-TTS Debugging and Fix Guide)

## 引言 (Introduction)

本文档记录了在Windows环境下，对 `Moxin-TTS` 项目在 `text` 模式下进行的一系列调试与修复过程。旨在解决从无法播放音频到LLM响应异常的多个问题。按照本指南中的最终代码状态，可以复现一个稳定可用的运行环境。

This document records the series of debugging and fixing processes for the `Moxin-TTS` project in `text` mode under a Windows environment. It aims to solve multiple issues ranging from inability to play audio to abnormal LLM responses. By following the final code state in this guide, a stable and usable running environment can be reproduced.

---

## 问题汇总 (Summary of Problems)

1.  **初始状态 (Initial State):** 程序在 `text` 模式下接收用户输入后，LLM能够生成文本，但TTS不发声，退出时控制台报 `[WinError 6] The handle is invalid` 错误。
2.  **文件句柄错误 (File Handle Errors):** 在尝试修复后，出现了新的文件访问错误 `[WinError 275/32]`，表现为临时音频文件创建后立即被删除或锁定，导致播放失败。
3.  **LLM响应异常 (Abnormal LLM Response):** AI模型每次只生成一个非常短的句子或词组（如“好的，”），然后便中止，无法进行连贯的长对话。
4.  **TTS耗时过长无反馈 (Long TTS Wait with No Feedback):** TTS音频合成耗时可能长达数分钟，期间程序没有log输出，用户无法判断程序是否仍在正常工作。
5.  **最终BUG (Final Bugs):** 在实现TTS进度条后，出现了 `name 'np' is not defined` 的程序崩溃，并且进度条本身也不准确。

---

## 最终修复方案 (Final Fixes)

以下是针对每个文件的最终修改，以解决上述所有问题。

### 1. 音频播放 (`src/voice_dialogue/audio/player.py`)

-   **问题:** `playsound` 库在Windows上处理临时文件时存在竞态条件。
-   **解决方案:** 放弃 `playsound`，改用 `pyaudio` 库直接从内存播放音频。

```python
# src/voice_dialogue/audio/player.py
import pyaudio
import numpy as np
def play_audio(audio_data, sample_rate=16000):
    # ... (code as implemented previously)
```

### 2. LLM服务 (`src/voice_dialogue/services/llm_service.py`)

-   **问题:** 聊天历史管理混乱、流式响应BUG导致LLM输出被截断。
-   **解决方案:**
    1.  重构 `get_session_history` 以使用持久化的 `InMemoryChatMessageHistory` 对象。
    2.  将流式 `pipeline.stream()` 替换为一次性的 `pipeline.invoke()` 以保证回复完整性。
    3.  使用正则表达式过滤LLM回复中的`<think>`等标签。

```python
# src/voice_dialogue/services/llm_service.py
# ... (code as implemented previously)
```

### 3. LLM与TTS配置

#### 3.1. `src/voice_dialogue/config/llm_config.py`
-   **问题:** 系统提示词限制了回复长度。
-   **解决方案:** 简化中文系统提示词，移除长度限制。

```python
# src/voice_dialogue/config/llm_config.py
CHINESE_SYSTEM_PROMPT = (
    "你是AI助手。请以自然流畅的中文口语化表达直接回答问题，避免冗余的思考过程。"
    "回答应准确、精炼且有依据。"
)
```

#### 3.2. `src/voice_dialogue/tts/configs/moyoyo.py`
-   **问题:** TTS引擎的文本分割方法被设为`cut0`（不分割），导致长文本被当作一整个单元处理，无法实现分片进度。
-   **解决方案:** 将`Luo Xiang`配置的`text_split_method`更改为`cut5`（自动分割）。

```python
# src/voice_dialogue/tts/configs/moyoyo.py for 'Luo Xiang'
'text_split_method': "cut5",
```

### 4. 核心服务与状态

#### 4.1. `src/voice_dialogue/core/constants.py`
-   **问题:** `chat_history_cache` 的类型与LangChain的History对象不兼容。
-   **解决方案:** 修改其类型定义以存储 `InMemoryChatMessageHistory` 对象。

```python
# src/voice_dialogue/core/constants.py
from langchain_core.chat_history import InMemoryChatMessageHistory
chat_history_cache: dict[str, InMemoryChatMessageHistory] = {}
```

#### 4.2. `src/voice_dialogue/services/audio_player_service.py`
-   **问题:** 包含了重复的历史管理逻辑。
-   **解决方案:** 移除 `HistoryMixin` 及其调用。

#### 4.3. `src/voice_dialogue/core/launcher.py`
-   **问题:** `SpeechStateMonitor` 在 `text` 模式下干扰音频播放状态。
-   **解决方案:** 在 `launch_text_mode` 函数中移除 `SpeechStateMonitor` 的启动。

---

### 5. TTS 详细进度反馈 (TTS Granular Progress)

-   **问题:** TTS合成无中间过程反馈，且实现过程中出现 `NameError`。
-   **解决方案:** 深入修复第三方库 `moyoyo_tts` 的流式功能，并重构应用层代码以正确处理音频流和进度反馈。

#### 5.1. 第三方库修复 (`third_party/moyoyo_tts/TTS_infer_pack/tts_infer_module.py`)

-   **修复:** 修正了 `inference` 和 `generate_audio` 方法中的参数传递和逻辑错误，使其能够正确地按片段生成和返回音频。

```python
# third_party/moyoyo_tts/TTS_infer_pack/tts_infer_module.py
# In inference method's `inputs` dict:
"return_fragment": self.return_fragment,

# The generate_audio method:
def generate_audio(self, text, warmup: bool = False):
    inference_generator = self.inference(
        text, self.text_lang, self.ref_audio, self.prompt_text, self.prompt_lang,
        self.top_k, self.top_p, self.temperature, self.text_split_method,
        self.batch_size, self.speed_factor, ref_text_free=False,
        split_bucket=self.split_bucket, fragment_interval=self.fragment_interval,
        seed=self.seed, parallel_infer=self.parallel_infer,
    )
    if self.return_fragment:
        yield from inference_generator
    else:
        # ...
```

#### 5.2. TTS运行时封装 (`src/voice_dialogue/tts/runtime/moyoyo.py`)

-   **修改:** 更新 `MoYoYoTTS` 封装类，在 `setup` 阶段通过修改参数字典来启用流式模式，并在 `synthesize` 方法中转发出自第三方库的音频流。

```python
# src/voice_dialogue/tts/runtime/moyoyo.py
# In setup method:
params = self.config.inference_parameters.model_dump()
params['return_fragment'] = True
self.tts_module.setup_inference_params(
    ref_audio=self.config.reference_audio_path,
    parallel_infer=False,
    **params
)
# In synthesize method:
def synthesize(self, text: str, **kwargs):
    for output, seed in self.tts_module.generate_audio(text):
        sample_rate, audio_data = output
        yield audio_data, sample_rate
```

#### 5.3. TTS服务层 (`src/voice_dialogue/services/tts_service.py`)

-   **修复:** 增加了 `import numpy as np` 以修复 `NameError`。
-   **修改:** 更新 `_process_task` 以消费音频流，累加片段并为每个片段打印进度日志。

```python
# src/voice_dialogue/services/tts_service.py
import numpy as np
# ...
def _process_task(self, voice_task: VoiceTask) -> None:
    # ...
    try:
        audio_fragments = []
        # ...
        for audio_fragment, sample_rate in self.tts_instance.synthesize(voice_task.answer_sentence):
            # ...
            audio_fragments.append(audio_fragment)
            fragment_count += 1
            logger.info(f"已合成 {fragment_count} 个音频片段...")
        # ...
        tts_generated_sentence_audio = (np.concatenate(audio_fragments), final_sample_rate)
    # ...
```

---

## 结论 (Conclusion)

通过以上一系列修改，`text` 模式下的核心功能得以恢复和稳定。我们解决了音频播放、LLM上下文、TTS进度反馈等多个层面的问题，最终实现了一个功能正确且用户体验更佳的系统。
