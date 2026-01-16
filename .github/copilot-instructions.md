# Moxin-TTS (Voice Dialogue System) - AI Coding Instructions

## Project Overview
Moxin-TTS is an AI-powered voice dialogue system supporting real-time ASR (speech recognition), LLM processing, and TTS (text-to-speech). The system uses a **multi-threaded queue-based pipeline architecture** for low-latency voice interactions.

## Critical Architecture Patterns

### Pipeline Architecture with Global Queues
The system uses **global multiprocessing queues** defined in [src/voice_dialogue/core/constants.py](src/voice_dialogue/core/constants.py) that connect services:

```python
audio_frames_queue → user_voice_queue → transcribed_text_queue → text_input_queue → audio_output_queue
```

- **Audio Capture** → `audio_frames_queue` → **Speech Monitor** → `user_voice_queue`
- **ASR Service** consumes `user_voice_queue` → produces `transcribed_text_queue`
- **LLM Service** consumes `transcribed_text_queue` → produces `text_input_queue`
- **TTS Service** consumes `text_input_queue` → produces `audio_output_queue`
- **Audio Player** consumes `audio_output_queue`

### State Management with Global Managers
- **`voice_state_manager`**: Tracks current task ID and voice activity states (thread-safe)
- **`session_manager`**: Manages conversation session IDs with UUID-based tracking
- All services inherit from [BaseThread](src/voice_dialogue/core/base.py) with `is_ready`, `is_exited`, and `is_stopped` properties

### Plugin Architecture for ASR/TTS
Both ASR and TTS use **registry-based plugin systems**:

- **TTS**: [src/voice_dialogue/tts/manager.py](src/voice_dialogue/tts/manager.py) - `TTSManager.register()` decorator
- **ASR**: [src/voice_dialogue/asr/manager.py](src/voice_dialogue/asr/manager.py) - `ASRManager.register()` decorator
- Implementations must inherit from `BaseTTSConfig`/`ASRInterface` and register via decorator
- Configs are discovered dynamically from [src/voice_dialogue/tts/models/](src/voice_dialogue/tts/models/) and [src/voice_dialogue/asr/models/](src/voice_dialogue/asr/models/)

Example pattern:
```python
@tts_registry.register('tts_classes', key='kokoro')
class KokoroTTS(TTSInterface):
    ...
```

### VoiceTask Model
[VoiceTask](src/voice_dialogue/models/voice_task.py) is the **central data structure** passed through the pipeline:
- Contains timing metrics: `whisper_start_time`, `llm_start_time`, `tts_start_time`, etc.
- Stores session context: `session_id`, `task_id`, `language`
- Accumulates data: `transcribed_text`, `answer_sentence`, `tts_generated_sentence_audio`

## Dual Runtime Modes

### 1. CLI Mode (`main.py --mode cli`)
- Launches standalone voice dialogue with [launch_system()](src/voice_dialogue/core/launcher.py)
- Directly starts all service threads (ASR, LLM, TTS, AudioPlayer)
- Speaker config resolution: Chinese names → English via [speaker_config.py](src/voice_dialogue/config/speaker_config.py)

### 2. API Mode (`main.py --mode api`)
- Launches FastAPI server via [server.py](src/voice_dialogue/api/server.py)
- WebSocket endpoint at `/api/v1/ws` for real-time dialogue
- Services managed by [ServiceManager](src/voice_dialogue/api/core/service_manager.py) with lifecycle control
- Frontend static files mounted at `/app` from `assets/` directory

## Key Development Patterns

### Adding New TTS/ASR Models
1. Create config class in [src/voice_dialogue/tts/models/](src/voice_dialogue/tts/models/) inheriting `BaseTTSConfig`
2. Implement: `get_model_storage_path()`, `is_model_complete()`, `download_model()`, `delete_model()`
3. Register with `@tts_config_registry.register()` decorator
4. Add speaker mapping in [speaker_config.py](src/voice_dialogue/config/speaker_config.py) if needed

### Thread Safety Conventions
- All services use `BaseThread` with event-based control (`_exit_event`, `_stop_event`)
- State managers use `threading.Lock()` for concurrent access (see [SessionIdManager](src/voice_dialogue/core/session_manager.py))
- Queues are `multiprocessing.Queue()` for inter-service communication

### Multiprocessing Setup (Critical)
[main.py](main.py) enforces `spawn` method and sets `TOKENIZERS_PARALLELISM=false` to avoid fork issues with PyTorch/Huggingface models. **Never remove these settings**.

## Build and Deployment

### Development
```bash
# Install dependencies (uses uv)
uv sync

# Run in CLI mode
python main.py --mode cli --language zh --speaker "罗翔"

# Run API server
python main.py --mode api --port 8000 --reload
```

### Production Build
```bash
# Full build (Python + Electron)
bash scripts/build.sh

# Python-only packaging
bash scripts/build-python.sh
```

- Uses PyInstaller with spec file at `build/pyinstaller/voice_dialogue.spec`
- Output bundled to `electron-app/python-dist/` for Electron integration
- Models stored in `assets/models/tts/{kokoro,moyoyo}/`

## Third-Party Integration
- **moyoyo_tts**: Bundled TTS engine in [third_party/moyoyo_tts/](third_party/moyoyo_tts/)
- **AECAudioRecorder**: Swift-based echo cancellation for macOS in [third_party/AECAudioRecorder/](third_party/AECAudioRecorder/)

## Testing
Test files in [tests/](tests/) focus on:
- [test_audio_generator.py](tests/test_audio_generator.py): TTS service validation
- [test_llm_dialogue.py](tests/test_llm_dialogue.py): LLM integration testing

## Common Pitfalls
- **Queue blocking**: Always use `timeout` in `queue.get()` to avoid deadlocks
- **Task invalidation**: Check `voice_state_manager.get_task_id()` before processing to handle user interruptions
- **Model paths**: Use `Path` objects and [config/paths.py](src/voice_dialogue/config/paths.py) for cross-platform compatibility
- **Chinese encoding**: All docstrings and logs use UTF-8; handle Chinese text explicitly in string processing
