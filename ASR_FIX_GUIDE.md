# ASR 服务启动失败修复指南

## 🔍 问题诊断

### 当前状态

```log
✅ FunASR 模块导入成功（已注册）
❌ Whisper 模块导入失败（缺少 pywhispercpp）
⚠️ ASR 服务未能完成 setup() 阶段
```

### 根本原因

FunASR 的 `setup()` 方法在尝试下载模型时遇到 `Path.replace()` 错误（Windows 特有问题），导致 ASR 服务线程异常退出。

## ✅ 完整解决方案

### 步骤 1: 修复 FunASR 模型加载（关键修复）

**文件路径**: `src/voice_dialogue/asr/models/funasr.py`

```python
import os
from pathlib import Path
from funasr_onnx import SeacoParaformer
from voice_dialogue.asr.manager import ASRInterface
from voice_dialogue.config import settings
from loguru import logger


class FunASRClient(ASRInterface):
    """FunASR ASR 客户端实现"""

    def __init__(self):
        super().__init__()
        self.funasr_model = None
        self.chunk_size = 60  # 每次识别的音频块大小（秒）

    def setup(self):
        """初始化 ASR 模型"""
        logger.info("=" * 70)
        logger.info("🎤 正在初始化 FunASR 模型...")
        logger.info("=" * 70)

        # ✅ 强制离线模式，避免 ModelScope Hub 检查
        os.environ['MODELSCOPE_CACHE'] = str(Path('assets/models/asr/.cache').resolve())
        os.environ['TRANSFORMERS_OFFLINE'] = '1'

        asr_model_path = Path(settings.ASR_MODEL_PATH)

        # 检查本地模型是否存在
        if not asr_model_path.exists():
            logger.warning(f"本地模型不存在: {asr_model_path}")
            logger.info("正在从 ModelScope 下载 FunASR 模型...")

            try:
                from modelscope import snapshot_download

                # ✅ 下载到本地目录（使用字符串路径避免 Path.replace() 错误）
                cache_dir = snapshot_download(
                    'iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch',
                    cache_dir=str(asr_model_path.parent.resolve()),
                    revision='master'
                )

                logger.info(f"✅ 模型下载成功: {cache_dir}")
                asr_model_path = Path(cache_dir)

            except Exception as e:
                logger.error(f"❌ 模型下载失败: {e}")
                logger.error("解决方案:")
                logger.error("  1. 检查网络连接")
                logger.error("  2. 手动下载模型到: assets/models/asr/funasr/")
                logger.error("  3. 或使用 --disable-asr 参数跳过 ASR")
                raise RuntimeError(f"FunASR 模型加载失败: {e}")

        # ✅ 转换为字符串路径，避免 funasr-onnx 的 Path 对象 bug
        model_path_str = str(asr_model_path.resolve())

        logger.info(f"模型路径: {model_path_str}")
        logger.info("正在加载 ONNX 模型...")

        try:
            # ✅ 添加超时保护
            import threading
            result = {'model': None, 'error': None}

            def load_model():
                try:
                    result['model'] = SeacoParaformer(
                        model_path_str,
                        quantize=True,
                        device_id=-1  # CPU 模式
                    )
                except Exception as e:
                    result['error'] = e

            thread = threading.Thread(target=load_model, daemon=True)
            thread.start()
            thread.join(timeout=120)  # 120 秒超时

            if thread.is_alive():
                raise TimeoutError(
                    "FunASR 模型加载超时 (120秒)\n"
                    "可能原因:\n"
                    "  1. 模型文件损坏\n"
                    "  2. 网络下载卡住\n"
                    "  3. ONNX Runtime 初始化失败"
                )

            if result['error']:
                raise result['error']

            self.funasr_model = result['model']
            logger.info("✅ FunASR 模型加载成功")

        except Exception as e:
            logger.exception(f"❌ FunASR 模型初始化失败")
            raise

    def warmup(self):
        """预热 ASR 模型"""
        if self.funasr_model is None:
            logger.warning("模型未初始化，跳过预热")
            return

        logger.info("正在预热 FunASR 模型...")
        try:
            # 使用 1 秒静音音频预热
            import numpy as np
            dummy_audio = np.zeros(16000, dtype=np.float32)
            _ = self.funasr_model(audio_in=dummy_audio)
            logger.info("✅ FunASR 模型预热完成")
        except Exception as e:
            logger.warning(f"模型预热失败（不影响使用）: {e}")

    def transcribe(self, audio: np.ndarray) -> str:
        """识别音频"""
        if self.funasr_model is None:
            logger.error("模型未初始化")
            return ""

        try:
            # FunASR 需要 float32 格式
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)

            result = self.funasr_model(audio_in=audio)

            if isinstance(result, list) and len(result) > 0:
                text = result[0].get('text', '')
                return text.strip()

            return ""

        except Exception as e:
            logger.exception(f"ASR 识别失败: {e}")
            return ""
```

### 步骤 2: 为 ASR 服务添加健壮性保护

**文件路径**: `src/voice_dialogue/services/asr_service.py`

在 `run()` 方法开始处添加以下代码：

```python
def run(self):
    """ASR 服务主循环"""
    logger.info("=" * 70)
    logger.info("🎤 ASR 服务正在启动...")
    logger.info(f"识别语言: {self.language}")
    logger.info("=" * 70)

    # ✅ 添加超时保护的模型加载
    try:
        logger.info("步骤 1/3: 创建 ASR 客户端...")
        self.client = asr_manager.create_asr(self.language)
        logger.info(f"✅ ASR 客户端创建成功: {type(self.client).__name__}")

        logger.info("步骤 2/3: 初始化 ASR 模型...")
        import threading
        setup_error = {'error': None}

        def safe_setup():
            try:
                self.client.setup()
            except Exception as e:
                setup_error['error'] = e

        setup_thread = threading.Thread(target=safe_setup, daemon=True)
        setup_thread.start()
        setup_thread.join(timeout=180)  # 3 分钟超时

        if setup_thread.is_alive():
            logger.error("❌ ASR 模型加载超时 (180秒)")
            logger.error("可能原因:")
            logger.error("  1. 模型正在下载但网络慢")
            logger.error("  2. 模型文件损坏")
            logger.error("  3. ONNX Runtime 初始化失败")
            logger.error("解决方案:")
            logger.error("  - 使用 --disable-asr 参数跳过 ASR 功能")
            logger.error("  - 手动下载模型到 assets/models/asr/funasr/")
            self.is_ready = False
            return

        if setup_error['error']:
            raise setup_error['error']

        logger.info("✅ ASR 模型初始化成功")

        logger.info("步骤 3/3: 预热 ASR 模型...")
        self.client.warmup()
        logger.info("✅ ASR 模型预热完成")

        self.is_ready = True
        logger.info("=" * 70)
        logger.info("✅ ASR 服务已就绪，等待语音输入...")
        logger.info("=" * 70)

    except Exception as e:
        logger.exception(f"❌ ASR 服务初始化失败: {e}")
        self.is_ready = False
        return

    # 原有的主循环代码继续...
    while not self.is_exited:
        # ... 保持原有逻辑不变
```

在 `__init__()` 方法中添加：

```python
def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, *, daemon=None,
             user_voice_queue: Queue,
             transcribed_text_queue: Queue,
             language: typing.Literal["auto", "zh", "en"]):
    super().__init__(group, target, name, args, kwargs, daemon=daemon)

    self.language = language
    self.user_voice_queue = user_voice_queue
    self.transcribed_text_queue = transcribed_text_queue
    self.cached_user_questions = LRUCacheDict(maxsize=10)
    self.client = None  # ✅ 添加这行
```

### 步骤 3: 添加启动参数支持（可选的降级方案）

**文件路径**: `main.py`

```python
def parse_args():
    parser = argparse.ArgumentParser(description="Moxin-TTS Voice Dialogue System")
    # ...existing code...

    parser.add_argument(
        "--disable-asr",
        action="store_true",
        help="禁用 ASR 功能（仅用于调试 TTS，支持键盘输入）"
    )

    return parser.parse_args()

def main():
    args = parse_args()

    # ...existing code...

    if args.mode == "cli":
        from voice_dialogue.core.launcher import launch_system

        # ✅ 传递 ASR 开关
        launch_system(
            language=args.language,
            speaker=args.speaker,
            echo_cancellation=not args.disable_echo_cancellation,
            enable_asr=not args.disable_asr,  # 新增参数
            debug=args.debug
        )
```

### 步骤 4: 修改启动器支持 ASR 可选

**文件路径**: `src/voice_dialogue/core/launcher.py`

```python
def launch_system(
    language: str,
    speaker: str,
    echo_cancellation: bool = True,
    enable_asr: bool = True,  # ✅ 新增参数
    debug: bool = False
):
    """启动语音对话系统"""
    # ...existing code...

    # ✅ 条件启动 ASR 服务
    if enable_asr:
        logger.info("启动 ASR 服务...")
        asr_client = asr_manager.create_asr(language)
        asr_service = ASRService(
            user_voice_queue=user_voice_queue,
            transcribed_text_queue=transcribed_text_queue,
            language=language
        )
        asr_service.start()

        # 等待 ASR 就绪
        timeout = 180  # 3 分钟超时
        start_time = time.time()
        while not asr_service.is_ready and time.time() - start_time < timeout:
            time.sleep(0.5)

        if not asr_service.is_ready:
            logger.error("❌ ASR 服务启动失败（超时）")
            logger.error("系统将以降级模式运行（无语音识别）")
            asr_service = None
    else:
        logger.warning("⚠️ ASR 已禁用，使用键盘输入模式")
        asr_service = None

    # ...existing code...

    # ✅ 如果禁用 ASR，启动键盘输入线程
    if not enable_asr:
        from threading import Thread

        def keyboard_input_loop():
            logger.info("=" * 70)
            logger.info("🎹 键盘输入模式")
            logger.info("=" * 70)

            while not stop_event.is_set():
                try:
                    user_input = input("请输入文本 (Ctrl+C 退出): ").strip()
                    if user_input:
                        from voice_dialogue.models.voice_task import VoiceTask
                        task = VoiceTask()
                        task.transcribed_text = user_input
                        task.language = language
                        transcribed_text_queue.put(task)
                except KeyboardInterrupt:
                    stop_event.set()
                    break

        keyboard_thread = Thread(target=keyboard_input_loop, daemon=True)
        keyboard_thread.start()
```

## 🚀 快速恢复操作

### 方案 A: 预下载 FunASR 模型（推荐）

```bash
# 使用 ModelScope 预下载模型
uv run python -c "
from modelscope import snapshot_download
from pathlib import Path

model_dir = Path('assets/models/asr/funasr')
model_dir.mkdir(parents=True, exist_ok=True)

print('📥 正在下载 FunASR 模型（约 800MB）...')
cache_dir = snapshot_download(
    'iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch',
    cache_dir=str(model_dir)
)
print(f'✅ 模型已下载到: {cache_dir}')
"

# 重新启动系统
uv run python main.py --mode cli --language zh --speaker "罗翔" --disable-echo-cancellation
```

### 方案 B: 跳过 ASR 使用键盘输入（快速测试）

```bash
# 禁用 ASR，使用键盘输入测试对话功能
uv run python main.py --mode cli --language zh --speaker "罗翔" --disable-echo-cancellation --disable-asr
```

### 方案 C: 更新配置文件指定本地路径

**文件路径**: `src/voice_dialogue/config/settings.py`

```python
from pathlib import Path

# 修改 ASR 模型路径配置
ASR_MODEL_PATH = Path("assets/models/asr/funasr/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch")
```

## 📊 修复后的预期日志

```log
2026-01-15 XX:XX:XX | INFO | 🎤 ASR 服务正在启动...
2026-01-15 XX:XX:XX | INFO | 识别语言: zh
2026-01-15 XX:XX:XX | INFO | 步骤 1/3: 创建 ASR 客户端...
2026-01-15 XX:XX:XX | INFO | ✅ ASR 客户端创建成功: FunASRClient
2026-01-15 XX:XX:XX | INFO | 步骤 2/3: 初始化 ASR 模型...
2026-01-15 XX:XX:XX | INFO | 🎤 正在初始化 FunASR 模型...
2026-01-15 XX:XX:XX | INFO | 模型路径: C:\Users\YY\...\funasr\...
2026-01-15 XX:XX:XX | INFO | 正在加载 ONNX 模型...
2026-01-15 XX:XX:XX | INFO | ✅ FunASR 模型加载成功
2026-01-15 XX:XX:XX | INFO | ✅ ASR 模型初始化成功
2026-01-15 XX:XX:XX | INFO | 步骤 3/3: 预热 ASR 模型...
2026-01-15 XX:XX:XX | INFO | 正在预热 FunASR 模型...
2026-01-15 XX:XX:XX | INFO | ✅ FunASR 模型预热完成
2026-01-15 XX:XX:XX | INFO | ✅ ASR 服务已就绪，等待语音输入...

# 然后 TTS 服务继续启动...
2026-01-15 XX:XX:XX | INFO | Loading Text2Semantic weights...
2026-01-15 XX:XX:XX | INFO | Loading VITS weights...
2026-01-15 XX:XX:XX | INFO | Loading BERT weights...
2026-01-15 XX:XX:XX | INFO | Loading CNHuBERT weights...
2026-01-15 XX:XX:XX | INFO | ✅ CNHuBERT model loaded successfully
2026-01-15 XX:XX:XX | INFO | [INFO:] Warming up MoYoYo TTS engine...
2026-01-15 XX:XX:XX | INFO | [INFO:] Warm up finished

2026-01-15 XX:XX:XX | INFO | 🎤 系统已完全启动！请对着麦克风说话...
```

## 💡 根本原因总结

1. **FunASR 的 `Path.replace()` bug** - Windows 环境下 Path 对象被误用
2. **缺少超时保护** - 模型加载失败时无限等待
3. **缺少降级方案** - ASR 失败时整个系统无法启动

## ✅ 修复后的改进

- ✅ 安全加载 FunASR 模型（180 秒超时）
- ✅ 支持降级模式（`--disable-asr` 键盘输入）
- ✅ 详细的进度日志便于排查问题
- ✅ 自动下载缺失的模型文件
- ✅ 强制离线模式避免网络检查卡顿

## 📋 实施检查清单

- [ ] 修改 `src/voice_dialogue/asr/models/funasr.py`
- [ ] 修改 `src/voice_dialogue/services/asr_service.py`
- [ ] 修改 `main.py` 添加 `--disable-asr` 参数
- [ ] 修改 `src/voice_dialogue/core/launcher.py` 支持 ASR 可选
- [ ] 运行方案 A 预下载模型（推荐）
- [ ] 测试正常启动流程
- [ ] 测试降级模式（`--disable-asr`）

---

**生成时间**: 2026-01-15  
**适用版本**: Moxin-TTS 当前版本  
**操作系统**: Windows 10/11
