# Offline Windows Voice Agent

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2064--bit-0078D6?style=for-the-badge&logo=windows&logoColor=white)
![Processing](https://img.shields.io/badge/Inference-100%25%20Offline%20CPU-1a7f37?style=for-the-badge)
![RAM](https://img.shields.io/badge/RAM-~389%20MB%20RSS-0969da?style=for-the-badge)
![NLU](https://img.shields.io/badge/Local%20NLU-0.24%20ms-8250df?style=for-the-badge)

A privacy-first, **100% offline Windows desktop voice & UI automation agent** engineered in **2,744 LOC across 10 Python modules**. Built for fast, low-memory CPU execution (**378–389 MB RAM**, **0.24 ms** local NLU resolution) without cloud APIs or heavy Electron overhead.

---

## Quantitative Highlights & Benchmarks

> Benchmarked on local Windows CPU (`int8` quantization, 4 threads, `small.en` Whisper model) inside the project virtual environment.

| Dimension | Measured / Verified Metric | Engineering Context |
| :--- | :--- | :--- |
| **Memory Footprint (RSS)** | **378.4 MB** loaded / **388.8 MB** post-STT | Native Tkinter UI + `int8` `faster-whisper` (zero browser/Electron overhead) |
| **Startup & Model Load** | **21.1 ms** engine init · **2.52 s** cold model load | `small.en` model occupies **463.6 MB** on disk |
| **Local NLU Latency** | **0.24 ms** average resolution | Deterministic + phonetic/frame/pragmatic pipeline with **0 ms** cloud delay |
| **Offline CPU STT** | **2.53 s** per 1.5 s audio clip | 16 kHz / 30 ms WebRTC VAD stream · **0 KB** external data transfer |
| **Command & Action Scope** | **62** commands · **195** phrases · **33** OS ops | **12** extensible action types including macros & `n8n` webhooks |
| **Zero-Config App Index** | **39** defaults + **116** auto-discovered apps | Scans Windows Start Menu `.lnk` shortcuts & Microsoft Store (UWP) apps |
| **UI Automation Control** | Up to **150** tagged screen elements | Scans **13** clickable control types (tree depth 14, 6 s scan budget) |
| **Codebase Footprint** | **2,744 LOC** across **10** Python modules | Self-contained local runtime; zero external databases or cloud services |

---

## Ontological Architecture

```mermaid
flowchart TD
    Root["Offline Windows Voice Agent (main.py: High-DPI + Logging)"]

    Root --> Percept
    Root --> State
    Root --> NLU
    Root --> Effect
    Root --> UI

    subgraph Percept["1. Perception & Audio I/O Layer (engine.py)"]
        Mic["Capture: sounddevice (16 kHz, int16, 30 ms frames)"]
        VAD["Gating: webrtcvad (0-3) / Push-to-Talk (F9)"]
        STT["Offline STT: faster-whisper (small.en, int8 CPU, 463.6 MB)"]
        TTS["Spoken Output: pyttsx3 SAPI5 Queue (Self-Muting)"]
        Mic --> VAD
        VAD --> STT
    end

    subgraph State["2. Dialogue & Session State Controller (engine.py)"]
        Modes["Listening Modes: wake_word (7 s window) | push_to_talk | always"]
        Interactive["Interactive States: pending | suggest | choice | dictating | numbers"]
        Modes --> Interactive
    end

    subgraph NLU["3. Cognitive / Linguistic Ontology (6-Stage Local NLU, 0.24 ms avg)"]
        S1["Stage 1: Lexicon & Pragmatics (linguistics.py: 12 pronunciations, repeat/it, negation)"]
        S2["Stage 2: Fuzzy & Slot Matcher (matcher.py: 62 commands, 195 phrases)"]
        S3["Stage 3: Indirect & Concept Frames (linguistics.py: 9 cues, 20 concepts, 20 frames)"]
        S4["Stage 4: Phonology & Morphology (linguistics.py: wsim, consonant skeleton, stem)"]
        S5["Stage 5: Intent, Entity & Vectors (nlp.py: jellyfish + optional fastembed MiniLM)"]
        S6["Stage 6: Auto-Learn & Fallback (engine.py: suggest -> say_sorry | web_search | n8n)"]
        S1 --> S2
        S2 --> S3
        S3 --> S4
        S4 --> S5
        S5 --> S6
    end

    subgraph Effect["4. Action & OS Effector Layer"]
        Act["Action Dispatcher (actions.py: 12 action types, 33 OS system ops)"]
        Apps["App Indexer (app_index.py: Start Menu .lnk + UWP Get-StartApps, 116 apps)"]
        UIA["Screen Labels (screen_labels.py: uiautomation, <=150 tags, 13 control types)"]
        Write["Writing Helpers (writing.py: dictation punctuate + Resume Coach)"]
    end

    subgraph UI["5. Presentation & Persistent Knowledge"]
        GUI["6-Tab Tkinter GUI (gui.py: 378-389 MB total RSS, hot reload)"]
        Store["JSON Stores: config.json (39) | commands.json (62) | lexicon.json | apps_cache.json"]
        GUI --> Store
        Store --> GUI
    end

    STT --> Modes
    Interactive --> S1
    Interactive --> Write
    S2 --> Act
    S3 --> Act
    S5 --> Act
    S5 -.-> Apps
    Act --> Apps
    Act --> UIA
    Act --> TTS
    Store -.-> S1
    Store -.-> S2
    Store -.-> S3
    GUI -.-> Modes
```

---

## Key Capabilities

### 1. Offline Audio & Speech Pipeline (`engine.py`)
* **16 kHz / 30 ms VAD Streaming:** Uses `sounddevice` + `webrtcvad` (aggressiveness `0–3`, `700 ms` silence cutoff) to capture speech cleanly on CPU.
* **Three Listening Modes:** `wake_word` (*"jarvis"* + customizable aliases and `7 s` follow-up window), `push_to_talk` (`F9`), and `always`.
* **Domain-Prompted Transcription:** Feeds your active shortcuts and commands into `faster-whisper` (`small.en`, `int8`) via `initial_prompt`, with hallucination and loop filtering.
* **Self-Muting TTS:** `pyttsx3` SAPI5 worker queue pauses mic ingestion while speaking to prevent self-triggering.

### 2. 6-Stage Local NLU Pipeline (`linguistics.py`, `matcher.py`, `nlp.py`)
1. **Pronunciation Library & Pragmatics:** Applies **12** custom *"heard → meant"* overrides (`lexicon.json`), resolves *"again"* / *"it"* from prior context, and safely cancels on negation (*"don't shut down"*).
2. **Fuzzy + Slot Matcher:** Matches **62** commands (**195** phrases) with filler normalization, `{target}`/`{query}`/`{number}` slot capture, and original casing recovery.
3. **Indirect Cues & Concept Frames:** Resolves **9** implied requests (*"too loud"* → *Volume down*) and parses **20** semantic concepts across **20** syntactic frames (*"boost the audio"* → *Volume up*).
4. **Phonology & Morphology:** Snaps misheard words using confusable-phoneme edit costs (`wsim`), consonant skeletons (`"gromo"` → `"chrome"`), and irregular/suffix stemming.
5. **Intent, Entity & Vector Fallback:** Combines open/close intent detection with `jellyfish` metaphone scoring across indexed apps, plus optional `fastembed` (`all-MiniLM-L6-v2`) semantic matching.
6. **Interactive Learning & Fallback:** Suggests closest commands (*"Did you mean...?"*) and persists confirmed phrases automatically, or falls back to `say_sorry`, web search, or `n8n`.

### 3. Windows Automation, UI Control & Writing Tools
* **33 Native OS Operations & 12 Action Types (`actions.py`):** Controls volume/media, lock/sleep/shutdown, screenshots, recycle bin, mouse clicks/scrolling, voice notes, multi-step `sequence` macros, and `n8n` POST webhooks.
* **Zero-Config App Discovery (`app_index.py`):** Indexes Start Menu `.lnk` files and Microsoft Store (UWP) apps (**116** apps cached locally in `apps_cache.json`).
* **Hands-Free Screen Numbering (`screen_labels.py`):** Scans the active window via Windows UI Automation (`uiautomation`) to tag up to **150** clickable buttons, links, tabs, and inputs across **13** control types.
* **Dictation & Writing Helpers (`writing.py`):** Formats spoken punctuation (*"new paragraph"*, *"bullet point"*, *"semicolon"*) and includes an offline rule-based resume bullet coach.
* **6-Tab Control Panel (`gui.py`):** Manage `Assistant` (live logs, typed testing, mic level test, one-click phrase teaching), `Commands`, `Shortcuts`, `Language library`, `Settings`, and `User guide` with hot-reload.

---

## Quick Start

1. **Install dependencies & download the offline speech model (`~500 MB`):**
   ```bat
   install.bat
   ```
2. **Launch the assistant:**
   ```bat
   run.bat
   ```
3. *(Optional)* Enable local vector semantic matching (`fastembed` / `all-MiniLM-L6-v2`):
   ```bat
   venv\Scripts\pip.exe install -r requirements-optional.txt
   ```

### Windows Permissions & Notes
* **Microphone access:** Enable desktop app mic access under **Windows Settings → Privacy & security → Microphone**.
* **Administrator mode (optional):** Only needed if you want global hotkeys (`Ctrl+Alt+J`) or simulated keystrokes to work inside elevated (Admin) applications.
* For full command lists and `n8n` webhook setup, see [USER_GUIDE.md](USER_GUIDE.md).

---

## Project Structure

| File | Responsibility |
| :--- | :--- |
| `main.py` | High-DPI awareness setup, logging initialization (`assistant.log`), Tkinter launch |
| `engine.py` | Audio stream, WebRTC VAD, `faster-whisper` STT, TTS loop, dialogue state, NLU pipeline |
| `gui.py` | 6-tab Tkinter desktop panel, live log, mic diagnostics, command/lexicon editors |
| `actions.py` | 12 action dispatchers, 33 built-in Windows OS operations, app launch/close, `n8n` |
| `linguistics.py` | Phonology (`wsim`, `skeleton`), stemming, concept frames, indirect & context pragmatics |
| `matcher.py` | Normalized fuzzy phrase & `{slot}` matcher + spoken number parser |
| `nlp.py` | Open/close intent detection, phonetic entity scoring, optional `fastembed` matcher |
| `app_index.py` | Start Menu `.lnk` + Microsoft Store (`Get-StartApps`) app indexer |
| `screen_labels.py` | Windows UI Automation foreground scanner for numbered click overlays |
| `writing.py` | Spoken-punctuation dictation formatter and offline resume bullet coach |
| `commands.json` / `config.json` / `lexicon.json` | Editable command definitions, shortcuts/settings, and linguistic rules |
